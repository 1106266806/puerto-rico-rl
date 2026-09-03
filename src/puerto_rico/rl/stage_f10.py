"""Stage F10 compact-relational controlled PPO ablation design contract.

This module describes the experiment boundary only.  It deliberately does not
start training, call an optimizer update, or write checkpoints.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    CANDIDATE_SPECS,
    F10_COMPACT_CONTRACT_PROTOCOL,
    candidate_manifest,
)
from puerto_rico.rl.stage_f4 import (
    F4_BUCKET_COMPOSITIONS,
    F4_BUCKET_FLOORS,
    F4_BUCKETS,
    F4_EXPECTED_EPISODE_SAMPLES,
    F4_TARGET_MIX,
    validate_seed_namespaces,
)
from puerto_rico.rl.stage_f7 import F7_HIDDEN_DIMS, F7_REWARD_TYPE
from puerto_rico.rl.stage_f7_eval import (
    F7_MILESTONE_PROTOCOLS,
    protocol_assignments,
)

STAGE_F10_PROTOCOL: Final[str] = "stage_f10_compact_relational_controlled_ppo_ablation_design_v1"
F10_PARENT_CHECKPOINT: Final[str] = (
    "runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_"
    "1300000/checkpoints/step_001300000.pt"
)
F10_PARENT_SHA256: Final[str] = "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90"
F10_PARENT_GLOBAL_STEP: Final[int] = 1_300_000
F10_ADDITIONAL_ENV_STEPS: Final[int] = 100_000
F10_MILESTONES: Final[tuple[int, ...]] = (
    1_325_000,
    1_350_000,
    1_375_000,
    1_400_000,
)
F10_SMOKE_STEPS: Final[int] = 4_096
F10_HIDDEN_DIMS: Final[tuple[int, int]] = (128, 128)
F10_REWARD_TYPE: Final[str] = "terminal_rank"
F10_TRAINING_ORDER: Final[tuple[str, ...]] = ("A_V2", "B_C11", "C_C9")
F10_FORMAL_GAMES_PER_MODEL: Final[int] = 3_000
F10_BOOTSTRAP_REPLICATES: Final[int] = 500
F10_BUCKETS: Final[tuple[str, ...]] = tuple(F4_BUCKETS)
F10_TARGET_MIX: Final[Mapping[str, float]] = MappingProxyType(dict(F4_TARGET_MIX))
F10_BUCKET_FLOORS: Final[Mapping[str, float]] = MappingProxyType(dict(F4_BUCKET_FLOORS))
F10_BUCKET_COMPOSITIONS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {bucket: tuple(values) for bucket, values in F4_BUCKET_COMPOSITIONS.items()}
)


F10_ARM_CANDIDATES: Final = MappingProxyType(
    {
        "A_V2": None,
        "B_C11": C11_CANDIDATE_ID,
        "C_C9": C9_CANDIDATE_ID,
    }
)

# Seed namespaces are intentionally disjoint from the earlier F7 experiment.
# The stride keeps paired schedules deterministic without reusing adjacent
# seeds when a caller requests a subset of a namespace.
F10_SEED_NAMESPACES: Final[Mapping[str, Mapping[str, int]]] = MappingProxyType(
    {
        "F10_TRAIN_PAIRED": MappingProxyType({"start": 130_000_000, "count": 1_000_000}),
        "F10_MILESTONE_PAIRED": MappingProxyType({"start": 131_000_000, "count": 1_000_000}),
        "F10_FORMAL_HOLDOUT_PAIRED": MappingProxyType({"start": 132_000_000, "count": 1_000_000}),
        "F10_RECOVERY": MappingProxyType({"start": 133_000_000, "count": 100_000}),
        "F10_DETERMINISM": MappingProxyType({"start": 134_000_000, "count": 100_000}),
        "F10_FIXED_PREFIX": MappingProxyType({"start": 135_000_000, "count": 100_000}),
        "F10_BOOTSTRAP": MappingProxyType({"start": 136_000_000, "count": 100_000}),
    }
)
F10_REQUIRED_SEED_NAMESPACES: Final[tuple[str, ...]] = tuple(F10_SEED_NAMESPACES)
F10_SEED_STRIDE: Final[int] = 1_000_003


F10_MIXED_PROTOCOL_NAMES: Final[tuple[str, ...]] = (
    "M7_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE",
)
F10_NEW_MIXED_PROTOCOL_NAMES: Final[tuple[str, ...]] = (
    "M8_S_NEW_SLD_QB",
    "M10_S_NEW_QB_HHE",
    "M12_S_NEW_SLD_HHE",
)
F10_CONTROL_PROTOCOL_NAMES: Final[tuple[str, ...]] = (
    "M1_RRR",
    "M2_SSS",
    "M3_D0_3",
    "M4_A_B_C",
    "M13_EXPERT_TRIPLE",
)

F10_METRICS: Final[tuple[str, ...]] = (
    "first_place_rate",
    "joint_first_rate",
    "average_rank",
    "average_vp",
    "score_margin",
    "seat_win_rate",
    "rounds",
    "end_reason",
    "production",
    "trade",
    "shipping",
    "terminal_resources",
)

F10_THRESHOLDS: Final[Mapping[str, float | int]] = MappingProxyType(
    {
        "first_place_non_regression_delta": -0.03,
        "average_rank_non_regression_delta": -0.10,
        "score_margin_non_regression_delta": -1.5,
        "first_place_improvement_delta": 0.03,
        "average_rank_improvement_delta": 0.10,
        "score_margin_improvement_delta": 1.5,
        "mixed_min_improvement_cells": 4,
        "new_mixed_min_improvement_cells": 2,
        "formal_games_per_model": F10_FORMAL_GAMES_PER_MODEL,
        "bootstrap_replicates": F10_BOOTSTRAP_REPLICATES,
    }
)


@dataclass(frozen=True, slots=True)
class F10EvaluationProtocol:
    """An F10 label mapped to an existing F7 evaluator protocol."""

    name: str
    source_protocol: str


F10_MILESTONE_PROTOCOLS: Final[tuple[F10EvaluationProtocol, ...]] = tuple(
    F10EvaluationProtocol(name=name, source_protocol=name) for name in F7_MILESTONE_PROTOCOLS
)
F10_FORMAL_PROTOCOLS: Final[tuple[F10EvaluationProtocol, ...]] = tuple(
    F10EvaluationProtocol(name=name.replace("M", "H", 1), source_protocol=name)
    for name in F7_MILESTONE_PROTOCOLS
)


def _protocol_source(protocol_name: str) -> str:
    """Resolve a milestone or formal label to its existing F7 protocol."""

    for protocol in (*F10_MILESTONE_PROTOCOLS, *F10_FORMAL_PROTOCOLS):
        if protocol.name == protocol_name:
            return protocol.source_protocol
    raise ValueError(f"unknown F10 evaluation protocol: {protocol_name}")


def seed_for(namespace: str, index: int) -> int:
    """Return one deterministic seed from a validated F10 namespace."""

    try:
        bounds = F10_SEED_NAMESPACES[namespace]
    except KeyError as exc:
        raise ValueError(f"unknown F10 seed namespace: {namespace}") from exc
    if not 0 <= index < bounds["count"]:
        raise ValueError(f"seed index {index} is outside namespace {namespace}")
    return bounds["start"] + index * F10_SEED_STRIDE


def paired_seed_schedule(namespace: str, count: int) -> tuple[int, ...]:
    """Generate the same deterministic seed list for every ablation arm."""

    if count <= 0:
        raise ValueError("paired seed count must be positive")
    return tuple(seed_for(namespace, index) for index in range(count))


def paired_evaluation_assignments(
    protocol_name: str,
    count: int,
    *,
    seed_namespace: str = "F10_MILESTONE_PAIRED",
) -> tuple[dict[str, object], ...]:
    """Build deterministic, paired seed/seat/opponent assignments.

    Opponent composition and rotation are delegated to the existing F7/F4
    evaluator.  The same returned tuple is supplied to A, B, and C.
    """

    source_protocol = _protocol_source(protocol_name)
    assignments = protocol_assignments(source_protocol)
    seeds = paired_seed_schedule(seed_namespace, count)
    return tuple(
        {
            "index": index,
            "seed": seed,
            "seat": index % 4,
            "opponents": tuple(assignments[index % len(assignments)]),
            "source_protocol": source_protocol,
        }
        for index, seed in enumerate(seeds)
    )


def _candidate_contracts_valid(errors: list[str]) -> None:
    expected = {
        C11_CANDIDATE_ID: (15, 462),
        C9_CANDIDATE_ID: (16, 463),
    }
    for candidate_id, (relational_width, input_width) in expected.items():
        spec = CANDIDATE_SPECS[candidate_id]
        if (spec.relational_width, spec.input_width) != (
            relational_width,
            input_width,
        ):
            errors.append(f"candidate width mismatch: {candidate_id}")


def validate_f10_contract() -> dict[str, object]:
    """Validate the design-only invariants before any future execution."""

    errors: list[str] = []
    _candidate_contracts_valid(errors)
    if F10_PARENT_GLOBAL_STEP + F10_ADDITIONAL_ENV_STEPS != F10_MILESTONES[-1]:
        errors.append("parent plus budget does not reach the final milestone")
    if tuple(F10_MILESTONES[i + 1] - F10_MILESTONES[i] for i in range(3)) != (
        25_000,
        25_000,
        25_000,
    ):
        errors.append("milestones are not spaced at 25k environment steps")
    if F10_HIDDEN_DIMS != tuple(F7_HIDDEN_DIMS):
        errors.append("hidden dimensions differ from the F7 controlled network")
    if F10_REWARD_TYPE != F7_REWARD_TYPE:
        errors.append("reward type differs from the frozen F7 reward")
    if tuple(F10_ARM_CANDIDATES) != F10_TRAINING_ORDER:
        errors.append("training order is not A -> B -> C")
    try:
        seed_validation = validate_seed_namespaces(
            F10_SEED_NAMESPACES,
            required=F10_REQUIRED_SEED_NAMESPACES,
        )
        if seed_validation["status"] != "PASS":
            errors.extend(str(error) for error in seed_validation["errors"])
    except (TypeError, ValueError) as exc:
        errors.append(f"seed namespaces invalid: {exc}")
    if len(F10_MILESTONE_PROTOCOLS) != 13 or len(F10_FORMAL_PROTOCOLS) != 13:
        errors.append("expected 13 milestone and 13 formal protocols")
    if tuple(protocol.name for protocol in F10_MILESTONE_PROTOCOLS) != tuple(
        F7_MILESTONE_PROTOCOLS
    ):
        errors.append("milestone protocols diverge from F7 evaluator labels")
    if tuple(protocol.source_protocol for protocol in F10_FORMAL_PROTOCOLS) != tuple(
        F7_MILESTONE_PROTOCOLS
    ):
        errors.append("formal protocols do not map to F7 evaluator labels")
    if tuple(F10_BUCKETS) != tuple(F4_BUCKETS):
        errors.append("curriculum bucket order diverges from F4")
    if dict(F10_TARGET_MIX) != dict(F4_TARGET_MIX):
        errors.append("curriculum target mix diverges from F4")
    if dict(F10_BUCKET_FLOORS) != dict(F4_BUCKET_FLOORS):
        errors.append("curriculum floors diverge from F4")
    if dict(F10_BUCKET_COMPOSITIONS) != dict(F4_BUCKET_COMPOSITIONS):
        errors.append("curriculum compositions diverge from F4")
    if sum(F10_TARGET_MIX.values()) != 1.0:
        errors.append("curriculum target mix does not sum to one")
    if F10_FORMAL_GAMES_PER_MODEL != 3_000 or F10_BOOTSTRAP_REPLICATES != 500:
        errors.append("formal evaluation budget diverges from the F10 prompt")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": tuple(errors),
        "optimizer_updates": 0,
        "checkpoint_writer_enabled": False,
    }


def make_f10_contract() -> dict[str, object]:
    """Return a JSON-safe manifest for the design report and future runner."""

    compact_contract = candidate_manifest()
    return {
        "protocol": STAGE_F10_PROTOCOL,
        "compact_contract_protocol": F10_COMPACT_CONTRACT_PROTOCOL,
        "parent": {
            "checkpoint": F10_PARENT_CHECKPOINT,
            "sha256": F10_PARENT_SHA256,
            "global_env_steps": F10_PARENT_GLOBAL_STEP,
        },
        "arms": [
            {
                "arm": arm,
                "candidate_id": candidate_id,
                "candidate": (
                    None if candidate_id is None else compact_contract["candidates"][candidate_id]
                ),
            }
            for arm, candidate_id in F10_ARM_CANDIDATES.items()
        ],
        "training": {
            "order": list(F10_TRAINING_ORDER),
            "additional_env_steps_per_arm": F10_ADDITIONAL_ENV_STEPS,
            "milestones": list(F10_MILESTONES),
            "smoke_steps": F10_SMOKE_STEPS,
            "hidden_dims": list(F10_HIDDEN_DIMS),
            "reward": F10_REWARD_TYPE,
            "online_pca_refit": False,
            "optimizer_updates_in_design": 0,
        },
        "curriculum": {
            "scheduler": "deficit_based_sample_weighted",
            "buckets": list(F10_BUCKETS),
            "target_mix": dict(F10_TARGET_MIX),
            "floors": dict(F10_BUCKET_FLOORS),
            "compositions": {
                bucket: list(values) for bucket, values in F10_BUCKET_COMPOSITIONS.items()
            },
            "expected_episode_samples": dict(F4_EXPECTED_EPISODE_SAMPLES),
            "paired_between_arms": True,
        },
        "seed_namespaces": {name: dict(bounds) for name, bounds in F10_SEED_NAMESPACES.items()},
        "milestone_protocols": [
            {
                "name": protocol.name,
                "source_protocol": protocol.source_protocol,
            }
            for protocol in F10_MILESTONE_PROTOCOLS
        ],
        "formal_protocols": [
            {
                "name": protocol.name,
                "source_protocol": protocol.source_protocol,
            }
            for protocol in F10_FORMAL_PROTOCOLS
        ],
        "metrics": list(F10_METRICS),
        "thresholds": dict(F10_THRESHOLDS),
        "gates": {
            "mixed_protocols": list(F10_MIXED_PROTOCOL_NAMES),
            "new_mixed_protocols": list(F10_NEW_MIXED_PROTOCOL_NAMES),
            "control_protocols": list(F10_CONTROL_PROTOCOL_NAMES),
            "representation_outcomes": [
                "REPRESENTATION_PASS",
                "REPRESENTATION_PARTIAL",
                "REPRESENTATION_FAIL",
            ],
        },
        "no_update_proof": {
            "optimizer_updates": 0,
            "checkpoint_writer": False,
            "new_checkpoints": False,
        },
    }
