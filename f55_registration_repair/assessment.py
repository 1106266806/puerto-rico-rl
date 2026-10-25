"""Read-only planning lower bound; never publishes a scientific budget or admission."""

from __future__ import annotations

import time
from typing import Any

from scripts.f55_context import COMPUTE_END, DEADLINE, OBSERVER_END, RUN_ROOT, read
from scripts.f55_protocol import sha


def remaining_budget(now: float | None = None, entry_seconds: float = 0) -> dict[str, Any]:
    now = time.time() if now is None else now
    pilot = read(RUN_ROOT / "pilot_result.json")
    q1 = read(RUN_ROOT / "validation_v1.json")
    if pilot["status"] != "PASS" or q1["status"] != "PASS":
        raise ValueError("retained complete qualification unavailable")
    if (pilot["samples"], pilot["updates"]) != (196608, 96):
        raise ValueError("retained pilot incomplete")
    durations = dict(
        train=1.25 * max(8 * pilot["wall_seconds"], 9570.715),
        dev_floor=1.25 * 25445.181,
        q2=max(9000, 1.25 * q1["wall_seconds"]),
        replay=3600.0,
        statistics=1800.0,
        audit=10800.0,
        delivery=1800.0,
        safety=1800.0,
    )
    required = sum(durations.values())
    compute = required - durations["delivery"] - durations["safety"]
    return dict(
        status="PLANNING_ONLY_NOT_ADMITTED",
        at=now,
        deadline_at=DEADLINE,
        compute_end=COMPUTE_END,
        observer_end=OBSERVER_END,
        remaining_hard_seconds=DEADLINE - now,
        remaining_compute_seconds=COMPUTE_END - now,
        measured_entry_qualification_seconds=entry_seconds,
        retained_q1_wall=q1["wall_seconds"],
        retained_pilot_wall=pilot["wall_seconds"],
        retained_q1_sha256=sha(RUN_ROOT / "validation_v1.json"),
        retained_pilot_sha256=sha(RUN_ROOT / "pilot_result.json"),
        durations_lower_bound=durations,
        post_cal_lower_bound_seconds=required,
        through_audit_lower_bound_seconds=compute,
        zero_cost_repair_and_cal_fits=now + required <= DEADLINE and now + compute <= COMPUTE_END,
        earliest_zero_cost_completion=now + required,
        complete_cal_envelope_seconds=7200,
        with_full_cal_envelope_seconds=required + 7200,
        cal_status="INCOMPLETE_NO_MEASURED_CURRENT_CAL_TIME",
        no_samples_or_acceptance_removed=True,
        scientific_launch_authorized=False,
        note="Ignores repair and CAL cost: a favorable lower bound, not a formal budget.",
    )
