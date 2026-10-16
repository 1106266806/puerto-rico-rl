"""Independent Python reductions and count-weighted seed bootstrap for F42."""

from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any

import numpy as np

from scripts.f42_context import MODELS, RUN_ROOT, TABLES, read
from scripts.f42_data import iter_inputs, validated_shadow
from scripts.f42_protocol import check, publish, sha


def scalar_metrics(ids: list[int], hp: list[float], cp: list[float]) -> dict[str, Any]:
    hs, cs = math.fsum(hp), math.fsum(cp)
    h, c = [x / hs for x in hp], [x / cs for x in cp]
    ih = max(range(len(ids)), key=lambda i: (h[i], -ids[i]))
    ic = max(range(len(ids)), key=lambda i: (c[i], -ids[i]))
    ordered = sorted(h, reverse=True)
    margin = None if len(ids) == 1 else ordered[0] - ordered[1]
    return {
        "disagreement": ih != ic,
        "h_margin": margin,
        "c_probability_of_h_action": c[ih],
        "h_action_probability_drop": h[ih] - c[ih],
        "total_variation": 0.5 * math.fsum(abs(a - b) for a, b in zip(h, c, strict=True)),
        "margin_bin": "FORCED"
        if margin is None
        else "0..0.02"
        if margin <= 0.02
        else "0.02..0.10"
        if margin <= 0.10
        else "0.10..1",
    }


def independent_bootstrap(delta: np.ndarray, draws: np.ndarray) -> dict[str, Any]:
    weights = np.zeros((10000, 16), dtype=np.int64)
    for b, row in enumerate(draws):
        for s in row:
            weights[b, int(s)] += 1
    point, per_seat, per_seed, loo_all, flips_all, intervals = [], [], [], [], [], []
    for repeat in delta:
        p_row, seat_row, seed_row, loo_row, flip_row, ci_row = [], [], [], [], [], []
        for table in repeat:
            paired = [math.fsum(map(float, row)) / 4 for row in table]
            mean = math.fsum(paired) / 16
            boot = weights @ np.asarray(paired) / 16
            ordered = sorted(map(float, boot))

            def quantile(q: float, ordered: list[float] = ordered) -> float:
                index = 9999 * q
                lo, hi = math.floor(index), math.ceil(index)
                return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo)

            loo = [math.fsum(x for j, x in enumerate(paired) if j != s) / 15 for s in range(16)]
            p_row.append(mean)
            seat_row.append(
                [math.fsum(float(table[s, f]) for s in range(16)) / 16 for f in range(4)]
            )
            seed_row.append(paired)
            loo_row.append(loo)
            flip_row.append(sum((mean > 0 and x < 0) or (mean < 0 and x > 0) for x in loo))
            ci_row.append([quantile(0.025), quantile(0.975)])
        point.append(p_row)
        per_seat.append(seat_row)
        per_seed.append(seed_row)
        loo_all.append(loo_row)
        flips_all.append(flip_row)
        intervals.append(ci_row)
    return {
        "point": point,
        "per_seat": per_seat,
        "per_seed": per_seed,
        "leave_one_seed_out": loo_all,
        "leave_one_seed_out_sign_flips": flips_all,
        "leave_one_seed_out_min": [[min(v) for v in repeat] for repeat in loo_all],
        "leave_one_seed_out_max": [[max(v) for v in repeat] for repeat in loo_all],
        "fixed_endpoint_equal_mean": [math.fsum(row[t] for row in point) / 3 for t in range(4)],
        "descriptive_95_ci": np.asarray(intervals).transpose(2, 0, 1).tolist(),
    }


def compare(a: Any, b: Any, count: list[int], errors: list[float]) -> None:
    if isinstance(a, dict):
        for key in a:
            compare(a[key], b[key], count, errors)
    elif isinstance(a, (list, tuple)):
        if len(a) != len(b):
            raise ValueError("independent shape mismatch")
        for x, y in zip(a, b, strict=True):
            compare(x, y, count, errors)
    elif isinstance(a, (int, float, bool)):
        if not math.isfinite(float(a)) or not math.isfinite(float(b)):
            raise ValueError("nonfinite independent statistic")
        error = abs(float(a) - float(b))
        if error > 1e-12:
            raise ValueError(f"independent numeric mismatch: {a} != {b}")
        count[0] += 1
        errors[0] = max(errors[0], error)
    elif a != b:
        raise ValueError("independent categorical mismatch")


