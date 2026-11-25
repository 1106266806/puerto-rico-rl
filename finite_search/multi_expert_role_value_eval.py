"""Blind split, immutable predictions and paired acceptance for multi-expert role value."""

from __future__ import annotations

import hashlib
import math
import os
import random
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

from experiment_ops.core import Refused, checked, encoded, read, sha, within
from f21_lr_retention.storage import verify

from finite_search.midterm_role_q_collect import ROUND_TARGETS, _opponents
from finite_search.midterm_role_q_eval import (
    BOOTSTRAP_DRAWS,
    ROUND_BANDS,
    TABLES,
    TRUTH_FIELDS,
    _audit_blind,
    _digest,
    _equal,
    _quantile,
    _rank_metrics,
    _select,
)
from finite_search.midterm_role_q_eval import (
    make_split as v1_split,
)
from finite_search.midterm_role_q_eval import (
    model_scores as v1_scores,
)
from finite_search.search import logits, stream
from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl.rewards import terminal_rank

Row = dict[str, Any]
Scorer = Callable[[Mapping[str, Any], Sequence[int]], Sequence[float]]
PROTOCOL = "MIDTERM_MULTI_EXPERT_ROLE_VALUE_01"
SOURCE_DOMAINS = {"TRAIN": 730100000, "HOLDOUT": 730200000, "QUAL": 730300000}
HOLDOUT_PER_TABLE = 24
HOLDOUT_REPEATS = 8
BOOTSTRAP_SEED = 730600001
FROZEN_BASELINES = ("ppo", "e6_direct", "expert_direct", "v1_q")
PRIMARY_METRIC = "rank_reward"
_COMPARATIVE_METRICS = (PRIMARY_METRIC, "concordance", "vp_margin", "tie_share")


def make_split(*, train_per_table: int) -> dict[str, list[Row]]:
    """Register each independent source once before collecting observations or labels."""
    if not 12 <= train_per_table <= 96 or train_per_table % 12:
        raise Refused("training size must balance three rounds and four seats within each table")
    cases: dict[str, list[Row]] = {phase: [] for phase in SOURCE_DOMAINS}
    for table_index, table in enumerate(TABLES):
        for phase, count in (
            ("TRAIN", train_per_table),
            ("HOLDOUT", HOLDOUT_PER_TABLE),
            ("QUAL", 1),
        ):
            for index in range(count):
                block, seat = divmod(index, 4)
                focus = (seat + table_index) % 4
                band = block % len(ROUND_BANDS) if phase != "QUAL" else table_index % 3
                cases[phase].append(
                    {
                        "root_id": f"multi-{phase.lower()}-{table}-{index:02d}",
                        "source_seed": SOURCE_DOMAINS[phase] + 100 * table_index + index,
                        "table_id": table,
                        "focus": focus,
                        "rotation": (index + table_index) % 6,
                        "round_band": ROUND_BANDS[band],
                        "split": phase,
                    }
                )
    audit_split(cases, train_per_table=train_per_table)
    return cases


def audit_split(cases: Mapping[str, Sequence[Row]], *, train_per_table: int) -> None:
    """Check seed, source identity and prespecified table, round and seat balance."""
    if set(cases) != set(SOURCE_DOMAINS):
        raise Refused("TRAIN, HOLDOUT and QUAL plans must be frozen together")
    rows = [row for group in cases.values() for row in group]
    seeds = {row["source_seed"] for row in rows}
    old_seeds = {row["source_seed"] for row in v1_split() + v1_split(qualification=True)}
    if len(seeds) != len(rows) or seeds & old_seeds:
        raise Refused("source seeds overlap between splits or with v1")
    if len({row["root_id"] for row in rows}) != len(rows):
        raise Refused("source identities overlap")
    for phase, size in (("TRAIN", train_per_table), ("HOLDOUT", HOLDOUT_PER_TABLE), ("QUAL", 1)):
        phase_cases = cases[phase]
        if len(phase_cases) != size * len(TABLES) or any(
            row["split"] != phase for row in phase_cases
        ):
            raise Refused(f"unexpected source membership for {phase}")
        for table_index, table in enumerate(TABLES):
            table_cases = [row for row in phase_cases if row["table_id"] == table]
            counts = Counter((row["round_band"], row["focus"]) for row in table_cases)
            expected_seeds = {SOURCE_DOMAINS[phase] + 100 * table_index + i for i in range(size)}
            if (
                len(table_cases) != size
                or {row["source_seed"] for row in table_cases} != expected_seeds
            ):
                raise Refused(f"unexpected seed or count in {phase}/{table}")
            if phase != "QUAL" and counts != {
                (band, seat): size // 12 for band in ROUND_BANDS for seat in range(4)
            }:
                raise Refused(f"unbalanced source plan in {phase}/{table}")


