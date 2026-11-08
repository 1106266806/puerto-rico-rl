"""Bounded codec/fingerprint profile from an existing failure; no decisions/games."""

# ruff: noqa: E402 -- standalone worker bootstrap.
from __future__ import annotations

import cProfile
import io
import pstats
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from puerto_rico.rl import expert_pool_p2_state as typed
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_digest import typed_digest
from scripts.p2_transactions import fingerprint


def main():
    from experiment_ops.core import Deadline
    from experiment_ops.native import register

    from puerto_rico.rl.expert_pool_credit_train import Resources

    register(ops.CONTROL / "profile")
    lease = Deadline(ops.cutoff("07:00") - 120, 120)
    resources = Resources("cpu")
    ops.freeze_check()
    receipt = ops.get("qualification/parity/attempt02/00.json")
    payload = ops.load("qualification/parity/attempt02/00_failure.pkl.gz", receipt["sha256"])
    value = payload["query"]["teacher"]
    bot = FrozenExpert(ops.EXPERTS, "E6", 0, value["seat"])
    State.compact(bot)
    results = {}
    for name, function in [
        ("restore", lambda: typed.restore(bot, value)),
        ("capture", lambda: typed.capture(bot)),
        ("fingerprint", lambda: fingerprint(value)),
        ("complete_typed_digest", lambda: typed_digest(value)),
    ]:
        lease.check()
        resources.check()
        profile = cProfile.Profile()
        start = time.perf_counter()
        profile.runcall(function)
        stream = io.StringIO()
        pstats.Stats(profile, stream=stream).sort_stats("cumtime").print_stats(10)
        results[name] = dict(seconds=time.perf_counter() - start, profile=stream.getvalue())
    if typed_digest(value) != typed_digest(typed.capture(bot)):
        raise ValueError("complete typed digest changed after original codec roundtrip")
    ops.put(
        "diagnosis/codec_profile_01.json",
        dict(
            status="PROFILE_ONLY",
            components=results,
            resources=resources.check(),
            decision_queries=0,
            new_games=0,
            optimizer_updates=0,
            ppo_updates=0,
            source_snapshot_sha256=receipt["sha256"],
        ),
    )
    for name, row in results.items():
        print(name, row["seconds"], row["profile"], flush=True)


if __name__ == "__main__":
    main()
