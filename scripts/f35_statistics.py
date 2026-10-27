"""Predeclared DEV method screen and fixed-checkpoint independent confirmation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f33_f35 import FAMILIES, NEW_TABLES, OLD_TABLES, TABLE_ORDER


def dev_method_screen(gain: Any) -> dict[str, Any]:
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (3, 28, 16) or not np.isfinite(gain).all():
        raise ProtocolViolation("invalid DEV paired tensor")
    per_repeat = gain.mean(axis=(1, 2))
    passed = (
        per_repeat.mean() >= 0.03
        and np.count_nonzero(per_repeat > 0) >= 2
        and np.all(per_repeat >= -0.10)
    )
    paired = gain.mean(axis=1)
    rng = np.random.default_rng(34034)
    reps = rng.integers(0, 3, size=(10000, 3))
    seeds = rng.integers(0, 16, size=(10000, 16))
    boot = paired[reps[:, :, None], seeds[:, None, :]].mean((1, 2))
    return {
        "passed": bool(passed),
        "per_repeat": per_repeat.tolist(),
        "overall": float(per_repeat.mean()),
        "descriptive_95_ci": np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        "scope": "EXPLORATORY_CROSSED_TRAINING_REPEAT_AND_SEED",
    }


def confirm_draws() -> Any:
    return np.random.default_rng(35035).integers(0, 96, size=(10000, 96))


def fixed_interval(gain: Any, indices: list[int], draws: Any = None) -> tuple[float, float, float]:
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (37, 96) or not np.isfinite(gain).all() or not indices:
        raise ProtocolViolation("invalid fixed confirmation tensor/group")
    if len(set(indices)) != len(indices) or any(i < 0 or i >= 37 for i in indices):
        raise ProtocolViolation("invalid group indices")
    values = gain[indices].mean(axis=0)
    if draws is None:
        draws = confirm_draws()
    boot = values[draws].mean(axis=1)
    lo, hi = np.quantile(boot, [1 / 120, 119 / 120], method="linear")
    return float(values.mean()), float(lo), float(hi)


def confirm_candidate(rank_gain: Any, first_gain: Any) -> dict[str, Any]:
    rank_gain, first_gain = (np.asarray(x, dtype=np.float64) for x in (rank_gain, first_gain))
    if any(x.shape != (37, 96) or not np.isfinite(x).all() for x in (rank_gain, first_gain)):
        raise ProtocolViolation("incomplete/nonfinite confirmation tensor")
    draws = confirm_draws()
    overall = fixed_interval(rank_gain, list(range(28)), draws)
    protected = {
        str(i): fixed_interval(rank_gain, [TABLE_ORDER.index(t) for t in group], draws)
        for i, group in enumerate((*FAMILIES, NEW_TABLES))
    }
    checks = {
        "overall_point": overall[0] >= 0.05,
        "overall_ci": overall[1] > 0,
        "group_guards": all(x[1] >= -0.10 for x in protected.values()),
        "table_rank_guards": bool(np.all(rank_gain.mean(axis=1) >= -0.25)),
        "table_first_guards": bool(np.all(first_gain.mean(axis=1) >= -0.05)),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "overall": list(overall),
        "protected_groups": protected,
        "table_rank_gain": rank_gain.mean(1).tolist(),
        "table_first_gain": first_gain.mean(1).tolist(),
    }


def final_choice(h_pass: bool, n_pass: bool, n_minus_h: Any = None) -> str:
    if h_pass and n_pass:
        if n_minus_h is None or len(n_minus_h) != 3 or not np.isfinite(n_minus_h).all():
            raise ProtocolViolation("missing/nonfinite predeclared N-H comparison")
        return "N" if n_minus_h[0] >= 0.05 and n_minus_h[1] > 0 else "H"
    return "N" if n_pass else "H" if h_pass else "P"


def analyze_confirm(ranks: Any, first: Any, roles: Mapping[str, str]) -> dict[str, Any]:
    if set(ranks) != set(first) or roles.get("P") not in ranks:
        raise ProtocolViolation("model/role mapping missing")
    results: dict[str, dict[str, Any]] = {}
    for role in ("H", "N"):
        model = roles.get(role)
        if model is None or model == roles["P"]:
            results[role] = {"passed": False, "status": "ABSENT_OR_PARENT"}
            continue
        if model not in ranks:
            raise ProtocolViolation("frozen candidate missing")
        results[role] = confirm_candidate(
            np.asarray(ranks[roles["P"]]).mean(2) - np.asarray(ranks[model]).mean(2),
            np.asarray(first[model]).mean(2) - np.asarray(first[roles["P"]]).mean(2),
        )
    nh = None
    if roles.get("N") is not None and roles.get("H") is not None:
        nh = fixed_interval(
            np.asarray(ranks[roles["H"]]).mean(2) - np.asarray(ranks[roles["N"]]).mean(2),
            list(range(28)),
        )
    choice = final_choice(results["H"]["passed"], results["N"]["passed"], nh)
    return {
        "candidate_results": results,
        "N_minus_H": list(nh) if nh else None,
        "recommendation_role": choice,
        "recommendation_model": roles[choice],
        "bootstrap_seed": 35035,
        "bootstrap_count": 10000,
        "ci_level": 1 - 0.05 / 3,
        "comparison_slots": ["H-P", "N-P", "N-H"],
        "missing_alpha_recycled": False,
        "learning_evidence_status": "FIXED_CANDIDATE_CONFIRMED"
        if choice != "P"
        else "NO_CONFIRMED_IMPROVEMENT",
        "promotion_status": "NOT_AUTHORIZED",
    }


def absolute_tables(ranks: Any, first: Any) -> dict[str, Any]:
    if ranks.shape != (28, 16, 4) or first.shape != ranks.shape:
        raise ProtocolViolation("invalid DEV model tensor")
    return {
        t: {"mean_rank": float(ranks[i].mean()), "first_place_rate": float(first[i].mean())}
        for i, t in enumerate(OLD_TABLES)
    }
