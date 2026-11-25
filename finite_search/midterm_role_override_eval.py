"""Prespecified source split, cross-fit calibration, and selective-override evaluation."""

from __future__ import annotations

import hashlib
import math
import random
from collections import defaultdict
from collections.abc import Callable, Sequence
from statistics import fmean, variance
from typing import Any

from experiment_ops.core import Refused, encoded

from finite_search.midterm_role_q_collect import ROUND_TARGETS, _opponents
from finite_search.midterm_role_q_eval import (
    ROUND_BANDS,
    TABLES,
    _audit_blind,
    _digest,
    _equal,
    _quantile,
    _select,
)
from finite_search.midterm_role_q_eval import (
    make_split as v1_split,
)
from finite_search.multi_expert_role_value_eval import make_split as multi_split
from finite_search.search import stream
from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl.rewards import terminal_rank

Row = dict[str, Any]
PROTOCOL = "MIDTERM_ROLE_OVERRIDE_01"
HOLDOUT_PER_TABLE = 36
REPEATS = 8
FOLDS = 4
BOOTSTRAP_SEED = 740600001
BOOTSTRAP_DRAWS = 10_000
MIN_EFFECT = 0.05
METHODS = ("ppo", "full_q", "override")
SEEDS = {"HOLDOUT": 740200000, "QUAL": 740300000}
GAP_QUANTILES = (0.0, 0.25, 0.5, 0.75)
MIN_CALIBRATION_RATE, MAX_CALIBRATION_RATE = 0.125, 0.5
_CASE_FIELDS = ("root_id", "split", "table_id", "focus", "rotation", "round_band")


def make_cases(split: str) -> list[Row]:
    """Freeze the blind and qualification seeds independently of the training assets."""
    base = SEEDS[split]
    size = HOLDOUT_PER_TABLE if split == "HOLDOUT" else 1
    rows = []
    for index, table in enumerate(TABLES):
        for root in range(size):
            block, seat = divmod(root, 4)
            band = block % len(ROUND_BANDS) if split == "HOLDOUT" else index % len(ROUND_BANDS)
            rows.append(
                {
                    "root_id": f"override-{split.lower()}-{table}-{root:02d}",
                    "split": split,
                    "table_id": table,
                    "source_seed": base + index * 100 + root,
                    "focus": (seat + index) % 4,
                    "round_band": ROUND_BANDS[band],
                    "rotation": (root + index) % 6,
                }
            )
    return rows


def training_sources() -> list[Row]:
    """Return only the two frozen TRAIN inventories used by the prior experiment."""
    old = [row for row in v1_split() if row["split"] == "TRAIN"]
    recent = multi_split(train_per_table=12)["TRAIN"]
    return [
        {**row, "origin": origin}
        for origin, cases in (("v1_train", old), ("new_train", recent))
        for row in cases
    ]


def make_folds() -> list[Row]:
    """Assign entire source games by a separate hash stream within each origin and table."""
    strata: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for case in training_sources():
        strata[case["origin"], case["table_id"]].append(case)
    checks: list[list[str]] = [[] for _ in range(FOLDS)]
    for cases in strata.values():
        ranked = sorted(
            cases, key=lambda row: (stream(PROTOCOL, "crossfit", row["root_id"]), row["root_id"])
        )
        for index, case in enumerate(ranked):
            checks[index % FOLDS].append(case["root_id"])
    roots = {case["root_id"] for case in training_sources()}
    return [
        {
            "fold": fold,
            "training_root_ids": sorted(roots - set(ids)),
            "validation_root_ids": sorted(ids),
        }
        for fold, ids in enumerate(checks)
    ]


