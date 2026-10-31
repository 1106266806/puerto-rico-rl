"""Native owner-death, bounded worker exit, and cold restore rehearsals."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import read

from scripts.p2_diag import CONTROL, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.training_process_safety import identity


def main():
    m = manifest()
    base = CONTROL / "qualification/native04"
    cutoff = m["window"]["compute_end"]
    commands = [
        ("A_export", ["scripts/p2_diag_qualify.py", "export", "A"]),
        ("A_restore", ["scripts/p2_diag_qualify.py", "restore", "A"]),
        ("B_export", ["scripts/p2_diag_qualify.py", "export", "B"]),
        ("B_restore", ["scripts/p2_diag_qualify.py", "restore", "B"]),
        ("B_four_seats", ["scripts/p2_diag.py", "block", "--condition", "B_final_sample"]),
        ("E6_four_seats", ["scripts/p2_diag.py", "block", "--condition", "E6"]),
    ]
    results = {}
    for key, argv in commands:
        inherited = CONTROL / "qualification/native03" / key
        if (inherited / "monitor_result.json").exists():
            prior = read(inherited / "monitor_result.json")
            if prior["status"] != "PASS" or prior["result"]["exit_code"] != 0:
                raise RuntimeError("cannot inherit failed native qualification")
            results[key] = dict(
                inherited_from=str(inherited), native=prior["result"], monitor=audit(inherited)
            )
            continue
        result = run([sys.executable, *argv], base / key, cutoff, 420)
        if result["exit_code"] != 0:
            raise RuntimeError(key + " failed")
        results[key] = dict(native=result, monitor=audit(base / key))
    # Actual child exits, with no scientific work or fake failure receipt.
    result = run([sys.executable, "-c", "raise SystemExit(7)"], base / "worker_exit", cutoff, 10)
    if result["exit_code"] != 7:
        raise RuntimeError("worker exit was not detected")
    results["worker_exit"] = result
    # A real owner is terminated: its Win32 Job must reclaim the sleeping child.
    root = base / "owner_death"
    args = [
        sys.executable,
        "scripts/p2_diag_monitor.py",
        "--cutoff",
        str(cutoff),
        "--maximum",
        "60",
        str(root),
        sys.executable,
        "-c",
        "import time; time.sleep(50)",
    ]
    with (
        (base / "owner_stdout.log").open("xb") as out,
        (base / "owner_stderr.log").open("xb") as err,
    ):
        child = subprocess.Popen(args, cwd=ROOT, stdout=out, stderr=err, creationflags=0x08000000)
        until = time.monotonic() + 15
        while not list((root / "monitor").glob("*.json")) or not list(
            (root / "native_scope").glob("command_*/launch.json")
        ):
            if child.poll() is not None or time.monotonic() > until:
                raise RuntimeError("owner rehearsal did not initialize")
            time.sleep(0.1)
        own = read(root / "identity.json")
        pid = int(own["pid"])
        ticks = int(own["created_ticks"])
        actual = identity(pid)
        if actual is None or actual.created_ticks != ticks:
            raise ValueError("owner identity conflict")
        targets = [read(p) for p in (root / "native_scope").glob("command_*/launch.json")]
        psutil.Process(pid).terminate()
        child.wait(timeout=10)
    time.sleep(0.5)
    for target in targets:
        actual = identity(target["pid"])
        if actual is not None and actual.created_ticks == int(target["created_ticks"]):
            raise RuntimeError("Job child survived owner death")
    evidence = audit(root)
    gap = time.monotonic() - evidence["last_monotonic"]
    if gap > 5:
        raise RuntimeError("owner-death tail evidence exceeds 5s bound")
    results["owner_death"] = dict(
        status="PASS", owner=own, targets=targets, tail_seconds=gap, durable=evidence
    )
    put(m, "qualification/native_rehearsal04.json", dict(status="PASS", results=results))
    print(json.dumps(dict(status="PASS", cases=list(results))), flush=True)


if __name__ == "__main__":
    main()
