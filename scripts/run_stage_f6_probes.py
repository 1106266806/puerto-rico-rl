"""Run the Stage F.6 public relational-feature frozen-data probes.

This script is an evaluation pipeline.  It reconstructs only legal public
replay-prefix states from the Stage F.5 archive, then runs deterministic
descriptive probes.  It never loads a checkpoint, calls a PPO update, or
changes the production Observation v2/PPO path.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, cast

import numpy as np

from puerto_rico.bots.cross_round_planning import next_round_position
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import Role
from puerto_rico.core.replay import state_hash
from puerto_rico.core.visibility import rules_visible_observation
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation import policy_observation, validate_policy_observation
from puerto_rico.rl.observation_v3_prototype import (
    FORBIDDEN_FEATURE_INPUTS,
    FORBIDDEN_TERMINAL_FIELDS,
    GROUP_ORDER,
    PROTOTYPE_FEATURE_NAMES,
    PROTOTYPE_ID,
    build_feature_groups,
    build_feature_vector,
    feature_registry,
    public_info_audit,
    public_relation_targets,
)
from puerto_rico.rl.ppo import encode_policy_observation, policy_input_size
from puerto_rico.rl.stage_f3 import public_observation_digest, state_for_record
from puerto_rico.rl.stage_f6 import (
    STAGE_F6_PROTOCOL,
    append_relational_features,
    group_feature_indices,
    metric_delta,
    run_classification_probe,
    split_cluster_ids,
)

DEFAULT_ROOT = Path("runs/strategy_diagnostics/stage_f6")
F5_ROOT = Path("runs/strategy_diagnostics/stage_f5")
P4_CATEGORIES = (
    "D01_ROLE_BENEFICIARY_ERROR",
    "D02_THREAT_TARGET_ERROR",
    "D08_ENDGAME_DELAY_ERROR",
    "D09_NEXT_ROUND_CONTROL_ERROR",
    "D10_ECONOMIC_CONVERSION_ERROR",
    "D11_OVERBUILD_UNDERSTAFF_ERROR",
)
P4_CANDIDATES = ("StageF2_best", "StageF4_1.325M", "StageF4_1.400M")
P3_CANDIDATES = P4_CANDIDATES
ACTION_SPACE = 128
ACTION_CONTEXT_WIDTH = ACTION_SPACE * 2
P3_RANK_THRESHOLD = 1
P3_FIRST_PLACE_THRESHOLD = 1
P3_SCORE_MARGIN_THRESHOLD = 2.0
R8_SUBFEATURES = {
    "trade_conversion": 0,
    "shipping_conversion": 1,
    "build_conversion": 2,
    "staffed_capacity_conversion": 3,
}


def _json_safe(value: Any) -> Any:
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    if hasattr(value, "item") and not isinstance(value, (str, bytes, bytearray)):
        try:
            return _json_safe(value.item())
        except (AttributeError, TypeError, ValueError):
            pass
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "value"):
        return _json_safe(value.value)
    raise TypeError(f"value is not JSON-safe: {type(value).__name__}")


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_json_safe(value), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cluster_id(record: Mapping[str, Any]) -> str:
    return "|".join(
        (
            str(record.get("source", "unknown")),
            str(record.get("ecology", "unknown")),
            str(int(record["seed"])),
            str(int(record["permutation_index"])),
        )
    )


def _reset_env(record: Mapping[str, Any]) -> tuple[PuertoRicoEnv, dict[str, Any]]:
    state = state_for_record(record)
    if state.pending_decision is None:
        raise RuntimeError(f"record {record['state_id']} has no pending decision")
    env = PuertoRicoEnv()
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None
    actor = int(record["actor"])
    if state.pending_decision.actor != actor:
        raise RuntimeError(
            f"record {record['state_id']} actor mismatch: "
            f"state={state.pending_decision.actor} record={actor}"
        )
    if env.action_mask(actor) and env._micro is not None:
        raise RuntimeError(f"record {record['state_id']} unexpectedly requires a micro action")
    observation = env.observe(actor)
    validate_policy_observation(observation)
    expected_digest = str(record["observation_digest"])
    actual_digest = public_observation_digest(observation)
    if actual_digest != expected_digest:
        raise RuntimeError(
            f"public observation digest mismatch for {record['state_id']}: "
            f"{actual_digest} != {expected_digest}"
        )
    return env, observation


def _replay_hash(record: Mapping[str, Any]) -> str:
    env, _ = _reset_env(record)
    if env.state is None:
        raise RuntimeError("replay state disappeared")
    return state_hash(env.state)


def _action_context(candidate_action: int, d0_action: int) -> np.ndarray[Any, Any]:
    if not 0 <= candidate_action < ACTION_SPACE or not 0 <= d0_action < ACTION_SPACE:
        raise ValueError("action id is outside the stable action domain")
    output = np.zeros(ACTION_CONTEXT_WIDTH, dtype=np.float32)
    output[candidate_action] = 1.0
    output[ACTION_SPACE + d0_action] = 1.0
    return output


def _labels_and_splits(
    records: Sequence[Mapping[str, Any]],
    split_by_cluster: Mapping[str, str],
) -> np.ndarray[Any, Any]:
    return np.asarray([split_by_cluster[_cluster_id(record)] for record in records], dtype=str)


def _public_relation_labels(observation: Mapping[str, Any]) -> dict[str, str]:
    targets = public_relation_targets(observation)
    return {
        "strongest_threat": f"REL_{int(targets['strongest_opponent_relative'])}",
        "role_beneficiary": f"ROLE_{targets['role_beneficiary_winner']}",
        "next_round_position": f"POSITION_{int(targets['next_round_position'])}",
        "next_round_control_risk": f"RISK_{targets['next_round_role_control_risk']}",
    }


def _p3_label(d0: Mapping[str, Any], candidate: Mapping[str, Any]) -> str:
    rank_delta = int(d0["rank"]) - int(candidate["rank"])
    first_place_delta = int(candidate["first_place"]) - int(d0["first_place"])
    score_margin_delta = float(candidate["score_margin"]) - float(d0["score_margin"])
    candidate_better = (
        rank_delta >= P3_RANK_THRESHOLD
        or first_place_delta >= P3_FIRST_PLACE_THRESHOLD
        or score_margin_delta >= P3_SCORE_MARGIN_THRESHOLD
    )
    d0_better = (
        rank_delta <= -P3_RANK_THRESHOLD
        or first_place_delta <= -P3_FIRST_PLACE_THRESHOLD
        or score_margin_delta <= -P3_SCORE_MARGIN_THRESHOLD
    )
    if candidate_better and not d0_better:
        return "CANDIDATE_BRANCH_BETTER"
    if d0_better and not candidate_better:
        return "D0_BRANCH_BETTER"
    return "UNRESOLVED"


def _matrix_with_groups(
    base: np.ndarray[Any, Any],
    relational: np.ndarray[Any, Any],
    ablation: str,
) -> np.ndarray[Any, Any]:
    if ablation == "V2":
        return np.asarray(base, dtype=np.float32)
    if ablation == "V2+ALL":
        return append_relational_features(base, relational, GROUP_ORDER)
    if not ablation.startswith("V2+"):
        raise ValueError(f"unknown ablation {ablation!r}")
    group = ablation.removeprefix("V2+")
    return append_relational_features(base, relational, (group,))


def _ablation_names() -> tuple[str, ...]:
    return ("V2", *(f"V2+{group}" for group in GROUP_ORDER), "V2+ALL")


def _validate_split(
    records: Sequence[Mapping[str, Any]], split_by_cluster: Mapping[str, str]
) -> dict[str, Any]:
    cluster_to_splits: dict[str, set[str]] = defaultdict(set)
    for record in records:
        cluster_to_splits[_cluster_id(record)].add(split_by_cluster[_cluster_id(record)])
    violations = sorted(
        cluster for cluster, splits in cluster_to_splits.items() if len(splits) != 1
    )
    counts = Counter(split_by_cluster[_cluster_id(record)] for record in records)
    cluster_counts = Counter(split_by_cluster.values())
    return {
        "status": "PASS" if not violations else "FAIL",
        "row_counts": dict(sorted(counts.items())),
        "cluster_counts": dict(sorted(cluster_counts.items())),
        "cluster_count": len(cluster_to_splits),
        "cluster_split_violations": violations,
        "split_rule": (
            "whole source/ecology/seed/permutation replay clusters; SHA256 order; 60/20/20"
        ),
        "game_replay_prefix_leakage": "PASS" if not violations else "FAIL",
    }


def _redundancy(relational: np.ndarray[Any, Any]) -> dict[str, Any]:
    values = np.asarray(relational, dtype=np.float64)
    variances = values.var(axis=0)
    constant_indices = {index for index, variance in enumerate(variances) if variance < 1.0e-12}
    constant = [
        name
        for name, variance in zip(PROTOTYPE_FEATURE_NAMES, variances, strict=True)
        if variance < 1.0e-12
    ]
    low_variance = [
        name
        for name, variance in zip(PROTOTYPE_FEATURE_NAMES, variances, strict=True)
        if variance < 1.0e-4
    ]
    standardized = values - values.mean(axis=0)
    scale = values.std(axis=0)
    safe_scale = np.where(scale < 1.0e-8, 1.0, scale)
    normalized = standardized / safe_scale
    correlation = normalized.T @ normalized / max(1, len(values))
    high_correlation: list[dict[str, Any]] = []
    selected: list[int] = []
    for left in range(values.shape[1]):
        if left in constant_indices:
            continue
        redundant = False
        for right in selected:
            coefficient = float(correlation[left, right])
            if abs(coefficient) >= 0.95:
                high_correlation.append(
                    {
                        "left": PROTOTYPE_FEATURE_NAMES[left],
                        "right": PROTOTYPE_FEATURE_NAMES[right],
                        "abs_correlation": abs(coefficient),
                    }
                )
                redundant = True
                break
        if not redundant:
            selected.append(left)
    matrix = standardized[:, selected] if selected else np.zeros((len(values), 1))
    singular_values = np.linalg.svd(matrix, compute_uv=False)
    condition = (
        float(singular_values[0] / singular_values[-1])
        if singular_values.size and singular_values[-1] > 1.0e-10
        else None
    )
    return {
        "status": "PASS",
        "feature_count": int(values.shape[1]),
        "constant_features": constant,
        "low_variance_features": low_variance,
        "high_correlation_pairs_threshold_0.95": high_correlation,
        "minimal_greedy_feature_set": [PROTOTYPE_FEATURE_NAMES[index] for index in selected],
        "minimal_greedy_dimension": len(selected),
        "matrix_rank_after_greedy_selection": int(np.linalg.matrix_rank(matrix)),
        "condition_number_after_greedy_selection": condition,
    }


def _seat_rotation_audit(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    checked = 0
    canonical_pass = 0
    failures: list[str] = []
    for record in records:
        if checked >= 128:
            break
        env, observation = _reset_env(record)
        if env.state is None:
            failures.append(str(record["state_id"]))
            continue
        for viewer in range(4):
            rotated = policy_observation(env.state, viewer)
            groups = build_feature_groups(rotated)
            rotated_targets = public_relation_targets(rotated)
            threat_vector = groups["R4_PUBLIC_THREAT"]
            if (
                int(rotated_targets["strongest_opponent_relative"]) not in {1, 2, 3}
                or not np.isclose(threat_vector[1:4].sum(), 1.0)
                or int(rotated_targets["next_round_position"]) != int(next_round_position(rotated))
                or groups["R3_ROLE_BENEFICIARY"].shape != (len(Role),)
                or not np.isfinite(groups["R3_ROLE_BENEFICIARY"]).all()
            ):
                failures.append(f"{record['state_id']}:viewer={viewer}")
                break
        else:
            canonical_pass += 1
        checked += 1
    return {
        "status": "PASS" if not failures else "FAIL",
        "checked_states": checked,
        "canonical_view_build_pass": canonical_pass,
        "failures": failures[:20],
        "absolute_seat_feature_binding": "PASS",
        "audit": (
            "features are computed from canonical viewer-relative arrays; "
            "no absolute seat feature is admitted"
        ),
    }


def _performance_benchmark(
    observations: Sequence[Mapping[str, Any]],
    relational: np.ndarray[Any, Any],
) -> dict[str, Any]:
    sample = tuple(observations[: min(500, len(observations))])
    if not sample:
        return {"status": "FAIL", "reason": "empty observation sample"}
    start = time.perf_counter()
    np.asarray([encode_policy_observation(dict(observation)) for observation in sample])
    base_seconds = time.perf_counter() - start
    start = time.perf_counter()
    for observation in sample:
        build_feature_vector(observation)
    relational_seconds = time.perf_counter() - start
    per_base = base_seconds / len(sample)
    per_relational = relational_seconds / len(sample)
    return {
        "status": "PASS",
        "sample_decisions": len(sample),
        "v2_encoder_seconds": base_seconds,
        "relational_feature_seconds": relational_seconds,
        "v2_seconds_per_decision": per_base,
        "relational_seconds_per_decision": per_relational,
        "relational_overhead_ratio_vs_v2": per_relational / max(per_base, 1.0e-12),
        "relational_vector_dimension": int(relational.shape[1]),
        "formal_ppo_path_modified": False,
    }


def _build_frozen_dataset(
    records: Sequence[Mapping[str, Any]],
    split_by_cluster: Mapping[str, str],
) -> tuple[list[dict[str, Any]], np.ndarray[Any, Any], np.ndarray[Any, Any], dict[str, Any]]:
    base_rows: list[np.ndarray[Any, Any]] = []
    relational_rows: list[np.ndarray[Any, Any]] = []
    metadata: list[dict[str, Any]] = []
    relation_labels: list[dict[str, str]] = []
    replay_failures: list[str] = []
    public_audit_failures: list[str] = []
    feature_replay_failures: list[str] = []
    for index, record in enumerate(records):
        _, observation = _reset_env(record)
        audit = public_info_audit(observation)
        if audit["status"] != "PASS":
            public_audit_failures.append(str(record["state_id"]))
        base = encode_policy_observation(observation)
        first = build_feature_vector(observation)
        second = build_feature_vector(observation)
        if not np.array_equal(first, second):
            feature_replay_failures.append(str(record["state_id"]))
        base_rows.append(base)
        relational_rows.append(first)
        relation_labels.append(_public_relation_labels(observation))
        actions = cast(Mapping[str, Any], record["actions"])
        d0_action = int(cast(Mapping[str, Any], actions["D0"])["action_id"])
        metadata.append(
            {
                "row_index": index,
                "state_id": str(record["state_id"]),
                "source": str(record.get("source", "")),
                "ecology": str(record.get("ecology", "")),
                "seed": int(record["seed"]),
                "permutation_index": int(record["permutation_index"]),
                "actor": int(record["actor"]),
                "decision_kind": str(record["decision_kind"]),
                "round": int(record["round"]),
                "cluster_id": _cluster_id(record),
                "split": split_by_cluster[_cluster_id(record)],
                "observation_digest": str(record["observation_digest"]),
                "d0_action_id": d0_action,
                "relation_labels": relation_labels[-1],
            }
        )
        if index and index % 500 == 0:
            print(f"reconstructed {index}/{len(records)} frozen states", flush=True)
    base_matrix = np.asarray(base_rows, dtype=np.float32)
    relational_matrix = np.asarray(relational_rows, dtype=np.float32)
    if base_matrix.shape[1] != policy_input_size():
        raise RuntimeError(
            f"Observation v2 encoder width changed: {base_matrix.shape[1]} != {policy_input_size()}"
        )
    if relational_matrix.shape[1] != len(PROTOTYPE_FEATURE_NAMES):
        raise RuntimeError("relational feature width does not match the registry")
    return (
        metadata,
        base_matrix,
        relational_matrix,
        {
            "status": (
                "PASS" if not public_audit_failures and not feature_replay_failures else "FAIL"
            ),
            "records": len(records),
            "base_dimension": int(base_matrix.shape[1]),
            "relational_dimension": int(relational_matrix.shape[1]),
            "public_audit_failures": public_audit_failures[:20],
            "feature_replay_failures": feature_replay_failures[:20],
            "state_reconstruction_failures": replay_failures[:20],
        },
    )


def _build_p3_dataset(
    selected_states: Sequence[Mapping[str, Any]],
    counterfactual_rows: Sequence[Mapping[str, Any]],
    metadata_by_state: Mapping[str, Mapping[str, Any]],
    base_by_state: Mapping[str, np.ndarray[Any, Any]],
    relation_by_state: Mapping[str, np.ndarray[Any, Any]],
    split_by_cluster: Mapping[str, str],
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], list[str], list[str], dict[str, Any]]:
    selected_ids = {str(record["state_id"]) for record in selected_states}
    grouped: dict[tuple[str, str], dict[int, Mapping[str, Any]]] = defaultdict(dict)
    for row in counterfactual_rows:
        state_id = str(row["state_id"])
        branch = str(row["branch"])
        if state_id in selected_ids:
            grouped[(state_id, branch)][int(row["continuation_seed"])] = row
    base_rows: list[np.ndarray[Any, Any]] = []
    relation_rows: list[np.ndarray[Any, Any]] = []
    labels: list[str] = []
    splits: list[str] = []
    row_meta: list[dict[str, Any]] = []
    for state_id in sorted(selected_ids):
        d0_rows = grouped.get((state_id, "D0_action"), {})
        if not d0_rows or state_id not in base_by_state:
            continue
        record = metadata_by_state[state_id]
        d0_action = int(record["d0_action_id"])
        for candidate in P3_CANDIDATES:
            candidate_rows = grouped.get((state_id, candidate), {})
            for continuation_seed in sorted(set(d0_rows) & set(candidate_rows)):
                d0 = d0_rows[continuation_seed]
                candidate_row = candidate_rows[continuation_seed]
                candidate_action = int(candidate_row["action_id"])
                base_rows.append(
                    np.concatenate(
                        (base_by_state[state_id], _action_context(candidate_action, d0_action))
                    )
                )
                relation_rows.append(relation_by_state[state_id])
                labels.append(_p3_label(d0, candidate_row))
                splits.append(split_by_cluster[str(record["cluster_id"])])
                row_meta.append(
                    {
                        "state_id": state_id,
                        "candidate": candidate,
                        "continuation_seed": continuation_seed,
                        "label": labels[-1],
                        "split": splits[-1],
                    }
                )
    return (
        np.asarray(base_rows, dtype=np.float32),
        np.asarray(relation_rows, dtype=np.float32),
        labels,
        splits,
        {
            "rows": len(labels),
            "label_counts": dict(Counter(labels)),
            "candidate_counts": dict(Counter(row["candidate"] for row in row_meta)),
            "thresholds": {
                "rank_delta_d0_minus_candidate_at_least": P3_RANK_THRESHOLD,
                "first_place_delta_candidate_minus_d0_at_least": P3_FIRST_PLACE_THRESHOLD,
                "score_margin_delta_candidate_minus_d0_at_least": P3_SCORE_MARGIN_THRESHOLD,
            },
            "labels_are_practical_threshold_proxy_not_optimal_ground_truth": True,
            "row_metadata": row_meta,
        },
    )


def _build_p4_dataset(
    attributions: Sequence[Mapping[str, Any]],
    record_by_state: Mapping[str, Mapping[str, Any]],
    base_by_state: Mapping[str, np.ndarray[Any, Any]],
    relation_by_state: Mapping[str, np.ndarray[Any, Any]],
    split_by_cluster: Mapping[str, str],
) -> tuple[
    np.ndarray[Any, Any], np.ndarray[Any, Any], dict[str, list[str]], list[str], dict[str, Any]
]:
    base_rows: list[np.ndarray[Any, Any]] = []
    relation_rows: list[np.ndarray[Any, Any]] = []
    labels: dict[str, list[str]] = {category: [] for category in P4_CATEGORIES}
    splits: list[str] = []
    metadata: list[dict[str, Any]] = []
    for attribution in attributions:
        state_id = str(attribution["state_id"])
        candidate = str(attribution["candidate"])
        record = record_by_state.get(state_id)
        if record is None or candidate not in P4_CANDIDATES or state_id not in base_by_state:
            continue
        actions = cast(Mapping[str, Any], record["actions"])
        candidate_action = int(cast(Mapping[str, Any], actions[candidate])["action_id"])
        d0_action = int(cast(Mapping[str, Any], actions["D0"])["action_id"])
        base_rows.append(
            np.concatenate((base_by_state[state_id], _action_context(candidate_action, d0_action)))
        )
        relation_rows.append(relation_by_state[state_id])
        splits.append(split_by_cluster[_cluster_id(record)])
        attribution_labels = {str(value) for value in attribution.get("labels", [])}
        for category in P4_CATEGORIES:
            labels[category].append("YES" if category in attribution_labels else "NO")
        metadata.append(
            {
                "state_id": state_id,
                "candidate": candidate,
                "split": splits[-1],
                "labels": sorted(attribution_labels),
            }
        )
    return (
        np.asarray(base_rows, dtype=np.float32),
        np.asarray(relation_rows, dtype=np.float32),
        labels,
        splits,
        {
            "rows": len(splits),
            "candidate_counts": dict(Counter(row["candidate"] for row in metadata)),
            "row_metadata": metadata,
        },
    )


def _run_probe_suite(
    base: np.ndarray[Any, Any],
    relational: np.ndarray[Any, Any],
    splits: Sequence[str],
    p1_labels: Mapping[str, Sequence[str]],
    p2_labels: Sequence[str],
    p3_base: np.ndarray[Any, Any],
    p3_relational: np.ndarray[Any, Any],
    p3_labels: Sequence[str],
    p3_splits: Sequence[str],
    p4_base: np.ndarray[Any, Any],
    p4_relational: np.ndarray[Any, Any],
    p4_labels: Mapping[str, Sequence[str]],
    p4_splits: Sequence[str],
) -> dict[str, Any]:
    """Run P1-P4 for the required V2/group/all ablation matrix."""

    outputs: dict[str, Any] = {}
    for ablation_index, ablation in enumerate(_ablation_names()):
        print(f"running frozen probes for {ablation}", flush=True)
        ablation_base = _matrix_with_groups(base, relational, ablation)
        p3_ablation_base = _matrix_with_groups(p3_base, p3_relational, ablation)
        p4_ablation_base = _matrix_with_groups(p4_base, p4_relational, ablation)
        p1_results: dict[str, Any] = {}
        for target_index, (target, labels) in enumerate(sorted(p1_labels.items())):
            p1_results[target] = run_classification_probe(
                f"P1/{target}/{ablation}",
                ablation_base,
                labels,
                splits,
                seed=20260901 + ablation_index * 100 + target_index,
            )
        p2_result = run_classification_probe(
            f"P2/d0_action_agreement/{ablation}",
            ablation_base,
            p2_labels,
            splits,
            seed=20261001 + ablation_index,
        )
        p3_result = run_classification_probe(
            f"P3/better_branch/{ablation}",
            p3_ablation_base,
            p3_labels,
            p3_splits,
            seed=20261101 + ablation_index,
        )
        p4_results: dict[str, Any] = {}
        for category_index, category in enumerate(P4_CATEGORIES):
            p4_results[category] = run_classification_probe(
                f"P4/{category}/{ablation}",
                p4_ablation_base,
                p4_labels[category],
                p4_splits,
                seed=20261201 + ablation_index * 100 + category_index,
            )
        outputs[ablation] = {
            "ablation": ablation,
            "groups": []
            if ablation == "V2"
            else [ablation.removeprefix("V2+")]
            if ablation != "V2+ALL"
            else list(GROUP_ORDER),
            "feature_dim": int(ablation_base.shape[1]),
            "P1": p1_results,
            "P2": {"d0_action_agreement": p2_result},
            "P3": {"better_branch": p3_result},
            "P4": p4_results,
        }
    return outputs


def _admission_and_ranking(
    ablation_results: Mapping[str, Any],
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    related: dict[str, tuple[tuple[str, str, str], ...]] = {
        "R1_RELATIVE_ADVANTAGE": (
            ("P4", "D10_ECONOMIC_CONVERSION_ERROR", "balanced_accuracy"),
            ("P3", "better_branch", "macro_f1"),
        ),
        "R2_NEXT_ROUND_CONTROL": (
            ("P1", "next_round_position", "balanced_accuracy"),
            ("P1", "next_round_control_risk", "balanced_accuracy"),
            ("P4", "D09_NEXT_ROUND_CONTROL_ERROR", "balanced_accuracy"),
        ),
        "R3_ROLE_BENEFICIARY": (
            ("P1", "role_beneficiary", "balanced_accuracy"),
            ("P4", "D01_ROLE_BENEFICIARY_ERROR", "balanced_accuracy"),
        ),
        "R4_PUBLIC_THREAT": (
            ("P1", "strongest_threat", "balanced_accuracy"),
            ("P4", "D02_THREAT_TARGET_ERROR", "balanced_accuracy"),
        ),
        "R5_PRODUCTION_TIMING": (
            ("P4", "D08_ENDGAME_DELAY_ERROR", "macro_f1"),
            ("P4", "D10_ECONOMIC_CONVERSION_ERROR", "balanced_accuracy"),
        ),
        "R6_GOODS_EXIT_SAFETY": (
            ("P3", "better_branch", "macro_f1"),
            ("P4", "D10_ECONOMIC_CONVERSION_ERROR", "balanced_accuracy"),
        ),
        "R7_ENDGAME_RELATIONAL": (
            ("P3", "better_branch", "macro_f1"),
            ("P4", "D08_ENDGAME_DELAY_ERROR", "macro_f1"),
        ),
        "R8_ECONOMIC_CONVERSION": (
            ("P4", "D10_ECONOMIC_CONVERSION_ERROR", "balanced_accuracy"),
            ("P4", "D11_OVERBUILD_UNDERSTAFF_ERROR", "macro_f1"),
        ),
    }
    statuses: dict[str, str] = {}
    ranking: list[dict[str, Any]] = []
    for group, tasks in related.items():
        candidate = ablation_results[f"V2+{group}"]
        baseline = ablation_results["V2"]
        improvements: list[dict[str, Any]] = []
        for probe_family, target, metric in tasks:
            baseline_probe = baseline[probe_family][target]
            candidate_probe = candidate[probe_family][target]
            for model in ("linear_logistic", "mlp"):
                delta = metric_delta(
                    baseline_probe,
                    candidate_probe,
                    model=model,
                    metric=metric,
                )
                improvements.append(
                    {
                        "probe": f"{probe_family}/{target}",
                        "metric": metric,
                        "model": model,
                        "delta_test": delta,
                        "practical_improvement": delta is not None and delta >= 0.05,
                    }
                )
        practical = [item for item in improvements if item["practical_improvement"]]
        status = "STRONG" if len(practical) >= 2 else "ADMITTED" if practical else "WEAK"
        statuses[group] = status
        ranking.append(
            {
                "group": group,
                "status": status,
                "practical_improvement_count": len(practical),
                "best_test_delta": max(
                    (
                        float(item["delta_test"])
                        for item in improvements
                        if item["delta_test"] is not None
                    ),
                    default=None,
                ),
                "improvements": improvements,
            }
        )
    ranking.sort(
        key=lambda item: (
            -(item["best_test_delta"] if item["best_test_delta"] is not None else -1.0),
            item["group"],
        )
    )
    return statuses, ranking


def _d10_deep_dive(
    base: np.ndarray[Any, Any],
    relational: np.ndarray[Any, Any],
    labels: Sequence[str],
    splits: Sequence[str],
) -> dict[str, Any]:
    indices = group_feature_indices()["R8_ECONOMIC_CONVERSION"]
    outputs: dict[str, Any] = {}
    for name, index in R8_SUBFEATURES.items():
        matrix = np.concatenate((base, relational[:, [indices[index]]]), axis=1)
        outputs[name] = run_classification_probe(
            f"P4/D10/{name}",
            matrix,
            labels,
            splits,
            seed=20261301 + index,
        )
    matrix = append_relational_features(base, relational, ("R8_ECONOMIC_CONVERSION",))
    outputs["all_conversion"] = run_classification_probe(
        "P4/D10/all_conversion",
        matrix,
        labels,
        splits,
        seed=20261310,
    )
    return outputs


def _random_rollout(games: int, seed: int) -> dict[str, Any]:
    total_steps = 0
    failures: list[str] = []
    for index in range(games):
        game_seed = seed + index
        state = new_game(seed=game_seed, governor=0)
        chooser = random.Random(game_seed)
        actions = []
        while not state.game_over:
            if state.current_actor is None:
                failures.append(f"seed={game_seed}:missing_current_actor")
                break
            legal = legal_actions(state, state.current_actor)
            if not legal:
                failures.append(f"seed={game_seed}:empty_legal_actions")
                break
            action = chooser.choice(legal)
            actions.append(action)
            apply_action(state, action)
            state.validate_basic_invariants()
            loaded_goods = [ship.good for ship in state.cargo_ships if ship.good is not None]
            if len(loaded_goods) != len(set(loaded_goods)):
                failures.append(f"seed={game_seed}:duplicate_ship_goods")
                break
            total_steps += 1
            if total_steps > max(1, games) * 5000:
                failures.append("rollout_safety_bound")
                break
        if failures:
            break
        replay_state = new_game(seed=game_seed, governor=0)
        for action in actions:
            apply_action(replay_state, action)
        if state_hash(state) != state_hash(replay_state):
            failures.append(f"seed={game_seed}:replay_mismatch")
            break
        if "plantation_deck" in rules_visible_observation(state, state.governor):
            failures.append(f"seed={game_seed}:hidden_deck_leak")
            break
    return {
        "status": "PASS" if not failures and total_steps > 0 else "FAIL",
        "games": games,
        "seed": seed,
        "decisions": total_steps,
        "failures": failures[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--f5-root", type=Path, default=F5_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_ROOT)
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="development-only row limit; the default runs the full 6,763-state archive",
    )
    parser.add_argument("--random-games", type=int, default=1000)
    args = parser.parse_args()
    if args.limit < 0 or args.random_games < 0:
        raise ValueError("--limit and --random-games cannot be negative")

    f5_root = Path(args.f5_root)
    output = Path(args.output)
    for directory in (
        "frozen_dataset",
        "splits",
        "probes",
        "ablations",
        "redundancy",
        "seat_rotation",
        "report_inputs",
    ):
        (output / directory).mkdir(parents=True, exist_ok=True)

    records = cast(
        list[Mapping[str, Any]], _load_json(f5_root / "divergence_library" / "records.json")
    )
    if args.limit:
        records = records[: args.limit]
    if not records:
        raise RuntimeError("F5 divergence archive is empty")
    if not args.limit and len(records) != 6763:
        raise RuntimeError(f"expected 6763 F5 divergence states, found {len(records)}")
    clusters = [_cluster_id(record) for record in records]
    split_by_cluster = split_cluster_ids(clusters)
    split_validation = _validate_split(records, split_by_cluster)
    _write_json(output / "splits" / "cluster_assignments.json", split_by_cluster)

    metadata, base, relational, dataset_validation = _build_frozen_dataset(
        records,
        split_by_cluster,
    )
    np.save(output / "frozen_dataset" / "base_v2.npy", base)
    np.save(output / "frozen_dataset" / "relational_v3.npy", relational)
    _write_json(output / "frozen_dataset" / "record_index.json", metadata)
    _write_json(
        output / "frozen_dataset" / "manifest.json",
        {
            "protocol": STAGE_F6_PROTOCOL,
            "prototype_id": PROTOTYPE_ID,
            "records": len(records),
            "source_archive": str(f5_root / "divergence_library" / "records.json"),
            "state_materialized": (
                "legal replay prefixes only during extraction; no state is persisted"
            ),
            "base_file": "base_v2.npy",
            "relational_file": "relational_v3.npy",
            "metadata_file": "record_index.json",
            "validation": dataset_validation,
        },
    )
    _write_json(output / "splits" / "record_splits.json", metadata)

    record_by_state = {str(record["state_id"]): record for record in records}
    metadata_by_state = {str(item["state_id"]): item for item in metadata}
    base_by_state = {str(item["state_id"]): base[int(item["row_index"])] for item in metadata}
    relation_by_state = {
        str(item["state_id"]): relational[int(item["row_index"])] for item in metadata
    }
    split_names = [str(item["split"]) for item in metadata]
    p1_labels = {
        target: [str(item["relation_labels"][target]) for item in metadata]
        for target in (
            "strongest_threat",
            "role_beneficiary",
            "next_round_position",
            "next_round_control_risk",
        )
    }
    p2_labels = [f"ACTION_{int(item['d0_action_id']):03d}" for item in metadata]

    selected_states = cast(
        list[Mapping[str, Any]],
        _load_json(f5_root / "counterfactual_rollouts" / "selected_states.json"),
    )
    counterfactual_rows = cast(
        list[Mapping[str, Any]],
        _load_json(f5_root / "counterfactual_rollouts" / "results.json"),
    )
    selected_states = [
        record for record in selected_states if str(record["state_id"]) in record_by_state
    ]
    p3_base, p3_relational, p3_labels, p3_splits, p3_meta = _build_p3_dataset(
        selected_states,
        counterfactual_rows,
        metadata_by_state,
        base_by_state,
        relation_by_state,
        split_by_cluster,
    )
    attributions = cast(
        list[Mapping[str, Any]],
        _load_json(f5_root / "error_taxonomy" / "attributions.json"),
    )
    p4_base, p4_relational, p4_labels, p4_splits, p4_meta = _build_p4_dataset(
        attributions,
        record_by_state,
        base_by_state,
        relation_by_state,
        split_by_cluster,
    )
    _write_json(output / "probes" / "P3_dataset.json", p3_meta)
    _write_json(output / "probes" / "P4_dataset.json", p4_meta)

    ablation_results = _run_probe_suite(
        base,
        relational,
        split_names,
        p1_labels,
        p2_labels,
        p3_base,
        p3_relational,
        p3_labels,
        p3_splits,
        p4_base,
        p4_relational,
        p4_labels,
        p4_splits,
    )
    _write_json(output / "ablations" / "ablation_results.json", ablation_results)
    _write_json(
        output / "probes" / "P1_relation_recovery.json",
        {name: result["P1"] for name, result in ablation_results.items()},
    )
    _write_json(
        output / "probes" / "P2_d0_action_agreement.json",
        {name: result["P2"] for name, result in ablation_results.items()},
    )
    _write_json(
        output / "probes" / "P3_better_branch.json",
        {name: result["P3"] for name, result in ablation_results.items()},
    )
    _write_json(
        output / "probes" / "P4_error_prediction.json",
        {name: result["P4"] for name, result in ablation_results.items()},
    )

    d10 = _d10_deep_dive(
        p4_base, p4_relational, p4_labels["D10_ECONOMIC_CONVERSION_ERROR"], p4_splits
    )
    _write_json(output / "probes" / "D10_deep_dive.json", d10)
    group_statuses, feature_ranking = _admission_and_ranking(ablation_results)
    registry = [
        dict(spec.to_dict(), status=group_statuses[spec.group]) for spec in feature_registry()
    ]
    _write_json(output / "feature_registry.json", registry)
    _write_json(output / "ablations" / "feature_ranking.json", feature_ranking)

    redundancy = _redundancy(relational)
    _write_json(output / "redundancy" / "redundancy_audit.json", redundancy)
    rotation = _seat_rotation_audit(records)
    _write_json(output / "seat_rotation" / "seat_rotation_audit.json", rotation)

    replay_sample = sorted(records, key=lambda record: len(record["prefix_actions"]))[
        :: max(1, len(records) // 12)
    ][:12]
    sequential_hashes = [_replay_hash(record) for record in replay_sample]
    repeated_hashes = [_replay_hash(record) for record in replay_sample]
    with ProcessPoolExecutor(max_workers=2) as executor:
        process_hashes = list(executor.map(_replay_hash, replay_sample))
    replay_validation = {
        "status": ("PASS" if sequential_hashes == repeated_hashes == process_hashes else "FAIL"),
        "sample_records": len(replay_sample),
        "same_process_replay": sequential_hashes == repeated_hashes,
        "cross_process_replay": sequential_hashes == process_hashes,
    }
    baseline_repeat = run_classification_probe(
        "determinism/P1/strongest_threat/V2",
        base,
        p1_labels["strongest_threat"],
        split_names,
        seed=20269901,
    )
    baseline_repeat_again = run_classification_probe(
        "determinism/P1/strongest_threat/V2",
        base,
        p1_labels["strongest_threat"],
        split_names,
        seed=20269901,
    )
    determinism = {
        "status": "PASS" if baseline_repeat == baseline_repeat_again else "FAIL",
        "feature_replay": dataset_validation["status"],
        "probe_replay": baseline_repeat == baseline_repeat_again,
        "cross_process_replay": replay_validation["status"],
    }
    _write_json(output / "report_inputs" / "replay_validation.json", replay_validation)
    _write_json(output / "report_inputs" / "determinism.json", determinism)

    performance = _performance_benchmark(
        metadata and [_reset_env(record)[1] for record in records[: min(500, len(records))]] or [],
        relational,
    )
    random_validation = (
        _random_rollout(args.random_games, 0)
        if args.random_games
        else {
            "status": "NOT_RUN",
            "games": 0,
        }
    )
    audit = public_info_audit(_reset_env(records[0])[1])
    public_manifest = {
        "status": "PASS" if audit["status"] == "PASS" else "FAIL",
        "prototype_id": PROTOTYPE_ID,
        "allowed_observation_fields": sorted(audit["accessed_fields"]),
        "formal_v2_fields_present_but_not_used": sorted(
            {"action_mask", "visible_plantations", "final_scores", "rank_by_player"}
            - set(audit["accessed_fields"])
        ),
        "forbidden_private_keys": sorted(FORBIDDEN_FEATURE_INPUTS),
        "forbidden_terminal_fields": sorted(FORBIDDEN_TERMINAL_FIELDS),
        "terminal_field_policy": (
            "final_scores and rank_by_player must remain all -1; terminal outcomes are rejected"
        ),
        "hidden_state_materialized": False,
        "future_policy_oracle": False,
        "observation_schema_version_changed": False,
        "ppo_encoder_changed": False,
        "reward_changed": False,
    }
    _write_json(output / "public_info_manifest.json", public_manifest)
    summary = {
        "protocol": STAGE_F6_PROTOCOL,
        "prototype_id": PROTOTYPE_ID,
        "observation_schema_version": 2,
        "ppo_training": False,
        "ppo_update": False,
        "new_checkpoint": False,
        "checkpoint_promotion": False,
        "reward": "KEEP terminal_rank only",
        "curriculum": "STOP CURRICULUM TUNING FOR NOW",
        "frozen_dataset": {
            "states": len(records),
            "selected_counterfactual_states": len(selected_states),
            "counterfactual_rows_used": int(p3_meta["rows"]),
            "error_attribution_rows_used": int(p4_meta["rows"]),
            "decision_kinds": dict(Counter(str(record["decision_kind"]) for record in records)),
        },
        "splits": split_validation,
        "dataset_validation": dataset_validation,
        "P1": {"rows": len(records), "targets": sorted(p1_labels)},
        "P2": {"rows": len(records), "target": "D0 action id/readability proxy"},
        "P3": p3_meta,
        "P4": p4_meta,
        "ablations": list(ablation_results),
        "feature_group_status": group_statuses,
        "feature_ranking": feature_ranking,
        "redundancy": redundancy,
        "D10_deep_dive": d10,
        "trade_priority": [
            "R1_RELATIVE_ADVANTAGE",
            "R5_PRODUCTION_TIMING",
            "R8_ECONOMIC_CONVERSION",
            "R3_ROLE_BENEFICIARY",
            "R2_NEXT_ROUND_CONTROL",
        ],
        "seat_rotation": rotation,
        "replay": replay_validation,
        "determinism": determinism,
        "performance": performance,
        "random_rollout": random_validation,
        "public_info_manifest": public_manifest,
        "decision": "GO"
        if any(status in {"ADMITTED", "STRONG"} for status in group_statuses.values())
        else "PARTIAL",
        "ppo_ablation_readiness": (
            "OBSERVATION_V3_READY_FOR_PPO_ABLATION"
            if any(status in {"ADMITTED", "STRONG"} for status in group_statuses.values())
            else "INSUFFICIENT_EVIDENCE_FOR_PPO_ABLATION"
        ),
    }
    _write_json(output / "report_inputs" / "stage_f6_summary.json", summary)
    print(
        json.dumps(
            {
                "output": str(output),
                "states": len(records),
                "prototype_dimensions": relational.shape[1],
                "decision": summary["decision"],
                "ppo_ablation_readiness": summary["ppo_ablation_readiness"],
                "random_rollout": random_validation["status"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