def audit_crossfit(
    fold_plan: Sequence[Row],
    fit_receipts: Sequence[Row],
    oof: Sequence[Row],
    *,
    expected_support: Sequence[str] | None = None,
) -> None:
    """Bind each calibration row to a held-out-fold model and the two TRAIN inventories."""
    if list(fold_plan) != make_folds() or len(fit_receipts) != FOLDS:
        raise Refused("crossfit plan differs from the frozen source-game folds")
    cases = {row["root_id"]: row for row in training_sources()}
    validation = {root: item["fold"] for item in fold_plan for root in item["validation_root_ids"]}
    seen = set()
    support: set[str] = set()
    models = {}
    for item, receipt in zip(fold_plan, fit_receipts, strict=True):
        raw_fit_ids = receipt["fit_root_ids"]
        fit_ids = set(raw_fit_ids)
        if (
            receipt["fold"] != item["fold"]
            or len(raw_fit_ids) != len(fit_ids)
            or not fit_ids
            or not fit_ids <= set(item["training_root_ids"])
        ):
            raise Refused("fold fit includes a validation, non-TRAIN or duplicate source")
        models[item["fold"]] = receipt["model_sha256"]
        support.update(fit_ids)
    if expected_support is not None and support != set(expected_support):
        raise Refused("crossfit changed the frozen full-Q training support")
    for item, receipt in zip(fold_plan, fit_receipts, strict=True):
        if set(receipt["fit_root_ids"]) != support & set(item["training_root_ids"]):
            raise Refused(
                "a fold did not fit the fixed common training support outside its validation set"
            )
    for row in oof:
        root_id = row["root_id"]
        if root_id not in cases or root_id in seen or validation[root_id] != row["fold"]:
            raise Refused("missing, duplicate or non-TRAIN out-of-fold calibration source")
        if (
            row["table_id"] != cases[root_id]["table_id"]
            or row["model_sha256"] != models[row["fold"]]
        ):
            raise Refused("out-of-fold prediction is not bound to its retained model and source")
        seen.add(root_id)
    if seen != cases.keys():
        raise Refused("every registered training source requires an out-of-fold prediction")


def _oof_stats(rows: Sequence[Row], threshold: float) -> Row:
    by_table: dict[str, list[float]] = defaultdict(list)
    changed = 0
    for row in rows:
        active = row["ppo"] != row["full_q"] and row["gap"] >= threshold
        changed += int(active)
        by_table[row["table_id"]].append(float(row["reward_delta"]) if active else 0.0)
    n = len(rows)
    gain = fmean(value for group in by_table.values() for value in group)
    standard_error = math.sqrt(
        sum(len(group) * variance(group) for group in by_table.values()) / n**2
    )
    return {
        "threshold": threshold,
        "changed_roots": changed,
        "change_rate": changed / n,
        "mean_reward_gain": gain,
        "standard_error": standard_error,
        "selection_score": gain - standard_error,
    }


def calibrate_threshold(oof: Sequence[Row]) -> Row:
    """Choose the preregistered gap threshold from TRAIN predictions only."""
    source_by_id = {row["root_id"]: row for row in training_sources()}
    if len(oof) != len(source_by_id) or {row["root_id"] for row in oof} != source_by_id.keys():
        raise Refused("calibration must cover only the complete TRAIN source inventory")
    for row in oof:
        changed = row["ppo"] != row["full_q"]
        if (
            row["table_id"] != source_by_id[row["root_id"]]["table_id"]
            or any(not math.isfinite(row[key]) for key in ("gap", "reward_delta"))
            or (changed and row["gap"] < 0)
            or (not changed and (row["gap"] != 0 or row["reward_delta"] != 0))
        ):
            raise Refused("invalid out-of-fold action, advantage or outcome")
    positive = sorted(
        row["gap"] for row in oof if row["ppo"] != row["full_q"] and row["gap"] > 1e-12
    )
    content = {"calibration_source_sha256": _digest(oof), "calibration_roots": len(oof)}
    if not positive:
        return {
            **content,
            "mode": "retain",
            "threshold": None,
            "reason": "no_positive_gap",
            "trials": [],
        }
    trials = [
        _oof_stats(oof, value) for value in sorted({_quantile(positive, q) for q in GAP_QUANTILES})
    ]
    eligible = [
        row for row in trials if MIN_CALIBRATION_RATE <= row["change_rate"] <= MAX_CALIBRATION_RATE
    ]
    best = (
        max(eligible, key=lambda row: (row["selection_score"], row["threshold"]))
        if eligible
        else trials[-1]
    )
    return {
        **content,
        "mode": "threshold",
        "threshold": best["threshold"],
        "reason": "rank_gain_minus_se" if eligible else "fallback_q75",
        "trials": trials,
        "chosen": best,
    }


def prediction_row(
    root: Row, ppo_scores: Sequence[float], q_scores: Sequence[float], gate: Row
) -> Row:
    """Construct the three decisions from identical legal action and observation data."""
    _audit_blind(root)
    actions = root["legal_actions"]
    if any(
        len(scores) != len(actions) or any(not math.isfinite(s) for s in scores)
        for scores in (ppo_scores, q_scores)
    ):
        raise Refused("baseline scores must be complete and finite")
    ppo, full_q = _select(actions, ppo_scores), _select(actions, q_scores)
    gap = max(0.0, float(q_scores[actions.index(full_q)] - q_scores[actions.index(ppo)]))
    replace = gate["mode"] == "threshold" and full_q != ppo and gap >= gate["threshold"]
    return {
        "root_id": root["root_id"],
        "blind_sha256": _digest(root),
        "legal_actions": actions,
        "ppo_scores": list(ppo_scores),
        "q_scores": list(q_scores),
        "gap": gap,
        "selected": {"ppo": ppo, "full_q": full_q, "override": full_q if replace else ppo},
        "reference_actions": sorted({ppo, full_q}),
    }


