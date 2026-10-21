"""Independent effect construction and scalar absolute summaries for the F46 audit."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f46_statistics import independent
from scripts.f50_context import CONDITIONS


def recompute(matrices: dict[str, Any], draws_path: Path) -> dict[str, Any]:
    rng = np.random.default_rng(46046)
    generated = {
        "seeds_64": rng.integers(0, 64, (10000, 64)),
        "seeds_32": rng.integers(0, 32, (10000, 32)),
        "repeats": rng.integers(0, 3, (10000, 3)),
    }
    with np.load(draws_path) as saved:
        if set(saved.files) != set(generated) or any(
            not np.array_equal(saved[k], v) for k, v in generated.items()
        ):
            raise ValueError("independent bootstrap RNG/matrix binding differs")
    results: dict[str, Any] = {}
    for table, metrics in matrices.items():
        n = 64 if table == "X01" else 32
        effects = {}
        for metric, tensor in metrics.items():
            values = {
                name: np.zeros((3, n, 4), dtype=np.int64)
                for name in ("rescue", "damage", "interaction", "H_minus_C")
            }
            for rep in range(3):
                ids = {name: CONDITIONS.index(f"{name}{rep}") for name in ("C", "HC", "CH")}
                for seed in range(n):
                    for seat in range(4):
                        h = int(tensor[CONDITIONS.index("H"), seed, seat])
                        c = int(tensor[ids["C"], seed, seat])
                        hc = int(tensor[ids["HC"], seed, seat])
                        ch = int(tensor[ids["CH"], seed, seat])
                        if metric == "first":
                            rescue = hc - c
                            damage = h - ch
                            gap = h - c
                        else:
                            rescue = c - hc
                            damage = ch - h
                            gap = c - h
                        values["rescue"][rep, seed, seat] = rescue
                        values["damage"][rep, seed, seat] = damage
                        values["interaction"][rep, seed, seat] = rescue - damage
                        values["H_minus_C"][rep, seed, seat] = gap
            effects[metric] = {
                k: independent(v, generated[f"seeds_{n}"], generated["repeats"])
                for k, v in values.items()
            }
        absolute = {}
        for model, condition in enumerate(CONDITIONS):
            rows = [[int(metrics["rank"][model, j, k]) for k in range(4)] for j in range(n)]
            totals = {
                metric: sum(int(metrics[metric][model, j, k]) for j in range(n) for k in range(4))
                for metric in metrics
            }
            absolute[condition] = dict(
                mean_rank=float(Fraction(totals["rank"], 4 * n)),
                first_rate=float(Fraction(totals["first"], 4 * n)),
                tied_last_rate=float(Fraction(totals["tied_last"], 4 * n)),
                native_fourth_rate=float(Fraction(totals["native_fourth"], 4 * n)),
                rank_distribution={
                    str(rank): sum(v == rank for row in rows for v in row) for rank in range(1, 5)
                },
                per_seed_rank=[float(Fraction(sum(row), 4)) for row in rows],
                per_seat_rank=[float(Fraction(sum(row[k] for row in rows), n)) for k in range(4)],
            )
        results[table] = dict(effects=effects, absolute=absolute)
    first = results["X01"]["effects"]["first"]
    res = first["rescue"]
    dam = first["damage"]
    rescue_supported = res["point"] >= 0.05 and min(res["descriptive_95_ci"]) > 0
    damage_supported = dam["point"] >= 0.05 and min(dam["descriptive_95_ci"]) > 0
    if first["H_minus_C"]["point"] <= 0:
        decision = "H_C_DEGRADATION_NOT_REPLICATED"
    elif rescue_supported and damage_supported and min(res["per_repeat"] + dam["per_repeat"]) > 0:
        decision = "STRONG_BIDIRECTIONAL_SUPPORT"
    elif rescue_supported and not damage_supported:
        decision = "RESCUE_ONLY_OR_INTERACTION"
    elif damage_supported and not rescue_supported:
        decision = "DAMAGE_ONLY"
    else:
        decision = "INSUFFICIENT_OR_INCONSISTENT"
    return dict(
        tables=results,
        interpretation=decision,
        primary=dict(rescue=res, damage=dam),
        scope="FIXED_THREE_ENDPOINTS_FOUR_TABLE_MECHANISM_ONLY",
        bootstrap_count=10000,
        bootstrap_seed=46046,
    )


def extract_original(finish: float) -> tuple[dict[str, Any], dict[str, Any]]:
    """Independent raw-record reader; never calls the primary tensor extractor."""
    from scripts.f50_context import INPUT_ROOT, RUN_ROOT, TABLES, read
    from scripts.f50_data import tasks
    from scripts.f50_protocol import canonical, check, sha

    fields = ("rank", "first", "tied_last", "native_fourth")
    matrices = {
        table: {
            field: np.full((10, 64 if table == "X01" else 32, 4), -1, dtype=np.int64)
            for field in fields
        }
        for table in TABLES
    }
    behavior: dict[str, Any] = {
        table: {condition: {} for condition in CONDITIONS} for table in TABLES
    }
    inventory = read(RUN_ROOT / "origin_transaction_index.json")
    seen: set[tuple[str, str, int, int]] = set()
    for spec in tasks("DEV"):
        check(finish)
        directory = (
            INPUT_ROOT
            / "evaluation/DEV"
            / spec["model_id"]
            / spec["table_id"]
            / f"seed_{spec['seed_index']:04d}"
        )
        for filename in ("commit.json", "shard.json"):
            path = directory / filename
            if inventory.get(str(path)) != sha(path):
                raise ValueError(f"independent.{spec['task_id']}.{filename}: SHA differs")
        receipt, raw = read(directory / "commit.json"), read(directory / "shard.json")
        if (
            receipt["task_id"] != spec["task_id"]
            or receipt["sha256"] != sha(directory / "shard.json")
            or canonical(raw["spec"]) != canonical(spec)
        ):
            raise ValueError(f"independent.{spec['task_id']}: transaction differs")
        if len(raw["rows"]) != 4:
            raise ValueError(f"independent.{spec['task_id']}: expected=4 actual={len(raw['rows'])}")
        for row in raw["rows"]:
            seat = row["focal"]
            key = (spec["table_id"], spec["model_id"], spec["seed_index"], seat)
            if (
                type(seat) is not int
                or seat not in range(4)
                or key in seen
                or canonical(row["spec"]) != canonical(spec)
            ):
                raise ValueError(
                    f"independent.{spec['task_id']}.seat: duplicate or identity differs"
                )
            seen.add(key)
            players = {player["seat"]: player for player in row["players"]}
            if len(row["players"]) != 4 or set(players) != {0, 1, 2, 3}:
                raise ValueError(f"independent.{spec['task_id']}.players: seat set differs")
            for player in players.values():
                if (
                    type(player["rank"]) is not int
                    or not 1 <= player["rank"] <= 4
                    or type(player["first_place"]) is not bool
                    or player["first_place"] != (player["rank"] == 1)
                ):
                    raise ValueError(
                        f"independent.{spec['task_id']}.player: integer rank/boolean differs"
                    )
            focal = players[seat]
            ranks = [player["rank"] for player in players.values()]
            rank = focal["rank"]
            values = dict(
                rank=rank,
                first=int(focal["first_place"]),
                tied_last=int(all(rank >= x for x in ranks)),
                native_fourth=int(rank == 4),
            )
            for field in fields:
                matrices[spec["table_id"]][field][
                    CONDITIONS.index(spec["model_id"]), spec["seed_index"], seat
                ] = values[field]
            target = behavior[spec["table_id"]][spec["model_id"]]
            for label, amount in focal["behavior"].items():
                pairs = (
                    [("role_" + role, count) for role, count in amount.items()]
                    if label == "role_frequencies"
                    else [(label, amount)]
                )
                for name, count in pairs:
                    if type(count) is not int or count < 0:
                        raise ValueError(
                            f"independent.{spec['task_id']}.behavior.{name}: invalid integer"
                        )
                    target[name] = target.get(name, 0) + count
    if len(seen) != 6400 or any(
        np.any(array < 0) for metrics in matrices.values() for array in metrics.values()
    ):
        raise ValueError("independent raw extraction incomplete")
    return matrices, behavior