def label_seed(case: Mapping[str, Any], replicate: int, purpose: str) -> int:
    """Return the versioned stream shared by all candidate roles in a repeat."""
    if replicate < 0 or (case["split"] != "TRAIN" and replicate >= HOLDOUT_REPEATS):
        raise Refused("replicate lies outside the admissible label stream")
    if purpose not in ("world", "opponents"):
        raise Refused("unknown terminal-label random stream")
    return stream(PROTOCOL, "terminal-label", case["split"], case["root_id"], replicate, purpose)


def audit_training_budget(
    actions: Mapping[str, Sequence[int]],
    proposals: Mapping[str, Mapping[str, int]],
    usage: Mapping[str, Mapping[str, Sequence[Sequence[int]]]],
    *,
    samples_per_root: int,
    generated_repeats: int | Mapping[str, int],
) -> Row:
    """Verify actual label keys used by each coverage arm before interpreting its contrast."""
    arms = {"e6_only", "multi_teacher", "all_roles_matched", "all_roles_full"}
    if set(usage) != arms or set(actions) != set(proposals) or not actions:
        raise Refused("training allocation is missing a root, proposal or contrast arm")
    if any(set(usage[arm]) != set(actions) for arm in arms):
        raise Refused("matched arms must use exactly the same training source games")
    totals = Counter[str]()
    for root_id, legal in actions.items():
        nominee = proposals[root_id]
        repeats = (
            generated_repeats if isinstance(generated_repeats, int) else generated_repeats[root_id]
        )
        if set(nominee) != {"ppo", "e6_direct", "expert_direct"} or set(nominee.values()) - set(
            legal
        ):
            raise Refused("missing or illegal teacher nomination in training allocation")
        for arm in arms:
            selected = usage[arm][root_id]
            selected_keys = {tuple(label) for label in selected}
            if len(selected) != len(selected_keys) or any(
                action not in legal or repeat not in range(repeats)
                for action, repeat in selected_keys
            ):
                raise Refused(f"duplicate or unregistered training label: {arm}/{root_id}")
            used_actions = {action for action, _ in selected_keys}
            expected = {
                "e6_only": {nominee["ppo"], nominee["e6_direct"]},
                "multi_teacher": set(nominee.values()),
                "all_roles_matched": set(legal),
                "all_roles_full": set(legal),
            }
            size = len(legal) * repeats if arm == "all_roles_full" else samples_per_root
            if len(selected) != size or used_actions != expected[arm]:
                raise Refused(f"training label budget or action coverage differs: {arm}/{root_id}")
            totals[arm] += len(selected)
    return {
        "roots": len(actions),
        "terminal_labels": dict(sorted(totals.items())),
        "usage_sha256": _digest(usage),
    }


