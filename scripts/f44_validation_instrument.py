"""One validation command includes inherited six-route and F44 representative instruments."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

from scripts.f44_context import WORKSPACE
from scripts.f44_protocol import env


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--stage", choices=("G1", "G5", "TARGETED"), required=True)
    stage = p.parse_args().stage
    finish = float(os.environ["F44_PHASE_FINISH"])
    for command in (
        [sys.executable, "scripts/validate_stage_f41.py", "--stage", stage],
        [sys.executable, "-m", "scripts.f44_evaluation", stage],
    ):
        subprocess.run(
            command,
            cwd=WORKSPACE,
            env=env(),
            check=True,
            timeout=min(3600, max(1, finish - time.time())),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
