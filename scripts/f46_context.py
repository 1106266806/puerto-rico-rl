"""Explicit F46 context: frozen-policy mechanism study and engineering only."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

PROTOCOL = "stage_f46_bidirectional_role_swap_v1"
SCOPE = "FROZEN_POLICY_MECHANISM_EVALUATION"
WORKSPACE = Path(__file__).resolve().parents[1]
F45_WORKSPACE = (
    Path("C:/Users/Lenovo/.codex/worktrees/f45-audit-repair-ck-pairing") / WORKSPACE.name
)
INPUT_ROOT = F45_WORKSPACE / "runs/ppo_baseline/stage_f45_audit_repair_and_ck_pairing"
RUN_ROOT = WORKSPACE / "runs/ppo_baseline/stage_f46_bidirectional_role_swap"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f46_bidirectional_role_swap"


def timestamp(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


T0 = timestamp("2026-10-19T20:22:12+08:00")
DEVELOPMENT_END = timestamp("2026-10-19T22:30:00+08:00")
ENGINEERING_END = timestamp("2026-10-20T00:45:00+08:00")
CAL_END = timestamp("2026-10-20T01:15:00+08:00")
BUDGET_END = timestamp("2026-10-20T01:30:00+08:00")
COMPUTE_END = timestamp("2026-10-20T11:00:00+08:00")
AUDIT_END = COMPUTE_END
NETWORK_END = timestamp("2026-10-20T11:45:00+08:00")
DELIVERY_END = timestamp("2026-10-20T11:55:00+08:00")
DEADLINE = timestamp("2026-10-20T12:00:00+08:00")
TABLES = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")
CONDITIONS = ("H", "C0", "HC0", "CH0", "C1", "HC1", "CH1", "C2", "HC2", "CH2")
MODELS = ("H", "s0C", "s1C", "s2C")
ALLOWED = frozenset(
    {
        "prepare",
        "preflight",
        "source_gate",
        "cal",
        "budget",
        "dev",
        "g5",
        "analyze",
        "audit",
        "deliver",
        "postcheck",
        "status",
        "INSTRUMENT",
    }
)


def fs_path(path: Path) -> Path:
    """Use Windows extended paths for atomic temporary names in deep task folders."""
    if os.name != "nt":
        return path
    text = os.path.abspath(str(path))
    slash = chr(92)
    prefix = slash * 2 + "?" + slash
    if text.startswith(prefix):
        return Path(text)
    if text.startswith(slash * 2):
        return Path(prefix + "UNC" + slash + text[2:])
    return Path(prefix + text)


def read(path: Path) -> Any:
    return json.loads(fs_path(path).read_text(encoding="utf-8-sig"))


@dataclass(frozen=True)
class ExecutionContext:
    workspace: Path = WORKSPACE
    input_root: Path = INPUT_ROOT
    run_root: Path = RUN_ROOT
    maintenance_root: Path = ENGINEERING
    protocol: str = PROTOCOL
    scope: str = SCOPE
    window_id: str = "0001"
    deadline: float = DEADLINE

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("F46 context differs")
        w = read(self.run_root / "implementation_window.json")
        for k, v in {
            "protocol": PROTOCOL,
            "run_scope": SCOPE,
            "deadline_at": DEADLINE,
            "window_id": self.window_id,
            "started_at": T0,
        }.items():
            if w.get(k) != v:
                raise ValueError(f"window.{k}: expected {v!r}, actual {w.get(k)!r}")


def active() -> ExecutionContext | None:
    value = os.getenv("F46_CONTEXT")
    if value is None:
        return None
    if Path(value).resolve() != (RUN_ROOT / "implementation_window.json").resolve():
        raise ValueError("F46 locator differs")
    ctx = ExecutionContext()
    ctx.validate()
    return ctx


def require_stage(scope: str, stage: str) -> None:
    if scope != SCOPE or stage not in ALLOWED:
        raise ValueError("stage outside F46 scope")


def guard_instrument(root: Path, stage: str) -> None:
    if active() is None:
        return
    if stage != "INSTRUMENT" or not root.resolve().is_relative_to(ENGINEERING.resolve()):
        raise ValueError("F46 inherited code permits engineering instruments only")


def window() -> dict[str, Any]:
    ExecutionContext().validate()
    w = dict(read(RUN_ROOT / "implementation_window.json"))
    w["started_at"] = min(w["started_at"], read(RUN_ROOT / "planning_origin.json")["started_at"])
    w.update(
        engineering_finish_at=ENGINEERING_END,
        cal_finish_at=CAL_END,
        compute_finish_at=COMPUTE_END,
        audit_finish_at=AUDIT_END,
        postcheck_finish_at=DELIVERY_END,
    )
    return w
