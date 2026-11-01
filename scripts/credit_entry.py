"""Public credit computation gate; metadata checks happen before importing Torch."""

# ruff: noqa: E402
from __future__ import annotations

import os
import runpy
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read, sha

from scripts.credit_ops import CONTROL, check_freeze, manifest


def main():
    started = time.perf_counter()
    mode, group = sys.argv[1:3]
    m = manifest()
    if time.time() >= m["window"]["compute_end"] - 120:
        raise TimeoutError("credit public entry compute cutoff")
    if mode in ("train", "eval"):
        check_freeze()
        admission = read(CONTROL / "production_admission.json")
        if admission["status"] != "PASS" or admission["execution_sha256"] != sha(
            CONTROL / "execution.json"
        ):
            raise ValueError("credit public entry production not admitted")
        if admission["heartbeat_sha256"] != sha(CONTROL / "heartbeat_trigger.json"):
            raise ValueError("credit public entry heartbeat identity changed")
    else:
        if read(CONTROL / "precheck.json")["status"] != "PASS":
            raise ValueError("credit qualification inputs not admitted")
    session = sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else "production"
    status = "FAIL"
    try:
        if mode == "eval":
            from scripts.credit_evaluation import evaluate

            evaluate(group, qualification=False)
        else:
            sys.argv[0] = str(ROOT / "scripts/credit_work.py")
            runpy.run_path(sys.argv[0], run_name="__main__")
        status = "PASS"
    finally:
        if time.time() < m["window"]["writer_end"]:
            value = dict(
                status=status,
                mode=mode,
                group=group,
                pid=os.getpid(),
                seconds=time.perf_counter() - started,
                wrapper_sha256=sha(Path(__file__)),
            )
            publish(
                CONTROL / "entry_attempts" / f"{mode}_{group}_{session}_{uuid.uuid4().hex}.json",
                value,
            )
            summary = CONTROL / "entry_receipts" / f"{mode}_{group}_{session}.json"
            if status == "PASS":
                if summary.exists():
                    old = read(summary)
                    if (old["status"], old["mode"], old["group"], old["wrapper_sha256"]) != (
                        "PASS",
                        mode,
                        group,
                        value["wrapper_sha256"],
                    ):
                        raise ValueError("conflicting public entry receipt")
                else:
                    publish(summary, value)


if __name__ == "__main__":
    main()
