"""Run the new E6 protocol with the existing Windows Job and witness chain."""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

import torch
from experiment_ops.core import Deadline, checked, publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts import e6_coverage_ops as ops
from scripts import e6_entry_control as entry
from scripts import e6_student_monitor as prior_monitor
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_g1 import with_globals
from scripts.p2_diag_monitor import Journal as NativeJournal

SCIENCE = ops.CUTS["07:30"]
WORKER_LOCK = ops.CONTROL / "worker"
MODULE = "scripts.e6_coverage_control"
RECOVERY = 120
MODES = {
    "safety": 60,
    "qual-live": 900,
    "qual-cold": 900,
    "qual-commit": 900,
    "collect": 420,
    "paired": 420,
    "score": 120,
}


class Journal(entry.Journal):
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


monitor = bind(prior_monitor._monitor, ops=ops, Journal=Journal)
startup = with_globals(entry.startup, ops=ops, SCIENCE=SCIENCE)
seal = adapted(
    entry.seal,
    {**entry.seal.__globals__, "ops": ops, "WORKER_LOCK": WORKER_LOCK},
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
    value = dict(
        stage=stage,
        at=time.time(),
        dispatch_allowed=dispatch_allowed,
        optimizer_updates=0,
        **fields,
    )
    ops.put("control/status.json", value)
    print(json.dumps(value), flush=True)


def validate(stage, indices):
    bounds = {
        "safety": (),
        "qual-live": (8,),
        "qual-cold": (8,),
        "qual-commit": (8,),
        "collect": (ops.BLOCKS * ops.BLOCK_SIZE,),
        "paired": (ops.ROOTS, ops.REPEATS),
        "score": (),
    }
    if (
        stage not in bounds
        or len(indices) != len(bounds[stage])
        or any(
            type(i) is not int or not 0 <= i < limit
            for i, limit in zip(indices, bounds[stage], strict=True)
        )
    ):
        raise ValueError("Unregistered coverage unit")


def check_phase(stage, indices):
    if stage == "collect":
        i = indices[0]
        previous = i // ops.BLOCK_SIZE - 1
        if previous >= 0:
            row = ops.get(f"guidance/coverage/{previous}.json")
            if (
                row["status"] != "INSUFFICIENT"
                or row["completed"] != (previous + 1) * ops.BLOCK_SIZE
            ):
                raise ValueError("Coverage block transition requires previous insufficient receipt")
        if i > 0 and not ops.existing(f"guidance/collection/attempt00/{i - 1:04}.json"):
            raise ValueError("Previous coverage game is missing")
    elif stage in {"paired", "score"}:
        if stage == "score":
            previous = ops.ROOTS * ops.REPEATS - 1
        else:
            previous = 4 * indices[0] + indices[1] - 1
        if previous >= 0 and not ops.existing(
            f"guidance/paired/{previous // 4:02}_{previous % 4}.json"
        ):
            raise ValueError("Previous paired result is missing")


def dispatch(stage, *indices):
    validate(stage, indices)
    maximum = MODES[stage]
    if time.time() + maximum + RECOVERY >= SCIENCE:
        raise TimeoutError("Next coverage unit cannot fit cap and recovery reserve")
    ops.admit(stage, check_sources=False)
    check_phase(stage, indices)
    ops.check_capacity(refresh=True)
    lease = uuid.uuid4().hex
    root = ops.CONTROL / "units" / f"{stage}_{'_'.join(map(str, indices))}_{lease}"
    ticket = dict(
        stage=stage,
        indices=list(indices),
        lease=lease,
        root=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=SCIENCE - RECOVERY,
    )
    publish(ops.CONTROL / "tickets" / f"{lease}.json", ticket)
    result = monitor.run(
        [str(ops.PYTHON), "-m", MODULE, "worker", lease, stage, *(str(i) for i in indices)],
        root,
        SCIENCE - RECOVERY,
        maximum,
    )
    recorded = read(root / "monitor_result.json")
    expected = 91 if stage == "qual-cold" else 0
    if recorded["status"] != "PASS" or not recorded["samples"] or result["exit_code"] != expected:
        raise RuntimeError(f"Coverage worker {stage} failed at {root}: {result}")
    checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
    monitor.audit(root)


def check_ticket(token, stage, indices):
    validate(stage, indices)
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        raise ValueError("Invalid coverage lease")
    ticket = read(ops.CONTROL / "tickets" / f"{token}.json")
    root = ops.CONTROL / "units" / f"{stage}_{'_'.join(map(str, indices))}_{token}"
    expected = dict(
        stage=stage,
        indices=indices,
        lease=token,
        root=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=SCIENCE - RECOVERY,
    )
    if ticket != expected or time.time() >= ticket["expires"]:
        raise ValueError("Expired or inconsistent coverage ticket")
    return root


def worker(token, stage, indices):
    root = check_ticket(token, stage, indices)
    register(root / "worker")
    with controller_lock(WORKER_LOCK):
        ops.admit(stage)
        check_phase(stage, indices)
        with (root / "claimed").open("xb") as stream:
            stream.write(token.encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        if stage == "safety":
            ops.put("qualification/native_safety.json", dict(status="PASS", lease=token))
            return
        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_coverage_g1 as g1

        torch.set_num_threads(1)
        lease = Deadline(
            SCIENCE - RECOVERY, 300 if stage in {"collect", "paired"} else MODES[stage]
        )
        resource = Resources("cpu")

        def check():
            lease.check()
            resource.check()
            ops.guard()

        check()
        if stage.startswith("qual-"):
            g1.qualify(indices[0], stage, check)
            if stage == "qual-cold":
                os._exit(91)
        elif stage == "collect":
            i = indices[0]
            table = ops.bound_input("guidance/scenes.json", "scenes")
            if table["task"] != ops.TASK or table["scenes"][i] != g1.specification(i):
                raise ValueError("Frozen coverage scene mismatch")
            if ops.existing(g1.root_name(i)):
                raise ValueError("Coverage game already submitted")
            ops.put(f"budget/roots/{token}.json", dict(index=i, lease=token))
            g1.collect(i)
        elif stage == "paired":
            g1.paired(indices[0], indices[1], check)
        elif stage == "score":
            g1.report_score(check)


def qualify():
    if ops.existing(ops.QUAL):
        return
    status("QUALIFICATION")
    for branch in range(8):
        prefix = f"qualification/branches/{branch:02}"
        if ops.existing(prefix + "_passed.json"):
            continue
        if not ops.existing(prefix + "_live.json"):
            dispatch("qual-live", branch)
        if not ops.existing(prefix + "_cold_intent.json"):
            dispatch("qual-cold", branch)
        if ops.existing(prefix + "_cold.json"):
            raise ValueError("Cold interruption boundary not witnessed")
        dispatch("qual-commit", branch)
    proofs = [ops.get(f"qualification/branches/{i:02}_passed.json") for i in range(8)]
    if any(
        r["branch"] != i or r["identity"]["manifest"] != ops.authority_sha("manifest")
        for i, r in enumerate(proofs)
    ):
        raise ValueError("Qualification proof identity mismatch")
    ops.put(
        ops.QUAL,
        dict(
            status="PASS",
            paths=16,
            reserved=len(ops.reserved()),
            manifest=ops.authority_sha("manifest"),
            branches=proofs,
        ),
    )


def guidance():
    from scripts import e6_coverage_g1 as g1

    if not ops.existing(ops.SELECTION):
        candidates = []
        for block in range(ops.BLOCKS):
            begin = block * ops.BLOCK_SIZE
            end = begin + ops.BLOCK_SIZE
            for i in range(begin, end):
                name = g1.root_name(i)
                if not ops.existing(name):
                    dispatch("collect", i)
                candidates.extend(g1.candidates_from(i, ops.get(name)))
                if (i + 1) % 4 == 0:
                    status("G1_COLLECTION", completed=i + 1, block=block, cap=g1.TOTAL)
            path = f"guidance/coverage/{block}.json"
            receipt, roots = g1.coverage(candidates, block, end)
            digest = ops.put(path, receipt)
            if roots is not None:
                ops.put(ops.SELECTION, g1.selection(roots, block, digest))
                break
        else:
            status("COVERAGE_INSUFFICIENT_AT_CAP", False, root_games=g1.TOTAL, continuations=0)
            return
    chosen = g1.selected()
    for i in range(ops.ROOTS):
        for repeat in range(ops.REPEATS):
            name = f"guidance/paired/{i:02}_{repeat}.json"
            if not ops.existing(name):
                dispatch("paired", i, repeat)
        status("G1_PAIRED_CONTINUATIONS", completed=(i + 1) * 8, root_games=chosen["root_games"])
    if not ops.existing("guidance/result.json"):
        dispatch("score")
    result = ops.get("guidance/result.json")
    status(result["status"], False, root_games=chosen["root_games"], continuations=768)


def run():
    from scripts.role_window_control import actual_context

    actual_context()
    register(ops.CONTROL / "runner")
    with controller_lock(ops.CONTROL):
        ops.admit("controller")
        try:
            startup()
            if not ops.existing("qualification/native_safety.json"):
                dispatch("safety")
            qualify()
            guidance()
        except BaseException as error:
            status(
                "PARTIAL_DEADLINE" if isinstance(error, TimeoutError) else "DEPENDENCY_STOP",
                False,
                reason=repr(error),
            )
            raise


def witness_exit():
    from experiment_ops.native import verify_exit

    locks = [dict(path=str(p), sha256=sha(p)) for p in ops.CONTROL.rglob("controller.lock")]
    result = verify_exit([ops.CONTROL], locks)
    name = ops.CONTROL.parent / f"{ops.CONTROL.name}_exit_{uuid.uuid4().hex}.json"
    publish(name, result)
    print(result, flush=True)
    if result["status"] != "PASS":
        raise ValueError("Coverage independent process exit verification failed")


def supervise():
    """Own the controller in a kill-on-close Job with the absolute cutoff."""
    from experiment_ops.native import run as native_run

    owner = ops.CONTROL.with_name(ops.CONTROL.name + "_owner")
    with controller_lock(owner):
        ops.admit("controller")
        result = native_run(
            [str(ops.PYTHON), "-m", MODULE, "run"],
            ops.ROOT,
            owner,
            SCIENCE,
            SCIENCE - time.time(),
        )
        publish(owner / f"run_{uuid.uuid4().hex}.json", result)
        state = ops.get("control/status.json")
        if state["dispatch_allowed"] is not False or state["stage"] == "DEPENDENCY_STOP":
            raise RuntimeError("Coverage requires bounded diagnosis before sealing")
        native_run(
            [str(ops.PYTHON), "-m", MODULE, "seal"],
            ops.ROOT,
            owner,
            ops.CUTS["08:10"],
            ops.CUTS["08:10"] - time.time(),
        )
        if not ops.existing("control/seal.json"):
            raise RuntimeError("Coverage writer did not seal")
        witness_exit()


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "worker":
        worker(args[0], args[1], list(map(int, args[2:])))
    elif not args and mode in {"run", "seal", "witness", "supervise"}:
        {"run": run, "seal": seal, "witness": witness_exit, "supervise": supervise}[mode]()
    else:
        raise SystemExit("Invalid coverage command")
