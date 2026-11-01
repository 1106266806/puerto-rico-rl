"""New 9500000 evaluation streams, isolated from historical path equivalence."""

# ruff: noqa: E402
import argparse
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import read, sha

from puerto_rico.rl import expert_pool_credit as credit
from scripts import credit_work as parent
from scripts import followup_work as work
from scripts.credit_evaluation import EvaluationLane
from scripts.followup_ops import CONTROL, check_freeze, manifest
from scripts.followup_ops import get as asset_get
from scripts.followup_ops import put as asset_put

_make = types.FunctionType(
    credit.Lane._make_bots.__code__,
    {**vars(credit), "seed": work.seed},
    "fresh_opponents",
    credit.Lane._make_bots.__defaults__,
)


class FreshLane(EvaluationLane):  # type: ignore[misc]  # Frozen base is Any under follow-imports=skip.
    _make_bots = _make


def run(group: str, update: int, mode: str, qualification: bool) -> None:
    def get(relative: str) -> Any:
        return asset_get(
            relative.replace("eval/F3/", "eval/qualification_F3/", 1) if qualification else relative
        )

    def put(relative: str, value: Any) -> Any:
        return asset_put(
            relative.replace("eval/F3/", "eval/qualification_F3/", 1).replace(
                "attempts/F3/", "attempts/qualification_F3/", 1
            )
            if qualification
            else relative,
            value,
        )

    game = types.FunctionType(
        work.game.__code__, {**vars(work), "Lane": FreshLane}, "fresh_game", work.game.__defaults__
    )
    evaluate = types.FunctionType(
        work.evaluate.__code__,
        {**vars(work), "get": get, "put": put, "game": game},
        "fresh_evaluate",
        work.evaluate.__defaults__,
    )
    evaluate(group, update, mode, "F3", qualification)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["eval", "qual_eval"])
    p.add_argument("group", choices=["C0M", "C1M"])
    p.add_argument("--update", type=int, choices=[64, 128], default=64)
    p.add_argument("--policy", choices=["argmax", "sample"], default="sample")
    p.add_argument("--stage", default="F3")
    p.add_argument("--checkpoint")
    p.add_argument("--sha256")
    p.add_argument("--output")
    a = p.parse_args()
    if a.mode == "eval":
        check_freeze()
        adm = read(CONTROL / "production_admission.json")
        if adm["status"] != "PASS" or adm["execution_sha256"] != sha(CONTROL / "execution.json"):
            raise ValueError("fresh eval not admitted")
        row = (
            manifest()["sources"][a.group]
            if a.update == 64
            else asset_get(f"runs/{a.group}/receipts/{a.update:04}.json")
        )
        root = parent.manifest()["primary"] if a.update == 64 else manifest()["primary"]
        if (
            not all((a.checkpoint, a.sha256, a.output))
            or Path(a.checkpoint).resolve() != Path(root, row["checkpoint"]).resolve()
            or a.sha256 != row["checkpoint_sha256"]
            or Path(a.output).resolve() != Path(manifest()["primary"]).resolve()
        ):
            raise ValueError("fresh explicit identity mismatch")
    run(a.group, a.update, a.policy, a.mode == "qual_eval")
