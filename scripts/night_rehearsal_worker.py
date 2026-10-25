"""Non-training fixture: saved RNG/counter, diagnosed fault, repair and exact resume.

Copied into an isolated rehearsal repository. No project model, game, experiment,
historical checkpoint, production runner or network API is imported or executed.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def write(path: Path, value: Any) -> None:
    # Keep bound receipt identities unchanged; expand only at the Windows I/O edge.
    if os.name == "nt":
        text = os.path.abspath(path)
        if not text.startswith("\\\\?\\"):
            text = "\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text
        path = Path(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    role = sys.argv[1]
    state = Path("runs/toy")
    state.mkdir(parents=True, exist_ok=True)
    scenario = json.loads(Path("scenario.json").read_text())["scenario"]
    receipt: dict[str, Any] = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
    }
    code = 0
    rng = random.Random(92)
    expected = [rng.randrange(1000000) for _ in range(8)]
    if role == "task" and os.environ.get("NIGHT_STAGE", "task") != "task":
        marker = state / (os.environ["NIGHT_STAGE"] + ".failed.json")
        if marker.exists():
            receipt["status"] = "COMPLETE"
        else:
            write(marker, {"injected": True})
            receipt.update(
                failure_kind="ENGINEERING",
                reason="maintenance fixture failure",
                processes_stopped=True,
            )
            code = 76
    elif role == "task":
        if scenario == "hang":
            # The grandchild must be gone even if the direct parent is terminated.
            child = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(120)"],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            write(state / "grandchild.json", {"pid": child.pid})
            time.sleep(120)
        if not (state / "checkpoint.json").exists():
            rng = random.Random(92)
            values = [rng.randrange(1000000) for _ in range(4)]
            write(state / "checkpoint.json", {"count": 4, "values": values, "rng": rng.getstate()})
            write(
                state / "checkpoint_binding.json",
                {"sha256": hashlib.sha256((state / "checkpoint.json").read_bytes()).hexdigest()},
            )
            receipt.update(
                failure_kind="TRANSIENT" if scenario == "transient" else "ENGINEERING",
                reason="injected interrupted toy task / wrong startup path",
                processes_stopped=True,
            )
            code = 75 if scenario == "transient" else 76
            if scenario == "unknown":
                return 19  # Deliberately no valid failure receipt.
            if scenario == "integrity":
                receipt["failure_kind"] = "INTEGRITY"
        elif scenario == "repeated":
            receipt.update(failure_kind="TRANSIENT", reason="repeat", processes_stopped=True)
            code = 75
        else:
            checkpoint = json.loads((state / "checkpoint.json").read_text())
            rng.setstate((checkpoint["rng"][0], tuple(checkpoint["rng"][1]), checkpoint["rng"][2]))
            actual = checkpoint["values"] + [rng.randrange(1000000) for _ in range(4)]
            assert actual == expected
            # Exclusive shard publication detects duplicate execution on restart.
            write(state / "complete.json", {"count": 8, "values": actual})
            receipt["status"] = "COMPLETE"
    elif role == "repair":
        if scenario == "repair_hang":
            time.sleep(120)
        Path("scripts/entry.py").write_text(
            'RUN_DIRECTORY = "runs/toy"\n', encoding="utf-8", newline="\n"
        )
        if scenario == "scope":
            Path("science.json").write_text("{}", encoding="utf-8")
        if scenario == "checkpoint":
            (state / "checkpoint.json").write_text("{}", encoding="utf-8")
        receipt["status"] = "REPAIRED"
    elif role == "validate":
        if scenario != "transient":
            assert Path("scripts/entry.py").read_text() == 'RUN_DIRECTORY = "runs/toy"\n'
        checks = {
            "regression": True,
            "full_required_checks": True,
            "scientific_semantics_unchanged": True,
        }
        if os.environ["NIGHT_PHASE"] == "PRODUCTION":
            # In this fixture entry.py is outside the RNG calculation dependencies.
            plan = json.loads(Path(os.environ["NIGHT_PLAN"]).read_bytes())
            checks["repair_outside_frozen_dependencies"] = plan.get("production_repair_files") == [
                "scripts/entry.py"
            ]
            checks["scientific_state_unchanged"] = (
                hashlib.sha256(Path("science.json").read_bytes()).hexdigest()
                == plan["protected_files"]["science.json"]
            )
        if scenario == "validation":
            checks["regression"] = False
        if (
            scenario == "validation_then_success"
            and not (state / "validation_failed.json").exists()
        ):
            write(
                state / "validation_failed.json", {"failure": "injected first regression failure"}
            )
            checks["regression"] = False
        receipt["checks"] = checks
    elif role == "restore":
        checkpoint_path = state / "checkpoint.json"
        if checkpoint_path.exists():
            binding = json.loads((state / "checkpoint_binding.json").read_text())
            assert hashlib.sha256(checkpoint_path.read_bytes()).hexdigest() == binding["sha256"]
            checkpoint = json.loads(checkpoint_path.read_text())
            assert checkpoint["count"] == 4 and checkpoint["values"] == expected[:4]
            if (state / "complete.json").exists():
                assert json.loads((state / "complete.json").read_text())["values"] == expected
        receipt["checks"] = dict.fromkeys(
            (
                "inputs_verified",
                "complete_state_verified",
                "source_compatible",
                "counters_verified",
                "no_duplicate_work",
                "processes_stopped",
            ),
            True,
        )
    else:
        raise ValueError(role)
    write(Path(os.environ["NIGHT_RECEIPT"]), receipt)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
