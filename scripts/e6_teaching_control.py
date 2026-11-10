"""Native Windows owner, phase gates and independent finite teaching closeout."""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

import psutil
from experiment_ops.core import Deadline, checked, publish, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_teaching_ops as ops
from scripts import generalist_monitor as old_monitor
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal
from scripts.p2_diag_monitor import Journal as NativeJournal

SCIENCE = ops.CUTS["07:30"]
RECOVERY = 120
WORKER_LOCK = ops.CONTROL / "worker"
MAXIMA = {
    "safety": 60,
    "q-collect": 420,
    "q-cold": 420,
    "q-learn": 900,
    "q-dev": 420,
    "collect": 720,
    "select": 900,
    "train": 900,
    "dev": 900,
    "score": 420,
}
QUAL = "qualification/result.json"


class Journal(old_monitor.Journal):
    next_size_check = 0.0

    def append(self, rss, free):
        ops.guard()
        now = time.monotonic()
        if now >= self.next_size_check:
            ops.check_capacity(refresh=True)
            self.next_size_check = now + 30
        NativeJournal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


monitor = bind(old_monitor, ops=ops, Journal=Journal)
# Use the same independent dual asset inventory and witness archive as the admitted G1.
seal = adapted(
    prior_seal,
    {**prior_seal.__globals__, "ops": ops, "WORKER_LOCK": WORKER_LOCK},
    [
        ("for path in p_paths:", "for path in p_paths:\n            ops.guard()"),
        (
            'if path.is_file() and path.name != "controller.lock":',
            'if path.is_file() and path.name != "controller.lock":'
            "\n                    ops.guard()",
        ),
    ],
)


def status(stage, dispatch_allowed=True, **fields):
    value = dict(stage=stage, at=time.time(), dispatch_allowed=dispatch_allowed, **fields)
    ops.put("control/status.json", value)
    print(json.dumps(value), flush=True)


def validity(stage, indices):
    ranges = {
        "safety": (),
        "q-collect": (range(4),),
        "q-cold": (range(4),),
        "q-learn": (),
        "q-dev": (),
        "collect": (range(3), range(0, 128, 4)),
        "select": (range(3),),
        "train": (range(3), range(0, 500, 50)),
        "dev": (range(180),),
        "score": (),
    }
    if (
        stage not in ranges
        or len(indices) != len(ranges[stage])
        or any(
            type(i) is not int or i not in bound
            for i, bound in zip(indices, ranges[stage], strict=True)
        )
    ):
        raise ValueError("Unregistered teaching work unit")


def gates(stage, indices):
    if stage != "safety" and ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native safety must pass before first computation")
    if stage == "q-cold" and not ops.exists(f"qualification/game_{indices[0]}.json"):
        raise ValueError("The live qualification path is absent")
    if stage == "q-learn" and any(
        ops.get(f"qualification/cold_{i}.json")["status"] != "PASS" for i in range(4)
    ):
        raise ValueError("Teacher recovery qualification required")
    if stage in {"collect", "select", "train", "dev", "score"}:
        q = ops.get(QUAL)
        if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
            raise ValueError("New teaching entrance lacks live engineering qualification")
    if stage in {"select", "train", "dev", "score"} and (
        ops.get("collection/complete.json")["games"] != 384
    ):
        raise ValueError("All training distributions must be completed before learning")
    if stage in {"train", "dev", "score"} and (
        ops.get("datasets/complete.json")["status"] != "PASS"
    ):
        raise ValueError("All three teacher data pools must qualify")
    if stage in {"dev", "score"} and ops.get("learning/complete.json")["updates"] != 1500:
        raise ValueError("Three exact teaching endpoints required before DEV")
    if stage == "score" and ops.get("dev/complete.json")["games"] != 2880:
        raise ValueError("Incomplete DEV results cannot enter inference")
    if stage == "train" and ops.CAPS["train"] - ops.budget_used("train") < 50:
        raise ops.BudgetError("The next complete learner block would exceed the attempt budget")


def dispatch(stage, *indices):
    validity(stage, indices)
    maximum = MAXIMA[stage]
    if time.time() + maximum + RECOVERY >= SCIENCE:
        raise TimeoutError("Next teaching unit cannot fit its bound plus save/return reserve")
    ops.admit()
    gates(stage, indices)
    ops.check_capacity(refresh=True)
    token = uuid.uuid4().hex
    root = ops.CONTROL / "units" / token
    ops.ticket(
        token,
        dict(
            token=token,
            stage=stage,
            indices=list(indices),
            directory=str(root),
            manifest=ops.authority_sha("manifest"),
            expires=SCIENCE - RECOVERY,
        ),
    )
    result = monitor.run(
        [str(ops.PYTHON), "-m", ops.MODULE, "worker", token, stage, *(str(i) for i in indices)],
        root,
        SCIENCE - RECOVERY,
        maximum,
    )
    witness = read(root / "monitor_result.json")
    checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
    if witness["status"] != "PASS" or not witness["samples"] or result["exit_code"] != 0:
        why = (
            ops.get(f"control/faults/{token}.json")
            if ops.exists(f"control/faults/{token}.json")
            else {}
        )
        if why.get("type") == "BudgetError":
            raise ops.BudgetError(why["error"])
        if why.get("type") == "TimeoutError" and time.time() + maximum + RECOVERY >= SCIENCE:
            raise TimeoutError(why["error"])
        raise RuntimeError(f"Teaching {stage} {indices} failed at {root}: {why or result}")
    monitor.audit(root)


