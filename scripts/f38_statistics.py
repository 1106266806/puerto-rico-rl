"""Predeclared DEV method screen and fixed-checkpoint independent confirmation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f36_f38 import FAMILIES, NEW_TABLES, OLD_TABLES, TABLE_ORDER


def dev_method_screen(gain: Any) -> dict[str, Any]:
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (3, 28, 32) or not np.isfinite(gain).all():
        raise ProtocolViolation("invalid DEV paired tensor")
    per_repeat = gain.mean(axis=(1, 2))
    passed = (
        per_repeat.mean() >= 0.03
        and np.count_nonzero(per_repeat > 0) >= 2
        and np.all(per_repeat >= -0.10)
    )
    paired = gain.mean(axis=1)
    rng = np.random.default_rng(37037)
    reps = rng.integers(0, 3, size=(10000, 3))
    seeds = rng.integers(0, 32, size=(10000, 32))
    boot = paired[reps[:, :, None], seeds[:, None, :]].mean((1, 2))
    return {
        "passed": bool(passed),
        "per_repeat": per_repeat.tolist(),
        "overall": float(per_repeat.mean()),
        "descriptive_95_ci": np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        "scope": "EXPLORATORY_CROSSED_TRAINING_REPEAT_AND_SEED",
    }


def validate_draws(draws: Any) -> Any:
    draws = np.asarray(draws)
    if (
        draws.shape != (10000, 96)
        or not np.issubdtype(draws.dtype, np.integer)
        or np.any(draws < 0)
        or np.any(draws >= 96)
    ):
        raise ProtocolViolation("invalid shared seed-index draws")
    return draws


def confirm_draws() -> Any:
    return validate_draws(np.random.default_rng(38038).integers(0, 96, size=(10000, 96)))


def fixed_interval(gain: Any, indices: list[int], draws: Any = None) -> tuple[float, float, float]:
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (37, 96) or not np.isfinite(gain).all() or not indices:
        raise ProtocolViolation("invalid fixed confirmation tensor/group")
    if len(set(indices)) != len(indices) or any(i < 0 or i >= 37 for i in indices):
        raise ProtocolViolation("invalid group indices")
    values = gain[indices].mean(axis=0)
    if draws is None:
        draws = confirm_draws()
    draws = validate_draws(draws)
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
    if (
        set(roles) != {"P", "H", "N"}
        or set(ranks) != set(first)
        or set(roles.values()) != set(ranks)
        or len(ranks) != 3
    ):
        raise ProtocolViolation("fixed P/H/N roles incomplete")
    from scripts.stage_f36_f38 import validate_tables

    validate_tables(OLD_TABLES, FAMILIES)
    groups = (*FAMILIES, NEW_TABLES)
    flat = [table for group in groups for table in group]
    if len(flat) != 37 or len(set(flat)) != 37 or set(flat) != set(TABLE_ORDER):
        raise ProtocolViolation("confirmation groups do not partition frozen tables")
    comparisons = {}
    for key, base, candidate in [("H-P", "P", "H"), ("N-P", "P", "N"), ("N-H", "H", "N")]:
        br = np.asarray(ranks[roles[base]], dtype=np.float64)
        cr = np.asarray(ranks[roles[candidate]], dtype=np.float64)
        bf = np.asarray(first[roles[base]], dtype=np.float64)
        cf = np.asarray(first[roles[candidate]], dtype=np.float64)
        for arr in (br, cr, bf, cf):
            if arr.shape != (37, 96, 4) or not np.isfinite(arr).all():
                raise ProtocolViolation("incomplete confirmation tensor")
        if any(np.any((x < 1) | (x > 4) | (x != np.floor(x))) for x in (br, cr)) or any(
            np.any((x != 0) & (x != 1)) for x in (bf, cf)
        ):
            raise ProtocolViolation("invalid rank/first input")
        comparisons[key] = confirm_candidate((br - cr).mean(2), (cf - bf).mean(2))
    passed = comparisons["N-P"]["passed"] and comparisons["N-H"]["passed"]
    choice = "N" if passed else "H"
    return {
        "comparisons": comparisons,
        "candidate_results": {"N": {"passed": passed}},
        "recommendation_role": choice,
        "recommendation_model": roles[choice],
        "bootstrap_seed": 38038,
        "bootstrap_count": 10000,
        "ci_level": 1 - 0.05 / 3,
        "comparison_slots": ["H-P", "N-P", "N-H"],
        "missing_alpha_recycled": False,
        "learning_evidence_status": "FIXED_CANDIDATE_CONFIRMED"
        if passed
        else "NO_CONFIRMED_IMPROVEMENT_OVER_H",
        "promotion_status": "NOT_AUTHORIZED",
    }


def absolute_tables(ranks: Any, first: Any) -> dict[str, Any]:
    if ranks.shape != (28, 32, 4) or first.shape != ranks.shape:
        raise ProtocolViolation("invalid DEV model tensor")
    return {
        t: {"mean_rank": float(ranks[i].mean()), "first_place_rate": float(first[i].mean())}
        for i, t in enumerate(OLD_TABLES)
    }


def select_n(
    model_ids: Any,
    scores_vs_h: Mapping[str, Any],
    scores_vs_p: Mapping[str, Any],
    method_pass: bool,
) -> Any:
    from scripts.stage_f36_f38 import RUN_IDS, choose_candidate

    if (
        tuple(model_ids) != RUN_IDS
        or set(model_ids) != set(scores_vs_h)
        or set(model_ids) != set(scores_vs_p)
    ):
        raise ProtocolViolation("candidate set mismatch")
    eligible = []
    for model in model_ids:
        h, p = scores_vs_h[model], scores_vs_p[model]
        if h.identity != p.identity or h.model_id != model or p.model_id != model:
            raise ProtocolViolation("candidate identity mismatch")
        if model.endswith("B") and not method_pass:
            continue
        if h.eligible and p.eligible:
            eligible.append(h)
    return choose_candidate(eligible)