def audit(finish: float) -> dict[str, Any]:
    g5 = read(RUN_ROOT / "validation_g5.json")
    if g5["status"] != "PASS" or len(g5["results"]) != 12:
        raise ValueError("independent final audit lacks complete G5")
    started = time.time()
    result = read(RUN_ROOT / "analysis_result.json")
    result_hash = sha(RUN_ROOT / "analysis_result.json")
    draws = np.load(RUN_ROOT / "bootstrap_draws.npy", allow_pickle=False)
    if sha(RUN_ROOT / "bootstrap_draws.npy") != result["bootstrap_draws_sha256"]:
        raise ValueError("draw hash mismatch")
    arrays = {
        m: {
            "rank": np.full((4, 16, 4), np.nan),
            "first": np.full((4, 16, 4), np.nan),
            "last": np.full((4, 16, 4), np.nan),
        }
        for m in MODELS
    }
    columns = (
        "c_probability_of_h_action",
        "h_action_probability_drop",
        "total_variation",
        "saved_H_to_C_KL",
    )
    groups: dict[str, Any] = {}
    role_games: dict[str, Any] = {}
    total = 0
    disagreements = 0
    for spec, shard, analysis in iter_inputs(finish):
        check(finish)
        origin, table = spec["model_id"], spec["table_id"]
        for raw in shard["rows"]:
            ix = (TABLES.index(table), spec["seed_index"], raw["focal"])
            arrays[origin]["rank"][ix] = raw["terminal_rank"]
            arrays[origin]["first"][ix] = raw["first_place"]
            arrays[origin]["last"][ix] = raw["terminal_rank"] == max(
                player["rank"] for player in raw["players"]
            )
            game = next(g for g in analysis["analyses"] if g["focal"] == raw["focal"])
            role_values: dict[str, list[Any]] = defaultdict(list)
            for row in validated_shadow(raw, game):
                m = scalar_metrics(
                    row["legal_ids"], row["H_probabilities"], row["candidate_probabilities"]
                )
                m["saved_H_to_C_KL"] = row["H_to_candidate_kl"]
                key = "|".join((origin, table, row["model_id"], row["decision_kind"]))
                cell = groups.setdefault(
                    key,
                    {
                        "n": 0,
                        "diff": 0,
                        "games": set(),
                        "legal": defaultdict(int),
                        "bins": {},
                        "columns": {k: [] for k in columns},
                        "margins": [],
                    },
                )
                cell["n"] += 1
                cell["diff"] += int(m["disagreement"])
                cell["games"].add((spec["seed_index"], raw["focal"]))
                cell["legal"][str(len(row["legal_ids"]))] += 1
                bc = cell["bins"].setdefault(m["margin_bin"], {"states": 0, "disagreements": 0})
                bc["states"] += 1
                bc["disagreements"] += int(m["disagreement"])
                for k in columns:
                    cell["columns"][k].append(float(m[k]))
                if m["h_margin"] is not None:
                    cell["margins"].append(m["h_margin"])
                if row["decision_kind"] == "choose_role" and origin == "H":
                    role_values[row["model_id"]].append(
                        [float(m[k]) for k in ("disagreement", *columns)]
                    )
                total += 1
                disagreements += int(m["disagreement"])
            for model, rows in role_values.items():
                role_games["|".join((table, model, str(spec["seed_index"]), str(raw["focal"])))] = [
                    math.fsum(v[i] for v in rows) / len(rows) for i in range(5)
                ]
    if (total, disagreements) != (141141, 6127) or set(groups) != set(result["action_groups"]):
        raise ValueError("independent coverage/count differs")
    count, errors = [0], [0.0]
    for k, c in groups.items():
        primary = result["action_groups"][k]
        compare(
            {
                "states": c["n"],
                "disagreements": c["diff"],
                "game_count": len(c["games"]),
                "legal_action_counts": dict(c["legal"]),
                "margin_bins": c["bins"],
            },
            primary,
            count,
            errors,
        )
        compare(
            {
                **{name: math.fsum(v) / c["n"] for name, v in c["columns"].items()},
                "disagreement": c["diff"] / c["n"],
            },
            primary["state_weighted_means"],
            count,
            errors,
        )
        compare(math.fsum(c["margins"]), primary["h_margin_sum"], count, errors)
    compare(role_games, result["H_origin_role_game_values"], count, errors)
    for table in TABLES:
        for endpoint in MODELS[1:]:
            values = [
                role_games["|".join((table, endpoint, str(seed), str(seat)))]
                for seed in range(16)
                for seat in range(4)
            ]
            mean = [math.fsum(row[i] for row in values) / 64 for i in range(5)]
            compare(
                mean,
                result["H_origin_role_equal_game_summary"][table + "|" + endpoint][
                    "equal_game_seat_seed_mean"
                ],
                count,
                errors,
            )
    rank_delta = np.stack([arrays["H"]["rank"] - arrays[m]["rank"] for m in MODELS[1:]])
    first_delta = np.stack([arrays[m]["first"] - arrays["H"]["first"] for m in MODELS[1:]])
    for metric, delta in (("rank_gain", rank_delta), ("first_gain", first_delta)):
        compare(independent_bootstrap(delta, draws), result["summaries"][metric], count, errors)
    for endpoint in MODELS:
        for ti, t in enumerate(TABLES):
            ranks = arrays[endpoint]["rank"][ti]
            compare(
                {
                    "rank_counts": {
                        str(v): int((ranks == v).sum()) for v in sorted(set(ranks.ravel()))
                    },
                    "last_place_rate": float(arrays[endpoint]["last"][ti].mean()),
                    "rank_four_rate": float((ranks == 4).mean()),
                    "per_seat_last_place_rate": arrays[endpoint]["last"][ti].mean(axis=0).tolist(),
                    "first_place_rate": float(arrays[endpoint]["first"][ti].mean()),
                },
                result["rank_distributions"][endpoint + "|" + t],
                count,
                errors,
            )
    if sha(RUN_ROOT / "analysis_result.json") != result_hash:
        raise ValueError("analysis changed during independent audit")
    check(finish)
    value = {
        "status": "PASS",
        "method": "PYTHON_FSUM_MAX_AND_SEED_MULTIPLICITY_WEIGHTS",
        "comparison_rows": total,
        "greedy_disagreements": disagreements,
        "values_checked": count[0],
        "maximum_absolute_error": errors[0],
        "tolerance": 1e-12,
        "analysis_result_sha256": result_hash,
        "wall_seconds": time.time() - started,
        "ended_at": time.time(),
    }
    publish(RUN_ROOT / "independent_numeric_audit.json", value)
    return value
