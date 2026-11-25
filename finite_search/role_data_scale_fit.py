"""Fit the same full-role, root-equal model at both registered training sizes."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Any

from experiment_ops.core import Deadline, Refused

from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value_fit as relative
from finite_search.midterm_role_q_eval import _audit_blind

Row = dict[str, Any]
FULL_ARM = "all_roles_full"
ROOT_WEIGHT_TOTAL = 64.0


def _full_role_plan(roots: Mapping[str, Row], repeats: int) -> Row:
    rows = []
    for root_id in sorted(roots):
        root = roots[root_id]
        _audit_blind(root)
        if root["split"] != "TRAIN" or root["root_id"] != root_id:
            raise Refused("model fitting only accepts registered TRAIN sources")
        actions = root["legal_actions"]
        pairs = [
            [rep, left, right] for rep in range(repeats) for left, right in combinations(actions, 2)
        ]
        rows.append(
            {
                "root_id": root_id,
                "legal_actions": actions,
                "repeat_count": repeats,
                "masks": {FULL_ARM: pairs},
            }
        )
    legal_roles = sum(len(row["legal_actions"]) for row in rows)
    return {
        "rows": rows,
        "coverage": {
            FULL_ARM: {
                "roots": len(rows),
                "distinct_role_labels": legal_roles,
                "distinct_action_repeat_labels": legal_roles * repeats,
                "paired_targets": sum(len(row["masks"][FULL_ARM]) for row in rows),
            }
        },
    }


def _coverage(cases: Sequence[Row], agreement: Mapping[str, bool]) -> Row:
    return {
        "size": len(cases),
        "tables": dict(Counter(case["table_id"] for case in cases)),
        "rounds": dict(Counter(case["round_band"] for case in cases)),
        "focal_seats": {str(k): v for k, v in Counter(case["focus"] for case in cases).items()},
        "ppo_e6_agree": sum(agreement.values()),
        "ppo_e6_disagree": len(cases) - sum(agreement.values()),
    }


def fit_arm(m: Row, cases: Sequence[Row], arm: str, lease: Deadline) -> Row:
    """Read only the named arm's registered TRAIN roots and paired terminal labels."""
    roots, sources = {}, []
    agreement: dict[str, bool] = {}
    rewards: dict[str, list[dict[int, float]]] = {}
    for case in cases:
        lease.check()
        root_id = case["root_id"]
        if root_id in roots or case["split"] != "TRAIN":
            raise Refused("the fitted arm must use distinct registered TRAIN roots")
        root = collect.load_blind(m, case)
        roots[root_id] = root
        nomination = native._require(m, f"training-strata/{root_id}")
        if (
            nomination["root_id"] != root_id
            or nomination["blind_sha256"] != collect._digest(root)
            or not set(nomination["proposals"].values()) <= set(root["legal_actions"])
        ):
            raise Refused("training nomination provenance differs from the source")
        agreement[root_id] = nomination["proposals"]["E6"] == nomination["proposals"]["ppo"]
        repeats = case["replicates"]
        rewards[root_id] = []
        row = {
            "root_id": root_id,
            "source_seed": case["source_seed"],
            "blind_sha256": collect._digest(root),
            "ppo_e6_agree": agreement[root_id],
            "label_sha256": [],
        }
        for rep in range(repeats):
            lease.check()
            batch = collect.load_batch(m, case, rep)
            if (
                batch["root_id"] != root_id
                or batch["replicate"] != rep
                or batch["blind_sha256"] != row["blind_sha256"]
                or batch["world_seed"] != collect._batch_stream(case, rep, "world")
                or batch["opponent_stream"] != collect._batch_stream(case, rep, "opponents")
                or [label["action_id"] for label in batch["labels"]] != root["legal_actions"]
            ):
                raise Refused("fit labels do not cover the frozen within-world legal role set")
            row["label_sha256"].append(collect._digest(batch))
            rewards[root_id].append(
                {label["action_id"]: label["rank_reward"] for label in batch["labels"]}
            )
        sources.append(row)
    if len({case["replicates"] for case in cases}) != 1:
        raise Refused("all roots in a training arm must use the same repeat count")
    plan = _full_role_plan(roots, cases[0]["replicates"])
    model = relative.fit_models(
        plan, roots, rewards, arms=(FULL_ARM,), root_weight_total=ROOT_WEIGHT_TOTAL
    )[FULL_ARM]
    lease.check()
    return {
        "protocol": m["protocol"],
        "arm": arm,
        "model": model,
        "model_sha256": collect._digest(model),
        "coverage": _coverage(cases, agreement),
        "effective_mean_loss_alpha": relative.ALPHA / ROOT_WEIGHT_TOTAL,
        "root_weight_total": ROOT_WEIGHT_TOTAL,
        "sources": sources,
    }
