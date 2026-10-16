"""Explicit diagnostic restart scope, admission and independent raw-result audit."""

from __future__ import annotations

import dataclasses
import math
import os
import time
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json

PROTOCOL = "stage_f39_f41_diagnostic_restart_v1"
RUN_SCOPE = "ENGINEERING_AND_F39_DIAGNOSTIC"
FORBIDDEN_STAGES = frozenset(
    {"PILOT", "CALIBRATION", "FORMAL", "FORMAL_TRAINING", "DEV", "CONFIRM"}
)


@dataclasses.dataclass(frozen=True)
class ExecutionContext:
    workspace: Path
    run_root: Path
    maintenance_root: Path
    scope: str = RUN_SCOPE
    window_id: str = "0001"

    @classmethod
    def load(cls, root: Path) -> ExecutionContext:
        workspace = Path(__file__).resolve().parents[1]
        expected = workspace / "runs/ppo_baseline/stage_f39_f41_diagnostic_restart"
        if root.resolve() != expected.resolve():
            raise ProtocolViolation("restart execution root differs")
        value = read_json(root / "implementation_window.json")
        if value["protocol"] != PROTOCOL or value["run_scope"] != RUN_SCOPE:
            raise ProtocolViolation("restart context identity differs")
        return cls(
            workspace,
            expected,
            workspace / "runs/engineering_validation/stage_f39_f41_diagnostic_restart",
        )


def require_stage(scope: str, stage: str) -> None:
    if scope != RUN_SCOPE or stage in FORBIDDEN_STAGES:
        raise ProtocolViolation("stage outside authorized restart scope")


def guard_root_stage(root: Path, stage: str) -> None:
    from scripts.f42_context import guard_instrument

    guard_instrument(root, stage)
    manifest = read_json(root / "manifest.json")
    if manifest.get("run_kind") == "INSTRUMENT":
        if stage != "INSTRUMENT":
            raise ProtocolViolation("instrument cannot dispatch production")
        return
    require_stage(str(manifest.get("run_scope")), stage)


def diagnostic_budget(now: float, g1_wall: float, compute_finish: float) -> dict[str, Any]:
    if (
        any(
            type(v) not in (int, float) or not math.isfinite(v) or v < 0
            for v in (now, g1_wall, compute_finish)
        )
        or g1_wall <= 0
    ):
        raise ProtocolViolation("invalid measured restart timing")
    g5 = max(9000.0, 1.25 * g1_wall)
    required = 5400 + 900 + g5 + 3600 + 5400 + 900
    return {
        "required_seconds": required,
        "g5_seconds": g5,
        "g1_wall_seconds": g1_wall,
        "decided_at": now,
        "fits": now + required <= compute_finish,
        "branch": "DIAGNOSTIC_ONLY",
        "run_scope": RUN_SCOPE,
    }


