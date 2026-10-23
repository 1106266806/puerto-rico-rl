"""Read-only F55 inspection; --record writes only append-only observations."""

from __future__ import annotations

import argparse
import json
import time

from scripts.f55_context import DEADLINE, ENGINEERING, RUN_ROOT, read
from scripts.f55_native import probe
from scripts.f55_protocol import agent_configuration, publish
from scripts.training_runtime_safety import ProcessIdentity


def snapshot() -> dict[str, object]:
    try:
        config = {"status": "MATCH", **agent_configuration()}
    except Exception as error:
        config = {"status": "MISMATCH_OR_UNAVAILABLE", "error": str(error)}
    phase = (
        read(RUN_ROOT / "status.json")
        if (RUN_ROOT / "status.json").exists()
        else {"phase": "NOT_STARTED"}
    )
    identities = {}
    for name in ("driver", "observer", "guardian"):
        p = ENGINEERING / f"{name}_native.json"
        if p.exists():
            r = read(p)
            identities[name] = {
                **r,
                "native_state": probe(ProcessIdentity(r["pid"], r["created_ticks"])),
            }
    return {
        "observed_at": time.time(),
        "configuration": config,
        "stage": phase,
        "progress": {
            name: read(RUN_ROOT / name)
            for name in (
                "bank_result.json",
                "pilot_result.json",
                "cal_result.json",
                "formal_result.json",
                "dev_result.json",
            )
            if (RUN_ROOT / name).exists()
        },
        "pending_quota_requests": [
            read(p)
            for p in (ENGINEERING / "quota_requests").glob("*.json")
            if not (ENGINEERING / "quota_observations" / p.name).exists()
        ],
        "latest_v1_test_event_mtime": (ENGINEERING / "V1/pytest_events.jsonl").stat().st_mtime
        if (ENGINEERING / "V1/pytest_events.jsonl").exists()
        else None,
        "latest_v2_test_event_mtime": (ENGINEERING / "V2/pytest_events.jsonl").stat().st_mtime
        if (ENGINEERING / "V2/pytest_events.jsonl").exists()
        else None,
        "native": identities,
        "deadline_at": DEADLINE,
        "seconds_to_deadline": DEADLINE - time.time(),
        "external_postcheck_present": (ENGINEERING / "external_postcheck_result.json").exists(),
        "observer_failure_present": (ENGINEERING / "observer_failure.json").exists(),
        "driver_failure_present": (ENGINEERING / "driver_failure.json").exists(),
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    writer = None
    if args.record and time.time() < DEADLINE - 1200:
        import os

        from scripts import training_process_safety as native
        from scripts.f55_deadline import arm_native_deadline
        from scripts.f55_native import register

        own = native.identity(os.getpid())
        if own is None:
            raise RuntimeError("observation writer native identity missing")
        register(own, "read_only_observation_writer")
        arm_native_deadline(min(time.time() + 120, DEADLINE - 1200))
        writer = {"pid": own.pid, "created_ticks": own.created_ticks}
    result = snapshot()
    if writer is not None:
        result["observation_writer"] = writer
        publish(ENGINEERING / "observations" / f"{time.time_ns()}.json", result)
    elif args.record:
        result["record_skipped"] = "POSTCHECK_CUTOFF_READ_ONLY"
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
