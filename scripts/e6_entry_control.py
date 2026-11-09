"""Run the admitted E6 entry protocol through serialized native Job units."""

from __future__ import annotations

import io
import json
import os
import sys
import time
import uuid
import zipfile
from pathlib import Path

import psutil
from experiment_ops.core import Deadline, checked, publish, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_entry_ops as ops
from scripts import e6_student_monitor as old_monitor
from scripts.critic_binding import bind


class Journal(old_monitor.Journal):
    def append(self, rss, free):
        ops.guard()
        old_monitor.original.original.Journal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


monitor = bind(old_monitor._monitor, ops=ops, Journal=Journal)
SCIENCE = ops.cutoff("07:30")
WORKER_LOCK = ops.CONTROL / "worker"


def status(stage, **fields):
    ops.put(
        "control/status.json",
        {"stage": stage, "at": time.time(), "formal_updates": 0, "ppo_updates": 0, **fields},
    )
    print(json.dumps({"stage": stage, **fields}), flush=True)


def safety_receipt():
    return f"qualification/native_safety_{ops.authority_sha('freeze')}.json"


def dispatch(stage, *indices, maximum=420):
    if time.time() + maximum + 120 >= SCIENCE:
        raise TimeoutError("Single unit cannot fit its cap and recovery reserve")
    if stage != "safety":
        ops.admit(stage, check_sources=False)
    lease = uuid.uuid4().hex
    root = ops.CONTROL / "units" / f"{stage}_{'_'.join(map(str, indices))}_{lease}"
    ticket = dict(
        stage=stage,
        indices=list(indices),
        lease=lease,
        root=str(root),
        manifest_sha256=ops.authority_sha("manifest"),
        expires=SCIENCE,
    )
    publish(ops.CONTROL / "tickets" / f"{lease}.json", ticket)
    result = monitor.run(
        [
            str(ops.PYTHON),
            "-m",
            "scripts.e6_entry_control",
            "worker",
            lease,
            stage,
            *(str(i) for i in indices),
        ],
        root,
        SCIENCE - 120,
        maximum,
    )
    witness = read(root / "monitor_result.json")
    if witness["status"] != "PASS" or not witness["samples"] or result["exit_code"] != 0:
        raise RuntimeError(f"Worker {stage} failed at {root}: {result}")
    checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
    monitor.audit(root)


def worker(token, stage, indices):
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        raise ValueError("Invalid native worker ticket")
    ticket = read(ops.CONTROL / "tickets" / f"{token}.json")
    if (ticket["lease"], ticket["stage"], ticket["indices"], ticket["manifest_sha256"]) != (
        token,
        stage,
        indices,
        ops.authority_sha("manifest"),
    ) or ticket["expires"] != SCIENCE:
        raise ValueError("Native worker ticket identity mismatch")
    register(Path(ticket["root"]) / "worker")
    with controller_lock(WORKER_LOCK):
        ops.admit(stage)
        with (Path(ticket["root"]) / "claimed").open("xb") as marker:
            marker.write(token.encode("ascii"))
            marker.flush()
            os.fsync(marker.fileno())
        if stage == "safety":
            if indices:
                raise ValueError("Invalid safety worker arguments")
            ops.put(
                safety_receipt(),
                dict(status="PASS", pid=os.getpid(), ticket=token),
            )
            return
        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_entry_d0 as d0
        from scripts import e6_entry_g1 as g1

        g1.torch.set_num_threads(1)
        gpu = stage in {"d0", "d0_qualification"}
        lease = Deadline(SCIENCE - 120, 600 if gpu else 300 if stage != "g1_qualification" else 900)
        resource = Resources("cuda" if gpu else "cpu")

        def check():
            lease.check()
            resource.check()

        check()
        if stage == "d0_qualification" and not indices:
            d0.qualify(d0.checked_data(), check)
        elif stage == "d0" and len(indices) == 1 and indices[0] in range(0, 300, 50):
            d0.run(indices[0], d0.checked_data(), check)
        elif stage == "g1_qualification" and not indices:
            g1.qualify(check)
        elif stage == "collect" and len(indices) == 1:
            g1.collect(indices[0])
        elif stage == "paired" and len(indices) == 2:
            g1.paired(*indices, check)
        else:
            raise ValueError("Unregistered native entry command")


