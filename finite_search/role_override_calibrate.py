"""Cross-fitted, TRAIN-only calibration for one selective PPO override rule."""

from __future__ import annotations

from collections import Counter
from statistics import fmean
from typing import Any

from experiment_ops.core import Deadline, Refused

from finite_search import midterm_role_override_eval as evaluation
from finite_search import midterm_role_q as native
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_fit as fit
from finite_search.midterm_role_q_eval import _audit_blind, _select
from finite_search.search import logits

Row = dict[str, Any]
Q_ARM = "all_roles_full"


def actor_logits(blind: Row, focal: Any) -> list[float]:
    scores = logits(focal, _audit_blind(blind))
    return [float(scores[action]) for action in blind["legal_actions"]]


def _fold_plan(plan: Row, excluded: set[str]) -> Row:
    # Preserve the historical full arm's supervision support. Every root still
    # participates in OOF calibration, including the original agreement roots.
    rows = [row for row in plan["rows"] if row["root_id"] not in excluded]
    coverage = {}
    for arm in fit.ARMS:
        masks = [row["masks"][arm] for row in rows]
        coverage[arm] = {
            "roots": len(rows),
            "distinct_role_labels": sum(len({a for _, x, y in p for a in (x, y)}) for p in masks),
            "distinct_action_repeat_labels": sum(fit._label_count(p) for p in masks),
            "paired_targets": sum(map(len, masks)),
        }
    return {**plan, "rows": rows, "coverage": coverage}


