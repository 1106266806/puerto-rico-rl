"""F26 fixed-checkpoint retention identities, seeds and paired statistics."""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts import evaluate_stage_f25 as origin_eval  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, read_json  # noqa: E402
from scripts.train_stage_f24 import write_once as write_once  # noqa: E402

PROTOCOL = "stage_f26_low_lr_targeted_retention_v1"
RUN_ROOT = ROOT / "runs/strategy_diagnostics/stage_f26_low_lr_targeted_retention"
ORIGIN = origin_eval.RUN_ROOT
MODEL_ORDER = ("PARENT", "s0L", "s1L", "s2L")
TABLE_ORDER = ("M1_RRR", "M2_SSS", "M3_D0_3", "M4_ABC", "M13_EXPERT_TRIPLE", "X01")
TABLE_TEMPLATES = {name: origin_eval.TABLE_TEMPLATES[name] for name in TABLE_ORDER}
EXPECTED_SHARDS = {"CALIBRATION": 96, "CONFIRM": 1536}
EXPECTED_SHAPE = (4, 6, 64, 4)
SAFE_OFF_AT = datetime(2026, 10, 6, 13, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
SOURCE_FILES = (
    "scripts/stage_f26.py",
    "scripts/evaluate_stage_f26.py",
    "tests/training/test_stage_f26_evaluation.py",
    "docs/stage-f26-targeted-retention.md",
    "prompts/62_STAGE_F26_TARGETED_RETENTION_PROMPT.md",
)


def initial_clock(started_at: float) -> dict[str, float]:
    if not math.isfinite(started_at) or started_at >= SAFE_OFF_AT - 3600:
        raise ValueError("insufficient or nonfinite execution window")
    return dict(
        started_at=started_at,
        deadline_at=SAFE_OFF_AT,
        evaluation_finish_at=SAFE_OFF_AT - 3600,
        validation_finish_at=SAFE_OFF_AT - 600,
        watchdog_reap_at=SAFE_OFF_AT - 60,
        safe_off_at=SAFE_OFF_AT,
    )


def validate_manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    if value.get("run_kind") == "INSTRUMENT":
        start, end = value["started_at"], value["deadline_at"]
        if not all(math.isfinite(x) for x in (start, end)) or not start < end <= start + 3600:
            raise ProtocolViolation("F26 instrument clock differs")
        clock = dict(
            started_at=start,
            deadline_at=end,
            evaluation_finish_at=end,
            validation_finish_at=end,
            watchdog_reap_at=end - 60,
            safe_off_at=end,
        )
    else:
        clock = initial_clock(float(value["started_at"]))
    if (
        value.get("protocol") != PROTOCOL
        or value.get("run_kind") not in {"EXPERIMENT", "INSTRUMENT"}
        or value.get("workers") != 4
        or value.get("torch_threads") != 1
        or value.get("training_started") is not False
        or any(value.get(key) != expected for key, expected in clock.items())
    ):
        raise ProtocolViolation("F26 manifest identity/clock differs")
    return value


def config_path_for_model(model_id: str) -> Path:
    if model_id == "PARENT":
        return ROOT / "configs/ppo_stage_c.json"
    if model_id in MODEL_ORDER[1:]:
        return ROOT / "configs/ppo_stage_f25_L.json"
    raise ProtocolViolation("unknown F26 model")


def freeze_budget(
    manifest: Mapping[str, Any], now: float, estimates: Sequence[float]
) -> dict[str, Any]:
    if (
        len(estimates) != 3
        or not all(math.isfinite(x) and x > 0 for x in estimates)
        or not math.isfinite(now)
        or now < manifest["started_at"]
    ):
        raise ValueError("invalid timing evidence")
    estimate = max(estimates)
    finish = manifest["evaluation_finish_at"]
    return dict(
        expected_shards=1536,
        estimated_seconds=estimate,
        safety_factor=1.25,
        drain_seconds=900,
        evaluation_finish_at=finish,
        feasible=now + 1.25 * estimate + 900 <= finish,
    )


def validate_complete_arrays(ranks: np.ndarray, first: np.ndarray) -> None:
    if (
        ranks.shape != EXPECTED_SHAPE
        or first.shape != EXPECTED_SHAPE
        or not np.isfinite(ranks).all()
        or not np.isfinite(first).all()
        or not np.isin(ranks, [1, 2, 3, 4]).all()
        or not np.isin(first, [0, 1]).all()
        or not np.array_equal(first.astype(bool), ranks == 1)
    ):
        raise ValueError("invalid complete F26 arrays")


def paired_gains(ranks: np.ndarray, first: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    validate_complete_arrays(ranks, first)
    return (
        np.stack([(ranks[0].astype(float) - ranks[i].astype(float)).mean(-1) for i in (1, 2, 3)]),
        np.stack([(first[i].astype(float) - first[0].astype(float)).mean(-1) for i in (1, 2, 3)]),
    )


def bootstrap_schedule() -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(26026)
    return rng.integers(0, 3, (10_000, 3)), rng.integers(0, 64, (10_000, 64))


def validate_ci_inputs(
    gain: np.ndarray, group: Sequence[int], reps: np.ndarray, seeds: np.ndarray
) -> None:
    if gain.shape != (3, 6, 64) or not np.isfinite(gain).all():
        raise ValueError("invalid F26 gains")
    if (
        not group
        or any(type(x) is not int for x in group)
        or len(set(group)) != len(group)
        or any(not 0 <= x < 6 for x in group)
    ):
        raise ValueError("invalid table group")
    for array, shape, high in ((reps, (10000, 3), 3), (seeds, (10000, 64), 64)):
        if (
            array.shape != shape
            or not np.issubdtype(array.dtype, np.integer)
            or np.any(array < 0)
            or np.any(array >= high)
        ):
            raise ValueError("invalid bootstrap schedule")


def crossed_ci(
    gain: np.ndarray, group: Sequence[int], reps: np.ndarray, seeds: np.ndarray
) -> tuple[float, tuple[float, float]]:
    validate_ci_inputs(gain, group, reps, seeds)
    values = gain[:, group, :].mean(1)
    samples = np.array([values[r][:, s].mean() for r, s in zip(reps, seeds, strict=True)])
    low, high = np.quantile(samples, (0.025, 0.975))
    return float(values.mean()), (float(low), float(high))


def evidence_label(status: str, tables: Mapping[str, Any]) -> str:
    if status != "COMPLETE":
        return "NOT_ASSESSED"
    if set(tables) != set(TABLE_ORDER):
        raise ValueError("F26 summary requires exactly six tables")
    for row in tables.values():
        for metric in ("rank", "first_place"):
            mean, (low, high) = row[metric]
            if not all(math.isfinite(x) for x in (mean, low, high)) or low > high:
                raise ValueError("invalid F26 interval")
    return (
        "TARGETED_RETENTION_SUPPORTED"
        if all(
            row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03
            for row in tables.values()
        )
        else "TARGETED_RETENTION_NOT_ESTABLISHED"
    )


def allocate_namespaces(
    progressions: list[tuple[int, int, int]], values: set[int]
) -> dict[str, dict[str, int]]:
    from scripts.stage_f20 import progression_intersects

    excluded = list(progressions)
    result = {}
    for name, count in (("CALIBRATION", 4), ("CONFIRM", 64)):
        for base in range(340_000_000, 340_010_000):
            triple = (base, 1, count)
            if any(progression_intersects(*triple, *old) for old in excluded):
                continue
            if any(base <= value < base + count for value in values):
                continue
            result[name] = dict(base=base, stride=1, count=count)
            excluded.append(triple)
            break
        else:
            raise ProtocolViolation(f"F26 seed search exhausted: {name}")
    return result
