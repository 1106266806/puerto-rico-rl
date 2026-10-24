"""Real child-process lease regression; fixture artifacts cannot enter science."""

import json
import os
import sys
import time
import uuid

import pytest
from scripts.f55_context import ENGINEERING
from scripts.f55_native import run_command


@pytest.mark.parametrize(
    "case",
    [
        "original",
        "clock",
        "U",
        "R",
        "expired",
        "wrong_window",
        "wrong_source",
        "record_mismatch",
        "late_commit",
        "worker_unknown",
        "native_deadline",
        "native_unknown",
    ],
)
def test_real_subprocess_lease_clock_recovery(case):
    label = "lease_cli_" + case + "_" + uuid.uuid4().hex
    try:
        run_command(
            [sys.executable, "-B", "-m", "tests.training.f55_lease_fixture", "--case", case],
            label,
            time.time() + 240,
            dict(os.environ),
        )
    except RuntimeError as error:
        if case not in {
            "native_deadline",
            "native_unknown",
        } or "ordinary command failure" not in str(error):
            raise
    directory = ENGINEERING / "commands" / label
    receipt = json.loads((directory / "exit.json").read_bytes())
    assert receipt["exit_kind"] == "NATIVE_NORMAL_EXIT"
    assert receipt["returncode"] == (124 if case in {"native_deadline", "native_unknown"} else 0)
    output = (directory / "output.log").read_text(encoding="utf-8")
    if case not in {"native_deadline", "native_unknown"}:
        result = json.loads(output.splitlines()[-1])
        assert result["engineering_fixture_only"] is True
        assert result["status"] == ("REPRODUCED" if case == "original" else "PASS")
    assignment = json.loads((directory / "job_assignment.json").read_bytes())
    assert assignment["assigned_suspended_before_resume"] is True
    assert assignment["held_handle_IsProcessInJob"] is True
