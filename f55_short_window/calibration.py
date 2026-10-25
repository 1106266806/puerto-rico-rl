"""A complete fresh CAL, with an independent admission and retained failed attempts."""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f55_protocol import (
    agent_configuration,
    env,
    publish,
    sha,
    verify_local_commit,
    verify_source,
)

CONTROL = ENGINEERING / "measured_continuation01"
CAL_LIMIT = 1800
HARD_END = 1792974600
CORE = "0F83FA16161B87B9A22482056979749E6BE23A240384EC999B08983280E8368B"
BINDING = "06D84FE80171EE3825182C2D29C6261C0A1ECA3C3C268029EC7AFB0A35C04981"


def verify_control() -> dict[str, Any]:
    manifest = Path(os.environ["F55_MEASURED_CONTROL"])
    expected = os.environ["F55_MEASURED_CONTROL_SHA256"]
    value = read(manifest)
    if (
        sha(manifest) != expected
        or value["core_sha256"] != CORE
        or value["binding_sha256"] != BINDING
    ):
        raise ValueError("control/core binding differs")
    for name, digest in value["files"].items():
        if sha(WORKSPACE / name) != digest:
            raise ValueError("control source differs: " + name)
    verify_source()
    return dict(value)


def command(mode: str, *args: str) -> list[str]:
    value = verify_control()
    bootstrap = WORKSPACE / "f55_short_window/bootstrap.py"
    # Parent verifies the exact bootstrap bytes before process creation.
    if sha(bootstrap) != value["files"]["f55_short_window/bootstrap.py"]:
        raise ValueError("bootstrap changed before dispatch")
    return [
        sys.executable,
        "-B",
        str(bootstrap),
        os.environ["F55_MEASURED_CONTROL"],
        os.environ["F55_MEASURED_CONTROL_SHA256"],
        mode,
        *args,
    ]


def request() -> dict[str, Any]:
    verify_control()
    config = agent_configuration()
    for name in ("cal_task_manifest.json", "cal_result.json", "formal_result.json", "budget.json"):
        if (RUN_ROOT / name).exists():
            raise FileExistsError("new CAL namespace or formal stage already exists: " + name)
    now = time.time()
    if now + CAL_LIMIT >= HARD_END - 3600:
        raise TimeoutError("insufficient time even for complete calibration and exit")
    value = dict(
        protocol="F55S_MEASURED_CONTINUATION01",
        purpose="CALIBRATION_ONLY",
        requested_at=now,
        expires_at=now + 600,
        configuration=config,
        control_sha256=os.environ["F55_MEASURED_CONTROL_SHA256"],
        source_sha256=CORE,
        training_authorized_by_this_receipt=False,
    )
    publish(CONTROL / "quota_request_calibration.json", value)
    return dict(value)


def verify_quota() -> None:
    from scripts.f55_quota import validate_api_evidence

    req = read(CONTROL / "quota_request_calibration.json")
    row = read(CONTROL / "quota_observation_calibration.json")
    validate_api_evidence(row)
    now = time.time()
    if (
        row["source"] != "codex_get_usage_limits"
        or row["control_sha256"] != os.environ["F55_MEASURED_CONTROL_SHA256"]
        or not req["requested_at"] <= row["observed_at"] <= now <= req["expires_at"]
    ):
        raise ValueError("fresh calibration quota receipt differs")


def calibrate() -> dict[str, Any]:
    verify_control()
    agent_configuration()
    verify_quota()
    verify_local_commit()
    now = time.time()
    finish = now + CAL_LIMIT
    publish(
        CONTROL / "calibration_admission.json",
        dict(
            status="ACCEPTED_CALIBRATION_ONLY",
            decided_at=now,
            finish_at=finish,
            hard_deadline=HARD_END,
            source_sha256=CORE,
            control_sha256=os.environ["F55_MEASURED_CONTROL_SHA256"],
            sample_count=448,
            transaction_count=112,
            formal_training_started=False,
        ),
    )
    from scripts import f55_native as native

    receipt = native.run_command(
        command("cal-worker", str(finish)), "MEASURED01_CAL", finish, env()
    )
    result = read(RUN_ROOT / "cal_result.json")
    if result["status"] != "PASS" or (result["games"], result["tasks"]) != (448, 112):
        raise ValueError("complete CAL result required")
    publish(
        CONTROL / "calibration_complete.json",
        dict(
            status="PASS",
            result_sha256=sha(RUN_ROOT / "cal_result.json"),
            receipt=receipt,
            wall_seconds=result["wall_seconds"],
            at=time.time(),
        ),
    )
    return dict(result)


def main() -> int:
    from scripts import training_process_safety as nt
    from scripts.f55_deadline import arm_native_deadline
    from scripts.f55_native import register

    own = nt.identity(os.getpid())
    if own is None:
        raise RuntimeError("native identity unavailable")
    mode = sys.argv[1]
    register(own, "MEASURED01/" + mode)
    arm_native_deadline(
        time.time()
        + (CAL_LIMIT + 15 if mode == "calibrate" else CAL_LIMIT if mode == "cal-worker" else 120)
    )
    try:
        if mode == "request":
            result = request()
        elif mode == "cal-worker":
            verify_control()
            from scripts.f55_evaluation import evaluate

            result = evaluate("CAL", float(sys.argv[2]))
        elif mode == "calibrate":
            result = calibrate()
        else:
            raise ValueError("unknown mode")
        print(json.dumps(dict(status=result.get("status", "REQUESTED"), mode=mode)))
        return 0
    except BaseException as error:
        publish(
            CONTROL / "failures" / f"{mode}_{time.time_ns()}.json",
            dict(
                type=type(error).__name__,
                error=str(error),
                traceback=traceback.format_exc(),
                at=time.time(),
            ),
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