def calibrate(
    m: Row,
    train_cohorts: list[tuple[Row, list[Row], str]],
    previous_plan: Row,
    focal: Any,
    lease: Deadline,
) -> Row:
    """Refit the prior estimator on four complements and select one OOF threshold."""
    descriptors, addresses = {}, {}
    roots, ppo_by_root = {}, {}
    rewards: dict[str, list[dict[int, float]]] = {}
    supported = {r["root_id"] for r in previous_plan["rows"]}
    excluded = set(previous_plan["excluded_ppo_e6_agree"])
    for storage, cases, origin in train_cohorts:
        for case in cases:
            lease.check()
            root_id = case["root_id"]
            if root_id in roots or case["split"] != "TRAIN":
                raise Refused("invalid source for OOF calibration")
            blind, source = advice.source_record(storage, case)
            roots[root_id] = blind
            ppo_by_root[root_id] = actor_logits(blind, focal)
            if (
                _select(blind["legal_actions"], ppo_by_root[root_id])
                != source["actual_role_action"]
            ):
                raise Refused("replayed frozen PPO choice differs from the TRAIN source")
            repeats = case.get("replicates", 4)
            addresses[root_id] = {"archive": storage["protocol"], "repeat_count": repeats}
            descriptors[root_id] = {**case, "origin": origin}
            rewards[root_id] = []
            for rep in range(repeats):
                lease.check()
                batch = collect.load_batch(storage, case, rep)
                if (
                    batch["root_id"] != root_id
                    or batch["replicate"] != rep
                    or batch["blind_sha256"] != collect._digest(blind)
                    or batch["world_seed"] != collect._batch_stream(case, rep, "world")
                    or batch["opponent_stream"] != collect._batch_stream(case, rep, "opponents")
                    or [r["action_id"] for r in batch["labels"]] != blind["legal_actions"]
                ):
                    raise Refused(
                        "calibration label receipt differs from the registered TRAIN batch"
                    )
                rewards[root_id].append({r["action_id"]: r["rank_reward"] for r in batch["labels"]})
                addresses[root_id].setdefault("label_sha256", []).append(collect._digest(batch))
    if supported & excluded or supported | excluded != set(roots):
        raise Refused("historical supervision support does not partition all TRAIN roots")
    actual_sources = {
        key: {
            field: value for field, value in row.items() if field not in {"protocol", "replicates"}
        }
        for key, row in descriptors.items()
    }
    if actual_sources != {row["root_id"]: row for row in evaluation.training_sources()}:
        raise Refused(
            "TRAIN receipt source assignments differ from the calibration preregistration"
        )
    fold_plan = evaluation.make_folds()
    rows, identities, fit_receipts = [], [], []
    for assignment in fold_plan:
        lease.check()
        fold, validation_ids = assignment["fold"], assignment["validation_root_ids"]
        plan = _fold_plan(previous_plan, set(validation_ids))
        fit_ids = sorted(row["root_id"] for row in plan["rows"])
        model = fit.fit_models(
            plan,
            {key: roots[key] for key in fit_ids},
            {key: rewards[key] for key in fit_ids},
        )[Q_ARM]
        fold_manifest = {
            "fold": fold,
            "fit_root_ids": fit_ids,
            "validation_root_ids": validation_ids,
            "fit_seeds_sha256": collect._digest([descriptors[k]["source_seed"] for k in fit_ids]),
            "validation_seeds_sha256": collect._digest(
                [descriptors[k]["source_seed"] for k in validation_ids]
            ),
            "model": model,
            "model_sha256": collect._digest(model),
            "preprocessing_sha256": collect._digest(
                {name: model[name] for name in ("features", "center", "scale")}
            ),
        }
        key = f"calibration/folds/{fold}"
        native._save(m, key, fold_manifest, lease)
        identities.append({"key": key, "sha256": collect._digest(fold_manifest)})
        fit_receipts.append(fold_manifest)
        for root_id in validation_ids:
            root = roots[root_id]
            q_scores = fit.score(model, _audit_blind(root), root["legal_actions"])
            item = evaluation.prediction_row(
                root, ppo_by_root[root_id], q_scores, {"mode": "retain"}
            )
            ppo, candidate = item["selected"]["ppo"], item["selected"]["full_q"]
            paired = [rep[candidate] - rep[ppo] for rep in rewards[root_id]]
            rows.append(
                {
                    **item,
                    **descriptors[root_id],
                    **addresses[root_id],
                    "fold": fold,
                    "ppo_e6_agree": root_id in excluded,
                    "paired_gain": paired,
                    "reward_delta": fmean(paired),
                    "gap": max(0.0, item["gap"]),
                    "ppo": ppo,
                    "full_q": candidate,
                    "model_sha256": fold_manifest["model_sha256"],
                }
            )
    evaluation.audit_crossfit(fold_plan, fit_receipts, rows, expected_support=sorted(supported))
    outcome = evaluation.calibrate_threshold(rows)
    coverage = {}
    for field in ("origin", "table_id", "focus", "round_band", "ppo_e6_agree"):
        coverage[field] = {
            str(bucket): {
                "roots": count,
                **_coverage(rows, field, bucket, outcome["threshold"]),
            }
            for bucket, count in Counter(row[field] for row in rows).items()
        }
    return {
        "protocol": evaluation.PROTOCOL,
        "folds": identities,
        "fold_plan": fold_plan,
        "deployed_model_sha256": m["assets"]["all_roles_full"],
        "fit_support": "historical_all_roles_full",
        "training_support_roots": len(supported),
        "calibration_roots": len(rows),
        "source_coverage": coverage,
        "outcome": outcome,
        "calibrated_choices": {
            row["root_id"]: _calibrated_choice(row, outcome["threshold"]) for row in rows
        },
        "rows": rows,
    }


def _coverage(
    rows: list[Row], field: str, bucket: str | bool | int, threshold: float | None
) -> Row:
    members = [row for row in rows if row[field] == bucket]
    selected = [row for row in members if _calibrated_choice(row, threshold) != row["ppo"]]
    return {
        "full_q_differs": sum(row["full_q"] != row["ppo"] for row in members),
        "overridden": len(selected),
        "override_rate": len(selected) / len(members),
        "mean_gain": sum(row["reward_delta"] for row in selected) / len(members),
    }


def _calibrated_choice(row: Row, threshold: float | None) -> int:
    if threshold is not None and row["gap"] >= threshold:
        return int(row["full_q"])
    return int(row["ppo"])
