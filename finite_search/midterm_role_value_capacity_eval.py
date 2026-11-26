"""Independent preregistered holdout for nonlinear relative role value."""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Callable, Mapping, Sequence
from statistics import fmean
from typing import Any

from experiment_ops.core import Refused, encoded

from finite_search.midterm_role_data_scale_eval import make_plan as scale_plan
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
PROTOCOL = "MIDTERM_ROLE_VALUE_CAPACITY_01"
HOLDOUT_PER_TABLE = 36
REPEATS = 8
METHODS = ("nonlinear", "ridge", "ppo")
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 760600001
PRACTICAL_PPO_MARGIN = 0.05
RIDGE_MODEL_SHA = "086e8ddfbbb6145c21c753cd7bd34ea64caf9e2c2c7e3b6bd32ec85d298aba6b"
_DOMAINS = {"HOLDOUT": 760200000, "QUAL": 760300000}
_CASE_KEYS = ("root_id", "split", "table_id", "focus", "rotation", "round_band")


def collection_case(case: Row) -> Row:
    return {**case, "protocol": PROTOCOL, "replicates": REPEATS}


def make_cases(split: str) -> list[Row]:
    """Freeze balanced new source seeds without accessing any previous outcomes."""
    base = _DOMAINS[split]
    size = HOLDOUT_PER_TABLE if split == "HOLDOUT" else 1
    rows = []
    for ordinal in range(size):
        block, seat = divmod(ordinal, 4)
        for index, table in enumerate(TABLES):
            rows.append(
                {
                    "root_id": f"capacity-{split.lower()}-{table}-{ordinal:02d}",
                    "split": split,
                    "table_id": table,
                    "source_seed": base + 100 * index + ordinal,
                    "focus": (seat + index) % 4,
                    "rotation": (ordinal + index) % 6,
                    "round_band": ROUND_BANDS[(block + seat + index) % len(ROUND_BANDS)],
                }
            )
    return rows


def audit_plan(plan: Mapping[str, Sequence[Row]]) -> None:
    if plan != {key: make_cases(key) for key in _DOMAINS}:
        raise Refused("new source-game inventory differs from the preregistered split")
    prior = v1_split() + v1_split(qualification=True)
    prior += [row for cases in multi_split(train_per_table=12).values() for row in cases]
    prior += override_cases("QUAL") + override_cases("HOLDOUT")
    prior += [row for cases in scale_plan().values() for row in cases]
    fresh = [row for cases in plan.values() for row in cases]
    for key in ("root_id", "source_seed"):
        values = {row[key] for row in fresh}
        if len(values) != len(fresh) or any(row[key] in values for row in prior):
            raise Refused("formal or qualification sources overlap with a previous experiment")


def prediction_row(root: Row, scores: Mapping[str, Sequence[float]]) -> Row:
    """Capture all legal scores and the common reference-action union."""
    _audit_blind(root)
    actions = root["legal_actions"]
    if set(scores) != set(METHODS) or any(
        len(values) != len(actions) or not all(math.isfinite(value) for value in values)
        for values in scores.values()
    ):
        raise Refused("expected complete finite scores for the three frozen methods")
    choices = {name: _select(actions, scores[name]) for name in METHODS}
    return {
        "root_id": root["root_id"],
        "blind_sha256": _digest(root),
        "legal_actions": actions,
        "scores": {name: list(scores[name]) for name in METHODS},
        "selected": choices,
        "reference_actions": sorted(set(choices.values())),
    }


def seal_predictions(
    cases: Sequence[Row], rows: Sequence[Row], *, design_sha256: str, identities: Mapping[str, str]
) -> Row:
    if list(cases) != make_cases("HOLDOUT") or [row["root_id"] for row in rows] != [
        case["root_id"] for case in cases
    ]:
        raise Refused("predictions must contain every reserved holdout source exactly once")
    if (
        set(identities) != set(METHODS)
        or identities["ridge"] != RIDGE_MODEL_SHA
        or any(
            len(value) != 64 or not set(value) <= set("0123456789abcdef")
            for value in (design_sha256, *identities.values())
        )
    ):
        raise Refused("method identities do not bind the fixed Ridge and registered peers")
    content = {
        "protocol": PROTOCOL,
        "design_sha256": design_sha256,
        "split_sha256": _digest(cases),
        "identities": dict(identities),
        "rows": list(rows),
        "reference_repeats": REPEATS,
    }
    return {**content, "seal_sha256": _digest(content)}


