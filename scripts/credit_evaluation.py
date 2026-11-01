"""Isolated evaluator namespace: retain frozen expert behavior, use the new seed domain."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl import expert_pool_storage_v2 as storage
from scripts import credit_work as work

# Clone function globals, never mutate the frozen module or vendor globals.
_constructor = types.FunctionType(
    storage.Lane.__init__.__code__,
    {**vars(storage), "seed": credit.seed},
    "credit_evaluation_constructor",
    storage.Lane.__init__.__defaults__,
)


class EvaluationLane(credit.Lane):
    def __init__(self, assets, specification, focal_id=None):
        self.decision_sequence = 0
        self.last_semantic_commit = False
        _constructor(self, assets, specification, focal_id)


evaluate_game = types.FunctionType(
    work.evaluate_game.__code__,
    {**vars(work), "Lane": EvaluationLane},
    "credit_evaluate_game",
    work.evaluate_game.__defaults__,
)
evaluate = types.FunctionType(
    work.evaluate.__code__,
    {**vars(work), "evaluate_game": evaluate_game},
    "credit_evaluate",
    work.evaluate.__defaults__,
)

assert _constructor.__globals__["seed"] is credit.seed
assert storage.Lane.__init__.__globals__["seed"] is not credit.seed
