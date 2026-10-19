"""Frozen complete-data analysis and independent raw-shard re-extraction."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from scripts.f46_context import CONDITIONS, PROTOCOL, RUN_ROOT, TABLES, read
from scripts.f46_protocol import check, publish, verify_source
from scripts.f46_statistics import compare, independent, paired

METRICS = ("rank", "first", "tied_last", "native_fourth")


def extract(finish: float, *, audit: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    from scripts.f46_evaluation import committed, directory, make_tasks, validate_task_set

    tasks = read(RUN_ROOT / "dev_task_manifest.json")["tasks"]
    validate_task_set(tasks)
    if tasks != make_tasks("DEV"):
        raise ValueError("frozen task order differs")
    matrices = {
        t: {k: np.full((10, 64 if t == "X01" else 32, 4), -1, dtype=np.int64) for k in METRICS}
        for t in TABLES
    }
    bindings = {}
    behavior: dict[str, Any] = {table: {c: {} for c in CONDITIONS} for table in TABLES}
    replayed = 0
    inferences = 0
    from scripts.f46_trace import verify_replay

    for spec in tasks:
        check(finish)
        d = directory(RUN_ROOT / "evaluation/DEV", spec)
        receipt = committed(RUN_ROOT / "evaluation/DEV", spec)
        if receipt is None:
            raise ValueError("missing complete task")
        bindings[str(d / "shard.json")] = receipt["sha256"]
        shard = read(d / "shard.json")
        for row in shard["rows"]:
            # Audit deliberately locates the focal player by identity, not array offset.
            p = (
                next(p for p in row["players"] if p["seat"] == row["focal"])
                if audit
                else row["players"][row["focal"]]
            )
            dest = behavior[spec["table_id"]][spec["model_id"]]
            for key, value in p["behavior"].items():
                entries = (
                    {"role_" + k: v for k, v in value.items()}
                    if key == "role_frequencies"
                    else {key: value}
                )
                for label, count in entries.items():
                    if type(count) is not int:
                        raise ValueError("noninteger public behavior count")
                    dest[label] = dest.get(label, 0) + count
            ranks = [int(q["rank"]) for q in row["players"]]
            vals = (
                p["rank"],
                int(p["first_place"]),
                int(p["rank"] == max(ranks)),
                int(p["rank"] == 4),
            )
            index = (CONDITIONS.index(spec["model_id"]), spec["seed_index"], row["focal"])
            for metric, v in zip(METRICS, vals, strict=True):
                if matrices[spec["table_id"]][metric][index] != -1:
                    raise ValueError("duplicate focal row")
                matrices[spec["table_id"]][metric][index] = v
            inferences += row["model_inference_calls"]
            if audit and row["trace"] is not None:
                verify_replay(row["trace"], finish)
                replayed += 1
    if any(np.any(a < 0) for table in matrices.values() for a in table.values()):
        raise ValueError("missing tensor cell")
    if audit and replayed != 1280:
        raise ValueError("independent fixed replay coverage differs")
    return matrices, dict(
        tasks=len(tasks),
        games=len(tasks) * 4,
        replayed_trace_games=replayed,
        model_inference_calls=inferences,
        shard_hashes=bindings,
        behavior_totals=behavior,
    )


def calculate(matrices: dict[str, Any], *, audit: bool = False) -> dict[str, Any]:
    with np.load(RUN_ROOT / "bootstrap_draws.npz") as frozen:
        results = {}
        for table, metrics in matrices.items():
            n = 64 if table == "X01" else 32
            d = frozen[f"seeds_{n}"]
            reps = frozen["repeats"]
            values = {}
            for metric, a in metrics.items():
                h = a[0]
                c = np.stack([a[CONDITIONS.index(f"C{s}")] for s in range(3)])
                hc = np.stack([a[CONDITIONS.index(f"HC{s}")] for s in range(3)])
                ch = np.stack([a[CONDITIONS.index(f"CH{s}")] for s in range(3)])
                orientation = -1 if metric in {"rank", "tied_last", "native_fourth"} else 1
                rescue = orientation * (hc - c)
                damage = orientation * (h[None] - ch)
                gap = orientation * (h[None] - c)
                f = independent if audit else paired
                values[metric] = {
                    name: f(delta, d, reps)
                    for name, delta in {
                        "rescue": rescue,
                        "damage": damage,
                        "interaction": rescue - damage,
                        "H_minus_C": gap,
                    }.items()
                }
            absolute = {}
            for k, condition in enumerate(CONDITIONS):
                ranks = metrics["rank"][k]
                absolute[condition] = {
                    "mean_rank": float(ranks.sum()) / (n * 4),
                    "first_rate": float(metrics["first"][k].sum()) / (n * 4),
                    "tied_last_rate": float(metrics["tied_last"][k].sum()) / (n * 4),
                    "native_fourth_rate": float(metrics["native_fourth"][k].sum()) / (n * 4),
                    "rank_distribution": {
                        str(j): int(np.count_nonzero(ranks == j)) for j in range(1, 5)
                    },
                    "per_seed_rank": (ranks.sum(axis=1) / 4).tolist(),
                    "per_seat_rank": (ranks.sum(axis=0) / n).tolist(),
                }
            results[table] = dict(effects=values, absolute=absolute)
    r = results["X01"]["effects"]["first"]["rescue"]
    d = results["X01"]["effects"]["first"]["damage"]
    gap = results["X01"]["effects"]["first"]["H_minus_C"]
    rp = r["point"] >= 0.05 and r["descriptive_95_ci"][0] > 0
    dp = d["point"] >= 0.05 and d["descriptive_95_ci"][0] > 0
    conclusion = (
        "STRONG_BIDIRECTIONAL_SUPPORT"
        if rp and dp and all(x > 0 for x in r["per_repeat"] + d["per_repeat"])
        else "RESCUE_ONLY_OR_INTERACTION"
        if rp and not dp
        else "DAMAGE_ONLY"
        if dp and not rp
        else "INSUFFICIENT_OR_INCONSISTENT"
    )
    if gap["point"] <= 0:
        conclusion = "H_C_DEGRADATION_NOT_REPLICATED"
    return dict(
        tables=results,
        interpretation=conclusion,
        primary=dict(rescue=r, damage=d),
        scope="FIXED_THREE_ENDPOINTS_FOUR_TABLE_MECHANISM_ONLY",
        bootstrap_count=10000,
        bootstrap_seed=46046,
    )


def analyze(finish: float) -> dict[str, Any]:
    verify_source()
    started = time.time()
    for name in ("validation_g1.json", "validation_g5.json"):
        v = read(RUN_ROOT / name)
        if v["status"] != "PASS" or len(v["results"]) != 12:
            raise ValueError("full G1/G5 required before effects")
    if read(RUN_ROOT / "dev_result.json")["games"] != 6400:
        raise ValueError("complete formal data required")
    matrices, inventory = extract(finish)
    result = dict(
        status="PASS",
        protocol=PROTOCOL,
        statistics=calculate(matrices),
        counts={k: v for k, v in inventory.items() if k != "shard_hashes"},
        scientific_updates=0,
        extra_shadow_inference=0,
        recommendation_role="H",
        default_model="F21",
        promotion_status="NOT_AUTHORIZED",
        wall_seconds=time.time() - started,
    )
    publish(RUN_ROOT / "analysis_shard_index.json", inventory["shard_hashes"])
    publish(RUN_ROOT / "analysis_result.json", result)
    return dict(status="PASS", wall_seconds=result["wall_seconds"])


def independent_audit(finish: float) -> dict[str, Any]:
    verify_source()
    started = time.time()
    matrices, inventory = extract(finish, audit=True)
    expected = read(RUN_ROOT / "analysis_result.json")
    from scripts.f46_independent import recompute

    result = compare(expected["statistics"], recompute(matrices), "statistics")
    compare(expected["counts"]["behavior_totals"], inventory["behavior_totals"], "behavior_totals")
    if inventory["shard_hashes"] != read(RUN_ROOT / "analysis_shard_index.json"):
        raise ValueError("raw shard index differs")
    return dict(
        **result,
        method="INDEPENDENT_FOCAL_ID_EXTRACTION_FRACTION_MULTIPLICITY",
        tasks=inventory["tasks"],
        games=inventory["games"],
        replayed_trace_games=inventory["replayed_trace_games"],
        wall_seconds=time.time() - started,
    )
