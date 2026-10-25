"""Deterministic real-process publication races against frozen and repaired registrars."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from typing import Any

import pytest
from scripts import training_process_safety as native
from scripts.f41_maintenance import JobScope, _process_handle
from scripts.f55_context import read
from scripts.f55_native import capture_command, exit_population, register
from scripts.f55_protocol import env, publish, sha
from scripts.training_runtime_safety import ProcessIdentity

from f55_registration_repair import entry, policy
from f55_registration_repair.test_entry import wait

ORIGINAL_SHA = "BD0ADFB433063FCD37022157500FFF3F3F28F61B88125A7314C7DD9C2D248E85"
TARGET_CODE = (
    "import os,time;"
    "from scripts import training_process_safety as n;"
    "from scripts.f55_native import register;"
    "from scripts.f55_deadline import arm_native_deadline;"
    "register(n.identity(os.getpid()),'REGFIX01/race_target');"
    "arm_native_deadline(time.time()+45);time.sleep(40)"
)


def run_race(original: bool, writers: int, conflicting_winner: bool = False) -> dict[str, Any]:
    scope = policy.CONTROL / "development" / ("r_" + uuid.uuid4().hex[:8])
    scope.mkdir(parents=True)
    # Production already has its native registry before the observer/driver race.
    (scope / "native").mkdir()
    owner = native.identity(os.getpid())
    assert owner is not None
    job = JobScope()
    processes: list[subprocess.Popen[bytes]] = []
    identities: set[ProcessIdentity] = set()
    streams: list[Any] = []
    started = time.time()

    def start(command: list[str], label: str) -> tuple[subprocess.Popen[bytes], ProcessIdentity]:
        stream = (scope / (label + ".log")).open("xb")
        streams.append(stream)
        process = subprocess.Popen(
            command,
            cwd=policy.WORKSPACE,
            env=env(),
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW | 4,
        )
        processes.append(process)
        ticks = native._ticks(native._kernel(), _process_handle(process))
        assert ticks is not None
        identity = ProcessIdentity(process.pid, ticks)
        identities.add(identity)
        register(identity, "REGFIX01/" + label, owner)
        job.assign_and_resume(process)
        publish(
            scope / "processes" / (label + ".json"),
            dict(
                pid=identity.pid,
                created_ticks=identity.created_ticks,
                assigned_suspended_before_resume=True,
                owner_pid=owner.pid,
                owner_ticks=owner.created_ticks,
            ),
        )
        return process, identity

    try:
        _, target = start([sys.executable, "-B", "-c", TARGET_CODE], "target")
        module_name = "f55_continuation.entry" if original else "f55_registration_repair.entry"
        source = policy.WORKSPACE / (module_name.replace(".", "/") + ".py")
        expected = ORIGINAL_SHA if original else sha(source)
        assert sha(source) == expected
        worker_processes = []
        for slot in range(writers):
            process, _ = start(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "f55_registration_repair.race_child",
                    module_name,
                    str(scope),
                    str(slot),
                    str(target.pid),
                    str(target.created_ticks),
                    expected,
                ],
                f"writer_{slot}",
            )
            worker_processes.append(process)
        ready = [wait(scope / f"ready_{slot}.json", 30) for slot in range(writers)]
        assert all(v["absent_after_check"] for v in ready)
        record = scope / "native" / f"{target.pid}_{target.created_ticks}.json"
        publish(scope / "release.json", dict(at=time.time(), real_writers=writers))
        link_ready = [wait(scope / f"link_ready_{slot}.json", 30) for slot in range(writers)]
        assert all(v["real_temporary_file_fsynced"] for v in link_ready)
        before = None
        if conflicting_winner:
            publish(
                record,
                dict(
                    pid=target.pid,
                    created_ticks=target.created_ticks + 1,
                    purpose="conflicting_winner",
                ),
            )
            before = sha(record)
        publish(scope / "link_release.json", dict(at=time.time(), real_writers=writers))
        codes = [process.wait(timeout=30) for process in worker_processes]
        assert all(
            native._kernel().WaitForSingleObject(_process_handle(p), 0) == 0
            for p in worker_processes
        )
        results = [read(scope / f"result_{slot}.json") for slot in range(writers)]
        assert all(v["paused_after_absence_check"] for v in results)
        if conflicting_winner:
            assert codes == [11] * writers
            assert all(v["error_type"] == "RuntimeError" for v in results)
            assert sha(record) == before
        elif original:
            assert sorted(codes) == [0, 11]
            failures = [v for v in results if v["status"] == "REJECTED"]
            assert len(failures) == 1
            assert failures[0]["error_type"] == "FileExistsError"
            assert failures[0]["winerror"] == 183
        else:
            assert codes == [0] * writers, results
        if not conflicting_winner:
            winner = read(record)
            assert (winner["pid"], winner["created_ticks"]) == (target.pid, target.created_ticks)
            assert winner["purpose"] in {f"writer_{slot}" for slot in range(writers)}
            first_sha = sha(record)
            if not original:
                previous = entry.ENGINEERING
                try:
                    entry.ENGINEERING = scope
                    entry.register(target, "later_observer", owner)
                finally:
                    entry.ENGINEERING = previous
                assert sha(record) == first_sha
        result = dict(
            status="PASS",
            original=original,
            writers=writers,
            conflicting_winner=conflicting_winner,
            results=results,
            record_sha256=sha(record),
            source_sha256=expected,
            wall_seconds=time.time() - started,
            scientific_samples=0,
        )
        publish(scope / "result.json", result)
        if conflicting_winner:
            record.rename(scope / "conflicting_winner.raw")
        return result
    finally:
        job.close(time.time() + 8)
        for process in processes:
            process.wait(timeout=5)
            assert native._kernel().WaitForSingleObject(_process_handle(process), 0) == 0
        for stream in streams:
            stream.close()
        proof = exit_population(identities)
        publish(scope / "native_exit.json", proof)


@pytest.mark.parametrize("round_number", range(10))
def test_frozen_original_real_two_writer_race_reproduces_183(round_number: int) -> None:
    result = run_race(True, 2)
    assert result["original"] is True


@pytest.mark.parametrize("writers", [2, 3])
@pytest.mark.parametrize("round_number", range(10))
def test_repair_real_concurrent_publication_preserves_winner(
    writers: int, round_number: int
) -> None:
    result = run_race(False, writers)
    assert result["writers"] == writers


def test_real_race_conflicting_winner_rejects_both_without_overwrite() -> None:
    run_race(False, 2, True)


@pytest.mark.parametrize("kind", ["pid", "ticks", "float", "string", "bool", "missing", "json"])
def test_existing_local_record_strict_identity_and_corruption_reject(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = policy.CONTROL / "development" / ("bad_" + uuid.uuid4().hex[:8])
    own = native.identity(os.getpid())
    assert own is not None
    path = scope / "native" / f"{own.pid}_{own.created_ticks}.json"
    value: dict[str, Any] = dict(pid=own.pid, created_ticks=own.created_ticks)
    if kind == "pid":
        value["pid"] += 1
    elif kind == "ticks":
        value["created_ticks"] += 1
    elif kind == "float":
        value["created_ticks"] = float(own.created_ticks)
    elif kind == "string":
        value["created_ticks"] = str(own.created_ticks)
    elif kind == "bool":
        value["pid"] = True
    elif kind == "missing":
        value.pop("created_ticks")
    if kind == "json":
        path.parent.mkdir(parents=True)
        path.write_bytes(b"{invalid")
    else:
        publish(path, value)
    before = sha(path)
    monkeypatch.setattr(entry, "ENGINEERING", scope)
    with pytest.raises((RuntimeError, ValueError)):
        entry.register(own, "must_not_replace_invalid_record")
    assert sha(path) == before
    # Invalid fixture data is not a real native registration. Keep raw bytes outside
    # the scanner's native directory after checking rejection, so final proof remains strict.
    destination = scope / "invalid_record.raw"
    path.rename(destination)
    publish(
        scope / "rejection_evidence.json",
        dict(kind=kind, raw_sha256=before, preserved_raw=str(destination), scientific_samples=0),
    )


@pytest.mark.parametrize("mode", ["launch", "driver", "observer", "guardian", "request", "stage"])
def test_scientific_cli_is_disabled_before_any_dispatch(mode: str) -> None:
    environment = env()
    for key in list(environment):
        if key.startswith("F55_CONT_FIXTURE"):
            environment.pop(key)
    claim = policy.CONTROL / "launch_claim.json"
    assert not claim.exists()
    code, _, stderr = capture_command(
        [sys.executable, "-B", "-m", "f55_registration_repair.entry", mode],
        15,
        environment,
    )
    assert code != 0 and b"scientific launch is not authorized" in stderr
    assert not claim.exists()
