"""Use the canonical night engine with explicit Sol engineering-revision routing."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from scripts import night_recovery as engine
from scripts.night_recovery_v2 import state_inventory


class Supervisor(engine.Supervisor):
    """Typed revision requests stop dependencies without relabeling them Astra faults."""

    def adapter(self, role: str) -> tuple[int, dict[str, Any]]:
        before = self.inventory()
        state_before = state_inventory(self)
        commit = self.git("rev-parse", "HEAD").decode().strip()
        code, row = super().adapter(role)
        if row.get("status") == "ENGINEERING_REVISION_REQUIRED":
            required = (
                "root_cause_verified",
                "inputs_verified",
                "scientific_state_verified",
                "processes_stopped",
                "scientific_semantics_unchanged",
            )
            if (
                code
                or not self.plan.get("allow_engineering_revision")
                or not all(row.get("checks", {}).get(k) is True for k in required)
                or not isinstance(row.get("reason"), str)
                or not row["reason"].strip()
            ):
                raise engine.RecoveryBlocked("unproven engineering revision request")
            if (
                self.stage["phase"] == "PRODUCTION"
                and row.get("checks", {}).get("repair_outside_frozen_dependencies") is not True
            ):
                raise engine.RecoveryBlocked("production frozen source migration requires Astra")
            if self.inventory() != before or state_inventory(self) != state_before:
                raise engine.RecoveryBlocked(
                    "revision diagnosis changed source or scientific state"
                )
            self.git_identity(commit)
            raise engine.EngineeringRevisionRequired(row["reason"])
        return code, row


def main() -> int:
    # This isolated namespace changes neither the shared engine nor old task globals.
    entry = types.FunctionType(
        engine.main.__code__,
        {**vars(engine), "Supervisor": Supervisor, "__file__": __file__},
        "role_learn_night_main",
        engine.main.__defaults__,
    )
    result = entry()
    return int(result)


if __name__ == "__main__":
    raise SystemExit(main())
