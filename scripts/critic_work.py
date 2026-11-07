"""Bounded critic work, reusing the verified evaluation and recovery entrypoints."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.rl import critic_spec as spec
from puerto_rico.rl.critic_eval import EvaluationTrace
from puerto_rico.rl.critic_runtime import Lane, Neural, Trainer, registry
from scripts import critic_ops as ops
from scripts import generalist_work as original
from scripts.critic_binding import adapted, bind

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
    u = 64 if os.environ.get("CRITIC_MIDPOINT") == "1" else 128
    row = ops.get(f"train/{arm}/{seed}/policies/{u:04}.json")
    if (row["arm"], row["seed"], row["domain"], row["update"], row["kind"]) != (
        arm,
        int(seed[1:]),
        "train",
        u,
        "A",
    ):
        raise ValueError("fixed critic endpoint identity differs")
    return row


def evaluation_environment(condition: str) -> None:
    """Bind the reward adapter for callers other than this module's CLI."""
    if condition in (*spec.P, "E6", "Strategic"):
        os.environ["GENERALIST_RUN"] = "S/s0"
    elif condition in [f"{arm}_s{s}" for arm in spec.ARMS for s in range(3)]:
        os.environ["GENERALIST_RUN"] = condition.replace("_", "/")
    else:
        raise ValueError("unregistered evaluation condition")


def evaluate(condition: str, mode: str, table: str, index: int) -> None:
    evaluation_environment(condition)
    _work.endpoint = endpoint
    if os.environ.get("CRITIC_MIDPOINT") == "1":
        # A separate receipt namespace; scenario identity remains the final DEV domain.
        fn = adapted(
            original.evaluate,
            {**vars(_work), "EvaluationTrace": EvaluationTrace},
            _EVAL_CHANGES
            + [
                (
                    '+ f"evaluation/{condition}/{mode}/{table}/{index:03}"',
                    '+ f"midpoint/{condition}/{mode}/{table}/{index:03}"',
                ),
            ],
        )
        fn(condition, mode, table, index)
    else:
        _evaluate(condition, mode, table, index)


_EVAL_CHANGES = [
    (
        "diagnostics: dict[str, Any] = {}",
        "diagnostics: dict[str, Any] = {}\n        observer=EvaluationTrace()",
    ),
    ("logits, _ = model(", "logits, predicted_value = model("),
    (
        "lane.transition(int(action))",
        "observer.record(locals())\n            lane.transition(int(action))"
        "\n            observer.start=lane.last_semantic_commit",
    ),
    (
        'game["diagnostics"] = diagnostics',
        'game["diagnostics"] = diagnostics\n        observer.finish(game)'
        "\n        from scripts.critic_strategy import summarize"
        '\n        game["strategy_diagnostic"]=summarize(game)',
    ),
]
_evaluate = adapted(
    original.evaluate,
    {**vars(_work), "EvaluationTrace": EvaluationTrace, "endpoint": endpoint},
    _EVAL_CHANGES,
)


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
            condition.replace("_", "/") if condition.split("_")[0] in spec.ARMS else "S/s0"
        )
        if mode == "midpoint":
            os.environ["CRITIC_MIDPOINT"] = "1"
        evaluate(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
