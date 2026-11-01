"""Isolated wrappers for unchanged real Job/worker/micro fault mechanisms."""

# ruff: noqa: E402
import argparse
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from scripts import credit_faults as old
from scripts.followup_ops import CONTROL, manifest, put


def cloned(name: Any) -> Any:
    f = getattr(old, name)
    return types.FunctionType(
        f.__code__,
        {**vars(old), "CONTROL": CONTROL, "manifest": manifest, "put": put, "__file__": __file__},
        name,
        f.__defaults__,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("case", choices=["native", "worker-exit", "worker-ipc", "evaluation", "owner"])
    p.add_argument("root", nargs="?")
    a = p.parse_args()
    if a.case == "owner":
        old.run(
            [sys.executable, "-c", "import time;time.sleep(40)"],
            Path(a.root),
            manifest()["window"]["compute_end"],
            50,
        )
    elif a.case.startswith("worker-"):
        cloned("worker_fault")(a.case.split("-")[1])
    else:
        cloned("native" if a.case == "native" else "evaluation")()
