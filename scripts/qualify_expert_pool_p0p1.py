"""Actual-entry qualification and independent backup restoration, without training."""

from __future__ import annotations

import os
import shutil
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from experiment_ops.core import publish, sha  # noqa: E402
from experiment_ops.native import run  # noqa: E402

from scripts.expert_pool_p0p1 import CONTROL, context  # noqa: E402


def main() -> None:
    m = context()
    session = CONTROL / "qualification" / uuid.uuid4().hex
    session.mkdir(parents=True)
    restored = session / "restored_assets"
    shutil.copytree(Path(m["backup"]) / "inputs", restored / "inputs")
    (restored / "control").mkdir()
    shutil.copyfile(
        Path(m["backup"]) / "control/expert_manifest.json",
        restored / "control/expert_manifest.json",
    )
    os.environ["EXPERT_POOL_ASSET_ROOT"] = str(restored)
    os.environ["PYTHONPATH"] = "src;."
    cases = [
        "tests/rules",
        "tests/unit/test_replay.py",
        "tests/integration/test_rl_interface.py",
        "tests/integration/test_expert_pool_contract.py",
        "tests/integration/test_expert_pool_transactions.py",
        "tests/integration/test_expert_pool_numerics.py",
        "tests/integration/test_expert_pool_resources.py",
    ]
    test = run(
        [sys.executable, "-m", "pytest", *cases, "-q"],
        ROOT,
        session / "tests",
        m["window"]["compute_end"],
        600,
    )
    if test["exit_code"] != 0:
        raise RuntimeError(f"qualification tests failed: {test['directory']}")
    entry = run(
        [sys.executable, "scripts/expert_pool_p0p1.py", "rehearse"],
        ROOT,
        session / "entry",
        m["window"]["compute_end"],
        600,
    )
    if entry["exit_code"] != 0:
        raise RuntimeError(f"real entry failed: {entry['directory']}")
    evidence = {}
    for item in (test, entry):
        for name in ("stdout.log", "stderr.log", "closed.json"):
            p = Path(item["directory"]) / name
            evidence[str(p)] = sha(p)
    result = {
        "exit_code": 0,
        "at": time.time(),
        "evidence": evidence,
        "backup_restored_to": str(restored),
        "tests": test,
        "entry": entry,
        "scope": "P0P1 domain qualification; night component fault tests recorded separately",
    }
    publish(session / "qualification.json", result)
    # The stable pointer is first published once after final-source qualification.
    publish(CONTROL / "qualification_v3.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