def startup():
    readings = []
    peak = 0
    for path in (ops.CONTROL / "units").glob("*/monitor_result.json"):
        peak = max(peak, read(path)["maximum_tree_rss"])
    quarter = 2**28
    rounded = ((peak + quarter - 1) // quarter) * quarter
    minimum = int(max(11.25 * 2**30, 6 * 2**30 + rounded))
    while time.time() + 540 < SCIENCE:
        ops.guard()
        readings.append(dict(at=time.time(), available=psutil.virtual_memory().available))
        if len(readings) >= 2 and all(x["available"] >= minimum for x in readings[-2:]):
            ops.put(
                f"control/headroom/{uuid.uuid4().hex}.json",
                dict(required=minimum, readings=readings[-2:]),
            )
            return
        time.sleep(30)
    raise TimeoutError("Headroom startup reached per-unit dispatch boundary")


def existing(name):
    return (ops.PRIMARY / name).exists()


def guidance():
    from scripts import e6_entry_g1 as g1
    from scripts.e6_student_guidance_selection import KINDS

    if not existing("qualification/teacher_interface_admission.json"):
        status("G1_INTERFACE_QUALIFICATION")
        dispatch("g1_qualification", maximum=900)
    candidates = []
    for index in range(384):
        name = f"guidance/collection/attempt00/{index:03}.json"
        if not existing(name):
            dispatch("collect", index)
        receipt = ops.get(name)
        if receipt["status"] != "PASS" or receipt["completed_games"] != 1:
            raise ValueError("G1 collection failure preserved for bounded diagnosis")
        checked(ops.BACKUP / receipt["payload"], receipt["sha256"])
        for candidate in receipt["roots"]:
            if candidate["kind"] not in KINDS or candidate["game"] != index:
                raise ValueError("G1 collection candidate identity mismatch")
            checked(ops.BACKUP / candidate["payload"], candidate["sha256"])
            candidates.append(candidate)
        if (index + 1) % 4 == 0:
            status("G1_COLLECTION", completed=index + 1, total=384)
    name = "guidance/selection.json"
    if not existing(name):
        try:
            ops.put(name, g1.select(candidates))
        except ValueError as error:
            if not str(error).startswith("G1_COVERAGE_INSUFFICIENT"):
                raise
            ops.put(
                name,
                dict(
                    status="G1_COVERAGE_INSUFFICIENT",
                    error=str(error),
                    root_games=384,
                    candidates=len(candidates),
                ),
            )
    selected = ops.get(name)
    if selected["status"] != "PASS":
        status(selected["status"], root_games=384, continuations=0, dispatch_allowed=False)
        return
    result = []
    for index, root in enumerate(selected["roots"]):
        for repeat in range(4):
            name = f"guidance/paired/{index:02}_{repeat}.json"
            if not existing(name):
                dispatch("paired", index, repeat)
            receipt = ops.get(name)
            if (
                receipt["status"] != "PASS"
                or receipt["completed_continuations"] != 2
                or receipt["root_sha256"] != root["sha256"]
                or receipt["uid"] != root["uid"]
            ):
                raise ValueError("Paired completion receipt mismatch")
            result.append(receipt)
        status("G1_PAIRED_CONTINUATIONS", completed=len(result) * 2, total=768, root_games=384)
    verdict = g1.score(result)
    ops.put("guidance/result.json", verdict | dict(root_games=384, continuations=768))
    status(verdict["status"], root_games=384, continuations=768, dispatch_allowed=False)


def run():
    from scripts.e6_entry_d0 import cursor

    register(ops.CONTROL / "runner")
    with controller_lock(ops.CONTROL):
        ops.admit("controller")
        try:
            startup()
            if not existing(safety_receipt()):
                dispatch("safety", maximum=60)
            if not existing("qualification/d0_recording.json"):
                status("D0_RECORD_QUALIFICATION")
                dispatch("d0_qualification", maximum=600)
            for start in range(0, 300, 50):
                saved = cursor()
                done = saved["update"] if saved is not None else 0
                if done <= start:
                    status("D0_REPRODUCTION", committed=done, next_end=start + 50)
                    dispatch("d0", start, maximum=600)
            d0 = ops.get("d0/result.json")
            status(
                "D0_COMPLETE",
                fit=d0["fit"],
                reproduction=d0["status"],
                metrics=d0["metrics"],
                actual_reservations=d0["actual_reservations"],
            )
            if d0["status"] != "REPRODUCED":
                raise ValueError("D0 reproduction difference requires isolation before G1")
            guidance()
        except BaseException as error:
            status(
                "PARTIAL_DEADLINE" if isinstance(error, TimeoutError) else "DEPENDENCY_STOP",
                reason=repr(error),
                dispatch_allowed=False,
            )
            raise


def seal():
    """Snapshot independent replicas and freeze dispatch after the runner exits."""
    register(ops.CONTROL / "seal")
    with controller_lock(ops.CONTROL), controller_lock(WORKER_LOCK):
        state = ops.get("control/status.json")
        if state.get("dispatch_allowed") is not False:
            raise ValueError("Execution status has not been closed")
        inventory = []
        p_paths = sorted(p.relative_to(ops.PRIMARY) for p in ops.PRIMARY.rglob("*") if p.is_file())
        f_paths = sorted(p.relative_to(ops.BACKUP) for p in ops.BACKUP.rglob("*") if p.is_file())
        if p_paths != f_paths:
            raise ValueError("D/F asset lists differ")
        for path in p_paths:
            p, f = ops.PRIMARY / path, ops.BACKUP / path
            digest = sha(p)
            checked(f, digest)
            if os.path.samestat(p.stat(), f.stat()):
                raise ValueError("Seal found aliased replicas")
            inventory.append(dict(path=path.as_posix(), sha256=digest, size=p.stat().st_size))
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as stream:
            for path in sorted(ops.CONTROL.rglob("*")):
                if path.is_file() and path.name != "controller.lock":
                    stream.write(path, path.relative_to(ops.CONTROL).as_posix())
        control_sha = ops.put("control/witness.zip", archive.getvalue(), binary=True)
        digest = ops.put("control/inventory.json", inventory)
        ops.put(
            "control/seal.json",
            dict(
                task=ops.TASK,
                status=state["stage"],
                dispatch_allowed=False,
                inventory_sha256=digest,
                witness_archive_sha256=control_sha,
            ),
        )


def witness():
    locks = [dict(path=str(p), sha256=sha(p)) for p in ops.CONTROL.rglob("controller.lock")]
    result = verify_exit([ops.CONTROL], locks)
    publish(ops.CONTROL.parent / f"{ops.CONTROL.name}_exit.json", result)
    print(result, flush=True)
    if result["status"] != "PASS":
        raise ValueError("Independent process exit verification failed")


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "worker":
        worker(args[0], args[1], list(map(int, args[2:])))
    elif not args and mode in {"run", "seal", "witness"}:
        {"run": run, "seal": seal, "witness": witness}[mode]()
    else:
        raise SystemExit("Invalid E6 entry command")