def verify_seal(
    seal: Row, cases: Sequence[Row], *, design_sha256: str, identities: Mapping[str, str]
) -> None:
    if (
        seal_predictions(cases, seal["rows"], design_sha256=design_sha256, identities=identities)
        != seal
    ):
        raise Refused("prediction seal does not bind the frozen design and method scores")


def verify_batch(case: Row, root: Row, actions: Sequence[int], rep: int, batch: Row) -> list[Row]:
    """Validate streamed pairing and terminal evidence without re-running rollouts."""
    descriptor = collection_case(case)
    opponent_seed = _batch_stream(descriptor, rep, "opponents")
    labels: list[Row] = batch["labels"]
    actor = case["focus"]
    if (
        sorted(set(actions)) != list(actions)
        or not set(actions) <= set(root["legal_actions"])
        or batch["root_id"] != case["root_id"]
        or batch["replicate"] != rep
        or batch["blind_sha256"] != hashlib.sha256(encoded(root)).hexdigest()
        or batch["world_seed"] != _batch_stream(descriptor, rep, "world")
        or batch["opponent_stream"] != opponent_seed
        or batch["opponents"]
        != _opponents(case["table_id"], actor, case["rotation"], opponent_seed)
        or not isinstance(batch["world_hash"], str)
        or len(batch["world_hash"]) != 64
        or [item["action_id"] for item in labels] != list(actions)
    ):
        raise Refused("paired label batch differs from the authorized roles and random streams")
    for row in labels:
        role, groups, points = row["action_id"], row["ranking_groups"], row["final_scores"]
        if (
            row["root_id"] != case["root_id"]
            or row["replicate"] != rep
            or row["role"] != FOUR_PLAYER_ROLES[role].value
            or not row["actions"]
            or row["actions"][0] != [actor, role]
            or not row["end_conditions"]
            or len(row["state_hash"]) != 64
            or set(points) != {"0", "1", "2", "3"}
            or sorted(seat for group in groups for seat in group) != list(range(4))
        ):
            raise Refused("terminal row has no valid role, action or ranking witness")
        truth = {
            "rank_reward": terminal_rank(groups, actor),
            "tie_share": 1 / len(groups[0]) if actor in groups[0] else 0,
            "vp_margin": points[str(actor)] - max(v for k, v in points.items() if k != str(actor)),
        }
        if not all(_equal(row[key], value) for key, value in truth.items()):
            raise Refused("terminal reward disagrees with the ranked final scores")
    return labels


def evaluate_holdout(
    seal: Row,
    cases: Sequence[Row],
    *,
    design_sha256: str,
    identities: Mapping[str, str],
    read_root: Callable[[Row], Row],
    read_repeat: Callable[[Row, int], Row],
) -> Row:
    """Read labels only after authenticating the frozen, complete predictions."""
    verify_seal(seal, cases, design_sha256=design_sha256, identities=identities)
    report = []
    seeds: set[int] = set()
    for case, sealed in zip(cases, seal["rows"], strict=True):
        root = read_root(case)
        if (
            any(root[key] != case[key] for key in _CASE_KEYS)
            or root["context"]["visible"]["round"] != ROUND_TARGETS[case["round_band"]]
            or prediction_row(root, sealed["scores"]) != sealed
        ):
            raise Refused("blind source or selected roles do not match the sealed prediction")
        actions = sealed["reference_actions"]
        grouped: dict[int, list[Row]] = {action: [] for action in actions}
        for rep in range(REPEATS):
            batch = read_repeat(case, rep)
            for row in verify_batch(case, root, actions, rep, batch):
                grouped[row["action_id"]].append(row)
            if batch["world_seed"] in seeds:
                raise Refused("repeated public-world stream in the new holdout")
            seeds.add(batch["world_seed"])
        methods = {
            key: {
                metric: fmean(item[metric] for item in grouped[action]) for metric in TRUTH_FIELDS
            }
            for key, action in sealed["selected"].items()
        }
        report.append(
            {
                "root_id": case["root_id"],
                "table_id": case["table_id"],
                "round_band": case["round_band"],
                "focus": case["focus"],
                "selected": sealed["selected"],
                "reference_actions": actions,
                "methods": methods,
            }
        )
    return summarize(seal, report)