def audit_training_plan(plan: Row, source_rows: Sequence[Row]) -> Row:
    """Recount training mask coverage and label cost without refitting the models."""
    by_id = {row["blind"]["root_id"]: row for row in source_rows}
    if len(by_id) != len(source_rows) or any(
        row["blind"]["split"] != "TRAIN" for row in source_rows
    ):
        raise Refused("training audit requires unique training roots")
    plans = {row["root_id"]: row for row in plan["rows"]}
    excluded = {
        root_id
        for root_id, row in by_id.items()
        if row["proposals"]["ppo"] == row["proposals"]["E6"]
    }
    if (
        len(plans) != len(plan["rows"])
        or plans.keys() != by_id.keys() - excluded
        or set(plan["excluded_ppo_e6_agree"]) != excluded
    ):
        raise Refused("training arms do not use the same eligible source games")
    actions, proposals, repeats = {}, {}, {}
    usage: dict[str, dict[str, list[tuple[int, int]]]] = defaultdict(dict)
    for root_id, item in plans.items():
        source = by_id[root_id]
        actions[root_id] = source["blind"]["legal_actions"]
        repeats[root_id] = source["repeats"]
        if item["legal_actions"] != actions[root_id] or item["repeat_count"] != repeats[root_id]:
            raise Refused("training mask differs from source candidate or repeat inventory")
        raw = source["proposals"]
        proposals[root_id] = {
            "ppo": raw["ppo"],
            "e6_direct": raw["E6"],
            "expert_direct": raw[plan["complement"]],
        }
        for arm, mask in item["masks"].items():
            if any(left >= right for _, left, right in mask) or len(
                {tuple(pair) for pair in mask}
            ) != len(mask):
                raise Refused("training mask has a repeated or unordered action pair")
            usage[arm][root_id] = sorted(
                {(action, rep) for rep, left, right in mask for action in (left, right)}
            )
    evidence = audit_training_budget(
        actions,
        proposals,
        usage,
        samples_per_root=plan["matched_labels_per_root"],
        generated_repeats=repeats,
    )
    for arm, labels in evidence["terminal_labels"].items():
        reported = plan["coverage"][arm]
        pairs = sum(len(item["masks"][arm]) for item in plans.values())
        if (
            reported["distinct_action_repeat_labels"] != labels
            or reported["paired_targets"] != pairs
        ):
            raise Refused("reported training coverage differs from actual masks")
    return evidence


def frozen_baselines(
    root: Row,
    focal: Any,
    v1_model: Row,
    *,
    e6_nomination: int,
    expert_nomination: int,
) -> dict[str, list[float]]:
    """Use raw PPO logits, v1 scores and the two teachers' actual top choices."""
    observation = _audit_blind(root)
    actions = root["legal_actions"]
    if e6_nomination not in actions or expert_nomination not in actions:
        raise Refused("teacher nomination lies outside the full legal set")
    ppo = logits(focal, observation)
    return {
        "ppo": [float(ppo[action]) for action in actions],
        "e6_direct": [float(action == e6_nomination) for action in actions],
        "expert_direct": [float(action == expert_nomination) for action in actions],
        "v1_q": v1_scores(v1_model, root["observation"], actions),
    }


def _check_root(case: Row, root: Row) -> None:
    _audit_blind(root)
    keys = ("root_id", "split", "table_id", "focus", "rotation", "round_band")
    if any(root[key] != case[key] for key in keys):
        raise Refused("blind root identity differs from the frozen source plan")
    expected_round = ROUND_TARGETS[case["round_band"]]
    if (
        root["context"]["visible"]["round"] != expected_round
        or root["observation"]["global_features"][0] != expected_round
    ):
        raise Refused("blind root does not occur at the reserved round")


def prediction_row(root: Row, scores: Row, scorers: Mapping[str, Scorer]) -> Row:
    """Freeze learned inference with the rules-visible tensor as its only state input."""
    _audit_blind(root)
    actions = tuple(root["legal_actions"])
    if set(scores) != set(FROZEN_BASELINES) or set(scores) & set(scorers):
        raise Refused("frozen baselines and learned inference names must be distinct")
    all_scores = {
        **scores,
        **{
            name: [float(value) for value in scorer(root["observation"], actions)]
            for name, scorer in scorers.items()
        },
    }
    for method, values in all_scores.items():
        if len(values) != len(actions) or any(not math.isfinite(value) for value in values):
            raise Refused(f"missing or nonfinite scores for {method}")
    for name in ("e6_direct", "expert_direct"):
        if sorted(all_scores[name]) != [0.0] * (len(actions) - 1) + [1.0]:
            raise Refused(f"direct baseline must have exactly one legal nominee: {name}")
    return {
        "root_id": root["root_id"],
        "blind_sha256": _digest(root),
        "actions": list(actions),
        "scores": all_scores,
        "selected": {method: _select(actions, values) for method, values in all_scores.items()},
    }


