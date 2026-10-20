"""Exercise storage fault injection with the real acceptance evidence hook."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest


@pytest.mark.parametrize("reverse", [False, True])
def test_fault_injection_preserves_evidence(tmp_path: Path, reverse: bool) -> None:
    root = Path(__file__).resolve().parents[2]
    source = "tests/integration/test_session_paths.py::"
    cases = [
        source + f"test_fault_never_publishes_partial[{operation}]"
        for operation in ("write", "fsync", "readback", "publish")
    ] + [
        source + "test_cleanup_keeps_first_failure[False]",
        source + "test_cleanup_keeps_first_failure[True]",
        source + "test_competing_different_content_publication",
    ]
    if reverse:
        cases.reverse()
    evidence = tmp_path / "events.jsonl"
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(
        F41_PYTEST_EVIDENCE=str(evidence),
        PYTHONPATH=os.pathsep.join((str(root / "src"), str(root))),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            *cases,
            "--import-mode=importlib",
            "-p",
            "tests.training.f41_restart_evidence",
            "--basetemp",
            str(tmp_path / "child"),
            "-o",
            "cache_dir=" + str(tmp_path / "cache"),
            "-q",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    output = result.stdout + result.stderr
    (tmp_path / "child.log").write_text(output, encoding="utf-8")
    assert result.returncode == 0, output
    assert "INTERNALERROR" not in output, output
    rows = [json.loads(line) for line in evidence.read_text(encoding="utf-8").splitlines()]
    by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_case[row["nodeid"]].append(row)
    assert set(by_case) == set(cases)
    assert len(rows) == 3 * len(cases)
    for case in cases:
        assert [row["when"] for row in by_case[case]] == ["setup", "call", "teardown"]
        assert all(row["outcome"] == "passed" for row in by_case[case]), by_case[case]
