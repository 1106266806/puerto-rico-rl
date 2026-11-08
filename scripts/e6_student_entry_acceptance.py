"""Current-source component and real native-entry witness admission."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from experiment_ops.core import checked, sha

from scripts import e6_student_rev02_monitor as monitor
from scripts import e6_student_rev02_ops as ops


def qualify(parity):
    temporary = (ops.CONTROL.parent / ("e6_acceptance_" + uuid.uuid4().hex)).resolve()
    if not temporary.is_relative_to(ops.ROOT.resolve()) or temporary.exists():
        raise ValueError("unsafe component fixture path")
    names = sorted(
        p.relative_to(ops.ROOT).as_posix()
        for p in (ops.ROOT / "tests/training").glob("test_e6_student_*.py")
    )
    names += [
        "tests/training/test_training_runtime_safety.py",
        "tests/training/test_p2_native_population.py",
        "tests/training/test_p2_transaction_identity.py",
    ]
    command = [
        str(ops.PYTHON),
        "-m",
        "pytest",
        *names,
        "-q",
        "--tb=short",
        "--basetemp",
        str(temporary),
    ]
    start = time.time()
    entry = monitor.run(command, ops.CONTROL / "component_outer00", ops.cutoff("07:30"), 720)
    directory = Path(entry["directory"])
    record = dict(
        command=command,
        exit_code=entry["exit_code"],
        stdout=(directory / "stdout.log").read_text(encoding="utf8"),
        stderr=(directory / "stderr.log").read_text(encoding="utf8"),
        seconds=time.time() - start,
        files=[dict(path=name, sha256=sha(ops.ROOT / name)) for name in names],
    )
    ops.put("qualification/component_tests.json", record)
    if entry["exit_code"]:
        raise ValueError("current-source component/negative/process fixture tests failed")
    witnesses = []
    for row in parity["receipts"]:
        attempt = int(row["receipt"].split("attempt", 1)[1].split("/", 1)[0])
        root = ops.CONTROL / f"parity_outer_attempt{attempt:02}_{row['index']:02}"
        witness = json.loads((root / "monitor_result.json").read_text(encoding="utf8"))
        if witness["status"] != "PASS" or witness["errors"] or witness["result"]["exit_code"] != 0:
            raise ValueError("actual native-entry witness failed")
        closed = ops.ROOT / witness["result"]["directory"] / "closed.json"
        checked(closed, witness["result"]["closed_sha256"])
        witnesses.append(
            dict(
                index=row["index"],
                resource_chain=monitor.audit(root),
                closed_sha256=witness["result"]["closed_sha256"],
            )
        )
    ops.put(
        "qualification/entry_safety.json",
        dict(
            status="PASS",
            components=record,
            witnesses=witnesses,
            note="Per-unit Job closure only; independent whole-task exit is checked at delivery.",
        ),
    )