def seal_predictions(
    cases: Sequence[Row],
    rows: Sequence[Row],
    *,
    gate: Row,
    design_sha256: str,
    model_sha256: str,
    ppo_sha256: str,
) -> Row:
    """Bind all choices, the fitted calibration and policy identities before truth."""
    if list(cases) != make_cases("HOLDOUT") or len(rows) != len(cases):
        raise Refused("the complete reserved blind split must be sealed")
    if gate["mode"] not in ("retain", "threshold") or (
        gate["mode"] == "threshold"
        and (not math.isfinite(gate["threshold"]) or gate["threshold"] <= 0)
    ):
        raise Refused("invalid frozen threshold")
    if [row["root_id"] for row in rows] != [case["root_id"] for case in cases]:
        raise Refused("sealed predictions must follow the unique source-game plan")
    content = {
        "protocol": PROTOCOL,
        "split_sha256": _digest(cases),
        "design_sha256": design_sha256,
        "model_sha256": model_sha256,
        "ppo_sha256": ppo_sha256,
        "gate_sha256": _digest(gate),
        "reference_repeats": REPEATS,
        "rows": list(rows),
    }
    return {**content, "seal_sha256": _digest(content)}


def verify_seal(
    seal: Row,
    cases: Sequence[Row],
    *,
    gate: Row,
    design_sha256: str,
    model_sha256: str,
    ppo_sha256: str,
) -> None:
    if (
        seal_predictions(
            cases,
            seal["rows"],
            gate=gate,
            design_sha256=design_sha256,
            model_sha256=model_sha256,
            ppo_sha256=ppo_sha256,
        )
        != seal
    ):
        raise Refused("holdout prediction seal differs from the preregistered model, split or gate")


def verify_batch(
    case: Row, root: Row, reference_actions: list[int], replicate: int, batch: Row
) -> list[Row]:
    """Confirm exactly the policy-choice union and recompute the registered terminal metrics."""
    labels: list[Row] = batch["labels"]
    focal = case["focus"]
    random_seed = stream(
        PROTOCOL, "terminal-label", case["split"], case["root_id"], replicate, "opponents"
    )
    world = stream(PROTOCOL, "terminal-label", case["split"], case["root_id"], replicate, "world")
    if (
        batch["root_id"] != case["root_id"]
        or batch["replicate"] != replicate
        or batch["world_seed"] != world
        or batch["opponent_stream"] != random_seed
        or batch["opponents"] != _opponents(case["table_id"], focal, case["rotation"], random_seed)
        or batch["blind_sha256"] != hashlib.sha256(encoded(root)).hexdigest()
        or not isinstance(batch["world_hash"], str)
        or len(batch["world_hash"]) != 64
        or [item["action_id"] for item in labels] != reference_actions
    ):
        raise Refused("terminal receipt differs from the sealed legal choices or streams")
    for result in labels:
        action, scores, ranks = (
            result["action_id"],
            result["final_scores"],
            result["ranking_groups"],
        )
        if (
            result["replicate"] != replicate
            or result["root_id"] != case["root_id"]
            or result["role"] != FOUR_PLAYER_ROLES[action].value
            or not result["actions"]
            or result["actions"][0] != [focal, action]
            or not result["end_conditions"]
            or len(result["state_hash"]) != 64
            or set(scores) != {"0", "1", "2", "3"}
            or sorted(seat for group in ranks for seat in group) != list(range(4))
            or not _equal(result["rank_reward"], terminal_rank(ranks, focal))
            or not _equal(
                result["vp_margin"],
                scores[str(focal)] - max(v for k, v in scores.items() if k != str(focal)),
            )
        ):
            raise Refused("terminal trace disagrees with its role, ranking or score")
    return labels


