"""First true G0 gate: compare native E6 to a disposable query on its live path."""

# ruff: noqa: E402 -- explicit repository bootstrap before project imports.

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import FunctionType

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline
from experiment_ops.native import controller_lock, register

from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl import expert_pool_storage_v2 as storage
from scripts import e6_student_ops as ops
from scripts.e6_student_query import SemanticQuery, seed

_constructor = FunctionType(
    storage.Lane.__init__.__code__,
    {**vars(storage), "seed": seed},
    "e6_lane_constructor",
    storage.Lane.__init__.__defaults__,
)
_bots = FunctionType(
    credit.Lane._make_bots.__code__,
    {**vars(credit), "seed": seed},
    "e6_lane_bots",
    credit.Lane._make_bots.__defaults__,
)


class ParityLane(credit.Lane):
    _make_bots = _bots

    def __init__(self, specification):
        self.query = SemanticQuery(
            ops.EXPERTS,
            specification["seat"],
            seed(
                "evaluation-focal",
                specification["stream"],
                specification["table"],
                specification["episode"],
                specification["seat"],
            ),
        )
        self.decision_sequence = 0
        self.last_semantic_commit = False
        _constructor(self, ops.EXPERTS, specification, "E6")

    def notify(self):
        storage.Lane.notify(self)
        self.query.notify(self.env.state)


def run(index):
    from puerto_rico.rl.expert_pool_credit_train import Resources

    register(ops.CONTROL / "parity")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    tables = [
        ("T_E", ["E1973", "E1996", "E1910"]),
        ("T_M", ["s0M", "s1M", "s2M"]),
        ("T_X", ["E1973", "s0M", "Strategic"]),
        ("T_S", ["Strategic"] * 3),
    ]
    if type(index) is not int or index not in range(16):
        raise ValueError("unregistered parity case")
    table, opponents = tables[index // 4]
    spec = dict(
        episode=index,
        table=table,
        seat=index % 4,
        opponents=opponents,
        seed=seed("Q", "parity", "game", index // 4),
        stream=ops.TASK + "/Q/parity",
    )
    with controller_lock(ops.CONTROL / "parity"):
        if (ops.PRIMARY / f"qualification/parity/{index:02}.json").exists():
            raise ValueError("parity case already committed")
        resource = Resources("cpu")
        lane = ParityLane(spec)
        evidence = []
        start = time.time()
        while not lane.env.done:
            lease.check()
            resource.check()
            lane.notify()
            pre_env_hash = state_hash(lane.env.state)
            pre_focal = storage.State.dumps(lane.focal)
            query = lane.query.suggest(lane.env, lease.check)
            if storage.State.dumps(lane.focal) != pre_focal:
                raise ValueError("query changed live native teacher")
            actual = []
            kind = lane.env.state.pending_decision.kind.value
            while True:
                lease.check()
                a = lane.focal.act_env(lane.env)
                actual.append(a)
                lane.step(a)
                if lane.last_semantic_commit:
                    break
            action = action_to_dict(lane.env._last_action)
            same = actual == [r["action"] for r in query["micro"]] and action == query["action"]
            evidence.append(
                dict(
                    round=lane.env.state.round_index,
                    kind=kind,
                    query=query["action"],
                    actual=action,
                    same=same,
                )
            )
            if not same:
                name = f"qualification/parity/{index:02}_first_divergence.pkl.gz"
                digest = ops.save(
                    name,
                    dict(
                        spec=spec,
                        evidence=evidence,
                        environment_before_hash=pre_env_hash,
                        native_before=pre_focal,
                        native_after=storage.State.dumps(lane.focal),
                        observer=storage.State.dumps(lane.query.observer),
                        query_after=query["query_state"],
                        query=query,
                        actual_micro=actual,
                        actual_action=action,
                    ),
                )
                result = dict(
                    status="TEACHER_STATE_SEMANTICS_UNRESOLVED",
                    index=index,
                    completed_games=0,
                    semantic_decisions=len(evidence),
                    payload=name,
                    sha256=digest,
                    first_difference=evidence[-1],
                    seconds=time.time() - start,
                    resources=resource.check(),
                    formal_games=0,
                    formal_updates=0,
                    ppo_updates=0,
                )
                ops.put(f"qualification/parity/{index:02}.json", result)
                ops.put(
                    "control/status.json",
                    dict(
                        stage=result["status"],
                        evidence=result,
                        next_action="Sol diagnosis; no G1 or imitation dispatch",
                    ),
                )
                print(json.dumps(result, ensure_ascii=False), flush=True)
                return 2
            lane.advance()
        result = dict(
            status="PASS",
            index=index,
            completed_games=1,
            semantic_decisions=len(evidence),
            game=lane.result(),
            seconds=time.time() - start,
            resources=resource.check(),
        )
        digest = ops.save(f"qualification/parity/{index:02}.pkl.gz", result)
        ops.put(f"qualification/parity/{index:02}.json", dict(status="PASS", sha256=digest))
        print("PASS", index, len(evidence), flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(run(int(sys.argv[1])))
