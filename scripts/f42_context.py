"""Explicit F42 context; no mutation of inherited runner globals."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROTOCOL = "stage_f42_offline_retention_audit_v1"
SCOPE = "ENGINEERING_AND_OFFLINE_RETENTION_AUDIT"
DEADLINE = 1792204800.0
WORKSPACE = Path(__file__).resolve().parents[1]
OLD_WORKSPACE = Path("C:/Users/Lenovo/.codex/worktrees/f39-f41-diagnostic-restart") / WORKSPACE.name
INPUT_ROOT = OLD_WORKSPACE / "runs/ppo_baseline/stage_f39_f41_diagnostic_restart"
RUN_ROOT = WORKSPACE / "runs/offline_analysis/stage_f42_offline_retention_audit"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f42_offline_retention_audit"
ALLOWED = frozenset(
    {
        "preflight",
        "source_gate",
        "analyze",
        "g5",
        "audit",
        "deliver",
        "postcheck",
        "status",
        "INSTRUMENT",
    }
)
FORBIDDEN = frozenset(
    {"PILOT", "CALIBRATION", "FORMAL", "FORMAL_TRAINING", "DEV", "CONFIRM", "DIAGNOSTIC"}
)
MODELS = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
TABLES = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")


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

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("F42 execution context differs")
        w = read(self.run_root / "implementation_window.json")
        if w["protocol"] != PROTOCOL or w["run_scope"] != SCOPE or w["deadline_at"] != DEADLINE:
            raise ValueError("F42 immutable window differs")


def active() -> Any:
    if os.getenv("F55_CONTEXT") is not None:
        from scripts.f55_context import active as f55_active

        return f55_active()
    if os.getenv("F54_CONTEXT") is not None:
        from scripts.f54_context import active as f54_active

        return f54_active()
    if os.getenv("F53_CONTEXT") is not None:
        from scripts.f53_context import active as f53_active

        return f53_active()
    if os.getenv("F52_CONTEXT") is not None:
        from scripts.f52_context import active as f52_active

        return f52_active()
    if os.getenv("F51_CONTEXT") is not None:
        from scripts.f51_context import active as f51_active

        return f51_active()
    if os.getenv("F50_CONTEXT") is not None:
        from scripts.f50_context import active as f50_active

        return f50_active()
    if os.getenv("F49_CONTEXT") is not None:
        from scripts.f49_context import active as f49_active

        return f49_active()
    if os.getenv("F48_CONTEXT") is not None:
        from scripts.f48_context import active as f48_active

        return f48_active()
    if os.getenv("F47_CONTEXT") is not None:
        from scripts.f47_context import active as f47_active

        return f47_active()
    if os.getenv("F46_CONTEXT") is not None:
        from scripts.f46_context import active as f46_active

        return f46_active()
    if os.getenv("F45_CONTEXT") is not None:
        from scripts.f45_context import active as f45_active

        return f45_active()
    if os.getenv("F44_CONTEXT") is not None:
        from scripts.f44_context import active as f44_active

        return f44_active()
    if os.getenv("F43_CONTEXT") is not None:
        from scripts.f43_context import active as f43_active

        return f43_active()
    value = os.getenv("F42_CONTEXT")
    if value is None:
        return None
    if Path(value).resolve() != (RUN_ROOT / "implementation_window.json").resolve():
        raise ValueError("unexpected F42 context locator")
    ctx = ExecutionContext()
    ctx.validate()
    return ctx


def require_stage(scope: str, stage: str) -> None:
    if scope != SCOPE or stage not in ALLOWED:
        raise ValueError("stage outside authorized F42 scope")


def engineering_root(default: Path) -> Path:
    ctx = active()
    return ctx.maintenance_root if ctx is not None else default


def guard_file(default: Path) -> Path:
    ctx = active()
    return ctx.run_root / "original_checkout_guard.json" if ctx is not None else default


def guard_instrument(root: Path, stage: str) -> None:
    if os.getenv("F55_CONTEXT") is not None:
        from scripts.f55_context import guard_instrument as f55_guard

        f55_guard(root, stage)
        return
    if os.getenv("F54_CONTEXT") is not None:
        from scripts.f54_context import guard_instrument as f54_guard

        f54_guard(root, stage)
        return
    if os.getenv("F53_CONTEXT") is not None:
        from scripts.f53_context import guard_instrument as f53_guard

        f53_guard(root, stage)
        return
    if os.getenv("F52_CONTEXT") is not None:
        from scripts.f52_context import guard_instrument as f52_guard

        f52_guard(root, stage)
        return
    if os.getenv("F51_CONTEXT") is not None:
        from scripts.f51_context import guard_instrument as f51_guard

        f51_guard(root, stage)
        return
    if os.getenv("F50_CONTEXT") is not None:
        from scripts.f50_context import guard_instrument as f50_guard

        f50_guard(root, stage)
        return
    if os.getenv("F49_CONTEXT") is not None:
        from scripts.f49_context import guard_instrument as f49_guard

        f49_guard(root, stage)
        return
    if os.getenv("F48_CONTEXT") is not None:
        from scripts.f48_context import guard_instrument as f48_guard

        f48_guard(root, stage)
        return
    if os.getenv("F47_CONTEXT") is not None:
        from scripts.f47_context import guard_instrument as f47_guard

        f47_guard(root, stage)
        return
    if os.getenv("F46_CONTEXT") is not None:
        from scripts.f46_context import guard_instrument as f46_guard

        f46_guard(root, stage)
        return
    if os.getenv("F45_CONTEXT") is not None:
        from scripts.f45_context import guard_instrument as f45_guard

        f45_guard(root, stage)
        return
    if os.getenv("F44_CONTEXT") is not None:
        from scripts.f44_context import guard_instrument as f44_guard

        f44_guard(root, stage)
        return
    if os.getenv("F43_CONTEXT") is not None:
        from scripts.f43_context import guard_instrument as f43_guard

        f43_guard(root, stage)
        return
    ctx = active()
    if ctx is None:
        return
    require_stage(ctx.scope, stage)
    if stage != "INSTRUMENT" or not root.resolve().is_relative_to(ctx.maintenance_root.resolve()):
        raise ValueError("F42 only permits inherited engineering instruments")


def instrument_stop(default: float) -> float:
    ctx = active()
    return ctx.deadline if ctx is not None else default