def evaluate_holdout(
    seal: Row,
    cases: Sequence[Row],
    *,
    gate: Row,
    design_sha256: str,
    model_sha256: str,
    ppo_sha256: str,
    read_root: Callable[[Row], Row],
    read_repeat: Callable[[Row, int], Row],
) -> Row:
    """Score frozen policies on all source games, counting unchanged roots as zero gain."""
    verify_seal(
        seal,
        cases,
        gate=gate,
        design_sha256=design_sha256,
        model_sha256=model_sha256,
        ppo_sha256=ppo_sha256,
    )
    rows = []
    for case, prediction in zip(cases, seal["rows"], strict=True):
        root = read_root(case)
        if (
            any(root[key] != case[key] for key in _CASE_FIELDS)
            or root["context"]["visible"]["round"] != ROUND_TARGETS[case["round_band"]]
            or prediction_row(root, prediction["ppo_scores"], prediction["q_scores"], gate)
            != prediction
        ):
            raise Refused(
                "sealed prediction does not match its observable source or the frozen gate"
            )
        evidence: dict[int, list[Row]] = defaultdict(list)
        actions = prediction["reference_actions"]
        for replicate in range(REPEATS):
            batch = read_repeat(case, replicate)
            for result in verify_batch(case, root, actions, replicate, batch):
                evidence[result["action_id"]].append(result)
        selected = prediction["selected"]
        by_method = {
            name: {
                key: fmean(row[key] for row in evidence[action])
                for key in ("rank_reward", "vp_margin")
            }
            for name, action in selected.items()
        }
        pair_sign = None
        if len(actions) == 2:
            differences = [
                a["rank_reward"] - b["rank_reward"]
                for a, b in zip(
                    evidence[selected["full_q"]], evidence[selected["ppo"]], strict=True
                )
            ]
            halves = (fmean(differences[:4]), fmean(differences[4:]))
            pair_sign = {
                "first": halves[0],
                "second": halves[1],
                "non_tied_agreement": None
                if any(_equal(item, 0.0) for item in halves)
                else float(halves[0] * halves[1] > 0.0),
            }
        rows.append(
            {
                "root_id": case["root_id"],
                "table_id": case["table_id"],
                "selected": selected,
                "modified": selected["override"] != selected["ppo"],
                "candidate_count": len(actions),
                "methods": by_method,
                "split_half": pair_sign,
            }
        )
    return summarize(seal, rows)


def _difference(row: Row, baseline: str, key: str) -> float:
    return float(row["methods"]["override"][key]) - float(row["methods"][baseline][key])


def summarize(seal: Row, rows: Sequence[Row]) -> Row:
    strata = [
        [index for index, row in enumerate(rows) if row["table_id"] == table] for table in TABLES
    ]
    changed = [bool(row["modified"]) for row in rows]
    rng = random.Random(BOOTSTRAP_SEED)
    samples = [
        [rng.choice(group) for group in strata for _ in group] for _ in range(BOOTSTRAP_DRAWS)
    ]

    def comparison(baseline: str, key: str, conditional: bool = False) -> Row:
        values = [_difference(row, baseline, key) for row in rows]
        subset = [value for i, value in enumerate(values) if not conditional or changed[i]]
        draws = []
        for sample in samples:
            measured = [values[i] for i in sample if not conditional or changed[i]]
            if measured:
                draws.append(fmean(measured))
        draws.sort()
        return {
            "roots": len(subset),
            "mean": fmean(subset) if subset else None,
            "ci_95": [_quantile(draws, 0.025), _quantile(draws, 0.975)] if draws else None,
            "defined_draws": len(draws),
        }

    primary = comparison("ppo", "rank_reward")
    estimate, interval = primary["mean"], primary["ci_95"]
    half = [
        row["split_half"]["non_tied_agreement"] for row in rows if row["split_half"] is not None
    ]
    comparable_halves = [value for value in half if value is not None]
    return {
        "seal_sha256": seal["seal_sha256"],
        "roots": len(rows),
        "paired_worlds": len(rows) * REPEATS,
        "continuations": sum(row["candidate_count"] for row in rows) * REPEATS,
        "primary_override_minus_ppo": primary,
        "supported": estimate >= MIN_EFFECT and interval[0] > 0,
        "minimum_practical_effect": MIN_EFFECT,
        "modified_roots": sum(changed),
        "override_rate": sum(changed) / len(rows),
        "modified_subset_override_minus_ppo": comparison("ppo", "rank_reward", conditional=True),
        "auxiliary_override_minus_full_q": comparison("full_q", "rank_reward"),
        "auxiliary_override_minus_ppo_vp_margin": comparison("ppo", "vp_margin"),
        "methods": {
            name: {
                metric: fmean(row["methods"][name][metric] for row in rows)
                for metric in ("rank_reward", "vp_margin")
            }
            for name in METHODS
        },
        "per_table": {
            table: {
                "roots": len(group),
                "overrides": sum(rows[i]["modified"] for i in group),
                "mean_reward_gain": fmean(
                    _difference(rows[i], "ppo", "rank_reward") for i in group
                ),
            }
            for table, group in zip(TABLES, strata, strict=True)
        },
        "split_half": {
            "paired_choice_roots": len(half),
            "non_tied_in_both_halves": len(comparable_halves),
            "agreement": fmean(comparable_halves) if comparable_halves else None,
        },
        "per_root": list(rows),
    }