def seal_predictions(
    cases: Sequence[Row],
    rows: Sequence[Row],
    *,
    design_sha256: str,
    identities: Mapping[str, str],
    primary_contrasts: Sequence[tuple[str, str]],
) -> Row:
    """Bind the plan, immutable evaluator inputs and scores before generating reference labels."""
    if not primary_contrasts or len(set(primary_contrasts)) != len(primary_contrasts):
        raise Refused("the primary selection contrasts must be fixed and unique")
    if not set(FROZEN_BASELINES) < set(identities):
        raise Refused("all frozen baselines and at least one learned method are required")
    fingerprints = [design_sha256, *identities.values()]
    if any(
        len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value)
        for value in fingerprints
    ):
        raise Refused("every frozen evaluator input needs a canonical SHA256")
    if any(
        left == right or left not in identities or right not in identities
        for left, right in primary_contrasts
    ):
        raise Refused("unregistered primary contrast")
    expected = [case["root_id"] for case in cases]
    indexed = {row["root_id"]: row for row in rows}
    if (
        len(rows) != len(expected)
        or set(indexed) != set(expected)
        or len(set(expected)) != len(expected)
    ):
        raise Refused("the prediction seal must contain every registered holdout once")
    if len(expected) != HOLDOUT_PER_TABLE * len(TABLES) or any(
        case["split"] != "HOLDOUT" for case in cases
    ):
        raise Refused("the seal requires the complete independent holdout plan")
    for row in rows:
        if set(row) != {"root_id", "blind_sha256", "actions", "scores", "selected"}:
            raise Refused("non-prediction data cannot be included in the blind seal")
        if set(row["scores"]) != set(identities) or set(row["selected"]) != set(identities):
            raise Refused("each registered method must predict every root")
        actions = row["actions"]
        if (
            not 4 <= len(actions) <= 7
            or sorted(set(actions)) != actions
            or not set(actions) <= set(range(7))
        ):
            raise Refused("sealed predictions must cover the full canonical legal role set")
        if any(
            len(values) != len(actions) or not all(math.isfinite(value) for value in values)
            for values in row["scores"].values()
        ):
            raise Refused("sealed method scores must be finite and complete")
        if any(
            row["selected"][name] != _select(row["actions"], values)
            for name, values in row["scores"].items()
        ):
            raise Refused("serialized selection differs from frozen scores")
    content = {
        "protocol": PROTOCOL,
        "design_sha256": design_sha256,
        "split_sha256": _digest(cases),
        "identities": dict(identities),
        "primary_contrasts": [list(pair) for pair in primary_contrasts],
        "reference_repeats": HOLDOUT_REPEATS,
        "rows": [indexed[root_id] for root_id in expected],
    }
    return {**content, "seal_sha256": _digest(content)}


def verify_seal(seal: Row, cases: Sequence[Row], design_sha256: str) -> None:
    content = {key: value for key, value in seal.items() if key != "seal_sha256"}
    if (
        seal["protocol"] != PROTOCOL
        or seal["reference_repeats"] != HOLDOUT_REPEATS
        or seal["seal_sha256"] != _digest(content)
        or seal["design_sha256"] != design_sha256
        or seal["split_sha256"] != _digest(cases)
    ):
        raise Refused("prediction seal differs from the registered design")
    rebuilt = seal_predictions(
        cases,
        seal["rows"],
        design_sha256=design_sha256,
        identities=seal["identities"],
        primary_contrasts=[tuple(pair) for pair in seal["primary_contrasts"]],
    )
    if rebuilt != seal:
        raise Refused("unexpected or misordered prediction content")


def committed_files(manifest: Row, key: str, names: tuple[str, ...]) -> dict[str, Path]:
    """Check independent D and F copies using the existing backup-first receipt format."""
    primary = Path(manifest["primary"])
    prefix = within(primary / "main", key)
    receipt = verify(manifest, prefix)
    if receipt["identity"] != {"key": key, "binding": manifest["binding"]} or set(
        receipt["files"]
    ) != set(names):
        raise Refused(f"unexpected transaction identity or inventory: {key}")
    mirror = Path(manifest["backup"]) / prefix.resolve().relative_to(primary.resolve())
    local_receipt = prefix / "receipt.json"
    backup_receipt = mirror / "receipts" / f"{sha(local_receipt)}.json"
    if os.path.samefile(local_receipt, backup_receipt):
        raise Refused(f"transaction receipts alias: {key}")
    result = {}
    for name in names:
        local, backup = within(prefix, name), within(mirror, name)
        checked(backup, receipt["files"][name])
        if os.path.samefile(local, backup):
            raise Refused(f"transaction payload aliases its backup: {key}/{name}")
        result[name] = backup
    return result


