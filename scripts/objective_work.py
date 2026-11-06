"""Bounded objective work, reusing the verified evaluation and recovery entrypoints."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.rl import objective_spec as spec
from puerto_rico.rl.objective_runtime import Lane, Neural, Trainer, registry
from scripts import generalist_work as original
from scripts import objective_ops as ops
from scripts.objective_binding import adapted, bind

_work = bind(
    original, ops=ops, spec=spec, Lane=Lane, Neural=Neural, Trainer=Trainer, registry=registry
)
setup = _work.setup
weight = _work.weight
train = adapted(
    original.train, vars(_work), [('saved["updates"] >= 96', 'saved["updates"] >= 128')]
)
qualification = _work.qualification
cold = _work.cold


def endpoint(name: str) -> Any:
    if name in spec.P:
        return registry()["parents"][name]
    if name in ("E6", "Strategic"):
        return name
    arm, seed = name.split("_")
    u = 64 if os.environ.get("OBJECTIVE_MIDPOINT") == "1" else 128
    row = ops.get(f"train/{arm}/{seed}/policies/{u:04}.json")
    if (row["arm"], row["seed"], row["domain"], row["update"], row["kind"]) != (
        arm,
        int(seed[1:]),
        "train",
        u,
        "A",
    ):
        raise ValueError("fixed objective endpoint identity differs")
    return row


def evaluate(condition: str, mode: str, table: str, index: int) -> None:
    _work.endpoint = endpoint
    if os.environ.get("OBJECTIVE_MIDPOINT") == "1":
        # A separate receipt namespace; scenario identity remains the final DEV domain.
        fn = adapted(
            original.evaluate,
            vars(_work),
            [
                (
                    '+ f"evaluation/{condition}/{mode}/{table}/{index:03}"',
                    '+ f"midpoint/{condition}/{mode}/{table}/{index:03}"',
                ),
            ],
        )
        fn(condition, mode, table, index)
    else:
        _work.evaluate(condition, mode, table, index)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "train":
        train(sys.argv[2], int(sys.argv[3]))
    elif mode == "qualify":
        qualification(sys.argv[2])
    elif mode == "cold":
        cold(sys.argv[2], int(sys.argv[3]))
    elif mode in ("evaluate", "midpoint"):
        condition = sys.argv[2]
        os.environ["GENERALIST_RUN"] = (
            condition.replace("_", "/") if condition.split("_")[0] in spec.ARMS else "A/s0"
        )
        if mode == "midpoint":
            os.environ["OBJECTIVE_MIDPOINT"] = "1"
        evaluate(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
