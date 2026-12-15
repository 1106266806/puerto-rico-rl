"""Bounded runner for additional independent trials without mutating the frozen launch code."""

import subprocess
import sys
import time

from n09_random_evolver import require
from sprint_core import END, FILES, ROOT, RUN, guard, pilot, setup, store


def launch() -> None:
    """Enclose this task's subprocess tree in a private kill-on-close Windows Job."""
    from experiment_ops.native import Job, controller_lock

    names = {
        "arena",
        "preference",
        "evidence",
        "intervene",
        "probe",
        "calibrate",
        "crosscheck",
        "robust",
    }
    label = sys.argv[1]
    require(label in names, "unknown stage")
    path = "scripts/sprint_" + label + ".py"
    guard()
    pilot.source(ROOT, FILES + ["scripts/sprint_followup.py", path])
    setup(label in {"preference", "intervene", "probe", "calibrate"})
    root = store.ROOTS[1] / RUN / "control" / label
    with controller_lock(root):
        start = time.time()
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", path, *sys.argv[2:]],
                cwd=ROOT,
                creationflags=0x00000004,
            )
            job.resume(proc)
            stop = time.monotonic() + END - start
            while proc.poll() is None:
                if time.time() >= END or time.monotonic() >= stop:
                    raise TimeoutError("external cutoff")
                time.sleep(0.25)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            job.close()
            if proc is not None:
                code = proc.wait(timeout=5)
                store.record(
                    f"control/{label}/{int(start * 1000)}",
                    dict(
                        command=sys.argv[1:],
                        started=start,
                        finished=time.time(),
                        exit_code=code,
                        closed=True,
                    ),
                )
                print(label, "exit", code, "seconds", round(time.time() - start), flush=True)
        raise SystemExit(code)


if __name__ == "__main__":
    launch()
