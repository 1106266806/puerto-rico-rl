"""Original-codec oracle and zero-event storage regression from a saved failure."""

# ruff: noqa: E402 -- standalone bounded diagnostic.
from __future__ import annotations

import importlib
import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline
from experiment_ops.native import register

from puerto_rico.core.replay import state_hash
from puerto_rico.rl import expert_pool_p2_state as original
from puerto_rico.rl.expert_pool_credit_train import Resources
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_student_rev02_ops as ops
from scripts import e6_student_state as delta
from scripts.e6_student_digest import typed_digest
from scripts.e6_student_query_v2 import SemanticQuery


def main():
    register(ops.CONTROL / "delta_profile")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:00") - 120, 120)
    resource = Resources("cpu")
    row = ops.get("qualification/parity/attempt04/02.json")
    value = ops.load("qualification/parity/attempt04/02_failure.pkl.gz", row["sha256"])
    old = value["query"]
    pre = old["pending"]["pre"]
    bot = FrozenExpert(ops.EXPERT_BACKUP, "E6", 0, pre["seat"])
    State.compact(bot)
    original.restore(bot, pre)
    lease.check()
    timings = {}
    start = time.perf_counter()
    image = delta.capture(bot)
    timings["capture"] = time.perf_counter() - start
    expected = typed_digest(original.capture(bot))
    if typed_digest(delta.expand(image)) != expected:
        raise ValueError("delta expansion differs from ORIGINAL complete codec")
    start = time.perf_counter()
    delta.restore(bot, image)
    timings["restore"] = time.perf_counter() - start
    if typed_digest(original.capture(bot)) != expected:
        raise ValueError("delta restore differs from ORIGINAL complete codec")
    query = SemanticQuery(ops.EXPERT_BACKUP, pre["seat"], 0)
    delta.restore(query.observer, image)
    query.sequence = old["sequence"]
    query.generation = old["generation"]
    query.intent_owner = old["intent_owner"]
    env = pickle.loads(old["pending"]["before_env"])
    events = len(env.state.events)
    suggestion = query.peek(env, lease.check)
    if suggestion["action"] != old["pending"]["suggestion"]["action"]:
        raise ValueError("original failing storage label changed")
    for item in suggestion["micro"]:
        env.step(item["action"])
    result = query.resolve(env, suggestion["uid"])
    reference = State.loads(value["native"]["focal"])
    if typed_digest(delta.expand(delta.capture(query.observer))) != typed_digest(reference):
        raise ValueError("storage regression does not preserve complete native VM")
    if len(env.state.events) != events or state_hash(env.state) != state_hash(
        pickle.loads(value["transactional"]["env"]).state
    ):
        raise ValueError("storage regression did not reproduce exact no-event engine commit")
    runtime = importlib.import_module(type(bot.policy.engine).__module__)
    evidence = dict(
        status="PASS",
        codec=delta.CODEC,
        full_original_codec_oracle=True,
        cold_expert_assets=str(ops.EXPERT_BACKUP),
        runtime_file=runtime.__file__,
        timings=timings,
        zero_event_storage=True,
        receipt=result,
        source_failure_sha256=row["sha256"],
        resources=resource.check(),
        new_games=0,
        diagnostic_decision_queries=1,
        optimizer_updates=0,
        ppo_updates=0,
    )
    ops.put("diagnosis/complete_delta_codec_00.json", evidence)
    print(json.dumps(evidence), flush=True)


if __name__ == "__main__":
    main()
