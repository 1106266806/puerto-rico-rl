"""Real-process rejection tests for the additive measured entry."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = "0F83FA16161B87B9A22482056979749E6BE23A240384EC999B08983280E8368B"
BINDING = "06D84FE80171EE3825182C2D29C6261C0A1ECA3C3C268029EC7AFB0A35C04981"


@pytest.mark.parametrize("fault", ["literal", "root", "file", "core", "binding", "mode"])
def test_real_bootstrap_rejects_before_scientific_dispatch(tmp_path: Path, fault: str) -> None:
    boot = ROOT / "f55_short_window/bootstrap.py"

    def digest(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest().upper()

    value = dict(
        protocol="F55S_MEASURED_CONTINUATION01",
        root=str(ROOT),
        files={"f55_short_window/bootstrap.py": digest(boot)},
        core_sha256=CORE,
        binding_sha256=BINDING,
    )
    mode = "calibrate"
    if fault == "root":
        value["root"] = str(tmp_path)
    if fault == "file":
        value["files"]["f55_short_window/bootstrap.py"] = "0" * 64
    if fault == "core":
        value["core_sha256"] = "0" * 64
    if fault == "binding":
        value["binding_sha256"] = "0" * 64
    if fault == "mode":
        mode = "formal"
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    literal = "0" * 64 if fault == "literal" else digest(path)
    environment = {
        k: v
        for k, v in os.environ.items()
        if k
        not in (
            "VALIDATION_SOURCE_BINDING_MANIFEST",
            "VALIDATION_SOURCE_BINDING_SHA256",
            "F55_SOURCE_ROUTING_REQUIRED",
            "F55_CONTEXT",
            "F55_DEV_SOURCE_BINDING",
        )
    }
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(boot), str(path), literal, mode],
        env=environment,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode != 0
    assert b"ValueError" in result.stderr
    assert not (
        ROOT / "runs/ppo_baseline/stage_f55s_lease_recovery/cal_task_manifest.json"
    ).exists()
    assert not (ROOT / "runs/ppo_baseline/stage_f55s_lease_recovery/formal_result.json").exists()
