"""No-update fault injection using the real F34 checkpoint restoration path."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


def main() -> int:
    fixture = json.loads(Path("fixture.json").read_bytes())
    implementation = Path(fixture["implementation"])
    sys.path[:0] = [str(implementation / "src"), str(implementation)]
    from scripts.audit_training_recovery import restore_copy
    from scripts.night_resume import consume_resume
    from scripts.training_runtime_safety import publish_once

    # Guard the actual imported implementation as well as the isolated hook.
    for name, sha in fixture["implementation_hashes"].items():
        if hashlib.sha256((implementation / name).read_bytes()).hexdigest() != sha:
            raise ValueError("rehearsal implementation changed")
    role = sys.argv[1]
    receipt: dict[str, Any] = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
    }
    checkpoint = Path("runs/checkpoint.pt")
    code = 0
    if role in {"restore", "task"}:
        if role == "task":
            restored_from, resume = consume_resume(Path.cwd())
            receipt["restored_from"] = restored_from
        result = restore_copy(checkpoint, fixture["checkpoint_sha256"], fixture["namespace_count"])
        if result != fixture["expected"]:
            raise ValueError("actual loaded state or next RNG differs")
        if role == "restore":
            receipt.update(
                stage=os.environ["NIGHT_STAGE"],
                checks=dict.fromkeys(
                    (
                        "inputs_verified",
                        "complete_state_verified",
                        "source_compatible",
                        "counters_verified",
                        "no_duplicate_work",
                        "processes_stopped",
                    ),
                    True,
                ),
                resume={
                    "artifacts": {"runs/checkpoint.pt": fixture["checkpoint_sha256"]},
                    "cursor": {result["run_id"]: result},
                },
            )
        else:
            assert resume["cursor"][result["run_id"]] == result
            marker = Path("runs/first_restored.json")
            if not marker.exists():
                publish_once(marker, result)
                receipt.update(
                    failure_kind="ENGINEERING",
                    reason="injected outer startup path fault",
                    processes_stopped=True,
                )
                code = 76
            else:
                if Path("scripts/entry.py").read_text() != "READY = True\n":
                    raise ValueError("startup fault remains")
                publish_once(Path("runs/resumed.json"), result)
                receipt["status"] = "COMPLETE"
    elif role == "repair":
        Path("scripts/entry.py").write_text("READY = True\n", encoding="utf-8", newline="\n")
        if fixture.get("corrupt_during_repair"):
            checkpoint.write_bytes(b"damaged")
        receipt["status"] = "REPAIRED"
    elif role == "validate":
        assert Path("scripts/entry.py").read_text() == "READY = True\n"
        receipt["checks"] = dict.fromkeys(
            (
                "regression",
                "full_required_checks",
                "scientific_semantics_unchanged",
                "repair_outside_frozen_dependencies",
                "scientific_state_unchanged",
            ),
            True,
        )
    else:
        raise ValueError(role)
    publish_once(Path(os.environ["NIGHT_RECEIPT"]), receipt)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
