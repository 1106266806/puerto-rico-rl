"""Independent multiplicity-weight statistics audit for F41 completed raw shards."""

from __future__ import annotations

import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json
from scripts.stage_f39_f41 import FAMILIES, TABLE_ORDER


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
    from scripts import evaluate_stage_f41 as evaluation
    from scripts.train_stage_f40 import frozen_phase_schedule, verify_source, write_once

    deadline = frozen_phase_schedule(root)["independent_audit_finish_at"]
    check_deadline(deadline)
    summary = read_json(root / "summary.json")
    counts = {"values": 0}
    if read_json(root / "budget.json")["fits"]:
        ranks, first = evaluation.summary_tensors(root, "DEV")
        expected = independent_method(ranks, first)
        compare(expected, summary["method"], counts)
        absolute = {
            m: {
                t: {
                    "mean_rank": float(np.sum(v[j]) / 128),
                    "first_place_rate": float(np.sum(first[m][j]) / 128),
                }
                for j, t in enumerate(TABLE_ORDER[:28])
            }
            for m, v in ranks.items()
        }
        compare(absolute, summary["absolute"], counts)
        for model in summary["comparisons"]:
            for base in ("H", "P"):
                rank = np.sum(ranks[base] - ranks[model], axis=(1, 2)) / 128
                fg = np.sum(first[model] - first[base], axis=(1, 2)) / 128
                actual = summary["comparisons"][model][base]
                compare(float(rank.sum() / 28), actual["overall_rank_gain"], counts)
                compare(
                    {
                        t: {"rank_gain": float(rank[j]), "first_gain": float(fg[j])}
                        for j, t in enumerate(TABLE_ORDER[:28])
                    },
                    actual["tables"],
                    counts,
                )
                if actual["rank_violations"] != [
                    t for j, t in enumerate(TABLE_ORDER[:28]) if rank[j] < -0.25
                ] or actual["first_violations"] != [
                    t for j, t in enumerate(TABLE_ORDER[:28]) if fg[j] < -0.05
                ]:
                    raise ProtocolViolation("independent protection diagnostic differs")
    from scripts.f39_trace import verify_replay

    for split in (
        ("DIAGNOSTIC", "DEV") if read_json(root / "budget.json")["fits"] else ("DIAGNOSTIC",)
    ):
        trace_summary = read_json(root / f"{split.lower()}_trace_summary.json")
        for item in trace_summary["analysis_index"]:
            if file_sha256(root / item["path"]) != item["sha256"]:
                raise ProtocolViolation("trace sidecar changed")
        traced = 0
        for spec in evaluation.verify_tasks(root, split):
            check_deadline(deadline)
            if not evaluation.trace_required(spec):
                continue
            directory = evaluation.shard_dir(root, spec)
            shard = directory / "shard.json"
            analysis = read_json(directory / "trace_analysis.json")
            if (
                analysis["shard_sha256"] != file_sha256(shard)
                or analysis["source_hash"] != spec["source_hash"]
            ):
                raise ProtocolViolation("trace audit binding differs")
            for row in read_json(shard)["rows"]:
                verify_replay(row["trace"], deadline)
                traced += 1
        if traced != 1024:
            raise ProtocolViolation("trace audit inventory incomplete")
    if (
        summary["recommendation_role"] != "H"
        or summary["confirmation_status"] != "NOT_PLANNED"
        or summary["promotion_status"] != "NOT_AUTHORIZED"
    ):
        raise ProtocolViolation("exploratory status differs")
    training = verify_training(root)
    check_deadline(deadline)
    result = {
        "status": "PASS",
        "method": "INDEPENDENT_MULTIPLICITY_WEIGHTS_AND_RAW_REPLAY",
        "values_checked": counts["values"],
        "tolerance": 1e-12,
        "summary_sha256": file_sha256(root / "summary.json"),
        "source_hash": verify_source(root),
        "training_integrity": training,
        "ended_at": time.time(),
    }
    write_once(root / "independent_statistics_audit.json", result)
    return result


