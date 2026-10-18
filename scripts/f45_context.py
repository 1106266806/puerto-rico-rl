"""Explicit isolated F45 context and stage admission."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

PROTOCOL = "stage_f45_audit_repair_and_ck_pairing_v1"
SCOPE = "ENGINEERING_AUDIT_RECOVERY_AND_PAIRED_TRAINING"
DEADLINE = 1792468800.0


def timestamp(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


ENGINEERING_END = timestamp("2026-10-19T09:00:00+08:00")
SUPPLEMENT_END = timestamp("2026-10-19T11:00:00+08:00")
CAL_END = timestamp("2026-10-19T13:30:00+08:00")
COMPUTE_END = timestamp("2026-10-20T09:30:00+08:00")
AUDIT_END = timestamp("2026-10-20T11:00:00+08:00")
NETWORK_END = timestamp("2026-10-20T11:45:00+08:00")
DELIVERY_END = timestamp("2026-10-20T11:55:00+08:00")
WORKSPACE = Path(__file__).resolve().parents[1]
F43_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f43-fresh-seed-retention-replication") / WORKSPACE.name
)
OLD_WORKSPACE = Path("C:/Users/Lenovo/.codex/worktrees/f39-f41-diagnostic-restart") / WORKSPACE.name
F42_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f42-offline-retention-audit") / WORKSPACE.name
)
INPUT_ROOT = OLD_WORKSPACE / "runs/ppo_baseline/stage_f39_f41_diagnostic_restart"
F42_INPUT = F42_WORKSPACE / "runs/offline_analysis/stage_f42_offline_retention_audit"
RUN_ROOT = WORKSPACE / "runs/ppo_baseline/stage_f45_audit_repair_and_ck_pairing"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f45_audit_repair_and_ck_pairing"
F44_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f44-fresh-seed-retention-restart") / WORKSPACE.name
)
F44_INPUT = F44_WORKSPACE / "runs/evaluation/stage_f44_fresh_seed_retention_replication"
MODELS = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
TABLES = ("X01", "D01")
ALLOWED = frozenset(
    {
        "prepare",
        "supplement",
        "pilot",
        "cal",
        "budget",
        "train",
        "dev",
        "preflight",
        "source_gate",
        "g5",
        "analyze",
        "audit",
        "deliver",
        "postcheck",
        "status",
        "INSTRUMENT",
    }
)


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


@dataclass(frozen=True)
class ExecutionContext:
    workspace: Path = WORKSPACE
    input_root: Path = INPUT_ROOT
    run_root: Path = RUN_ROOT
    maintenance_root: Path = ENGINEERING
    scope: str = SCOPE
    protocol: str = PROTOCOL
    window_id: str = "0001"
    deadline: float = DEADLINE

    @property
    def input_roots(self) -> tuple[Path, ...]:
        from scripts.f39_assets import ASSET_ROOT, PREVIOUS_ROOT

        return (
            ASSET_ROOT,
            PREVIOUS_ROOT,
            OLD_WORKSPACE,
            F42_WORKSPACE,
            F43_WORKSPACE,
            F44_WORKSPACE,
        )

    @property
    def source_hash(self) -> str:
        import hashlib

        return (
            hashlib.sha256((self.run_root / "source_manifest.json").read_bytes())
            .hexdigest()
            .upper()
        )

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("F45 context differs")
        w = read(self.run_root / "implementation_window.json")
        if (w["protocol"], w["run_scope"], w["deadline_at"], w["window_id"]) != (
            PROTOCOL,
            SCOPE,
            DEADLINE,
            self.window_id,
        ):
            raise ValueError("F45 immutable window differs")


def active() -> ExecutionContext | None:
    value = os.getenv("F45_CONTEXT")
    if value is None:
        return None
    if Path(value).resolve() != (RUN_ROOT / "implementation_window.json").resolve():
        raise ValueError("F45 locator differs")
    ctx = ExecutionContext()
    ctx.validate()
    return ctx


def require_stage(scope: str, stage: str) -> None:
    if scope != SCOPE or stage not in ALLOWED:
        raise ValueError("stage outside F45 scope")


def guard_instrument(root: Path, stage: str) -> None:
    if active() is None:
        return
    require_stage(SCOPE, stage)
    if stage != "INSTRUMENT" or not root.resolve().is_relative_to(ENGINEERING.resolve()):
        raise ValueError("F45 inherited code only permits isolated instruments")


def window() -> dict[str, Any]:
    value = dict(read(RUN_ROOT / "implementation_window.json"))
    value.update(
        engineering_finish_at=min(value["started_at"] + 21600, ENGINEERING_END),
        supplement_finish_at=SUPPLEMENT_END,
        cal_finish_at=CAL_END,
        compute_finish_at=COMPUTE_END,
        audit_finish_at=AUDIT_END,
        postcheck_finish_at=DELIVERY_END,
    )
    return value
