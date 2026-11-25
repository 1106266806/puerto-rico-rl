"""Reconstruct the sealed assessment from F after validating native dispatch order."""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import (
    Deadline,
    Refused,
    checked,
    copy_verified,
    encoded,
    publish,
    read,
    sha,
)
from experiment_ops.native import verify_exit
from finite_search import midterm_role_q_collect as collect
from finite_search import multi_expert_role_value as control
from finite_search import multi_expert_role_value_advice as advice
from finite_search import multi_expert_role_value_eval as evaluation
from finite_search.midterm_role_q import INTERRUPTED
from finite_search.midterm_role_q_eval import TABLES

Row = dict[str, Any]
FILETIME_OFFSET = 116444736000000000


def _receipt_times(m: Row, key: str) -> list[int]:
    d = Path(m["primary"]) / "main" / key / "receipt.json"
    f = Path(m["backup"]) / "main" / key / "receipts" / (sha(d) + ".json")
    checked(f, sha(d))
    return [path.stat().st_mtime_ns for path in (d, f)]


def _chronology(m: Row, seal: Row) -> Row:
    primary, backup = Path(m["primary"]), Path(m["backup"])
    release_f = evaluation.committed_files(m, control.RELEASE_KEY, ("data.json",))["data.json"]
    release = read(release_f)
    if (
        release["binding"] != m["binding"]
        or release["stage"] != "holdout-labels"
        or release["ordinal"] != 0
        or release["seal_sha256"] != seal["seal_sha256"]
    ):
        raise Refused("release is not bound to the first sealed holdout dispatch")
    attempts = sorted((primary / "control/attempts").glob("holdout-labels-000-*.json"))
    outcomes = sorted((primary / "control/native").glob("holdout-labels-000-*.json"))
    if len(attempts) != 1 or len(outcomes) != 1:
        raise Refused("ambiguous first holdout attempt inventory")
    attempt = attempts[0]
    attempt_f = checked(backup / attempt.relative_to(primary), sha(attempt))
    first = read(attempt)
    if first != {
        "stage": "holdout-labels",
        "ordinal": 0,
        "cutoff": first["cutoff"],
        "seal_sha256": seal["seal_sha256"],
    }:
        raise Refused("native ticket differs from the release")
    outcome = read(checked(outcomes[0], sha(backup / outcomes[0].relative_to(primary))))
    launch = Path(outcome["directory"]) / "launch.json"
    launch_f = checked(backup / "native" / launch.parent.name / launch.name, sha(launch))
    row = read(launch_f)
    actor_started = (int(row["created_ticks"]) - FILETIME_OFFSET) * 100
    if (
        outcome["exit_code"] != 0
        or row["cutoff"] != first["cutoff"]
        or row["command"][-5] != str(primary / "control/manifest.json")
        or row["command"][-4] != m["binding"]
        or row["command"][-2:] != ["holdout-labels", "0"]
    ):
        raise Refused("first native launch differs from the bound dispatched unit")
    sealed = max(_receipt_times(m, control.SEAL_KEY))
    released = _receipt_times(m, control.RELEASE_KEY)
    dispatched = release["dispatched_at_ns"]
    tickets = [path.stat().st_mtime_ns for path in (attempt, attempt_f)]
    if not (
        sealed
        < dispatched
        <= min(released)
        <= max(released)
        <= min(tickets)
        <= max(tickets)
        < actor_started
    ):
        raise Refused("native UTC creation time and durable D/F receipts do not agree")
    release_d = primary / "main" / control.RELEASE_KEY / "data.json"
    return {
        "seal_committed_ns": sealed,
        "admission_requested_ns": dispatched,
        "admission_receipt_ns": released,
        "native_ticket_ns": tickets,
        "native_created_ns": actor_started,
        "release_payload_mtime_minus_requested_ns": release_d.stat().st_mtime_ns - dispatched,
        "first_native_ticket_sha256": sha(attempt),
        "first_native_launch_sha256": sha(launch),
    }


