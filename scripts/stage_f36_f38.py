"""Frozen F36--F38 selection, curriculum, and confirmation protocol."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import PPOConfig
from scripts import stage_f31 as prior
from scripts.evaluate_stage_f32 import TABLE_ORDER as _OLD_TABLES
from scripts.evaluate_stage_f32 import TABLE_TEMPLATES as _OLD_TEMPLATES
from scripts.stage_f21 import ProtocolViolation, sha256_json

OLD_TABLES = tuple(_OLD_TABLES)
OLD_TEMPLATES = dict(_OLD_TEMPLATES)

PROTOCOL = "stage_f36_f38_h_continuation_v1"
RUN_IDS = tuple(f"s{i}{arm}" for i in range(3) for arm in ("C", "B"))
RUN_SPEC: dict[str, dict[str, Any]] = {
    r: {
        "replicate": int(r[1]),
        "arm": r[2],
        "anchor_beta": 0.10,
        "role_coefficient": 0.10,
        "other_coefficient": 0.10,
    }
    for r in RUN_IDS
}
WAVES = (RUN_IDS[:4], RUN_IDS[4:])
LEARNING_RATE = 0.000075
TARGET_SAMPLES = 524_288
PILOT_SAMPLES = 32_768
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
PARENT_GLOBAL_STEPS = TEACHER_GLOBAL_STEPS = 3_135_008
INITIAL_UPDATES = TEACHER_UPDATES = 1537
PARENT_SHA256 = "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA"
START_SHA = (PARENT_SHA256,) * 3
SEED_STRIDE = 1_000_003
INSTRUMENT_BASE = 990_000_113
INSTRUMENT_COUNT = 8196
OPTIMIZER_TRANSITION = "inherit_h_model_adam_reset_rng_collector"
DEADLINE_AT = datetime.fromisoformat("2026-10-17T08:00:00+08:00").timestamp()
WINDOW_SECONDS = 7 * 86400  # maximum input sanity bound; absolute deadline is authoritative
NEW_TABLES = tuple(f"Z{i}{j}" for i in range(3) for j in range(3))
TABLE_ORDER = (*OLD_TABLES, *NEW_TABLES)
TABLE_TEMPLATES = {
    **OLD_TEMPLATES,
    **{
        f"Z{i}{j}": ("E", f"P{i}", expert, "D0")
        for i in range(3)
        for j, expert in enumerate(("SLD_v3", "QB_v3", "HHE_v3"))
    },
}
FAMILIES = (
    tuple(t for t in OLD_TABLES if t.startswith("M")),
    tuple(t for t in OLD_TABLES if t.startswith("X")),
    ("D01", "D02", "D03", "H01", "H02", "H03"),
)


def validate_tables(tables: Sequence[str], families: Sequence[Sequence[str]]) -> None:
    if tuple(tables) != tuple(OLD_TABLES) or tuple(map(tuple, families)) != FAMILIES:
        raise ProtocolViolation("fixed table order/families differ")
    if tuple(map(len, families)) != (13, 9, 6):
        raise ProtocolViolation("invalid family sizes")
    flat = [t for group in families for t in group]
    if len(set(flat)) != 28 or set(flat) != set(tables):
        raise ProtocolViolation("families do not partition original tables")


@dataclass(frozen=True)
class CandidateScore:
    model_id: str
    identity: str
    overall: float
    worst_family: float
    min_table_rank: float
    min_table_first: float

    @property
    def eligible(self) -> bool:
        return (
            self.overall >= 0.05
            and self.worst_family >= -0.10
            and self.min_table_rank >= -0.25
            and self.min_table_first >= -0.05
        )


def score_candidate(
    model_id: str,
    identity: str,
    parent: Mapping[str, Any],
    candidate: Mapping[str, Any],
    table_order: Sequence[str] = OLD_TABLES,
    families: Sequence[Sequence[str]] = FAMILIES,
) -> CandidateScore:
    validate_tables(table_order, families)
    if set(parent) != set(table_order) or set(candidate) != set(table_order):
        raise ProtocolViolation("candidate tables missing/extra")
    rank, first = {}, {}
    for t in table_order:
        p, c = parent[t], candidate[t]
        for row in (p, c):
            for key, lo, hi in (("mean_rank", 1, 4), ("first_place_rate", 0, 1)):
                value = row[key]
                if (
                    type(value) not in (int, float)
                    or not math.isfinite(value)
                    or not lo <= value <= hi
                ):
                    raise ProtocolViolation("invalid candidate metric")
        rank[t] = float(p["mean_rank"] - c["mean_rank"])
        first[t] = float(c["first_place_rate"] - p["first_place_rate"])
    return CandidateScore(
        model_id,
        identity,
        sum(rank.values()) / 28,
        min(sum(rank[t] for t in g) / len(g) for g in families),
        min(rank.values()),
        min(first.values()),
    )


def choose_candidate(scores: Sequence[CandidateScore]) -> CandidateScore | None:
    if len({x.model_id for x in scores}) != len(scores):
        raise ProtocolViolation("duplicate candidate model IDs")
    for x in scores:
        if not all(
            math.isfinite(v)
            for v in (x.overall, x.worst_family, x.min_table_rank, x.min_table_first)
        ):
            raise ProtocolViolation("nonfinite candidate score")
    qualified = [x for x in scores if x.eligible]
    return (
        min(qualified, key=lambda x: (-x.overall, -x.worst_family, x.model_id))
        if qualified
        else None
    )


def objective(arm: str) -> dict[str, Any]:
    if arm not in {"C", "B"}:
        raise ProtocolViolation("unknown F34 arm")
    return {
        **prior.objective("U"),
        "reference_checkpoint_sha256": PARENT_SHA256,
        "reference_config": "configs/ppo_stage_f32.json",
        "role_definition": "ALL_DECISION_KINDS_EQUAL",
        "optimizer_transition": OPTIMIZER_TRANSITION,
    }


def curriculum(arm: str) -> tuple[dict[str, float], dict[str, float]]:
    if arm == "C":
        return prior.curriculum("U")
    if arm == "B":
        return dict.fromkeys(OLD_TABLES, 1 / 28), dict.fromkeys(OLD_TABLES, 0.0)
    raise ProtocolViolation("unknown curriculum")


def curriculum_identity(arm: str) -> dict[str, Any]:
    if arm == "C":
        return prior.curriculum_identity("U")
    targets, floors = curriculum(arm)
    return {
        "targets": targets,
        "floors": floors,
        "tables": list(OLD_TABLES),
        "templates": {t: list(OLD_TEMPLATES[t]) for t in OLD_TABLES},
        "component_protocol": "f34_actual_sample_minimum_v1",
        "count_timing": "AFTER_BUFFER_ADD_BEFORE_FINISH",
        "endpoint_tolerance": 0.005,
        "tie_break": "ACTIVE_GAMES_THEN_FIXED_ORDER",
        "seat": "TABLE_CURSOR_MOD4",
    }


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != 0.000075:
        raise ProtocolViolation("parent config differs")
    if model_id in {"P", "PARENT"}:
        return parent
    if model_id not in RUN_SPEC:
        raise ProtocolViolation("unknown new model")
    return dataclasses.replace(parent, learning_rate=LEARNING_RATE)


def experiment_spec() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "run_kind": "EXPERIMENT",
        "run_ids": list(RUN_IDS),
        "run_spec": RUN_SPEC,
        "target_samples": TARGET_SAMPLES,
        "pilot_samples": PILOT_SAMPLES,
        "samples_per_update": 2048,
        "segment_samples": SEGMENT_SAMPLES,
        "parent_sha256": PARENT_SHA256,
        "parent_global_steps": PARENT_GLOBAL_STEPS,
        "parent_update_count": INITIAL_UPDATES,
        "learning_rate": LEARNING_RATE,
        "workers": 4,
        "torch_threads": 1,
        "waves": [list(w) for w in WAVES],
        "curricula": {a: curriculum_identity(a) for a in ("C", "B")},
        "objectives": {a: objective(a) for a in ("C", "B")},
        "tables": list(OLD_TABLES),
        "confirm_tables": list(TABLE_ORDER),
        "families": [list(g) for g in FAMILIES],
        "cal_seeds": 6,
        "dev_seeds": 32,
        "confirm_seeds": 96,
        "bootstrap_count": 10000,
        "dev_bootstrap_seed": 37037,
        "confirm_bootstrap_seed": 38038,
        "confirm_alpha": 0.05 / 3,
        "point_gates": {
            "overall": 0.05,
            "family": -0.10,
            "table_rank": -0.25,
            "table_first": -0.05,
        },
        "method_gates": {"overall": 0.03, "positive_repeats": 2, "min_repeat": -0.10},
        "selection": "OVERALL_DESC_WORST_FAMILY_DESC_MODEL_ID_ASC",
        "final_choice": "N_OVER_H_ONLY_IF_GAIN_005_AND_CI_LO_POSITIVE",
        "deadline_at": DEADLINE_AT,
        "promotion_status": "NOT_AUTHORIZED",
    }


def execution_window(started_at: float, stop_at: float) -> dict[str, float]:
    if not math.isfinite(started_at) or stop_at != DEADLINE_AT or stop_at <= started_at + 7200:
        raise ProtocolViolation("invalid immutable absolute execution window")
    return {
        "started_at": started_at,
        "stop_at": stop_at,
        "dispatch_stop_at": stop_at - 9900,
        "production_finish_at": stop_at - 9000,
        "compute_finish_at": stop_at - 3600,
        "network_finish_at": stop_at - 900,
        "delivery_finish_at": stop_at - 300,
        "watchdog_reap_at": stop_at - 60,
    }


def phase_schedule(window: Mapping[str, Any], g1_seconds: Sequence[float]) -> dict[str, Any]:
    if not g1_seconds or any(
        type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in g1_seconds
    ):
        raise ProtocolViolation("missing real G1 timing")
    reserve = max(9000.0, 1.25 * sum(g1_seconds))
    finish = float(window["production_finish_at"]) - reserve - 1800
    return {
        "window_id": window["window_id"],
        "g5_reserve_seconds": reserve,
        "statistics_reserve_seconds": 1800,
        "audit_reserve_seconds": 5400,
        "evaluation_finish_at": finish,
        "evaluation_dispatch_stop_at": finish - 900,
        "validation_finish_at": float(window["production_finish_at"]) - 1800,
        "statistics_finish_at": window["production_finish_at"],
        "independent_audit_finish_at": window["compute_finish_at"],
    }


def validate_distribution(
    samples: Mapping[str, Any], arm: str, target: int = TARGET_SAMPLES
) -> dict[str, Any]:
    if arm == "C":
        return prior.validate_distribution(samples, "U", target)
    if (
        arm != "B"
        or set(samples) != set(OLD_TABLES)
        or any(type(v) is not int or v < 0 for v in samples.values())
    ):
        raise ProtocolViolation("invalid balanced sample counts")
    if sum(samples.values()) != target or any(
        abs(v / target - 1 / 28) > 0.005 for v in samples.values()
    ):
        raise ProtocolViolation("balanced endpoint share/total failed")
    return {"status": "PASS", "arm": arm, "shares": {k: v / target for k, v in samples.items()}}


def model_identity(path: Path, config: Path) -> dict[str, Any]:
    from scripts.stage_f20 import file_sha256

    cfg = __import__("json").loads(config.read_text(encoding="utf-8-sig"))
    value = {
        "checkpoint_sha256": file_sha256(path),
        "config_sha256": file_sha256(config),
        "schema": {k: v for k, v in cfg.items() if "schema" in k or "encoder" in k},
    }
    from puerto_rico.rl.action_codec import ActionCodec
    from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
    from puerto_rico.rl.ppo import PPO_SCHEMA_VERSION, require_torch

    payload = require_torch().load(path, map_location="cpu", weights_only=False)
    expected = {
        "ppo_schema_version": PPO_SCHEMA_VERSION,
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "ruleset_version": "basic-4p-v1",
    }
    if any(payload.get(k) != v for k, v in expected.items()):
        raise ProtocolViolation("checkpoint schema differs from executable adapters")
    return {
        "path": str(path.resolve()),
        "config_path": str(config.resolve()),
        **value,
        "identity": sha256_json(value),
        "checkpoint_schema": expected,
        "checkpoint_schema_sha256": sha256_json(expected),
    }


def required_seconds(
    pilot_wall: float,
    historical_train: float,
    dev_estimates: Sequence[float],
    confirm_estimates: Sequence[float],
    g1_seconds: float,
) -> float:
    values = [pilot_wall, historical_train, g1_seconds, *dev_estimates, *confirm_estimates]
    if (
        not dev_estimates
        or not confirm_estimates
        or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values)
    ):
        raise ProtocolViolation("nonfinite/nonpositive budget input")
    train = max(16 * pilot_wall, historical_train)
    return (
        1.25 * (train + max(dev_estimates) + max(confirm_estimates))
        + 2700
        + max(9000, 1.25 * g1_seconds)
        + 1800
        + 5400
        + 900
    )
