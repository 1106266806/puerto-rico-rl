"""Short-window arithmetic and complete-CAL evidence, without scientific dispatch."""

from __future__ import annotations

import math
from typing import Any

DEADLINE = 1792974600.0
COMPUTE_END = 1792970100.0
ADMISSION_END = 1792917000.0  # 2026-10-25 16:30 Beijing
PILOT_WALL = 1280.8780076503754
Q1_WALL = 8056.065043449402
TABLES = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")
CONDITIONS = ("H", "s0U", "s0R", "s1U", "s1R", "s2U", "s2R")
COUNTS = {
    "formal_samples": 1572864,
    "formal_updates": 768,
    "cal_games": 448,
    "cal_transactions": 112,
    "dev_games": 4480,
    "dev_transactions": 1120,
    "q2_commands": 12,
    "q2_nodes": 1820,
    "q2_events": 5460,
    "cal_replay": 224,
    "dev_replay": 896,
    "bootstrap": 10000,
    "history_records": 740702,
}


def positive(value: Any, name: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"invalid positive finite timing: {name}")
    return float(value)


def cal_projection(rows: list[dict[str, Any]]) -> float:
    """Require all original condition/table/seed transactions and four unique seats."""
    expected = {(t, m, i) for t in TABLES for m in CONDITIONS for i in range(4)}
    seen = set()
    slow: dict[tuple[str, str], float] = {}
    if len(rows) != 112:
        raise ValueError("complete 112-transaction CAL required")
    for row in rows:
        spec = row["spec"]
        key = (spec["table_id"], spec["model_id"], spec["seed_index"])
        seats = row["rows"]
        if (
            row.get("status") != "COMMITTED"
            or key not in expected
            or key in seen
            or len(seats) != 4
            or {r["focal"] for r in seats} != {0, 1, 2, 3}
        ):
            raise ValueError("CAL identity, duplicate or four-seat completeness differs")
        seen.add(key)
        seconds = positive(row["wall_seconds"], "transaction")
        stratum = (key[0], key[1])
        slow[stratum] = max(slow.get(stratum, 0.0), seconds)
    if seen != expected:
        raise ValueError("CAL stratum coverage incomplete")
    return sum(v * (64 if table == "X01" else 32) for (table, _), v in slow.items()) / 4


def assess(
    now: float,
    cal_wall: float,
    projection: float,
    *,
    compatibility_passed: bool = False,
    rehearsal_passed: bool = False,
) -> dict[str, Any]:
    """Planning only: a fitting duration can never authorize scientific launch."""
    now = positive(now, "now")
    cal_wall = positive(cal_wall, "CAL")
    projection = positive(projection, "slow stratum projection")
    dev = 1.25 * max(10 * cal_wall, projection + 1200)
    durations = {
        "train": 1.25 * max(8 * PILOT_WALL, 9570.715),
        "dev": dev,
        "q2": max(9000, 1.25 * Q1_WALL),
        "replay": 3600.0,
        "statistics": 1800.0,
        "audit": 10800.0,
        "shared_recovery": 5400.0,
    }
    total = sum(durations.values())
    timing_fits = now <= ADMISSION_END and dev <= 8100 and now + total <= COMPUTE_END
    return {
        "status": "PLANNING_ONLY_NOT_ADMITTED",
        "observed_at": now,
        "admission_end": ADMISSION_END,
        "compute_end": COMPUTE_END,
        "hard_deadline": DEADLINE,
        "durations_seconds": durations,
        "required_compute_seconds": total,
        "earliest_compute_finish": now + total,
        "timing_fits": timing_fits,
        "qualification_ready": compatibility_passed and rehearsal_passed,
        "scientific_launch_authorized": False,
        "production_started": False,
        "sample_and_acceptance_counts": COUNTS,
        "old_fixed_dev_floor_removed_only_in_this_new_planning_contract": True,
        "delivery_and_exit_follow_original_fixed_0715_0830_schedule": True,
    }