def verify_label_batch(case: Row, root: Row, batch: Row, replicate: int) -> list[Row]:
    """Recheck label identity, common-world streams and reward against the terminal record."""
    actions = root["legal_actions"]
    labels: list[Row] = batch["labels"]
    focus = case["focus"]
    world_hash = batch["world_hash"]
    opponents = label_seed(case, replicate, "opponents")
    if (
        batch["root_id"] != case["root_id"]
        or batch["replicate"] != replicate
        or batch["world_seed"] != label_seed(case, replicate, "world")
        or batch["opponent_stream"] != opponents
        or batch["opponents"] != _opponents(case["table_id"], focus, case["rotation"], opponents)
        or batch["blind_sha256"] != hashlib.sha256(encoded(root)).hexdigest()
        or not isinstance(world_hash, str)
        or len(world_hash) != 64
        or [item["action_id"] for item in labels] != actions
    ):
        raise Refused("terminal batch differs from its frozen root, repeat or candidate set")
    for item in labels:
        action = item["action_id"]
        groups = item["ranking_groups"]
        scores = item["final_scores"]
        if (
            item["root_id"] != case["root_id"]
            or item["replicate"] != replicate
            or item["role"] != FOUR_PLAYER_ROLES[action].value
            or not item["end_conditions"]
            or len(item["state_hash"]) != 64
            or not item["actions"]
            or item["actions"][0] != [focus, action]
            or sorted(seat for group in groups for seat in group) != [0, 1, 2, 3]
            or set(scores) != {"0", "1", "2", "3"}
        ):
            raise Refused("invalid terminal role, action prefix, scores or ranking groups")
        expected = {
            "rank_reward": terminal_rank(groups, focus),
            "tie_share": 1.0 / len(groups[0]) if focus in groups[0] else 0.0,
            "vp_margin": scores[str(focus)]
            - max(value for seat, value in scores.items() if seat != str(focus)),
        }
        if any(not _equal(item[key], value) for key, value in expected.items()):
            raise Refused("terminal metrics disagree with the ranked scores")
    return labels


def _mean(values: Sequence[float | None]) -> float | None:
    defined = [value for value in values if value is not None]
    return fmean(defined) if defined else None


def _evaluate_root(case: Row, prediction: Row, evidence: dict[int, list[Row]]) -> Row:
    actions = prediction["actions"]
    truths = {
        key: [fmean(row[key] for row in evidence[action]) for action in actions]
        for key in TRUTH_FIELDS
    }
    rank = truths[PRIMARY_METRIC]
    half = HOLDOUT_REPEATS // 2
    halves = [
        [
            fmean(row[PRIMARY_METRIC] for row in evidence[action][start : start + half])
            for action in actions
        ]
        for start in (0, half)
    ]
    nominations = {prediction["selected"][name] for name in ("e6_direct", "expert_direct")}
    best = {action for action, score in zip(actions, rank, strict=True) if _equal(score, max(rank))}
    stability = _rank_metrics(*halves)
    reverse = _rank_metrics(*halves[::-1])
    chosen = {}
    for method, scores in prediction["scores"].items():
        action = prediction["selected"][method]
        offset = actions.index(action)
        chosen[method] = {
            "selected": action,
            "unproposed": action not in nominations,
            **_rank_metrics(scores, rank),
            **{key: truths[key][offset] for key in TRUTH_FIELDS},
        }
    return {
        "root_id": case["root_id"],
        "table_id": case["table_id"],
        "round_band": case["round_band"],
        "focus": case["focus"],
        "experts_disagree": len(nominations) == 2,
        "unproposed_candidates": len(actions) - len(nominations),
        "has_unproposed_best": bool(best - nominations),
        "all_best_unproposed": not bool(best & nominations),
        "truth_all_tied": _equal(max(rank), min(rank)),
        "candidate_truth": {
            key: dict(zip(actions, values, strict=True)) for key, values in truths.items()
        },
        "stability_4plus4": {
            **stability,
            "reverse_concordance": reverse["concordance"],
            "reverse_pair_coverage": reverse["pair_coverage"],
        },
        "methods": chosen,
    }