def worker(token, stage, indices):
    validity(stage, indices)
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Malformed teaching ticket")
    root = ops.CONTROL / "units" / token
    expected = dict(
        token=token,
        stage=stage,
        indices=indices,
        directory=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=SCIENCE - RECOVERY,
    )
    if (
        read(ops.CONTROL / "tickets" / f"{token}.json") != expected
        or time.time() >= expected["expires"]
    ):
        raise ValueError("Expired or mismatched teaching ticket")
    register(root / "worker")
    with controller_lock(WORKER_LOCK):
        ops.admit(sources=True)
        gates(stage, indices)
        with (root / "claimed").open("xb") as marker:
            marker.write(token.encode("ascii"))
            marker.flush()
            os.fsync(marker.fileno())
        if stage == "safety":
            ops.put("qualification/native.json", dict(status="PASS", ticket=token, pid=os.getpid()))
            return

        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_teaching_work as work

        torch.set_num_threads(1)
        lease = Deadline(SCIENCE - RECOVERY, MAXIMA[stage] - 30)
        resource = Resources("cuda" if stage in {"q-learn", "train"} else "cpu")
        next_resource = 0.0

        def check():
            nonlocal next_resource
            lease.check()
            now = time.monotonic()
            if now >= next_resource:
                resource.check()
                ops.guard()
                next_resource = now + 0.25

        try:
            check()
            if stage in {"q-collect", "q-cold"}:
                work.collect(0, indices[0], check, qualification=True, cold=stage == "q-cold")
            elif stage == "q-learn":
                work.q_learner(check)
            elif stage == "q-dev":
                work.evaluate("H_role", "D2", 0, 0, 0, check, qualification=True)
            elif stage == "collect":
                work.collect(indices[0], indices[1], check)
            elif stage == "select":
                work.select(indices[0], check)
            elif stage == "train":
                work.train(indices[0], indices[1], check)
            elif stage == "dev":
                key = ops.schedule()["dev"][indices[0]]
                if tuple(key) != ops.dev_schedule()[indices[0]]:
                    raise ValueError("Frozen DEV index mapping differs")
                mode, table, start, p, taught = key
                work.evaluate(mode, table, start, p, taught, check)
            elif stage == "score":
                from scripts.e6_teaching_score import score

                score(check)
        except Exception as error:
            ops.put(
                f"control/faults/{token}.json",
                dict(type=type(error).__name__, error=repr(error), phase=stage, indices=indices),
            )
            raise


