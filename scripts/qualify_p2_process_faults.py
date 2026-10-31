"""Actual P2 worker lifecycle faults and non-mutating clock/lock fixtures."""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import Deadline, publish  # noqa: E402

from puerto_rico.rl import expert_pool_p2_train as runtime  # noqa: E402
from puerto_rico.rl.expert_pool_p2 import seed  # noqa: E402
from scripts.expert_pool_p2 import CONTROL, context  # noqa: E402
from scripts.night_recovery import RecoveryBlocked, exclusive  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "case",
        choices=(
            "worker-exit",
            "ipc-timeout",
            "partial-start",
            "owner-exit",
            "clock-lock",
            "native-cutoff",
        ),
    )
    parser.add_argument("session")
    args = parser.parse_args()
    m = context("qualification")
    directory = CONTROL / "revision03/process_faults" / args.session
    directory.mkdir(parents=True, exist_ok=True)
    if args.case == "native-cutoff":
        from experiment_ops.core import Refused, read
        from experiment_ops.native import run

        started = time.monotonic()
        try:
            run(
                [sys.executable, "-c", "import time;time.sleep(30)"],
                ROOT,
                directory / "cutoff",
                time.time() + 1,
                1,
            )
        except Refused:
            pass
        else:
            raise AssertionError("real native timeout not reached")
        closures = list((directory / "cutoff").glob("command_*/closed.json"))
        assert len(closures) == 1
        closed = read(closures[0])
        assert closed["all_job_processes_exited"] and "TimeoutError" in closed["error"]
        assert time.monotonic() - started < 15
        publish(directory / "native-cutoff.json", {"status": "PASS", "closed": str(closures[0])})
        return
    if args.case == "clock-lock":
        from experiment_ops import core

        original = core.time
        clock = {"wall": 100.0, "mono": 0.0}
        core.time = SimpleNamespace(time=lambda: clock["wall"], monotonic=lambda: clock["mono"])
        try:
            lease = Deadline(110.0, 10)
            clock.update(wall=90.0, mono=10.0)
            try:
                lease.check()
            except TimeoutError:
                pass
            else:
                raise AssertionError("clock rollback returned unit budget")
            clock.update(wall=100.0, mono=0.0)
            forward = Deadline(110.0, 10)
            clock.update(wall=111.0, mono=1.0)
            try:
                forward.check()
            except TimeoutError:
                pass
            else:
                raise AssertionError("clock jump exceeded absolute deadline")
        finally:
            core.time = original
        with exclusive(directory / "scope.lock"):
            try:
                with exclusive(directory / "scope.lock"):
                    raise AssertionError("duplicate controller lock acquired")
            except (OSError, RecoveryBlocked):
                pass
        publish(directory / "clock-lock.json", {"status": "PASS", "system_clock_changed": False})
        return
    if args.case == "partial-start":
        original = runtime.mp.get_context
        real = original("spawn")
        starts = []

        class Context:
            Pipe = staticmethod(real.Pipe)

            @staticmethod
            def Process(*a, **kw):
                if starts:
                    raise OSError("injected second worker creation failure")
                process = real.Process(*a, **kw)
                starts.append(process)
                return process

        runtime.mp.get_context = lambda _: Context()
        try:
            try:
                runtime.Workers(Path(m["experts"]), seed("fault", args.session))
            except OSError:
                pass
            else:
                raise AssertionError("partial startup failure not injected")
        finally:
            runtime.mp.get_context = original
        if any(process.is_alive() for process in starts):
            raise AssertionError("partially constructed worker leaked")
        publish(directory / "partial-start.json", {"status": "PASS"})
        return
    workers = runtime.Workers(Path(m["experts"]), seed("fault", args.session))
    try:
        workers.exchange("frame")
        if args.case == "owner-exit":
            publish(
                directory / "owner-ready.json",
                {"pid": os.getpid(), "children": [process.pid for process in workers.processes]},
            )
            os._exit(17)
        if args.case == "worker-exit":
            workers.processes[0].terminate()
            workers.processes[0].join(timeout=3)
        else:
            psutil.Process(workers.processes[0].pid).suspend()
        started = time.monotonic()
        try:
            workers.exchange("snapshot", timeout=1)
        except RuntimeError:
            pass
        else:
            raise AssertionError("worker failure not rejected")
        assert time.monotonic() - started < 5
    finally:
        workers.close()
    assert not any(process.is_alive() for process in workers.processes)
    assert not mp.active_children()
    publish(directory / (args.case + ".json"), {"status": "PASS"})


if __name__ == "__main__":
    main()
