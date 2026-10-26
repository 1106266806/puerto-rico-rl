"""Actual native ownership, process death, deadline and loopback timeout cases."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from ops_reliability.common import EVIDENCE, ROOT, bound_environment, read
from ops_reliability.verification import native_snapshot
from scripts import training_process_safety as native
from scripts.night_process import run_tree
from scripts.training_runtime_safety import ProcessIdentity


def test_full_host_snapshot_has_pid4_and_native_self() -> None:
    population, evidence = native_snapshot()
    own = native.identity(os.getpid())
    assert own is not None and population[own.pid] == own.created_ticks
    assert 4 in population and evidence["self_GetProcessTimes_match"]


def test_real_native_timeout_closes_job_and_preserves_log(tmp_path: Path) -> None:
    with pytest.raises(TimeoutError):
        run_tree(
            [sys.executable, "-c", "import time;time.sleep(60)"],
            ROOT,
            tmp_path / "timeout",
            time.time() + 0.25,
            bound_environment(),
        )
    launch = read(tmp_path / "timeout/launch.json")
    assert native.identity(launch["pid"]) != ProcessIdentity(launch["pid"], launch["created_ticks"])
    assert read(tmp_path / "timeout/closed.json")["all_job_processes_exited"]


def test_observer_death_reaps_private_job_but_sibling_survives(tmp_path: Path) -> None:
    child_code = (
        "from ops_reliability.common import register;register('death_fixture_worker');"
        "import time;time.sleep(60)"
    )
    observer_code = (
        "from pathlib import Path;import sys,time;"
        "from ops_reliability.common import register,ROOT,bound_environment;"
        "from scripts.night_process import run_tree;register('death_fixture_observer');"
        "run_tree([sys.executable,'-B','-c',sys.argv[2]],ROOT,Path(sys.argv[1]),"
        "time.time()+40,bound_environment())"
    )
    observer = subprocess.Popen(
        [sys.executable, "-B", "-c", observer_code, str(tmp_path / "owned"), child_code],
        env={**os.environ, **bound_environment()},
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    sibling = subprocess.Popen(
        [sys.executable, "-B", "-c", child_code],
        env={**os.environ, **bound_environment()},
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        cutoff = time.monotonic() + 20
        while not (tmp_path / "owned/launch.json").exists():
            assert observer.poll() is None
            if time.monotonic() >= cutoff:
                raise TimeoutError("observer initialization timed out")
            time.sleep(0.01)
        launch = read(tmp_path / "owned/launch.json")
        marker = EVIDENCE / "native" / f"{launch['pid']}_{launch['created_ticks']}.json"
        while not marker.exists():
            if time.monotonic() >= cutoff:
                raise TimeoutError("child never reached its post-resume registration")
            time.sleep(0.01)
        observer.kill()
        observer.wait(timeout=5)
        cutoff = time.monotonic() + 5
        expected = ProcessIdentity(launch["pid"], launch["created_ticks"])
        while native.identity(expected.pid) == expected:
            if time.monotonic() >= cutoff:
                raise TimeoutError("private Job child survived observer death")
            time.sleep(0.02)
        assert sibling.poll() is None
    finally:
        for process in (observer, sibling):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def test_real_loopback_network_timeout_is_bounded(tmp_path: Path) -> None:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    server.settimeout(5)
    address = server.getsockname()

    def stall() -> None:
        try:
            connection, _ = server.accept()
            with connection:
                connection.recv(4096)
                time.sleep(1.5)
        finally:
            server.close()

    thread = threading.Thread(target=stall, daemon=True)
    thread.start()
    code = (
        "import urllib.request,socket;"
        f"url='http://127.0.0.1:{address[1]}/';"
        "\ntry: urllib.request.urlopen(url,timeout=.2)\n"
        "except (TimeoutError,socket.timeout): print('BOUNDED_NETWORK_FAILURE')\n"
        "else: raise RuntimeError('expected stalled loopback response')\n"
    )
    try:
        result = run_tree(
            [sys.executable, "-B", "-c", code],
            ROOT,
            tmp_path / "network",
            time.time() + 15,
            bound_environment(),
        )
        assert result == 0
        assert "BOUNDED_NETWORK_FAILURE" in (tmp_path / "network/stdout.log").read_text()
    finally:
        thread.join(timeout=5)
        assert not thread.is_alive()


def test_source_rejection_does_not_create_launch_claim(tmp_path: Path) -> None:
    from ops_reliability.common import publish, sha
    from ops_reliability.entry import run_layer

    manifest = tmp_path / "manifest.json"
    publish(
        manifest,
        {
            "protocol": "OPS_RELIABILITY_01",
            "source_hashes": {},
            "qualification_status": "DEVELOPMENT",
        },
    )
    with pytest.raises(ValueError, match="qualification"):
        run_layer("run", manifest, sha(manifest))


def test_subprocess_exit_seven_is_not_retried(tmp_path: Path) -> None:
    code = run_tree(
        [sys.executable, "-c", "raise SystemExit(7)"],
        ROOT,
        tmp_path / "exit7",
        time.time() + 10,
        bound_environment(),
    )
    assert code == 7
    assert read(tmp_path / "exit7/closed.json")["all_job_processes_exited"]
    assert len(list(tmp_path.glob("exit7/launch.json"))) == 1


def test_native_creation_ticks_are_json_integers_not_float(tmp_path: Path) -> None:
    run_tree(
        [sys.executable, "-c", "pass"],
        ROOT,
        tmp_path / "identity",
        time.time() + 10,
        bound_environment(),
    )
    row = json.loads((tmp_path / "identity/launch.json").read_bytes())
    assert type(row["created_ticks"]) is int
    assert row["created_ticks"] > 2**53


def test_initialization_watchdog_stops_unknown_hung_import(tmp_path: Path) -> None:
    code = "from ops_reliability.initialization import arm;import time;arm(.1);time.sleep(60)"
    result = run_tree(
        [sys.executable, "-B", "-c", code],
        ROOT,
        tmp_path / "initialization",
        time.time() + 10,
        bound_environment(),
    )
    assert result == 124
    assert read(tmp_path / "initialization/closed.json")["all_job_processes_exited"]


def test_unit_watchdog_stops_hung_computation(tmp_path: Path) -> None:
    code = (
        "from ops_reliability.units import hard_unit;import time;"
        "\nwith hard_unit(.1): time.sleep(60)\n"
    )
    result = run_tree(
        [sys.executable, "-B", "-c", code],
        ROOT,
        tmp_path / "unit",
        time.time() + 10,
        bound_environment(),
    )
    assert result == 124
    assert read(tmp_path / "unit/closed.json")["all_job_processes_exited"]
