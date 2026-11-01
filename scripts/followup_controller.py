"""Independent production owner adds new-domain evaluator routing only."""

# ruff: noqa: E402
import argparse
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import read

from scripts import followup_supervisor as original
from scripts.followup_ops import manifest


def dispatch(label: Any, args: Any, maximum: Any, minimum: Any = 10.2) -> Any:
    if (
        args[0] == "scripts/followup_work.py"
        and "--stage" in args
        and args[args.index("--stage") + 1] == "F3"
    ):
        m = manifest()
        group = args[2]
        update = int(args[args.index("--update") + 1])
        old = read(Path(m["parent"]) / "manifest.json")
        row = (
            m["sources"][group]
            if update == 64
            else read(Path(m["primary"]) / f"runs/{group}/receipts/{update:04}.json")
        )
        root = old["primary"] if update == 64 else m["primary"]
        args = [
            "scripts/followup_fresh_eval.py",
            *args[1:],
            "--checkpoint",
            str(Path(root) / row["checkpoint"]),
            "--sha256",
            row["checkpoint_sha256"],
            "--output",
            m["primary"],
        ]
    return original.dispatch(label, args, maximum, minimum)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["outer", "controller"])
    a = p.parse_args()
    f = getattr(original, a.mode)
    cloned = types.FunctionType(
        f.__code__,
        {**vars(original), "dispatch": dispatch, "__file__": __file__},
        f.__name__,
        f.__defaults__,
    )
    cloned()
