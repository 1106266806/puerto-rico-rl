"""Authenticate completed F35 evidence and diagnose its complete DEV data."""

from __future__ import annotations

import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f36_assets import ASSET_ROOT, F35_ROOT, H_PATH, H_SHA, P_PATH, P_SHA
from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json
from scripts.stage_f36_f38 import FAMILIES, OLD_TABLES, PROTOCOL, model_identity


def verify_history() -> dict[str, Any]:
    final = read_json(F35_ROOT / "final.json")
    if final.get("status") != "COMPLETE" or final.get("recommendation_role") != "H":
        raise ProtocolViolation("F35 verified H conclusion unavailable")
    for key, name in [
        ("summary_sha256", "summary.json"),
        ("audit_sha256", "independent_statistics_audit.json"),
        ("historical_selection_sha256", "historical_selection.json"),
        ("new_selection_sha256", "new_candidate_selection.json"),
        ("confirmation_candidates_sha256", "confirmation_candidates.json"),
    ]:
        if final[key] != file_sha256(F35_ROOT / name):
            raise ProtocolViolation("F35 final binding changed")
    selected = read_json(F35_ROOT / "historical_selection.json")
    if (
        selected["H"]["identity"]
        != "A44365A9BE246AFE4F372B2F01F4B0C5D7B536238CBF70ADFDE3B3070A5DA529"
    ):
        raise ProtocolViolation("historical H identity differs")
    for path, digest in [(H_PATH, H_SHA), (P_PATH, P_SHA)]:
        if file_sha256(path) != digest:
            raise ProtocolViolation("historical checkpoint changed")
    if (
        model_identity(H_PATH, ASSET_ROOT / "configs/ppo_stage_f32.json")["identity"]
        != selected["H"]["identity"]
    ):
        raise ProtocolViolation("H config identity changed")
    post = (
        ASSET_ROOT
        / "runs/engineering_validation/stage_f33_f35/execution_02/postcheck_supplement_01"
    )
    receipt = read_json(post / "supplemental_delivery.json")
    if receipt.get("status") != "PASS" or receipt.get("safe_to_sleep") is not True:
        raise ProtocolViolation("F35 safe terminal evidence missing")
    if file_sha256(F35_ROOT / "final.json") != receipt["scientific_final_sha256"]:
        raise ProtocolViolation("supplemental F35 final binding changed")
    report = ASSET_ROOT / "reports/87_STAGE_F33_F35_CURRICULUM_CONFIRMATION_REPORT.md"
    if file_sha256(report) != "3FEDF3D2D01F870E6CCA3FC0948115B56D47AC02A2CE3477FE07852625908C20":
        raise ProtocolViolation("audited historical report changed")
    bindings = {
        name: file_sha256(F35_ROOT / name)
        for name in [
            "final.json",
            "summary.json",
            "independent_statistics_audit.json",
            "source_manifest.json",
            "input_manifest.json",
            "seed_manifest.json",
            "dev_task_manifest.json",
            "dev_status.json",
            "new_candidate_selection.json",
            "historical_selection.json",
            "training_summary.json",
        ]
    }
    return {
        "bindings": bindings,
        "P": {**selected["P"], **model_identity(P_PATH, ASSET_ROOT / "configs/ppo_stage_c.json")},
        "H": {**selected["H"], **model_identity(H_PATH, ASSET_ROOT / "configs/ppo_stage_f32.json")},
        "evaluation_wall_seconds": read_json(F35_ROOT / "confirm_status.json")["wall_seconds"],
        "evaluation_shards": 7104,
        "historical_training_seconds": 16363.97335767746,
        "historical_dev_seconds": read_json(F35_ROOT / "dev_status.json")["wall_seconds"],
        "historical_report_sha256": file_sha256(report),
    }


def select_history(root: Path) -> dict[str, Any]:
    from scripts.train_stage_f37 import write_once

    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        **verify_history(),
        "selection_kind": "REUSE_INDEPENDENTLY_CONFIRMED_H_NO_NEW_HISTORICAL_SELECTION",
        "promotion_status": "NOT_AUTHORIZED",
    }
    write_once(root / "historical_selection.json", value)
    timing = root / "historical_selection_timing.json"
    if not timing.exists():
        write_once(timing, {"wall_seconds": 0.0})
    return value


