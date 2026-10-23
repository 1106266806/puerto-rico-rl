"""Independent raw transaction reader and scalar/Fraction/multiplicity statistics."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f46_statistics import independent
from scripts.f55_context import CONDITIONS, RUN_ROOT, TABLES, read
from scripts.f55_protocol import check, sha

FIELDS = ("rank", "first", "tied_last", "native_fourth")


def extract_original(finish: float) -> dict[str, Any]:
    inventory = read(RUN_ROOT / "dev_task_manifest.json")["tasks"]
    index = read(RUN_ROOT / "dev_result.json")["transaction_sha256"]
    matrices = {
        t: {m: np.full((7, 64 if t == "X01" else 32, 4), -1, dtype=np.int64) for m in FIELDS}
        for t in TABLES
    }
    seen = set()
    if len(inventory) != 1120 or len(index) != 1120:
        raise ValueError("independent DEV task count differs")
    for number, spec in enumerate(inventory):
        check(finish)
        path = RUN_ROOT / "dev/transactions" / f"{number:05d}.json"
        if index.get(str(number)) != sha(path):
            raise ValueError("independent raw transaction SHA differs")
        transaction = read(path)
        if (
            transaction.get("status") != "COMMITTED"
            or transaction["spec"] != spec
            or len(transaction["rows"]) != 4
        ):
            raise ValueError("independent transaction identity differs")
        for row in transaction["rows"]:
            seat = row["focal"]
            key = (spec["table_id"], spec["model_id"], spec["seed_index"], seat)
            if key in seen or type(seat) is not int or seat not in range(4) or row["spec"] != spec:
                raise ValueError("independent duplicate/foreign seat")
            seen.add(key)
            players = {p["seat"]: p for p in row["players"]}
            if set(players) != {0, 1, 2, 3}:
                raise ValueError("independent terminal seat inventory differs")
            for player in players.values():
                if (
                    type(player["rank"]) is not int
                    or not 1 <= player["rank"] <= 4
                    or type(player["first_place"]) is not bool
                    or player["first_place"] != (player["rank"] == 1)
                ):
                    raise ValueError("independent integer rank/first differs")
            p = players[seat]
            rank = p["rank"]
            if any(
                v["rank"] != 1 + sum(o["rank"] < v["rank"] for o in players.values())
                for v in players.values()
            ):
                raise ValueError("competition rank gaps differ")
            for field, value in dict(
                rank=rank,
                first=int(p["first_place"]),
                tied_last=int(all(rank >= v["rank"] for v in players.values())),
                native_fourth=int(rank == 4),
            ).items():
                matrices[spec["table_id"]][field][
                    CONDITIONS.index(spec["model_id"]), spec["seed_index"], seat
                ] = value
    if len(seen) != 4480 or any(
        (tensor < 0).any() for table in matrices.values() for tensor in table.values()
    ):
        raise ValueError("independent incomplete tensor")
    return matrices


def recompute(matrices: dict[str, Any], draws_path: Path) -> dict[str, Any]:
    rng = np.random.default_rng(55055)
    generated = dict(
        seeds_64=rng.integers(0, 64, (10000, 64)),
        seeds_32=rng.integers(0, 32, (10000, 32)),
        repeats=rng.integers(0, 3, (10000, 3)),
    )
    with np.load(draws_path, allow_pickle=False) as saved:
        if set(saved.files) != set(generated) or any(
            not np.array_equal(saved[k], v) for k, v in generated.items()
        ):
            raise ValueError("independent bootstrap matrix identity differs")
    results: dict[str, Any] = {}
    for table in TABLES:
        metrics = matrices[table]
        n = 64 if table == "X01" else 32
        effects = {}
        for field, tensor in metrics.items():
            deltas = {
                name: np.zeros((3, n, 4), dtype=np.int64)
                for name in ("R_minus_U", "H_minus_U", "R_minus_H")
            }
            for rep in range(3):
                for seed in range(n):
                    for seat in range(4):
                        h = int(tensor[0, seed, seat])
                        u = int(tensor[CONDITIONS.index(f"s{rep}U"), seed, seat])
                        r = int(tensor[CONDITIONS.index(f"s{rep}R"), seed, seat])
                        sign = 1 if field == "first" else -1
                        deltas["R_minus_U"][rep, seed, seat] = sign * (r - u)
                        deltas["H_minus_U"][rep, seed, seat] = sign * (h - u)
                        deltas["R_minus_H"][rep, seed, seat] = sign * (r - h)
            effects[field] = {
                name: independent(delta, generated[f"seeds_{n}"], generated["repeats"])
                for name, delta in deltas.items()
            }
        absolute = {}
        for i, name in enumerate(CONDITIONS):
            absolute[name] = {
                field: float(
                    Fraction(sum(int(tensor[i, j, k]) for j in range(n) for k in range(4)), 4 * n)
                )
                for field, tensor in metrics.items()
            }
        results[table] = dict(effects=effects, absolute=absolute)
    primary = results["X01"]["effects"]["first"]["R_minus_U"]
    guard = results["D01"]["effects"]["first"]["R_minus_U"]
    gap = results["X01"]["effects"]["first"]["H_minus_U"]
    conclusion = "INSUFFICIENT_OR_INCONSISTENT"
    if (
        primary["exact_point"]["numerator"] * 20 >= primary["exact_point"]["denominator"]
        and min(primary["per_repeat"]) > 0
        and primary["cross_repeat_sensitivity_95_ci"][0] > 0
    ):
        conclusion = (
            "ROLE_REPLAY_FOLLOWUP_CANDIDATE"
            if guard["cross_repeat_sensitivity_95_ci"][0] >= -0.03
            else "SIGNAL_WITH_D01_TRADEOFF"
        )
    if gap["exact_point"]["numerator"] <= 0:
        conclusion = "DEGRADATION_NOT_REPLICATED"
    return dict(
        tables=results,
        interpretation=conclusion,
        primary=dict(X01=primary, D01=guard),
        method_interval="cross_repeat_sensitivity_95_ci",
        bootstrap_seed=55055,
        bootstrap_count=10000,
        scope="THREE_TRAINING_REPEATS_FOUR_FIXED_TABLES_NO_PROMOTION",
    )
