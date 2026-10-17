"""Explicit isolated F44 context and stage admission."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROTOCOL = "stage_f44_fresh_seed_retention_replication_v1"
SCOPE = "ENGINEERING_AND_FROZEN_POLICY_REPLICATION"
DEADLINE = 1792296000.0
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
RUN_ROOT = WORKSPACE / "runs/evaluation/stage_f44_fresh_seed_retention_replication"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f44_fresh_seed_retention_replication"
MODELS = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
TABLES = ("X01", "D01")
ALLOWED = frozenset(
    {
        "preflight",
        "source_gate",
        "replicate",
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

        return (ASSET_ROOT, PREVIOUS_ROOT, OLD_WORKSPACE, F42_WORKSPACE, F43_WORKSPACE)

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
            raise ValueError("F44 context differs")
        w = read(self.run_root / "implementation_window.json")
        if (w["protocol"], w["run_scope"], w["deadline_at"], w["window_id"]) != (
            PROTOCOL,
            SCOPE,
            DEADLINE,
            self.window_id,
        ):
            raise ValueError("F44 immutable window differs")


def active() -> ExecutionContext | None:
    value = os.getenv("F44_CONTEXT")
    if value is None:
        return None
    if Path(value).resolve() != (RUN_ROOT / "implementation_window.json").resolve():
        raise ValueError("F44 locator differs")
    ctx = ExecutionContext()
    ctx.validate()
    return ctx


def require_stage(scope: str, stage: str) -> None:
    if scope != SCOPE or stage not in ALLOWED:
        raise ValueError("stage outside F44 scope")


def guard_instrument(root: Path, stage: str) -> None:
    if active() is None:
        return
    require_stage(SCOPE, stage)
    if stage != "INSTRUMENT" or not root.resolve().is_relative_to(ENGINEERING.resolve()):
        raise ValueError("F44 inherited code only permits isolated instruments")
