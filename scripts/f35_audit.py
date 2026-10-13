"""Independent multiplicity-weight statistics audit for F35 completed raw shards."""

from __future__ import annotations

import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json
from scripts.stage_f33_f35 import FAMILIES, NEW_TABLES, TABLE_ORDER


def independent_confirm(
    ranks: Mapping[str, Any], first: Mapping[str, Any], roles: Mapping[str, str]
) -> dict[str, Any]:
    draws = np.random.default_rng(35035).integers(0, 96, size=(10000, 96))
    weights = np.stack([np.bincount(row, minlength=96) for row in draws]) / 96

    def interval(gain: Any, tables: list[int]) -> list[float]:
        values = np.mean(gain[tables], axis=0)
        boot = np.einsum("bs,s->b", weights, values)
        lo, hi = np.quantile(boot, [1 / 120, 119 / 120], method="linear")
        return [float(values.mean()), float(lo), float(hi)]

    results = {}
    for role in ("H", "N"):
        model = roles.get(role)
        if model is None or model == roles["P"]:
            results[role] = {"passed": False, "status": "ABSENT_OR_PARENT"}
            continue
        r = np.mean(ranks[roles["P"]], axis=2) - np.mean(ranks[model], axis=2)
        f = np.mean(first[model], axis=2) - np.mean(first[roles["P"]], axis=2)
        if (
            r.shape != (37, 96)
            or f.shape != r.shape
            or not np.isfinite(r).all()
            or not np.isfinite(f).all()
        ):
            raise ProtocolViolation("independent audit tensor invalid")
        overall = interval(r, list(range(28)))
        groups = {
            str(i): interval(r, [TABLE_ORDER.index(t) for t in group])
            for i, group in enumerate((*FAMILIES, NEW_TABLES))
        }
        checks = {
            "overall_point": overall[0] >= 0.05,
            "overall_ci": overall[1] > 0,
            "group_guards": all(v[1] >= -0.10 for v in groups.values()),
            "table_rank_guards": bool(np.min(r.mean(1)) >= -0.25),
            "table_first_guards": bool(np.min(f.mean(1)) >= -0.05),
        }
        results[role] = {
            "passed": all(checks.values()),
            "checks": checks,
            "overall": overall,
            "protected_groups": groups,
            "table_rank_gain": r.mean(1).tolist(),
            "table_first_gain": f.mean(1).tolist(),
        }
    nh = None
    if roles.get("N") is not None and roles.get("H") is not None:
        nh = interval(
            np.mean(ranks[roles["H"]], axis=2) - np.mean(ranks[roles["N"]], axis=2), list(range(28))
        )
    hp, npass = results["H"]["passed"], results["N"]["passed"]
    choice = "P"
    if hp:
        choice = "H"
    if npass and (not hp or (nh is not None and nh[0] >= 0.05 and nh[1] > 0)):
        choice = "N"
    return {
        "candidate_results": results,
        "N_minus_H": nh,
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


def independent_dev(gain: Any) -> dict[str, Any]:
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (3, 28, 16) or not np.isfinite(gain).all():
        raise ProtocolViolation("invalid independent DEV tensor")
    paired = np.sum(gain, axis=1) / 28
    rng = np.random.default_rng(34034)
    reps = rng.integers(0, 3, size=(10000, 3))
    seeds = rng.integers(0, 16, size=(10000, 16))
    rw = np.stack([np.bincount(row, minlength=3) for row in reps]) / 3
    sw = np.stack([np.bincount(row, minlength=16) for row in seeds]) / 16
    bootstrap = np.einsum("br,rs,bs->b", rw, paired, sw)
    repeats = np.sum(paired, axis=1) / 16
    passed = (
        float(repeats.mean()) >= 0.03 and sum(v > 0 for v in repeats) >= 2 and min(repeats) >= -0.10
    )
    return {
        "passed": bool(passed),
        "per_repeat": repeats.tolist(),
        "overall": float(repeats.mean()),
        "descriptive_95_ci": np.quantile(bootstrap, [0.025, 0.975], method="linear").tolist(),
        "scope": "EXPLORATORY_CROSSED_TRAINING_REPEAT_AND_SEED",
    }


def compare(expected: Any, actual: Any, counts: dict[str, int] | None = None) -> None:
    if counts is None:
        counts = {"values": 0}
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(expected) != set(actual):
            raise ProtocolViolation("independent audit fields differ")
        for k in expected:
            compare(expected[k], actual[k], counts)
    elif isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)) or len(expected) != len(actual):
            raise ProtocolViolation("independent audit array shape differs")
        for left, right in zip(expected, actual, strict=True):
            compare(left, right, counts)
    elif type(expected) in (float, int):
        if (
            type(actual) not in (float, int)
            or not np.isfinite(actual)
            or abs(expected - actual) > 1e-12
        ):
            raise ProtocolViolation("independent statistic differs beyond 1e-12")
        counts["values"] += 1
    elif expected != actual:
        raise ProtocolViolation("independent audit categorical result differs")


