"""Full-inventory paired outcomes; never publish partial effect estimates."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from scripts.f43_context import MODELS, RUN_ROOT, TABLES, read
from scripts.f43_evaluation import committed, directory, make_tasks, validate_task_set
from scripts.f43_protocol import check, publish, sha, verify_source
from scripts.f43_statistics import paired_summary, shared_draws


def tensors(finish: float) -> tuple[Any, Any, Any]:
    tasks = read(RUN_ROOT / "task_manifest.json")["tasks"]
    validate_task_set(tasks)
    expected = make_tasks(
        read(RUN_ROOT / "seed_manifest.json")["namespaces"]["REPLICATION"]["values"]
    )
    if tasks != expected:
        raise ValueError("full task identity differs")
    rank = np.full((4, 2, 64, 4), np.nan)
    first = np.full_like(rank, np.nan)
    last = np.full_like(rank, np.nan)
    for spec in tasks:
        check(finish)
        if committed(RUN_ROOT / "evaluation", spec) is None:
            raise ValueError("missing committed raw task")
        for row in read(directory(RUN_ROOT / "evaluation", spec) / "shard.json")["rows"]:
            ix = (
                MODELS.index(spec["model_id"]),
                TABLES.index(spec["table_id"]),
                spec["seed_index"],
                row["focal"],
            )
            p = row["players"][row["focal"]]
            if np.isfinite(rank[ix]):
                raise ValueError("duplicate tensor cell")
            rank[ix] = p["rank"]
            first[ix] = p["first_place"]
            last[ix] = p["rank"] == max(q["rank"] for q in row["players"])
    if not all(np.isfinite(v).all() for v in (rank, first, last)):
        raise ValueError("incomplete tensors")
    return rank, first, last


def analyze(finish: float) -> dict[str, Any]:
    verify_source()
    started = time.time()
    for name in ("validation_g1.json", "validation_g5.json"):
        v = read(RUN_ROOT / name)
        if v["status"] != "PASS" or len(v["results"]) != 12:
            raise ValueError("effects require complete G1/G5")
    result = read(RUN_ROOT / "replication_result.json")
    if (result["tasks"], result["games"], result["replay_games"]) != (512, 2048, 2048):
        raise ValueError("effects require full replication")
    rank, first, last = tensors(finish)
    draws = np.load(RUN_ROOT / "bootstrap_draws_frozen.npy", allow_pickle=False)
    if not np.array_equal(draws, shared_draws()):
        raise ValueError("frozen draws differ")
    summaries = {
        "rank_gain": paired_summary(rank[0:1] - rank[1:], draws),
        "first_gain": paired_summary(first[1:] - first[0:1], draws),
        "last_place_gain": paired_summary(last[0:1] - last[1:], draws),
        "rank_four_gain": paired_summary(
            (rank[0:1] == 4).astype(float) - (rank[1:] == 4).astype(float), draws
        ),
    }
    distributions = {}
    for mi, m in enumerate(MODELS):
        for ti, t in enumerate(TABLES):
            a = rank[mi, ti]
            f = first[mi, ti]
            last_flags = last[mi, ti]
            distributions[m + "|" + t] = {
                "rank_counts": {str(k): int((a == k).sum()) for k in range(1, 5)},
                "first_place_rate": float(f.mean()),
                "last_group_rate": float(last_flags.mean()),
                "raw_rank_four_rate": float((a == 4).mean()),
                "per_seat_rank_mean": a.mean(axis=0).tolist(),
                "per_seat_first_rate": f.mean(axis=0).tolist(),
                "per_seat_last_rate": last_flags.mean(axis=0).tolist(),
            }
    primary = summaries["rank_gain"]["table_results"]
    point = primary["point"][3][0]
    ci = [primary["descriptive_95_ci"][i][3][0] for i in range(2)]
    interpretation = (
        "NEGATIVE_REPLICATION_SUPPORTED"
        if ci[1] < 0
        else "NEGATIVE_DIRECTION_UNCERTAIN"
        if point < 0
        else "NEGATIVE_POINT_NOT_REPLICATED_NO_EQUIVALENCE_CLAIM"
    )
    value = {
        "status": "PASS",
        "scope": "FRESH_SEED_FIXED_ENDPOINT_REPLICATION",
        "analysis_scope": "FRESH_SEED_FIXED_ENDPOINT_REPLICATION",
        "scientific_evaluation_games": 2048,
        "models": list(MODELS),
        "tables": list(TABLES),
        "tasks": 512,
        "games": 2048,
        "model_inference_calls": result["model_inference_calls"],
        "focal_model_inference_calls": result["focal_model_inference_calls"],
        "primary": {
            "metric": "X01_FIXED_THREE_C_EQUAL_MEAN_RANK_GAIN_H_MINUS_C",
            "point": point,
            "descriptive_95_ci": ci,
            "interpretation": interpretation,
        },
        "summaries": summaries,
        "rank_distributions": distributions,
        "bootstrap_draws_sha256": sha(RUN_ROOT / "bootstrap_draws_frozen.npy"),
        "old_16_seed_reference": read(
            __import__("scripts.f43_context", fromlist=["INPUT_ROOT"]).INPUT_ROOT
            / "diagnostic_result.json"
        )["comparisons_vs_H"],
        "old_and_new_pooled": False,
        "formal_training_status": "NOT_RUN",
        "learning_effect_status": "NOT_EVALUATED",
        "candidate_status": "NOT_SELECTED_BY_DESIGN",
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
        "recommendation_role": "H",
        "default_model": "F21",
        "scientific_training_samples": 0,
        "scientific_ppo_updates": 0,
        "limitations": [
            "Fixed endpoints, not training-seed population inference.",
            "Two selected tables, not overall strength.",
            "Intervals descriptive; no multiplicity-adjusted secondary claims.",
            "No action-level causal or K-training-effect claim.",
        ],
        "wall_seconds": time.time() - started,
        "ended_at": time.time(),
    }
    publish(RUN_ROOT / "analysis_result.json", value)
    return {"status": "PASS", "games": 2048, "wall_seconds": value["wall_seconds"]}