def verify_training(root: Path) -> dict[str, Any]:
    """Verify all receipt chains, F21 initial state, and twenty-four formal milestones."""
    import dataclasses

    from scripts import train_stage_f40 as runner
    from scripts.f40_update import validate_update_metrics
    from scripts.stage_f39_f41 import PILOT_SAMPLES, RUN_IDS, SEGMENT_SAMPLES, TARGET_SAMPLES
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
            previous_checkpoint = runner.PARENT_SHA256
            for update in range(1, target // 2048 + 1):
                path = directory / "receipts" / f"update_{update:06d}.json"
                receipt = read_json(path)
                runner.verify_receipt_window(root, receipt)
                validate_update_metrics(receipt["update_metrics"])
                if any(
                    receipt["update_metrics"][k] != identity.uniform_anchor_beta
                    for k in ("role_coefficient", "other_coefficient")
                ):
                    raise ProtocolViolation("actual updater beta differs from frozen arm")
                expected_bindings = {
                    "source_hash": identity.source_hash,
                    "input_hash": identity.input_hash,
                    "seed_hash": identity.seed_hash,
                    "execution_identity_hash": runner.sha256_json(dataclasses.asdict(identity)),
                    "model_id": run,
                    "effective_config_hash": identity.effective_config_hash,
                    "training_seed": identity.training_seed,
                    "reference_checkpoint_sha256": identity.reference_checkpoint_sha256,
                    "uniform_anchor_beta": identity.uniform_anchor_beta,
                    "input_checkpoint_sha256": previous_checkpoint,
                }
                if any(receipt.get(k) != v for k, v in expected_bindings.items()):
                    raise ProtocolViolation("independent training binding differs")
                previous_checkpoint = receipt["sha256"]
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
                        payload["global_env_steps"] != 3135008 + update * 2048
                        or payload["update_count"] != 1537 + update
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
    if (root / "training_summary.json").exists() and totals["milestones"] != 24:
        raise ProtocolViolation("formal twenty-four milestones incomplete")
    return {"status": "PASS", **totals}


def independent_method(ranks: Mapping[str, Any], first: Mapping[str, Any]) -> dict[str, Any]:
    rng = np.random.default_rng(41041)
    rd = rng.integers(0, 3, (10000, 3))
    sd = rng.integers(0, 32, (10000, 32))
    rw = np.stack([np.bincount(row, minlength=3) for row in rd]) / 3
    sw = np.stack([np.bincount(row, minlength=32) for row in sd]) / 32
    rg = np.stack([np.sum(ranks[f"s{i}C"] - ranks[f"s{i}K"], axis=2) / 4 for i in range(3)])
    fg = np.stack([np.sum(first[f"s{i}K"] - first[f"s{i}C"], axis=2) / 4 for i in range(3)])

    def describe(values: Any, indices: list[int]) -> dict[str, Any]:
        pair = np.sum(values[:, indices, :], axis=1) / len(indices)
        boot = np.einsum("br,rs,bs->b", rw, pair, sw)
        return {
            "overall": float(pair.sum() / 96),
            "per_repeat": (pair.sum(axis=1) / 32).tolist(),
            "descriptive_95_ci": np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        }

    groups = {
        "M13": [TABLE_ORDER.index(t) for t in FAMILIES[0]],
        "X9": [TABLE_ORDER.index(t) for t in FAMILIES[1]],
        "POOL6": [TABLE_ORDER.index(t) for t in FAMILIES[2]],
    }
    return {
        "overall_rank_K_minus_C": describe(rg, list(range(28))),
        "X9_first_K_minus_C": describe(fg, groups["X9"]),
        "groups": {
            name: {"rank": describe(rg, idx), "first": describe(fg, idx)}
            for name, idx in groups.items()
        },
        "scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON",
        "bootstrap_count": 10000,
        "bootstrap_seed": 41041,
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
    }