def startup():
    readings = []
    maximum = 0
    for path in (ops.CONTROL / "units").glob("*/monitor_result.json"):
        maximum = max(maximum, read(path)["maximum_tree_rss"])
    rounded = ((maximum + 2**28 - 1) // 2**28) * 2**28
    startup_gib = ops.get("control/manifest.json")["startup_gib"]
    required = max(startup_gib * 2**30, 6 * 2**30 + rounded)
    status("WAITING_FOR_RAM", required_gib=required / 2**30)
    while time.time() + 1020 < SCIENCE:
        ops.guard()
        available = psutil.virtual_memory().available
        readings.append(dict(at=time.time(), available=available))
        if len(readings) >= 2 and all(r["available"] >= required for r in readings[-2:]):
            ops.put(
                f"control/startup/{uuid.uuid4().hex}.json",
                dict(required=required, readings=readings[-2:]),
            )
            return
        readings = readings[-1:]
        time.sleep(30)
    raise TimeoutError("Insufficient startup headroom through the last safe dispatch")


def qualify():
    if ops.exists(QUAL):
        return
    status("QUALIFICATION")
    if not ops.exists("qualification/native.json"):
        dispatch("safety")
    for i in range(4):
        if not ops.exists(f"qualification/game_{i}.json"):
            dispatch("q-collect", i)
        if not ops.exists(f"qualification/cold_{i}.json"):
            dispatch("q-cold", i)
    if not ops.exists("qualification/learner.json"):
        dispatch("q-learn")
    if not ops.exists("qualification/dev.json"):
        dispatch("q-dev")
    ops.put(
        QUAL,
        dict(
            status="PASS",
            manifest=ops.authority_sha("manifest"),
            games=4,
            cold_paths=4,
            teacher_off_games=4,
            learner=ops.get("qualification/learner.json"),
        ),
    )


def science():
    qualify()
    for start in range(0, 128, 4):
        for p in range(3):
            if not all(ops.exists(ops.game_path(p, i)) for i in range(start, start + 4)):
                dispatch("collect", p, start)
        status("COLLECTION", games=3 * (start + 4), target=384)
    ops.put("collection/complete.json", dict(games=384, phase="all_parents"))
    for p in range(3):
        if not ops.exists(ops.dataset_path(p)):
            dispatch("select", p)
    labels = [ops.get(ops.dataset_path(p)) for p in range(3)]
    if any(r["status"] != "PASS" for r in labels):
        status(
            "DATA_COVERAGE_INSUFFICIENT",
            False,
            games=384,
            updates=0,
            parents=[{k: r[k] for k in ("status", "parent", "eligible", "layers")} for r in labels],
        )
        return
    ops.put("datasets/complete.json", dict(status="PASS", labels=sum(r["count"] for r in labels)))
    for start in range(0, 500, 50):
        for p in range(3):
            if not ops.exists(ops.train_path(p, start + 50)):
                dispatch("train", p, start)
        status("LEARNING", updates=3 * (start + 50), target=1500)
    ops.put("learning/complete.json", dict(updates=1500, semantic_draws=96000))
    for index, key in enumerate(ops.dev_schedule()):
        mode, table, start, p, taught = key
        if not all(
            ops.exists(ops.dev_path(mode, table, i, p, taught))
            for i in range(start, start + ops.EVAL_BLOCK)
        ):
            dispatch("dev", index)
        if (index + 1) % 6 == 0:
            status("DEV", games=(index + 1) * 16, target=2880)
    ops.put("dev/complete.json", dict(games=2880))
    if not ops.exists("dev/result.json"):
        dispatch("score")
    result = ops.get("dev/result.json")
    status(result["status"], False, games=2880, updates=1500, gates=result["gates"])


def run():
    from scripts.role_window_control import actual_context

    actual_context()
    register(ops.CONTROL / "runner")
    with controller_lock(ops.CONTROL):
        ops.admit(sources=True)
        try:
            startup()
            science()
        except (TimeoutError, ops.BudgetError) as error:
            status(
                "PARTIAL_DEADLINE" if isinstance(error, TimeoutError) else "PARTIAL_BUDGET",
                False,
                reason=repr(error),
            )
        except Exception as error:
            status("DEPENDENCY_STOP", reason=repr(error))
            raise


def witness():
    scopes = (ops.CONTROL, ops.OWNER)
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in scopes for p in root.rglob("controller.lock")
    ]
    result = verify_exit(list(scopes), locks)
    publish(ops.CONTROL.with_name(ops.CONTROL.name + f"_exit_{uuid.uuid4().hex}.json"), result)
    if result["status"] != "PASS":
        raise ValueError("Independent teaching exit verification failed")
    return result


def supervise():
    from scripts.p2_native import run as native_run

    with controller_lock(ops.OWNER):
        ops.admit()
        result = native_run(
            [str(ops.PYTHON), "-m", ops.MODULE, "run"],
            ops.ROOT,
            ops.OWNER,
            SCIENCE,
            SCIENCE - time.time(),
        )
        publish(ops.OWNER / f"run_{uuid.uuid4().hex}.json", result)
        row = ops.get("control/status.json")
        if row["dispatch_allowed"] is not False:
            if time.time() < SCIENCE - RECOVERY or row["stage"] == "DEPENDENCY_STOP":
                raise RuntimeError(f"Teaching requires bounded engineering diagnosis: {row}")
            status("PARTIAL_DEADLINE", False, last_stage=row["stage"], forced_owner_close=True)
        native_run(
            [str(ops.PYTHON), "-m", ops.MODULE, "seal"],
            ops.ROOT,
            ops.OWNER,
            ops.CUTS["08:10"],
            ops.CUTS["08:10"] - time.time(),
        )
        if not ops.exists("control/seal.json"):
            raise RuntimeError("Teaching writer did not seal")
    # This owner exits before the independent verification command is invoked.


def finalize():
    if time.time() < SCIENCE:
        raise ValueError("Forced closeout may only follow the science deadline")
    with controller_lock(ops.OWNER):
        if not ops.exists("control/seal.json"):
            row = ops.get("control/status.json")
            if row["dispatch_allowed"] is not False:
                status(
                    "PARTIAL_DEPENDENCY"
                    if row["stage"] == "DEPENDENCY_STOP"
                    else "PARTIAL_DEADLINE",
                    False,
                    last_stage=row,
                )
            seal()


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        worker(args[0], args[1], [int(i) for i in args[2:]])
    elif not args and mode in {
        "prepare",
        "revise-waiter",
        "run",
        "supervise",
        "witness",
        "finalize",
    }:
        {
            "prepare": ops.prepare,
            "revise-waiter": ops.revise_waiter,
            "run": run,
            "supervise": supervise,
            "witness": witness,
            "finalize": finalize,
        }[mode]()
    elif not args and mode == "seal":
        seal()
    else:
        raise SystemExit("Invalid teaching command")