def audit(root: Path) -> dict[str, Any]:
    from scripts import evaluate_stage_f35 as evaluation
    from scripts.train_stage_f34 import frozen_phase_schedule, verify_source, write_once

    check_deadline(frozen_phase_schedule(root)["independent_audit_finish_at"])
    summary = read_json(root / "summary.json")
    candidates = read_json(root / "confirmation_candidates.json")
    counts = {"values": 0}
    if len(candidates["models"]) > 1:
        ranks, first = evaluation.summary_tensors(root, "CONFIRM")
        expected = independent_confirm(ranks, first, candidates["roles"])
        compare(expected, {k: summary[k] for k in expected}, counts)
    else:
        if (
            summary.get("learning_evidence_status") != "NO_NEW_CANDIDATE"
            or summary.get("recommendation_role") != "P"
        ):
            raise ProtocolViolation("no-candidate branch differs")
    selected = read_json(root / "new_candidate_selection.json")
    if selected.get("method") is not None:
        ranks, _first = evaluation.summary_tensors(root, "DEV")
        gain = np.stack([(ranks[f"s{i}C"] - ranks[f"s{i}B"]).mean(2) for i in range(3)])
        compare(independent_dev(gain), selected["method"], counts)
        absolute = {
            m: {
                t: {
                    "mean_rank": float(np.sum(v[i]) / 64),
                    "first_place_rate": float(np.sum(_first[m][i]) / 64),
                }
                for i, t in enumerate(TABLE_ORDER[:28])
            }
            for m, v in ranks.items()
        }
        compare(absolute, selected["absolute"], counts)
        eligible = []
        for model in (f"s{i}{a}" for i in range(3) for a in ("C", "B")):
            if model.endswith("B") and not selected["method"]["passed"]:
                continue
            rank = np.mean(ranks["P"] - ranks[model], axis=(1, 2))
            first_gain = np.mean(_first[model] - _first["P"], axis=(1, 2))
            family = [
                float(np.mean(rank[[TABLE_ORDER.index(t) for t in group]])) for group in FAMILIES
            ]
            overall = float(np.mean(rank))
            if (
                overall >= 0.05
                and min(family) >= -0.10
                and min(rank) >= -0.25
                and min(first_gain) >= -0.05
            ):
                eligible.append((overall, min(family), model))
        winner = (
            sorted(eligible, key=lambda row: (-row[0], -row[1], row[2]))[0][2] if eligible else None
        )
        if winner != (selected["N"]["model_id"] if selected["N"] else None):
            raise ProtocolViolation("independent DEV nomination differs")
    training_counts = verify_training(root)
    check_deadline(frozen_phase_schedule(root)["independent_audit_finish_at"])
    value = {
        "status": "PASS",
        "method": "INDEPENDENT_MULTIPLICITY_WEIGHTS",
        "values_checked": counts["values"],
        "tolerance": 1e-12,
        "source_hash": verify_source(root),
        "summary_sha256": file_sha256(root / "summary.json"),
        "candidates_sha256": file_sha256(root / "confirmation_candidates.json"),
        "new_selection_sha256": file_sha256(root / "new_candidate_selection.json"),
        "training_integrity": training_counts,
        "ended_at": time.time(),
    }
    write_once(root / "independent_statistics_audit.json", value)
    return value


def verify_training(root: Path) -> dict[str, Any]:
    """Verify all receipt chains, F21 initial state, and forty-eight formal milestones."""
    import dataclasses

    from scripts import train_stage_f34 as runner
    from scripts.stage_f31 import validate_update_metrics
    from scripts.stage_f33_f35 import PILOT_SAMPLES, RUN_IDS, SEGMENT_SAMPLES, TARGET_SAMPLES
    from scripts.train_stage_f20 import _digest

    parent = runner.require_torch().load(runner.PARENT, map_location="cpu", weights_only=False)
    totals = {"receipts": 0, "milestones": 0, "routes": 0}
    for kind, target in (("PILOT", PILOT_SAMPLES), ("FORMAL", TARGET_SAMPLES)):
        folder = root / kind.lower()
        if not folder.exists():
            continue
        for run in RUN_IDS:
            directory = folder / run
            identity = runner.recovery_identity(root, run, kind)
            initial = read_json(directory / "initial_transition.json")
            if (
                initial["model_digest"] != _digest(parent["model_state"])
                or initial["adam_digest"] != _digest(parent["optimizer_state"])
                or initial["learning_rate"] != 0.000075
            ):
                raise ProtocolViolation("formal/Pilot did not restart the original F21 state")
            previous = None
            for update in range(1, target // 2048 + 1):
                path = directory / "receipts" / f"update_{update:06d}.json"
                receipt = read_json(path)
                runner.verify_receipt_window(root, receipt)
                validate_update_metrics(receipt["update_metrics"])
                if (
                    receipt["previous_receipt_sha256"] != previous
                    or receipt["update_count"] != update
                    or receipt["added_samples"] != update * 2048
                    or receipt["update_metrics_sha256"]
                    != runner.sha256_json(receipt["update_metrics"])
                ):
                    raise ProtocolViolation("training receipt chain/counters differ")
                previous = file_sha256(path)
                totals["receipts"] += 1
                if kind == "FORMAL" and update * 2048 % SEGMENT_SAMPLES == 0:
                    milestone = directory / f"milestone_{update * 2048:09d}.pt"
                    if file_sha256(milestone) != receipt["sha256"]:
                        raise ProtocolViolation("formal milestone/receipt SHA differs")
                    payload = runner.require_torch().load(
                        milestone, map_location="cpu", weights_only=False
                    )
                    if (
                        payload["global_env_steps"] != 2348576 + update * 2048
                        or payload["update_count"] != 1153 + update
                        or payload["stage_f24_state"]["recovery_identity"]
                        != dataclasses.asdict(identity)
                        or not payload["optimizer_state"]["state"]
                    ):
                        raise ProtocolViolation("formal checkpoint identity/Adam/counters differ")
                    totals["milestones"] += 1
            store = runner.GenerationStore(directory, identity)
            if store.committed_samples() != target:
                raise ProtocolViolation("training endpoint incomplete")
            totals["routes"] += 1
    if (root / "training_summary.json").exists() and totals["milestones"] != 48:
        raise ProtocolViolation("formal forty-eight milestones incomplete")
    return {"status": "PASS", **totals}
