"""P3 pilot entry point. Use the frozen window and native Windows Job per unit."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "src")]

from experiment_ops.core import Deadline, Refused, io, read, sha
from experiment_ops.native import controller_lock, run, verify_exit

from puerto_rico.rl import public_history_spec as spec
from scripts import p3_midterm_inputs as inputs
from scripts import p3_midterm_work as work
from scripts import training_process_safety as process
from scripts.p3_public_history_receipts import Receipts

ROOT = inputs.ROOTS[0]
CONTROL = ROOT / "control"
Q_MAXIMUM = 820.0
SAVE_ALLOWANCE = 45.0
JOB_REAP = 15.0
Q_EVAL: tuple[dict[str, Any], ...] = tuple(
    {"stage": "q_eval", "table": table, "index": 0, "arm": "B", "parent": 0}
    for table in ("D1", "D3")
)


def training_units() -> Iterator[dict[str, Any]]:
    for update in range(1, spec.MIDTERM_UPDATES + 1):
        for parent in range(len(spec.PARENTS)):
            for arm in spec.ARMS:
                yield {"stage": "train", "arm": arm, "parent": parent, "update": update}


def endpoint_units() -> Iterator[dict[str, Any]]:
    for parent in range(len(spec.PARENTS)):
        for arm in spec.ARMS:
            yield {
                "stage": "endpoint",
                "arm": arm,
                "parent": parent,
                "update": spec.MIDTERM_UPDATES,
            }


def dev_units() -> Iterator[dict[str, Any]]:
    for table, count in spec.MIDTERM_DEV.items():
        for index in range(count):
            for parent in range(len(spec.PARENTS)):
                for arm in spec.CONDITIONS:
                    yield {
                        "stage": "dev",
                        "arm": arm,
                        "parent": parent,
                        "table": table,
                        "index": index,
                    }


def _store(digest: str) -> Receipts:
    return Receipts(*inputs.ROOTS, digest, task=spec.MIDTERM_TASK)


def _present(store: Receipts, row: dict[str, Any], *, fault: bool = False) -> bool:
    key = work.unit_key(row) + ("/fault" if fault else "")
    primary = store.primary / "receipts" / f"{key}.json"
    backup = store.backup / "receipts" / f"{key}.json"
    if not io(primary).is_file() and not io(backup).is_file():
        return False
    if not io(primary).is_file():
        store.recover_primary_commit(key, row, Deadline(inputs.CONTENT_END, 30).check)
    store.reference(key, row)
    return True


def _budget(row: dict[str, Any]) -> None:
    stage = row["stage"]
    if stage == "endpoint":
        return
    cap = spec.MIDTERM_CAPS[stage]
    occupied: set[str] = set()
    for root in inputs.ROOTS:
        occupied.update(path.name for path in io(root / f"physical/{stage}").glob("*.json"))
    used = len(occupied)
    cost = 4 if stage in ("dev", "q_eval") else 1
    if used + cost > cap:
        raise Refused(f"P3 {stage} physical cap cannot fit the next unit: {used}+{cost}>{cap}")


def _admission(report: Path, digest: str) -> dict[str, Any]:
    """Parent coordination receipt identifies the authorized concurrent allocation."""
    value = read(report)
    if (
        value["task"] != spec.MIDTERM_TASK
        or value["window"] != inputs.WINDOW
        or value["manifest_sha256"] != digest
        or value["gpu_learners"] != 1
        or value["cpu_workers"] != 2
        or value["old_e6_controller_stopped"] is not True
        or value["allow_current_parallel_window"] is not True
    ):
        raise Refused("P3 resource admission does not match this execution window")
    return cast(dict[str, Any], value)


def _registered(root: Path, digest: str, row: dict[str, Any], mode: str, attempt: str) -> None:
    context = read(root / f"dispatch/{attempt}.json")
    if (
        context["manifest_sha256"] != digest
        or context["row"] != row
        or context["mode"] != mode
        or context["attempt"] != attempt
    ):
        raise Refused("P3 child is outside the authorized native dispatch")
    launch_files = list(io(root / "process" / attempt).glob("command_*/launch.json"))
    if len(launch_files) != 1:
        raise Refused("P3 worker requires its unique Windows Job launch record")
    launch = read(launch_files[0])
    coordinator = process.identity(context["parent_pid"])
    native_child = process.identity(launch["pid"])
    worker = process.identity(os.getpid())
    if (
        coordinator is None
        or native_child is None
        or worker is None
        or str(coordinator.created_ticks) != context["parent_created_ticks"]
        or str(native_child.created_ticks) != launch["created_ticks"]
        or process.descendants(coordinator).get(native_child.pid) != native_child
        or (native_child != worker and process.descendants(native_child).get(worker.pid) != worker)
    ):
        raise Refused("P3 worker is outside the authenticated native Job ancestry")


def _launch(
    digest: str,
    row: dict[str, Any],
    maximum: float,
    *,
    mode: str = "work",
) -> None:
    lease = Deadline(inputs.COMPUTE_END, maximum + SAVE_ALLOWANCE + JOB_REAP)
    if inputs.COMPUTE_END - time.time() < maximum + SAVE_ALLOWANCE + JOB_REAP:
        raise Refused("P3 compute window cannot fit the next unit and its save/reap allowance")
    lease.check()
    work.resource_guard()
    _budget(row)
    coordinator = process.identity(os.getpid())
    if coordinator is None:
        raise Refused("P3 coordinator lacks a native process identity")
    attempt = uuid.uuid4().hex
    cutoff = time.time() + maximum
    save_end = cutoff + SAVE_ALLOWANCE
    context = {
        "task": spec.MIDTERM_TASK,
        "window": inputs.WINDOW,
        "manifest_sha256": digest,
        "row": row,
        "mode": mode,
        "parent_pid": coordinator.pid,
        "parent_created_ticks": str(coordinator.created_ticks),
        "attempt": attempt,
        "cutoff": cutoff,
        "save_end": save_end,
    }
    work.dual_json(f"control/dispatch/{attempt}.json", context)
    frozen = ROOT / "source"
    command = [
        sys.executable,
        str(frozen / "scripts/p3_midterm_public_history.py"),
        "_worker",
        "--manifest-sha",
        digest,
        "--attempt",
        attempt,
    ]
    result = run(command, frozen, CONTROL / "process" / attempt, save_end + JOB_REAP, maximum + 60)
    work.dual_json(f"control/closed/{attempt}.json", {**context, **result})
    if result["exit_code"] != 0:
        raise Refused(
            f"P3 unit {work.unit_key(row)} failed. Native receipt is {result['directory']}"
        )
    print(
        json.dumps({"completed": work.unit_key(row), "mode": mode, "attempt": attempt}), flush=True
    )


def qualification(digest: str, store: Receipts) -> dict[str, Any]:
    for row in work.Q_ORDER:
        if row["unit"] in ("collection", "optimization") and not _present(store, row, fault=True):
            _launch(digest, row, Q_MAXIMUM, mode="fault")
        if not _present(store, row):
            _launch(
                digest,
                row,
                Q_MAXIMUM,
                mode="resume" if row["unit"] in ("collection", "optimization") else "work",
            )
    for row in Q_EVAL:
        if not _present(store, row):
            _launch(digest, row, Q_MAXIMUM)
    result = qualification_evidence(store)
    work.dual_json("control/qualification_work.json", result)
    return result


def qualification_evidence(store: Receipts) -> dict[str, Any]:
    q = [store.load(work.unit_key(row), row) for row in work.Q_ORDER]
    evaluations = [store.load(work.unit_key(row), row) for row in Q_EVAL]
    if not all(item["status"] == "PASS" for item in [*q, *evaluations]):
        raise Refused("P3 native qualification has an incomplete or failed receipt")
    train_seconds = max(item["duration_seconds"] for item in q[1:])
    dev_seconds = max(item["duration_seconds"] for item in evaluations)
    limits = {
        "train_seconds": max(120.0, train_seconds * 1.5 + 30.0),
        "dev_seconds": max(120.0, dev_seconds * 1.5 + 30.0),
    }
    if max(limits.values()) > Q_MAXIMUM:
        raise Refused("P3 measured worst unit cannot fit the native unit limit")
    return {
        "status": "PASS",
        "manifest_sha256": store.manifest_sha256,
        "qualification_games": 1 + sum(len(item["games"]) for item in evaluations),
        "max_observed_train_seconds": train_seconds,
        "max_observed_dev_block_seconds": dev_seconds,
        "decision_profile": q[0]["timing"],
        **limits,
    }


def run_pilot(digest: str, store: Receipts) -> dict[str, Any]:
    evidence = qualification_evidence(store)
    exit_path = "control/qualification_exit.json"
    inputs.check_output(exit_path)
    exit_receipt = read(ROOT / exit_path)
    if exit_receipt["status"] != "PASS" or exit_receipt["manifest_sha256"] != digest:
        raise Refused("P3 qualification requires external native exit verification")
    for row in training_units():
        if not _present(store, row):
            _launch(digest, row, evidence["train_seconds"])
    for row in endpoint_units():
        if not _present(store, row):
            _launch(digest, row, 60)
    for row in dev_units():
        if not _present(store, row):
            _launch(digest, row, evidence["dev_seconds"])
    from puerto_rico.rl.public_history_score import score

    parents = {("P", i): value for i, value in enumerate(inputs.PARENT_SHA)}
    for row in endpoint_units():
        key = work.unit_key(row)
        parents[row["arm"], row["parent"]] = store.reference(key, row)["sha256"]
    paired = (store.load(work.unit_key(row), row) for row in dev_units())
    result = cast(dict[str, Any], score(work.DEV, paired, parents))
    Deadline(inputs.CONTENT_END, 30).check()
    work.dual_json("control/paired_pilot_result.json", result)
    return result


def verify_qualification_exit(digest: str, store: Receipts) -> dict[str, Any]:
    evidence = qualification_evidence(store)
    root = CONTROL / "closed"
    closed = []
    for report in sorted(io(root).glob("*.json")):
        row = read(report)
        if row["row"]["stage"] not in ("qualification", "q_eval"):
            continue
        if row["exit_code"] != 0 or row["manifest_sha256"] != digest:
            raise Refused(f"failed or unrelated P3 qualification closure: {report.name}")
        native_record = Path(row["directory"]) / "closed.json"
        if sha(native_record) != row["closed_sha256"]:
            raise Refused("P3 native closure hash mismatch")
        if read(native_record)["all_job_processes_exited"] is not True:
            raise Refused("P3 native Job did not close")
        closed.append(row)
    expected = {work.unit_key(row) for row in (*work.Q_ORDER, *Q_EVAL)}
    seen = {work.unit_key(row["row"]) for row in closed}
    if seen != expected or len(closed) != len(expected) + 2:
        raise Refused("P3 qualification lacks the complete native closure set")
    lock = CONTROL / "controller.lock"
    census = verify_exit(
        [CONTROL / "process" / row["attempt"] for row in closed],
        [{"path": str(lock), "sha256": sha(lock)}],
    )
    if census["status"] != "PASS":
        raise Refused("P3 qualification processes have not fully exited")
    result = {**evidence, "native_exit": census, "native_jobs": len(closed)}
    exit_path = "control/qualification_exit.json"
    work.dual_json(exit_path, result)
    inputs.check_output(exit_path)
    return result


def _worker(digest: str, attempt: str) -> dict[str, Any]:
    if REPO != (ROOT / "source").resolve():
        raise Refused("P3 child must run from the verified frozen primary source")
    if len(attempt) != 32 or any(c not in "0123456789abcdef" for c in attempt):
        raise Refused("invalid P3 attempt identity")
    inputs.reopen(digest)
    path = f"control/dispatch/{attempt}.json"
    inputs.check_output(path)
    event = read(ROOT / path)
    row, mode = event["row"], event["mode"]
    _registered(CONTROL, digest, row, mode, attempt)
    return work.execute(
        _store(digest),
        row,
        attempt,
        Deadline(min(inputs.COMPUTE_END, event["cutoff"])),
        Deadline(min(inputs.COMPUTE_END, event["save_end"])),
        mode=mode,
    )


def status(store: Receipts) -> dict[str, Any]:
    def committed(row: dict[str, Any]) -> bool:
        key = work.unit_key(row)
        if not io(store.primary / "receipts" / f"{key}.json").is_file():
            return False
        store.reference(key, row)
        return True

    return {
        "task": spec.MIDTERM_TASK,
        "manifest_sha256": store.manifest_sha256,
        "qualification_units": sum(map(committed, work.Q_ORDER)),
        "qualification_eval_blocks": sum(map(committed, Q_EVAL)),
        "train_updates": sum(map(committed, training_units())),
        "endpoints": sum(map(committed, endpoint_units())),
        "dev_games": 4 * sum(map(committed, dev_units())),
        "physical_counts": {
            stage: len(list(io(ROOT / f"physical/{stage}").glob("*.json")))
            for stage in spec.MIDTERM_CAPS
        },
        "paired_result": io(CONTROL / "paired_pilot_result.json").is_file(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "preflight",
            "freeze",
            "qualify",
            "verify-qualification-exit",
            "run",
            "status",
            "_worker",
        ),
    )
    parser.add_argument("--manifest-sha")
    parser.add_argument("--attempt")
    parser.add_argument("--admission", type=Path)
    args = parser.parse_args()
    if args.command == "preflight":
        result = inputs.input_inventory()
    elif args.command == "freeze":
        Deadline(inputs.COMPUTE_END).check()
        with controller_lock(CONTROL):
            result = inputs.freeze(REPO)
    elif args.command == "_worker":
        result = _worker(args.manifest_sha, args.attempt)
    else:
        value, digest = inputs.reopen(args.manifest_sha)
        store = _store(digest)
        if args.command == "status":
            result = status(store)
        elif args.command == "verify-qualification-exit":
            result = verify_qualification_exit(digest, store)
        else:
            if not args.manifest_sha or not args.admission:
                parser.error("native dispatch requires --manifest-sha and --admission")
            inputs.confirm(value)
            admission = _admission(args.admission, digest)
            with controller_lock(CONTROL):
                work.dual_json("control/resource_admission.json", admission)
                if args.command == "qualify":
                    result = qualification(digest, store)
                else:
                    result = run_pilot(digest, store)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
