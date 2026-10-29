"""Exact task membership and independently audited crossed paired inference."""

from __future__ import annotations

import hashlib
from fractions import Fraction
from typing import Any

import numpy as np
from experiment_ops.core import Refused, read
from f21_lr_retention.statistics import linear

from f21_recheck import storage
from f21_recheck.protocol import MODELS, SPLITS, game_seed, keys

METRICS = ("rank", "joint_first", "score_margin")


def rows(
    m: dict[str, Any], split: str, tables: tuple[str, ...], *, qualified: bool = False
) -> list[dict[str, Any]]:
    from f21_recheck.science import opponents

    result = []
    for name, table, index in keys(split, tables, qualified=qualified):
        directory = storage.directory(m, split, name, table, index)
        receipt = storage.verify(m, directory)
        identity = receipt["identity"]
        if identity != {
            "split": split,
            "model": name,
            "table": table,
            "seed_index": index,
            "games": 4,
            "data_file": identity["data_file"],
            "binding": m["binding"],
        }:
            raise Refused("evaluation receipt identity differs")
        payload = read(directory / identity["data_file"])
        if payload["optimizer_steps"] != 0:
            raise Refused("evaluation invoked optimizer")
        data = payload["rows"]
        if len(data) != 4 or {r["seat"] for r in data} != set(range(4)):
            raise Refused("four-seat block incomplete/duplicate")
        for row in data:
            seat = row["seat"]
            if (row["model"], row["table"], row["split"], row["seed_index"], row["seed"]) != (
                name,
                table,
                split,
                index,
                game_seed(split, index),
            ):
                raise Refused("row key/seed differs")
            if row["opponents"] != opponents(split, table, index, seat)[1]:
                raise Refused("actual opponent class/order/random stream differs")
            if any(type(row[x]) is not int for x in METRICS) or not 1 <= row["rank"] <= 4:
                raise Refused("invalid/noninteger score")
            if row["joint_first"] != int(row["rank"] == 1):
                raise Refused("first/rank differs")
        result.extend(data)
    return result


def summarize(data: list[dict[str, Any]], split: str, tables: tuple[str, ...]) -> dict[str, Any]:
    n = SPLITS[split]
    expected = {(name, table, i, s) for name, table, i in keys(split, tables) for s in range(4)}
    actual = [(r["model"], r["table"], r["seed_index"], r["seat"]) for r in data]
    if len(actual) != len(expected) or set(actual) != expected:
        raise Refused("statistics requires frozen complete unique keys")
    by_key = dict(zip(actual, data, strict=True))
    values: dict[tuple[str, str, str], Any] = {}
    means = {}
    for name in MODELS:
        for table in tables:
            summary = {}
            for metric in METRICS:
                raw = np.array(
                    [[by_key[name, table, i, s][metric] for s in range(4)] for i in range(n)],
                    dtype=np.int64,
                )
                exact = Fraction(sum(int(x) for x in raw.flat), n * 4)
                if float(exact) != float(raw.mean()):
                    raise Refused("independent exact mean differs")
                values[name, table, metric] = raw.mean(axis=1)
                summary[metric] = {
                    "mean": float(exact),
                    "exact": str(exact),
                    "per_seat": [float(x) for x in raw.mean(axis=0)],
                }
            means[f"{name}/{table}"] = summary
    result: dict[str, Any] = {
        "status": "PASS",
        "split": split,
        "tables": list(tables),
        "games": len(data),
        "means": means,
        "promotion_status": "NOT_AUTHORIZED",
    }
    if split != "HOLDOUT":
        return result
    rng = np.random.default_rng(2026103001)
    train = rng.integers(0, 3, size=(10000, 3))
    evaluation = rng.integers(0, n, size=(10000, n))
    tc = np.stack([(train == i).sum(axis=1) for i in range(3)], axis=1)
    ec = np.stack([(evaluation == i).sum(axis=1) for i in range(n)], axis=1)
    effects: dict[str, Any] = {}
    for contrast in ("C_vs_A", "M_vs_A", "M_vs_C", "M_vs_F21", "C_vs_F21"):
        for metric in METRICS:
            paired = {}
            for table in tables:
                left_arm, right_arm = contrast.split("_vs_")
                v = np.stack(
                    [
                        values[f"s{r}{left_arm}", table, metric]
                        - values[f"s{r}{right_arm}" if right_arm != "F21" else "F21", table, metric]
                        for r in range(3)
                    ]
                )
                paired[table] = -v if metric == "rank" else v
            paired["equal_tables"] = np.stack(list(paired.values())).mean(axis=0)
            for table, v in paired.items():
                direct = v[train[:, :, None], evaluation[:, None, :]].mean(axis=(1, 2))
                audit = np.einsum("nr,ri,ni->n", tc, v, ec) / (3 * n)
                if not np.allclose(direct, audit, rtol=0, atol=1e-12):
                    raise Refused("independent weighted bootstrap differs")
                low, high = np.quantile(direct, [0.025, 0.975], method="linear")
                if (
                    max(
                        abs(low - linear(audit, Fraction(1, 40))),
                        abs(high - linear(audit, Fraction(39, 40))),
                    )
                    > 1e-12
                ):
                    raise Refused("independent linear quantile differs")
                effects[f"{contrast}/{metric}/{table}"] = {
                    "gain": float(v.mean()),
                    "ci95": [float(low), float(high)],
                    "per_training_seed": [float(x) for x in v.mean(axis=1)],
                }

    def retained(contrast: str, table: str) -> bool:
        return all(
            effects[f"{contrast}/{metric}/{table}"]["ci95"][0] > -margin
            for metric, margin in (("rank", 0.10), ("joint_first", 0.05))
        )

    gates = {
        f"{contrast}_retained/{table}": retained(contrast, table)
        for contrast in ("C_vs_A", "M_vs_A", "M_vs_C", "M_vs_F21", "C_vs_F21")
        for table in tables
    }
    if "M2" in tables:
        primary = [effects[f"{c}/rank/M2"] for c in ("M_vs_C", "M_vs_A")]
        repeats = primary[0]["per_training_seed"]
        gates["primary_repair_signal"] = (
            all(x["gain"] >= 0.10 and x["ci95"][0] > 0 for x in primary)
            and sum(x > 0 for x in repeats) >= 2
            and min(repeats) >= -0.10
        )
        gates["M2_shortfall_retained"] = retained("M_vs_F21", "M2")
    if "E" in tables:
        gates["expert_retained"] = retained("M_vs_F21", "E") and retained("M_vs_A", "E")
    if "S" in tables:
        gates["strategic_retained"] = retained("M_vs_C", "S") and retained("M_vs_A", "S")
    if set(tables) == {"E", "M2", "S"}:
        gates["bounded_repair_success"] = all(
            gates[k]
            for k in (
                "primary_repair_signal",
                "M2_shortfall_retained",
                "expert_retained",
                "strategic_retained",
            )
        )
    result.update(
        effects=effects,
        gates=gates,
        bootstrap=10000,
        statistics_seed=2026103001,
        independent_numeric_audit=True,
        independent_training_pairs=3,
        paired_evaluation_seed_blocks=n,
        seats_per_block=4,
        draws_sha256=hashlib.sha256(train.tobytes() + evaluation.tobytes()).hexdigest(),
    )
    return result