def freeze_budget(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f40 as r

    ctx = ExecutionContext.load(root)
    lock = read_json(root / "controller.lock")
    own = native.identity(os.getpid())
    if own is None or (lock["pid"], lock["created_ticks"]) != (own.pid, own.created_ticks):
        raise ProtocolViolation("once-only budget requires the actual exclusive controller lock")
    r.verify_preflight(root)
    path = root / "budget.json"
    bindings = {
        "window_hash": r.window_hash(root),
        "source_hash": r.verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "validation_g1_sha256": file_sha256(root / "validation_g1.json"),
        "run_scope": ctx.scope,
    }
    if path.exists():
        saved = read_json(path)
        if saved["bindings"] != bindings:
            raise ProtocolViolation("immutable restart budget input differs")
        return saved
    g1 = read_json(root / "validation_g1.json")
    command_wall = max(float(x["ended_at"]) for x in g1["results"]) - min(
        float(x["started_at"]) for x in g1["results"]
    )
    value = {
        **diagnostic_budget(time.time(), command_wall, r.DEADLINE_AT - 9000),
        "bindings": bindings,
    }
    r.write_once(path, value)
    return value


def schedule(root: Path, g1: dict[str, Any]) -> dict[str, Any]:
    from scripts import train_stage_f40 as r

    window = r.active_window(root)
    budget_path = root / "budget.json"
    wall = max(float(x["ended_at"]) for x in g1["results"]) - min(
        float(x["started_at"]) for x in g1["results"]
    )
    reserve = max(9000.0, 1.25 * wall)
    if budget_path.exists():
        budget = read_json(budget_path)
        start = budget["decided_at"]
        evaluation = start + 6300
        validation = evaluation + reserve
        statistics = validation + 3600
        audit = statistics + 5400
    else:
        evaluation = window["production_finish_at"] - reserve - 9900
        validation = window["production_finish_at"] - 9900
        statistics = window["production_finish_at"] - 6300
        audit = window["production_finish_at"] - 900
    return {
        "window_id": window["window_id"],
        "evaluation_finish_at": evaluation,
        "evaluation_dispatch_stop_at": evaluation - 900,
        "validation_finish_at": validation,
        "statistics_finish_at": statistics,
        "independent_audit_finish_at": min(audit, window["compute_finish_at"]),
        "g5_reserve_seconds": reserve,
        "statistics_reserve_seconds": 3600,
        "audit_reserve_seconds": 5400,
        "window_hash": r.window_hash(root),
        "manifest_hash": file_sha256(root / "manifest.json"),
        "validation_g1_sha256": file_sha256(root / "validation_g1.json"),
    }


def audit_diagnostic(root: Path) -> dict[str, Any]:
    from scripts import evaluate_stage_f41 as e
    from scripts import train_stage_f40 as r
    from scripts.f39_assets import DIAGNOSTIC_TABLES
    from scripts.f39_trace import verify_replay
    from scripts.f41_audit import compare

    finish = r.frozen_phase_schedule(root)["independent_audit_finish_at"]
    check_deadline(finish)
    result = read_json(root / "diagnostic_result.json")
    e.verify_finished_evaluation(root, "DIAGNOSTIC")
    tables: dict[tuple[str, str], Any] = {}
    games = 0
    for spec in e.verify_tasks(root, "DIAGNOSTIC"):
        directory = e.shard_dir(root, spec)
        shard = read_json(directory / "shard.json")
        analysis = read_json(directory / "trace_analysis.json")
        if (
            analysis["shard_sha256"] != file_sha256(directory / "shard.json")
            or analysis["source_hash"] != spec["source_hash"]
        ):
            raise ProtocolViolation("diagnostic analysis binding differs")
        key = (spec["model_id"], spec["table_id"])
        cell = tables.setdefault(key, {"rank": 0.0, "first": 0.0, "n": 0})
        for row in shard["rows"]:
            check_deadline(finish)
            verify_replay(row["trace"], finish)
            cell["rank"] += float(row["terminal_rank"])
            cell["first"] += float(row["first_place"])
            cell["n"] += 1
            games += 1
    if games != 1024 or len(tables) != 16 or any(x["n"] != 64 for x in tables.values()):
        raise ProtocolViolation("independent diagnostic inventory differs")
    expected: dict[str, Any] = {}
    for model in ("OLD_s0C", "OLD_s1C", "OLD_s2C"):
        expected[model] = {}
        for table in DIAGNOSTIC_TABLES:
            h, c = tables[("H", table)], tables[(model, table)]
            expected[model][table] = {
                "rank_gain": (h["rank"] - c["rank"]) / 64,
                "first_gain": (c["first"] - h["first"]) / 64,
            }
    compare(expected, result["comparisons_vs_H"])
    value = {
        "status": "PASS",
        "method": "INDEPENDENT_RAW_SUMS_AND_SEMANTIC_MICRO_REPLAY",
        "games": games,
        "tasks": 256,
        "tolerance": 1e-12,
        "diagnostic_result_sha256": file_sha256(root / "diagnostic_result.json"),
        "source_hash": r.verify_source(root),
        "ended_at": time.time(),
    }
    r.write_once(root / "independent_diagnostic_audit.json", value)
    return value


def execute(root: Path, workers: int) -> dict[str, Any]:
    from scripts import train_stage_f40 as r

    r.verify_agent_configuration()
    r.guard_execution_mode(root, "all")
    ctx = ExecutionContext.load(root)
    budget = freeze_budget(root)
    if not budget["fits"]:
        result = {
            "status": "ENGINEERING_CHECKPOINT",
            "diagnostic_status": "NOT_STARTED_BUDGET",
            "reason": "FROZEN_DIAGNOSTIC_BUDGET_INSUFFICIENT",
        }
    else:
        r.run_diagnostic(root, workers)
        r.mark_phase(root, "G5")
        r.run_validation(root, "G5")
        r.mark_phase(root, "INDEPENDENT_AUDIT")
        audit_diagnostic(root)
        result = {
            "status": "COMPLETE",
            "diagnostic_status": "COMPLETE",
            "independent_audit": "PASS",
            "diagnostic_result_sha256": file_sha256(root / "diagnostic_result.json"),
        }
    r.verify_history_inventory(root)
    for name in (
        "pilot",
        "formal",
        "calibration_task_manifest.json",
        "dev_task_manifest.json",
        "confirm_task_manifest.json",
    ):
        if (root / name).exists():
            raise ProtocolViolation("forbidden training/evaluation artifact in diagnostic scope")
    final = {
        **result,
        "protocol": PROTOCOL,
        "run_scope": ctx.scope,
        "core_code_status": "PASS",
        "formal_training_status": "NOT_RUN",
        "formal_samples": 0,
        "formal_updates": 0,
        "diagnostic_games": 1024 if result["status"] == "COMPLETE" else 0,
        "learning_evidence_status": "NOT_EVALUATED",
        "recommendation_role": "H",
        "default_model": "F21",
        "candidate_status": "NOT_SELECTED_BY_DESIGN",
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
        "started_at": r.validate_manifest(root)["started_at"],
        "ended_at": time.time(),
        "budget_sha256": file_sha256(root / "budget.json"),
    }
    r.write_once(root / "final.json", final)
    r.atomic_json(root / "execution_status.json", final)
    return final
