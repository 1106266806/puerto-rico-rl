"""F55 explicit read-only origin and write-only new-output context."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.f46_context import fs_path as fs_path
from scripts.f46_context import read as read

PROTOCOL = "stage_f55_role_state_replay_v2"
SCOPE = "ROLE_STATE_REPLAY_RETENTION_TRAINING"
WORKSPACE = Path(__file__).resolve().parents[1]
ORIGIN_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f46-bidirectional-role-swap") / WORKSPACE.name
)
INPUT_ROOT = ORIGIN_WORKSPACE / "runs/ppo_baseline/stage_f46_bidirectional_role_swap"
ORIGIN_ENGINEERING = (
    ORIGIN_WORKSPACE / "runs/engineering_validation/stage_f46_bidirectional_role_swap"
)
RUN_ROOT = WORKSPACE / "runs/ppo_baseline/stage_f55r_admit_cli_recovery"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f55r_admit_cli_recovery"
PREVIOUS_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f47-f46-repair-and-reaudit") / WORKSPACE.name
)
PREVIOUS_ROOT = PREVIOUS_WORKSPACE / "runs/ppo_baseline/stage_f47_f46_repair_and_reaudit"
REPAIR_END = datetime.fromisoformat("2026-10-24T19:00:00+08:00").timestamp()
BASE_COMMIT = "4b5a1f1aff65f0d00c00bb14e2faf1ae2f9d760e"
ORIGIN_SOURCE_SHA = "7EAE6BC823CD30375D27CD9AD537121D73B01287A746A5136DD0F411E02B23EF"
TABLES = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")
CONDITIONS = ("H", "s0U", "s0R", "s1U", "s1R", "s2U", "s2R")


def timestamp(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


T0 = timestamp("2026-10-24T11:54:21.918+08:00")
DEVELOPMENT_END = timestamp("2026-10-24T19:00:00+08:00")
R1_END = timestamp("2026-10-24T21:30:00+08:00")
DATA_END = timestamp("2026-10-25T04:00:00+08:00")
R2_END = timestamp("2026-10-26T07:15:00+08:00")
STATS_END = timestamp("2026-10-26T07:15:00+08:00")
AUDIT_END = timestamp("2026-10-26T07:15:00+08:00")
COMPUTE_END = timestamp("2026-10-26T07:15:00+08:00")
NETWORK_END = timestamp("2026-10-26T07:30:00+08:00")
DELIVERY_END = timestamp("2026-10-26T07:45:00+08:00")
WRITER_END = timestamp("2026-10-26T08:00:00+08:00")
OBSERVER_END = timestamp("2026-10-26T08:10:00+08:00")
DEADLINE = timestamp("2026-10-26T08:30:00+08:00")


@dataclass(frozen=True)
class ExecutionContext:
    workspace: Path = WORKSPACE
    input_root: Path = INPUT_ROOT
    run_root: Path = RUN_ROOT
    maintenance_root: Path = ENGINEERING
    protocol: str = PROTOCOL
    scope: str = SCOPE
    window_id: str = "0002"
    deadline: float = DEADLINE

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("F55 context differs")
        w = read(self.run_root / "implementation_window.json")
        for key, expected in dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            window_id="0002",
            started_at=T0,
            deadline_at=DEADLINE,
        ).items():
            if w.get(key) != expected:
                raise ValueError(f"window.{key}: expected={expected!r}, actual={w.get(key)!r}")


def active() -> ExecutionContext | None:
    if any(os.getenv(f"F{v}_CONTEXT") is not None for v in range(42, 55)):
        raise ValueError("conflicting historical execution context")
    locator = os.getenv("F55_CONTEXT")
    if locator is None:
        return None
    if Path(locator).resolve() != (RUN_ROOT / "implementation_window.json").resolve():
        raise ValueError("F55 context locator differs")
    ctx = ExecutionContext()
    ctx.validate()
    return ctx


def guard_instrument(root: Path, stage: str) -> None:
    if active() is not None and (
        stage != "INSTRUMENT" or not root.resolve().is_relative_to(ENGINEERING.resolve())
    ):
        raise ValueError("F55 inherited runner permits new-tree engineering instruments only")


def writable(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(WORKSPACE.resolve()):
        raise ValueError("write outside F55 workspace")
    return fs_path(path)


def window() -> dict[str, Any]:
    ExecutionContext().validate()
    return dict(read(RUN_ROOT / "implementation_window.json"))
