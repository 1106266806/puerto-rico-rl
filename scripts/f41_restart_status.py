"""Read actual native/disk supervision; recording observations never dispatches work."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts import train_stage_f40 as r
from scripts.f41_restart import ExecutionContext
from scripts.f41_restart_watch import inspect_native, recorded_identities


def snapshot(root: Path) -> dict[str, Any]:
    ctx = ExecutionContext.load(root)
    launches = list(ctx.maintenance_root.glob("execution_*/external_launch.json"))
    base = (
        max(launches, key=lambda p: p.stat().st_mtime_ns).parent
        if launches
        else ctx.maintenance_root / "execution_01"
    )
    at = time.time()
    try:
        model = {"status": "MATCH", **r.verify_agent_configuration()}
    except BaseException as error:
        model = {"status": "MISMATCH_OR_UNAVAILABLE", "reason": str(error)}
    identities = recorded_identities(root, base)
    processes = []
    for identity in sorted(identities, key=lambda p: (p.pid, p.created_ticks)):
        state, actual = inspect_native(identity)
        processes.append(
            {
                "pid": identity.pid,
                "created_ticks": identity.created_ticks,
                "state": state,
                "observed_ticks": actual.created_ticks if actual else None,
            }
        )
    stage = (
        r.read_json(root / "execution_status.json")
        if (root / "execution_status.json").exists()
        else {"status": "IMPLEMENTING"}
    )
    g1 = (
        r.read_json(root / "validation_g1_progress.json")
        if (root / "validation_g1_progress.json").exists()
        else None
    )
    events = list(base.glob("*failure*.json")) + list(base.glob("*unknown_exit*.json"))
    post = (
        r.read_json(base / "external_postcheck_result.json")
        if (base / "external_postcheck_result.json").exists()
        else None
    )
    final = r.read_json(root / "final.json") if (root / "final.json").exists() else None
    alive = [p for p in processes if p["state"] in {"MATCHING_ALIVE", "UNKNOWN"}]
    phase = stage.get("phase", stage.get("status"))
    return {
        "observed_at": at,
        "model_configuration": model,
        "execution_status": stage,
        "actual_phase": phase,
        "g1_completed_commands": len(g1["results"]) if g1 else 0,
        "native_processes": processes,
        "active_owned_processes": alive,
        "controller_lock_present": (root / "controller.lock").exists(),
        "failure_evidence": [{"path": str(p), "sha256": r.file_sha256(p)} for p in events],
        "final_status": final["status"] if final else None,
        "external_postcheck": post,
        "safe_to_sleep": bool(
            post
            and post["status"] == "PASS"
            and final
            and not alive
            and not (root / "controller.lock").exists()
        ),
        "no_work_dispatched": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    value = snapshot(r.RUN_ROOT)
    if args.record:
        r.write_once(r.RUN_ROOT / "observations" / f"{int(value['observed_at'] * 1e6)}.json", value)
    print(json.dumps(value, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