def _check(m: Row) -> Row:
    primary, backup = Path(m["primary"]), Path(m["backup"])
    lock = primary / "control/controller.lock"
    host = verify_exit([primary / "native"], [{"path": str(lock), "sha256": sha(lock)}])
    if host["status"] != "PASS":
        raise Refused("a registered process still owns the experiment")
    cases = m["design"]["plans"]["HOLDOUT"]
    seal = control._holdout_seal(m)
    timeline = _chronology(m, seal)
    expected = {(case["root_id"], str(rep)) for case in cases for rep in range(advice.REPEATS)}
    for root in (primary, backup):
        actual = {
            (path.parent.parent.name, path.parent.name)
            for path in (root / "main/label-runs/HOLDOUT").glob("*/*/data.json")
        }
        if actual != expected:
            raise Refused("holdout receipt inventory differs from the frozen split")

    def root_reader(case: Row) -> Row:
        descriptor = advice.collection_case(case)
        key = collect.root_key(descriptor)
        files = evaluation.committed_files(m, key, ("blind.json", "source.json"))
        if read(files["source.json"])["descriptor"] != descriptor:
            raise Refused("holdout source descriptor differs from the frozen split")
        return read(files["blind.json"])

    def repeat_reader(case: Row, rep: int) -> Row:
        key = collect.batch_key(case, rep)
        files = evaluation.committed_files(m, key, ("data.json",))
        path = files["data.json"]
        if path.stat().st_mtime_ns < timeline["native_created_ns"]:
            raise Refused("holdout label payload precedes the first native launch")
        return read(path)

    result = evaluation.evaluate_holdout(
        seal,
        cases,
        design_sha256=m["design_sha256"],
        read_root=root_reader,
        read_repeat=repeat_reader,
    )
    summ = evaluation.committed_files(m, "summary", ("data.json",))["data.json"]
    if encoded(result) != summ.read_bytes():
        raise Refused("cold holdout reconstruction differs from the published result")
    sample = m["design"]["plans"]["QUAL"] + [
        next(case for case in cases if case["table_id"] == table) for table in TABLES
    ]
    replays = [
        collect.verify_cold(m, advice.collection_case(case), 0, Deadline(time.time() + 90, 90))
        for case in sample
    ]
    native = list((primary / "control/native").glob("*.json"))
    for path in native:
        record = read(checked(backup / "control/native" / path.name, sha(path)))
        d = Path(record["directory"])
        f = backup / "native" / d.name
        for name, field in (
            ("closed.json", "closed_sha256"),
            ("stdout.log", "stdout_sha256"),
            ("stderr.log", "stderr_sha256"),
        ):
            checked(d / name, record[field])
            checked(f / name, record[field])
        expected_code = INTERRUPTED if record["stage"] == "qualify-interrupt" else 0
        if record["exit_code"] != expected_code:
            raise Refused(f"unexpected completed native exit: {path}")
    counts = {}
    for split, plan in m["design"]["plans"].items():
        batches = list((backup / "main/label-runs" / split).glob("*/*/data.json"))
        if len(batches) != len(plan) * advice.REPEATS:
            raise Refused(f"label inventory differs from plan: {split}")
        counts[split] = {
            "roots": len(plan),
            "worlds": len(batches),
            "terminal_continuations": sum(len(read(path)["labels"]) for path in batches),
        }
    return {
        "status": "PASS",
        "protocol": control.PROTOCOL,
        "manifest_sha256": m["binding"],
        "summary_sha256": sha(summ),
        "holdout_seal_sha256": seal["seal_sha256"],
        "timeline": timeline,
        "native_receipts_verified": len(native),
        "holdout_payloads_verified": len(expected),
        "f_only_replay_samples": replays,
        "counts": counts,
        "host_exit": host,
        "verifier_sha256": sha(Path(__file__)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    manifest = control._bind(args.manifest, args.sha256)
    report = _check(manifest)
    if args.write:
        path = (
            Path(manifest["primary"]) / "control" / f"outcome-reconstruction-{time.time_ns()}.json"
        )
        publish(path, report)
        mirror = Path(manifest["backup"]) / path.relative_to(Path(manifest["primary"]))
        print({"witness": str(path), "sha256": copy_verified(path, mirror)})
    print(report)


if __name__ == "__main__":
    main()
