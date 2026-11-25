"""Nested source-game scale comparison and independent sealed holdout evaluation."""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Callable, Mapping, Sequence
from statistics import fmean
from typing import Any

from experiment_ops.core import Refused, encoded

from finite_search.midterm_role_override_eval import make_cases as override_cases
from finite_search.midterm_role_q_collect import ROUND_TARGETS, _batch_stream, _opponents
from finite_search.midterm_role_q_eval import (
    ROUND_BANDS,
    TABLES,
    TRUTH_FIELDS,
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
from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl.rewards import terminal_rank

Row = dict[str, Any]
PROTOCOL = "MIDTERM_ROLE_DATA_SCALE_01"
SOURCE_DOMAINS = {"TRAIN": 750100000, "HOLDOUT": 750200000, "QUAL": 750300000}
SMALL_ROOTS, LARGE_ROOTS = 64, 256
HOLDOUT_PER_TABLE = 48
REPEATS = 8
ALPHA = 0.0625
METHODS = ("small", "large", "ppo", "old_q")
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 750600001
PRACTICAL_PPO_MARGIN = 0.05
_CASE_FIELDS = ("root_id", "split", "table_id", "focus", "rotation", "round_band")


def collection_case(case: Row) -> Row:
    return {**case, "protocol": PROTOCOL, "replicates": REPEATS}


def _case(phase: str, table: int, focus: int, ordinal: int, band: int) -> Row:
    name = TABLES[table]
    return {
        "root_id": f"scale-{phase.lower()}-{name}-{ordinal:02d}",
        "split": phase,
        "table_id": name,
        "focus": focus,
        "rotation": (ordinal + table) % 6,
        "round_band": ROUND_BANDS[band],
        "source_seed": SOURCE_DOMAINS[phase] + 100 * table + ordinal,
    }


def make_plan() -> dict[str, list[Row]]:
    """Interleave tables and seats, with the prespecified 64-root cohort first."""
    train = [
        _case("TRAIN", table, focus, 16 * focus + repeat, (repeat + focus + table) % 3)
        for repeat in range(16)
        for table in range(len(TABLES))
        for focus in range(4)
    ]
    holdout = [
        _case("HOLDOUT", table, focus, index * 4 + focus, (index + focus + table) % 3)
        for index in range(HOLDOUT_PER_TABLE // 4)
        for table in range(len(TABLES))
        for focus in range(4)
    ]
    qualification = [_case("QUAL", table, table, 0, table % 3) for table in range(len(TABLES))]
    return {"TRAIN": train, "HOLDOUT": holdout, "QUAL": qualification}


def audit_plan(plan: Mapping[str, Sequence[Row]]) -> None:
    """Reject changes to the exact allocation and accidental reuse of past sources."""
    if plan != make_plan():
        raise Refused("source placement, seed or small-set nesting changed")
    new = [case for cases in plan.values() for case in cases]
    old = v1_split() + v1_split(qualification=True)
    old += [case for cases in multi_split(train_per_table=12).values() for case in cases]
    old += override_cases("HOLDOUT") + override_cases("QUAL")
    ids = {case["root_id"] for case in new}
    seeds = {case["source_seed"] for case in new}
    if (
        len(ids) != len(new)
        or len(seeds) != len(new)
        or any(case["root_id"] in ids or case["source_seed"] in seeds for case in old)
    ):
        raise Refused("source inventory repeats a game identity or a historical seed")


def _check_root(case: Row, root: Row) -> None:
    _audit_blind(root)
    expected_round = ROUND_TARGETS[case["round_band"]]
    if (
        any(root[key] != case[key] for key in _CASE_FIELDS)
        or root["context"]["visible"]["round"] != expected_round
        or root["observation"]["global_features"][0] != expected_round
    ):
        raise Refused("observed root is not the frozen source-game decision")


def prediction_row(root: Row, scores: Mapping[str, Sequence[float]]) -> Row:
    """Retain all legal predictions and identify the reference action union."""
    _audit_blind(root)
    actions = root["legal_actions"]
    if set(scores) != set(METHODS) or any(
        len(values) != len(actions) or not all(math.isfinite(value) for value in values)
        for values in scores.values()
    ):
        raise Refused("all four methods must score every legal candidate finitely")
    selected = {method: _select(actions, scores[method]) for method in METHODS}
    return {
        "root_id": root["root_id"],
        "blind_sha256": _digest(root),
        "legal_actions": actions,
        "scores": {name: list(scores[name]) for name in METHODS},
        "selected": selected,
        "reference_actions": sorted(set(selected.values())),
    }


def seal_predictions(
    cases: Sequence[Row], rows: Sequence[Row], *, design_sha256: str, identities: Mapping[str, str]
) -> Row:
    """Freeze both training endpoints, baselines and every holdout choice before outcomes."""
    if list(cases) != make_plan()["HOLDOUT"] or [row["root_id"] for row in rows] != [
        case["root_id"] for case in cases
    ]:
        raise Refused("each preregistered holdout root must be sealed once in source order")
    if set(identities) != set(METHODS) or any(
        len(value) != 64 or any(letter not in "0123456789abcdef" for letter in value)
        for value in (design_sha256, *identities.values())
    ):
        raise Refused("the design and four scoring methods must have exact SHA256 identities")
    content = {
        "protocol": PROTOCOL,
        "design_sha256": design_sha256,
        "split_sha256": _digest(cases),
        "identities": dict(identities),
        "reference_repeats": REPEATS,
        "rows": list(rows),
    }
    return {**content, "seal_sha256": _digest(content)}


def verify_seal(
    seal: Row, cases: Sequence[Row], *, design_sha256: str, identities: Mapping[str, str]
) -> None:
    if (
        seal_predictions(cases, seal["rows"], design_sha256=design_sha256, identities=identities)
        != seal
    ):
        raise Refused("seal no longer matches the design, models and complete source inventory")


def verify_batch(
    case: Row, root: Row, allowed: Sequence[int], repeat: int, batch: Row
) -> list[Row]:
    """Verify the authorized candidate set, paired streams and natural terminal rows."""
    if (
        not 0 <= repeat < REPEATS
        or list(allowed) != sorted(set(allowed))
        or not set(allowed) <= set(root["legal_actions"])
    ):
        raise Refused("invalid authorized action or repeat set")
    labels: list[Row] = batch["labels"]
    focal = case["focus"]
    descriptor = collection_case(case)
    opponent_stream = _batch_stream(descriptor, repeat, "opponents")
    if (
        batch["root_id"] != case["root_id"]
        or batch["replicate"] != repeat
        or batch["world_seed"] != _batch_stream(descriptor, repeat, "world")
        or batch["opponent_stream"] != opponent_stream
        or batch["opponents"]
        != _opponents(case["table_id"], focal, case["rotation"], opponent_stream)
        or batch["blind_sha256"] != hashlib.sha256(encoded(root)).hexdigest()
        or not isinstance(batch["world_hash"], str)
        or len(batch["world_hash"]) != 64
        or [item["action_id"] for item in labels] != list(allowed)
    ):
        raise Refused("paired evidence differs from its source, candidate set or random domain")
    for label in labels:
        action = label["action_id"]
        scores, groups = label["final_scores"], label["ranking_groups"]
        if (
            label["root_id"] != case["root_id"]
            or label["replicate"] != repeat
            or label["role"] != FOUR_PLAYER_ROLES[action].value
            or not label["actions"]
            or label["actions"][0] != [focal, action]
            or not label["end_conditions"]
            or len(label["state_hash"]) != 64
            or set(scores) != {"0", "1", "2", "3"}
            or sorted(seat for group in groups for seat in group) != list(range(4))
        ):
            raise Refused("terminal receipt has an invalid action or ranking witness")
        truth = {
            "rank_reward": terminal_rank(groups, focal),
            "tie_share": 1.0 / len(groups[0]) if focal in groups[0] else 0.0,
            "vp_margin": scores[str(focal)]
            - max(value for seat, value in scores.items() if seat != str(focal)),
        }
        if any(not _equal(label[name], value) for name, value in truth.items()):
            raise Refused("recorded reward disagrees with terminal ranking or VP")
    return labels


def audit_fit_artifacts(
    small: Row,
    large: Row,
    *,
    read_root: Callable[[Row], Row],
    read_repeat: Callable[[Row, int], Row],
) -> Row:
    """Verify both endpoint cohorts against the same immutable TRAIN label inventory."""
    cases = make_plan()["TRAIN"]
    feature_identity = None
    for size, name, fit in ((SMALL_ROOTS, "small", small), (LARGE_ROOTS, "large", large)):
        model = fit["model"]
        if (
            fit["protocol"] != PROTOCOL
            or fit["arm"] != name
            or fit["coverage"]["size"] != size
            or not _equal(fit["effective_mean_loss_alpha"], ALPHA)
            or not _equal(model["alpha"] / fit["root_weight_total"], ALPHA)
            or fit["model_sha256"] != hashlib.sha256(encoded(model)).hexdigest()
            or [item["root_id"] for item in fit["sources"]]
            != [case["root_id"] for case in cases[:size]]
        ):
            raise Refused(
                "training endpoint differs from the registered cohort or mean-loss penalty"
            )
        identity = model["schema"], model["arm"], model["features"], model["alpha"]
        if feature_identity is not None and identity != feature_identity:
            raise Refused("training endpoints use different feature or model definitions")
        feature_identity = identity
    if small["sources"] != large["sources"][:SMALL_ROOTS]:
        raise Refused("the two fits do not share identical labels for the nested small set")

    totals: dict[str, Row] = {}
    roles = pairs = 0
    seeds: set[int] = set()
    for count, (case, source) in enumerate(zip(cases, large["sources"], strict=True), 1):
        root = read_root(case)
        _check_root(case, root)
        if (
            source["source_seed"] != case["source_seed"]
            or source["blind_sha256"] != hashlib.sha256(encoded(root)).hexdigest()
            or len(source["label_sha256"]) != REPEATS
        ):
            raise Refused("endpoint evidence names an unregistered root or repeat count")
        actions = root["legal_actions"]
        roles += len(actions)
        pairs += REPEATS * math.comb(len(actions), 2)
        for repeat, digest in enumerate(source["label_sha256"]):
            batch = read_repeat(case, repeat)
            verify_batch(case, root, actions, repeat, batch)
            if batch["world_seed"] in seeds or hashlib.sha256(encoded(batch)).hexdigest() != digest:
                raise Refused("training world seed or committed label fingerprint differs")
            seeds.add(batch["world_seed"])
        if count in (SMALL_ROOTS, LARGE_ROOTS):
            name, fit = ("small", small) if count == SMALL_ROOTS else ("large", large)
            measured = {
                "roots": count,
                "distinct_role_labels": roles,
                "distinct_action_repeat_labels": roles * REPEATS,
                "paired_targets": pairs,
            }
            if fit["model"]["training_coverage"] != measured:
                raise Refused("model coverage disagrees with the committed legal-role labels")
            totals[name] = measured
    return {"nested_roots": SMALL_ROOTS, "worlds": len(seeds), "measured_coverage": totals}


def evaluate_holdout(
    seal: Row,
    cases: Sequence[Row],
    *,
    design_sha256: str,
    identities: Mapping[str, str],
    read_root: Callable[[Row], Row],
    read_repeat: Callable[[Row, int], Row],
) -> Row:
    """Independently recompute policy choices and outcomes from the sealed test sources."""
    verify_seal(seal, cases, design_sha256=design_sha256, identities=identities)
    rows = []
    world_seeds: set[int] = set()
    for case, sealed in zip(cases, seal["rows"], strict=True):
        root = read_root(case)
        _check_root(case, root)
        if prediction_row(root, sealed["scores"]) != sealed:
            raise Refused("sealed choices differ from the legal method predictions")
        actions = sealed["reference_actions"]
        evidence: dict[int, list[Row]] = {action: [] for action in actions}
        for repeat in range(REPEATS):
            batch = read_repeat(case, repeat)
            for row in verify_batch(case, root, actions, repeat, batch):
                evidence[row["action_id"]].append(row)
            if batch["world_seed"] in world_seeds:
                raise Refused("duplicate holdout world stream")
            world_seeds.add(batch["world_seed"])
        summaries = {
            method: {
                metric: fmean(row[metric] for row in evidence[action]) for metric in TRUTH_FIELDS
            }
            for method, action in sealed["selected"].items()
        }
        rows.append(
            {
                "root_id": case["root_id"],
                "table_id": case["table_id"],
                "round_band": case["round_band"],
                "focus": case["focus"],
                "selected": sealed["selected"],
                "candidate_count": len(actions),
                "methods": summaries,
            }
        )
    return summarize(seal, rows)


def _diff(row: Row, left: str, right: str, metric: str) -> float:
    return float(row["methods"][left][metric]) - float(row["methods"][right][metric])


def summarize(seal: Row, rows: Sequence[Row]) -> Row:
    """Compare the two set sizes, with distinct PPO and historical-Q comparisons."""
    strata = [[i for i, row in enumerate(rows) if row["table_id"] == table] for table in TABLES]
    rng = random.Random(BOOTSTRAP_SEED)
    samples = [
        [rng.choice(group) for group in strata for _ in group] for _ in range(BOOTSTRAP_DRAWS)
    ]

    def interval(left: str, right: str, metric: str) -> Row:
        values = [_diff(row, left, right, metric) for row in rows]
        draws = sorted(fmean(values[i] for i in indexes) for indexes in samples)
        return {
            "roots": len(values),
            "mean": fmean(values),
            "ci_95": [_quantile(draws, 0.025), _quantile(draws, 0.975)],
        }

    comparisons = [
        ("large", "small"),
        ("large", "ppo"),
        ("large", "old_q"),
        ("small", "ppo"),
        ("small", "old_q"),
    ]
    paired = {
        f"{left}_minus_{right}": {metric: interval(left, right, metric) for metric in TRUTH_FIELDS}
        for left, right in comparisons
    }
    primary = paired["large_minus_small"]["rank_reward"]
    ppo = paired["large_minus_ppo"]["rank_reward"]
    same = sum(row["selected"]["large"] == row["selected"]["small"] for row in rows)
    return {
        "seal_sha256": seal["seal_sha256"],
        "roots": len(rows),
        "paired_worlds": len(rows) * REPEATS,
        "continuations": sum(row["candidate_count"] for row in rows) * REPEATS,
        "same_choice_roots": same,
        "same_choice_rate": same / len(rows),
        "primary": primary,
        "scale_gain_supported": primary["ci_95"][0] > 0,
        "practical_ppo_margin": PRACTICAL_PPO_MARGIN,
        "practical_ppo_gain_supported": ppo["mean"] >= PRACTICAL_PPO_MARGIN and ppo["ci_95"][0] > 0,
        "methods": {
            name: {
                metric: fmean(row["methods"][name][metric] for row in rows)
                for metric in TRUTH_FIELDS
            }
            for name in METHODS
        },
        "paired_differences": paired,
        "per_table": {
            table: {
                "roots": len(group),
                "mean_scale_gain": fmean(
                    _diff(rows[i], "large", "small", "rank_reward") for i in group
                ),
                "mean_large_minus_ppo": fmean(
                    _diff(rows[i], "large", "ppo", "rank_reward") for i in group
                ),
            }
            for table, group in zip(TABLES, strata, strict=True)
        },
        "per_root": list(rows),
    }
