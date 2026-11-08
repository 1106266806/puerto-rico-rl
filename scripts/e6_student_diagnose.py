"""Bounded procedure-level diagnosis from immutable G0 snapshots; no new games."""

# ruff: noqa: E402 -- explicit repository bootstrap.
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline, sha
from experiment_ops.native import register

from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_student_ops as ops


def main():
    from puerto_rico.rl.expert_pool_credit_train import Resources

    register(ops.CONTROL / "diagnosis")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:00") - 120, 300)
    receipt = ops.get("qualification/parity/00.json")
    payload = ops.load(receipt["payload"], receipt["sha256"])
    native = State.loads(payload["native_before"])
    observer = State.loads(payload["observer"])
    differences = [
        k
        for k in native["vm"]["globals"]
        if native["vm"]["globals"][k] != observer["vm"]["globals"][k]
    ]
    if differences != ["strcomputer_immediate_choice"]:
        raise ValueError("diagnosis needs reevaluation; unexpected global differences")
    assert native["vm"]["rng"] == observer["vm"]["rng"]
    assert native["vm"]["cells"] == observer["vm"]["cells"]
    assert native["boundary"] == observer["boundary"]
    resource = Resources("cpu")
    bot = FrozenExpert(ops.EXPERTS, "E6", 0, native["seat"])
    State.compact(bot)
    cases = []
    for label, initial, desired in [
        ("native", native, None),
        ("observer", observer, None),
        ("native_without_intent", native, ""),
        ("observer_with_intent", observer, "6"),
    ]:
        lease.check()
        state = copy.deepcopy(initial)
        if desired is not None:
            state["vm"]["globals"]["strcomputer_immediate_choice"]["data"] = ("str", desired)
        State.restore(bot, state)
        before = bot.policy.engine.globals["strcomputer_immediate_choice"].value
        # All five face-up crops and a quarry are available in the captured case.
        # 0 is the legal optional pass; the same complete option string is used in all four.
        selected = bot.policy.call("intdecide_on_plantation", "0123456", native["seat"] + 1)
        cases.append(
            dict(
                case=label,
                intent_before=before,
                result=int(selected),
                intent_after=bot.policy.engine.globals["strcomputer_immediate_choice"].value,
            )
        )
        resource.check()
    assert [r["result"] for r in cases] == [6, 1, 1, 6]
    result = dict(
        status="REPRODUCED_INTENT_STATE_DEPENDENCE",
        source_payload=receipt["payload"],
        source_sha256=receipt["sha256"],
        native_observer_global_differences=differences,
        same_boundary_rng_cells=True,
        cases=cases,
        new_games=0,
        new_neural_inferences=0,
        new_optimizer_updates=0,
        legacy_procedure_calls=4,
        generated_source_sha256=sha(ops.EXPERTS / "inputs/evolver_model/evolver_generated.py"),
        resources=resource.check(),
        conclusion=(
            "Discarding the chosen-role query loses immediate_choice intent required by "
            "later plantation choice; changing propagation requires scientific review."
        ),
    )
    ops.put("diagnosis/intent_state_reproduction.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