def diagnose(root: Path) -> dict[str, Any]:
    from scripts.evaluate_stage_f35 import shard_dir, validate_shard
    from scripts.train_stage_f34 import verify_receipt_window
    from scripts.train_stage_f37 import write_once

    path = root / "historical_dev_diagnosis.json"
    if path.exists():
        value = read_json(path)
        if value["bindings"] != verify_history()["bindings"]:
            raise ProtocolViolation("diagnostic input changed")
        return value
    began = time.time()
    deadline = began + 5400
    history = verify_history()
    tasks = read_json(F35_ROOT / "dev_task_manifest.json")["tasks"]
    models = ["P", "H", *(f"s{i}{a}" for i in range(3) for a in ("C", "B"))]
    if len(tasks) != 3584 or len({x["task_id"] for x in tasks}) != 3584:
        raise ProtocolViolation("historical DEV task count differs")
    ranks = {m: np.full((28, 16, 4), np.nan) for m in models}
    first = {m: np.full((28, 16, 4), np.nan) for m in models}
    margins = {m: np.full((28, 16, 4), np.nan) for m in models}
    roles: dict[str, dict[str, Counter[str]]] = {
        m: {t: Counter() for t in OLD_TABLES} for m in models
    }
    behavior: dict[str, dict[str, list[dict[str, Any]]]] = {
        m: {t: [] for t in OLD_TABLES} for m in models
    }
    opportunities: dict[str, dict[str, list[dict[str, Any]]]] = {
        m: {t: [] for t in OLD_TABLES} for m in models
    }
    for spec in tasks:
        check_deadline(deadline)
        if (
            spec["model_id"] not in models
            or spec["table_id"] not in OLD_TABLES
            or not 0 <= spec["seed_index"] < 16
        ):
            raise ProtocolViolation("historical DEV task identity differs")
        directory = shard_dir(F35_ROOT, spec)
        receipt = read_json(directory / "commit.json")
        verify_receipt_window(F35_ROOT, receipt)
        if (
            receipt["task_id"] != spec["task_id"]
            or receipt["sha256"] != file_sha256(directory / "shard.json")
            or receipt["task_manifest_sha256"] != history["bindings"]["dev_task_manifest.json"]
        ):
            raise ProtocolViolation("historical DEV shard receipt changed")
        record = read_json(directory / "shard.json")
        if record["spec"] != spec:
            raise ProtocolViolation("historical DEV shard spec changed")
        validate_shard(record["rows"], spec)
        m, t = spec["model_id"], spec["table_id"]
        for row in record["rows"]:
            idx = (OLD_TABLES.index(t), spec["seed_index"], row["focal"])
            if np.isfinite(ranks[m][idx]):
                raise ProtocolViolation("duplicate historical DEV cell")
            ranks[m][idx] = row["terminal_rank"]
            first[m][idx] = row["first_place"]
            margins[m][idx] = row["score_margin"]
            # F35 stores focal-player role counts directly, already separated from opponents.
            rc = row["role_counts"]
            if any(type(v) is not int or v < 0 for v in rc.values()):
                raise ProtocolViolation("invalid focal role count")
            roles[m][t].update(rc)
            behavior[m][t].append(row["behavior"])
            opportunities[m][t].append(row["public_opportunities"])
    if any(not np.isfinite(x).all() for d in (ranks, first, margins) for x in d.values()):
        raise ProtocolViolation("incomplete historical DEV")
    audited = read_json(F35_ROOT / "new_candidate_selection.json")["absolute"]
    for m in models:
        for i, t in enumerate(OLD_TABLES):
            if (
                abs(float(ranks[m][i].mean()) - audited[m][t]["mean_rank"]) > 1e-12
                or abs(float(first[m][i].mean()) - audited[m][t]["first_place_rate"]) > 1e-12
            ):
                raise ProtocolViolation("historical audited absolute result changed")
    comparisons: dict[str, Any] = {}
    for m in models[2:]:
        comparisons[m] = {}
        for base in ("P", "H"):
            gains = (ranks[base] - ranks[m]).mean((1, 2))
            fg = (first[m] - first[base]).mean((1, 2))
            comparisons[m][base] = {
                "overall_rank_gain": float(gains.mean()),
                "families": {
                    str(i): {
                        "rank_gain": float(gains[[OLD_TABLES.index(t) for t in g]].mean()),
                        "first_gain": float(fg[[OLD_TABLES.index(t) for t in g]].mean()),
                    }
                    for i, g in enumerate(FAMILIES)
                },
                "tables": {
                    t: {
                        "rank_gain": float(gains[i]),
                        "first_gain": float(fg[i]),
                        "candidate_mean_rank": float(ranks[m][i].mean()),
                        "candidate_first_rate": float(first[m][i].mean()),
                        "rank_distribution": {
                            str(k): float((ranks[m][i] == k).mean()) for k in range(1, 5)
                        },
                        "mean_score_margin": float(margins[m][i].mean()),
                        "score_margin_difference": float((margins[m][i] - margins[base][i]).mean()),
                        "focal_role_counts": dict(roles[m][t]),
                    }
                    for i, t in enumerate(OLD_TABLES)
                },
            }
    repeated = {
        a: {
            b: {
                t: sum(
                    comparisons[f"s{i}{a}"][b]["tables"][t]["first_gain"] < -0.05 for i in range(3)
                )
                for t in OLD_TABLES
            }
            for b in ("P", "H")
        }
        for a in ("C", "B")
    }
    training = read_json(F35_ROOT / "training_summary.json")
    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "bindings": history["bindings"],
        "games": 14336,
        "shards": 3584,
        "comparisons": comparisons,
        "first_loss_repeat_counts": repeated,
        "training_coverage": training,
        "coverage_grain_note": (
            "C original curriculum buckets; B exact 28 tables. No fabricated per-table C counts."
        ),
        "available_behavior": behavior,
        "available_public_opportunities": opportunities,
        "interpretation": "DESCRIPTIVE_ASSOCIATION_ONLY_NO_ACTION_TRACE_OR_CAUSAL_ATTRIBUTION",
        "old_bootstrap_recomputed": False,
        "new_games": 0,
        "wall_seconds": time.time() - began,
    }
    check_deadline(deadline)
    write_once(path, value)
    return value