def evaluate_holdout(
    seal: Row,
    cases: Sequence[Row],
    *,
    design_sha256: str,
    read_root: Callable[[Row], Row],
    read_repeat: Callable[[Row, int], Row],
) -> Row:
    """Recompute a frozen comparison using committed evidence, without fitting or simulating."""
    verify_seal(seal, cases, design_sha256)
    rows = []
    seeds: set[int] = set()
    for case, prediction in zip(cases, seal["rows"], strict=True):
        root = read_root(case)
        _check_root(case, root)
        if (
            prediction["blind_sha256"] != _digest(root)
            or prediction["actions"] != root["legal_actions"]
        ):
            raise Refused("sealed prediction is bound to a different blind observation")
        evidence: dict[int, list[Row]] = defaultdict(list)
        for repeat in range(HOLDOUT_REPEATS):
            batch = read_repeat(case, repeat)
            for row in verify_label_batch(case, root, batch, repeat):
                evidence[row["action_id"]].append(row)
            if batch["world_seed"] in seeds or batch["opponent_stream"] in seeds:
                raise Refused("terminal-label random streams overlap")
            seeds.update((batch["world_seed"], batch["opponent_stream"]))
        rows.append(_evaluate_root(case, prediction, evidence))
    return _summarize(seal, rows)


def _summarize(seal: Row, rows: list[Row]) -> Row:
    methods = tuple(seal["identities"])
    primary = [tuple(pair) for pair in seal["primary_contrasts"]]
    contrast_label_count = ("all_roles_full", "all_roles_matched")
    contrasts = dict.fromkeys(
        primary
        + ([contrast_label_count] if set(contrast_label_count) <= set(methods) else [])
        + [
            (method, baseline)
            for method in methods
            if method not in FROZEN_BASELINES
            for baseline in FROZEN_BASELINES
        ]
    )

    def difference(row: Row, left: str, right: str, metric: str) -> float | None:
        a, b = (row["methods"][method][metric] for method in (left, right))
        return None if a is None or b is None else a - b

    def describe(group: list[Row]) -> Row:
        comparable = sum(not row["truth_all_tied"] for row in group)
        return {
            "roots": len(group),
            "comparable_roots": comparable,
            "all_tied_roots": len(group) - comparable,
            "all_best_unproposed_roots": sum(row["all_best_unproposed"] for row in group),
            "has_unproposed_best_roots": sum(row["has_unproposed_best"] for row in group),
            "methods": {
                method: {
                    metric: _mean([row["methods"][method][metric] for row in group])
                    for metric in (*_COMPARATIVE_METRICS, "pair_coverage", "unproposed")
                }
                for method in methods
            },
            "stability_4plus4": {
                metric: _mean([row["stability_4plus4"][metric] for row in group])
                for metric in (
                    "concordance",
                    "pair_coverage",
                    "reverse_concordance",
                    "reverse_pair_coverage",
                )
            },
            "paired_differences": {
                f"{left}_minus_{right}": {
                    metric: _mean([difference(row, left, right, metric) for row in group])
                    for metric in _COMPARATIVE_METRICS
                }
                for left, right in contrasts
            },
        }

    groups = {table: [row for row in rows if row["table_id"] == table] for table in TABLES}
    samples = _stratified_samples(rows)
    comparisons = {}
    for left, right in contrasts:
        pair = {}
        for metric in _COMPARATIVE_METRICS:
            values = [difference(row, left, right, metric) for row in rows]
            draws = sorted(
                value
                for indexes in samples
                if (value := _mean([values[i] for i in indexes])) is not None
            )
            # Only the prespecified primary selection comparisons make simultaneous claims.
            tail = (
                0.025 / len(primary)
                if (left, right) in primary and metric == PRIMARY_METRIC
                else 0.025
            )
            pair[metric] = {
                "mean": _mean(values),
                "roots": sum(value is not None for value in values),
                "defined_draws": len(draws),
                "interval_level": 1 - 2 * tail,
                "interval": [_quantile(draws, tail), _quantile(draws, 1 - tail)] if draws else None,
            }
        comparisons[f"{left}_minus_{right}"] = pair
    return {
        "seal_sha256": seal["seal_sha256"],
        "primary_metric": PRIMARY_METRIC,
        "primary_contrasts": seal["primary_contrasts"],
        "reference_repeats": HOLDOUT_REPEATS,
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "overall": describe(rows),
        "per_table": {table: describe(group) for table, group in groups.items()},
        "expert_disagreement": describe([row for row in rows if row["experts_disagree"]]),
        "all_best_unproposed": describe([row for row in rows if row["all_best_unproposed"]]),
        "paired_differences": comparisons,
        "per_root": rows,
    }


