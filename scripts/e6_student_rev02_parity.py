"""Independent native and transactional E6 lanes; exactly two real games per case."""

# ruff: noqa: E402 -- standalone worker entrypoint.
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
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_digest import typed_digest
from scripts.e6_student_query_v2 import SemanticQuery, seed

_constructor = FunctionType(
    storage.Lane.__init__.__code__, {**vars(storage), "seed": seed}, "e6_rev02_init"
)
_bots = FunctionType(
    credit.Lane._make_bots.__code__, {**vars(credit), "seed": seed}, "e6_rev02_bots"
)


class Lane(credit.Lane):
    _make_bots = _bots

    def __init__(self, specification, transactional=False):
        self.query = (
            SemanticQuery(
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
            if transactional
            else None
        )
        self.decision_sequence, self.last_semantic_commit = 0, False
        _constructor(self, ops.EXPERTS, specification, None if transactional else "E6")

    def notify(self):
        storage.Lane.notify(self)
        if self.query is not None:
            self.query.notify(self.env.state)


def specification(index):
    tables = [
        ("T_E", ["E1973", "E1996", "E1910"]),
        ("T_M", ["s0M", "s1M", "s2M"]),
        ("T_X", ["E1973", "s0M", "Strategic"]),
        ("T_S", ["Strategic"] * 3),
    ]
    if type(index) is not int or index not in range(16):
        raise ValueError("unregistered parity case")
    table, opponents = tables[index // 4]
    return dict(
        episode=index,
        table=table,
        seat=index % 4,
        opponents=opponents,
        seed=seed("Q", "parity", "game", index // 4),
        stream=ops.TASK + "/Q/parity",
    )


def run(index, attempt=0):
    from puerto_rico.rl import expert_pool_p2_state as typed
    from puerto_rico.rl.expert_pool_credit_train import Resources
    from scripts import e6_student_state as delta

    register(ops.CONTROL / "parity")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 600)
    if type(attempt) is not int or attempt not in range(10):
        raise ValueError("parity retry limit")
    name = f"qualification/parity/attempt{attempt:02}/{index:02}"
    with controller_lock(ops.CONTROL / "parity"):
        if (ops.PRIMARY / (name + ".json")).exists():
            raise ValueError("parity case already resolved; preserve receipt")
        resource = Resources("cpu")
        spec = specification(index)
        start = time.time()
        native, query = Lane(spec), Lane(spec, True)
        evidence = []
        try:
            while not native.env.done:
                lease.check()
                resource.check()
                if query.env.done or state_hash(native.env.state) != state_hash(query.env.state):
                    raise ValueError("independent lanes diverged before decision")
                native.notify()
                query.notify()
                before_native = typed.capture(native.focal)
                if typed_digest(before_native) != typed_digest(
                    delta.expand(delta.capture(query.query.observer))
                ):
                    raise ValueError("native and query VM differ before decision")
                kind = native.env.state.pending_decision.kind.value
                suggestion = query.query.peek(query.env, lease.check)
                actual = []
                while True:
                    action = native.focal.act_env(native.env)
                    actual.append(action)
                    native.step(action)
                    if native.last_semantic_commit:
                        break
                for micro in suggestion["micro"]:
                    query.step(micro["action"])
                if actual != [m["action"] for m in suggestion["micro"]]:
                    raise ValueError("native and query micro plans differ")
                if action_to_dict(native.env._last_action) != suggestion["action"]:
                    raise ValueError("native and query semantic plans differ")
                receipt = query.query.resolve(query.env, suggestion["uid"])
                if typed_digest(typed.capture(native.focal)) != typed_digest(
                    delta.expand(delta.capture(query.query.observer))
                ):
                    raise ValueError("native and committed query VM differ")
                if typed_digest(delta.capture(query.query.observer)) != receipt["teacher_sha"]:
                    raise ValueError("committed query image digest differs")
                evidence.append(dict(kind=kind, action=suggestion["action"], accepted=True))
                native.advance()
                query.advance()
            first, second = native.result(), query.result()
            if first["state_hash"] != second["state_hash"]:
                raise ValueError("independent terminal hashes differ")
            digest = ops.save(
                name + ".pkl.gz",
                dict(
                    native=first,
                    transactional=second,
                    evidence=evidence,
                    native_teacher=storage.State.dumps(native.focal),
                    query=query.query.snapshot(),
                ),
            )
            result = dict(
                status="PASS",
                index=index,
                completed_games=2,
                semantic_decisions=len(evidence),
                sha256=digest,
                seconds=time.time() - start,
                resources=resource.check(),
                formal_games=0,
                formal_updates=0,
                ppo_updates=0,
            )
            ops.put(name + ".json", result)
            print(json.dumps(result), flush=True)
            return 0
        except BaseException as error:
            digest = ops.save(
                name + "_failure.pkl.gz",
                dict(
                    spec=spec,
                    error=repr(error),
                    evidence=evidence,
                    native=native.snapshot(),
                    transactional=query.snapshot(),
                    query=query.query.snapshot(),
                ),
            )
            result = dict(
                status="QUALIFICATION_NEEDS_REPAIR",
                index=index,
                error=repr(error),
                completed_games=0,
                semantic_decisions=len(evidence),
                sha256=digest,
                seconds=time.time() - start,
                formal_games=0,
                formal_updates=0,
                ppo_updates=0,
            )
            ops.put(name + ".json", result)
            ops.put(
                "control/status.json",
                dict(
                    stage="G0_NEEDS_REPAIR",
                    dispatch_allowed=False,
                    evidence=result,
                    next_action="Sol bounded diagnosis; preserve failure, no G1 or learning",
                ),
            )
            print(json.dumps(result), flush=True)
            raise


if __name__ == "__main__":
    raise SystemExit(run(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) == 3 else 0))