def _delta(row: Row, a: str, b: str, metric: str) -> float:
    return float(row["methods"][a][metric]) - float(row["methods"][b][metric])


def summarize(seal: Row, rows: Sequence[Row]) -> Row:
    strata = [[i for i, row in enumerate(rows) if row["table_id"] == table] for table in TABLES]
    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.choice(group) for group in strata for _ in group] for _ in range(BOOTSTRAP_DRAWS)]

    def comparison(left: str, right: str, metric: str, *, changed_only: bool = False) -> Row:
        keys = {
            i
            for i, row in enumerate(rows)
            if not changed_only or row["selected"][left] != row["selected"][right]
        }
        values = [_delta(row, left, right, metric) for row in rows]
        boot = sorted(
            fmean(sample) for group in draws if (sample := [values[i] for i in group if i in keys])
        )
        return {
            "roots": len(keys),
            "mean": fmean(values[i] for i in sorted(keys)) if keys else None,
            "ci_95": [_quantile(boot, 0.025), _quantile(boot, 0.975)] if boot else None,
            "defined_draws": len(boot),
        }

    pairs = (("nonlinear", "ridge"), ("nonlinear", "ppo"), ("ridge", "ppo"))
    comparisons = {
        f"{a}_minus_{b}": {metric: comparison(a, b, metric) for metric in TRUTH_FIELDS}
        for a, b in pairs
    }
    changed = {
        f"nonlinear_minus_{b}": comparison("nonlinear", b, "rank_reward", changed_only=True)
        for b in ("ridge", "ppo")
    }
    primary = comparisons["nonlinear_minus_ridge"]["rank_reward"]
    ppo = comparisons["nonlinear_minus_ppo"]["rank_reward"]
    return {
        "seal_sha256": seal["seal_sha256"],
        "roots": len(rows),
        "paired_worlds": len(rows) * REPEATS,
        "continuations": REPEATS * sum(len(row["reference_actions"]) for row in rows),
        "primary": primary,
        "nonlinear_gain_supported": primary["ci_95"][0] > 0,
        "practical_ppo_margin": PRACTICAL_PPO_MARGIN,
        "practical_ppo_gain_supported": ppo["ci_95"][0] > 0 and ppo["mean"] >= PRACTICAL_PPO_MARGIN,
        "methods": {
            name: {
                metric: fmean(row["methods"][name][metric] for row in rows)
                for metric in TRUTH_FIELDS
            }
            for name in METHODS
        },
        "same_choice_roots": len(rows) - changed["nonlinear_minus_ridge"]["roots"],
        "same_choice_rate": 1 - changed["nonlinear_minus_ridge"]["roots"] / len(rows),
        "paired_differences": comparisons,
        "changed_choice_subsets": changed,
        "per_table": {
            table: {
                "roots": len(group),
                "changed_vs_ridge": sum(
                    rows[i]["selected"]["nonlinear"] != rows[i]["selected"]["ridge"] for i in group
                ),
                "mean_nonlinear_minus_ridge": fmean(
                    _delta(rows[i], "nonlinear", "ridge", "rank_reward") for i in group
                ),
                "mean_nonlinear_minus_ppo": fmean(
                    _delta(rows[i], "nonlinear", "ppo", "rank_reward") for i in group
                ),
            }
            for table, group in zip(TABLES, strata, strict=True)
        },
        "per_root": list(rows),
    }