def _stratified_samples(rows: Sequence[Row]) -> list[list[int]]:
    rng = random.Random(BOOTSTRAP_SEED)
    strata = [[i for i, row in enumerate(rows) if row["table_id"] == table] for table in TABLES]
    return [[rng.choice(group) for group in strata for _ in group] for _ in range(BOOTSTRAP_DRAWS)]


def first_holdout_attempt(
    manifest: Row,
    cases: Sequence[Row],
    *,
    design_sha256: str,
    seal_key: str,
) -> Row:
    """Build the first admission record for the controller to commit before worker launch."""
    path = committed_files(manifest, seal_key, ("data.json",))["data.json"]
    seal = read(path)
    verify_seal(seal, cases, design_sha256)
    if any(
        file.is_file()
        for side in ("primary", "backup")
        for file in (Path(manifest[side]) / "main/label-runs/HOLDOUT").rglob("*")
    ):
        raise Refused("holdout label files existed before the first admitted dispatch")
    return {
        "binding": manifest["binding"],
        "stage": "holdout-labels",
        "ordinal": 0,
        "seal_sha256": seal["seal_sha256"],
        "dispatched_at_ns": time.time_ns(),
    }


def audit_holdout_receipts(
    manifest: Row,
    cases: Sequence[Row],
    *,
    design_sha256: str,
    seal_key: str,
    first_attempt: Path,
) -> Row:
    """Read F evidence only after confirming D/F seal receipt times and the dispatch binding."""
    seal_file = committed_files(manifest, seal_key, ("data.json",))["data.json"]
    seal = read(seal_file)
    verify_seal(seal, cases, design_sha256)
    primary_seal = within(Path(manifest["primary"]) / "main", seal_key) / "receipt.json"
    backup_seal = seal_file.parent / "receipts" / f"{sha(primary_seal)}.json"
    attempt_rel = first_attempt.resolve().relative_to(Path(manifest["primary"]).resolve())
    backup_attempt = Path(manifest["backup"]) / attempt_rel
    checked(backup_attempt, sha(first_attempt))
    attempt = read(first_attempt)
    seal_committed = max(primary_seal.stat().st_mtime_ns, backup_seal.stat().st_mtime_ns)
    dispatched = attempt["dispatched_at_ns"]
    if (
        attempt["stage"] != "holdout-labels"
        or attempt["ordinal"] != 0
        or attempt["binding"] != manifest["binding"]
        or attempt["seal_sha256"] != seal["seal_sha256"]
        or not seal_committed < dispatched <= first_attempt.stat().st_mtime_ns
    ):
        raise Refused("the first holdout label attempt lacks a prior matching seal")

    expected_batches = {
        (case["root_id"], str(repeat)) for case in cases for repeat in range(HOLDOUT_REPEATS)
    }
    for side in ("primary", "backup"):
        base = Path(manifest[side]) / "main/label-runs/HOLDOUT"
        available = {
            (path.parent.parent.name, path.parent.name) for path in base.glob("*/*/data.json")
        }
        if available != expected_batches:
            raise Refused(f"unexpected complete holdout batch inventory on {side}")

    def root_reader(case: Row) -> Row:
        key = f"roots/HOLDOUT/{case['root_id']}"
        files = committed_files(manifest, key, ("blind.json", "source.json"))
        descriptor = {**case, "protocol": PROTOCOL, "replicates": HOLDOUT_REPEATS}
        if read(files["source.json"])["descriptor"] != descriptor:
            raise Refused("source receipt does not match the reserved source seed")
        return read(files["blind.json"])

    def repeat_reader(case: Row, repeat: int) -> Row:
        key = f"label-runs/HOLDOUT/{case['root_id']}/{repeat}"
        files = committed_files(manifest, key, ("data.json",))
        if files["data.json"].stat().st_mtime_ns < dispatched:
            raise Refused("holdout reference payload predates the admitted dispatch")
        return read(files["data.json"])

    return evaluate_holdout(
        seal, cases, design_sha256=design_sha256, read_root=root_reader, read_repeat=repeat_reader
    )
