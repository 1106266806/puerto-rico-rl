"""Crossed training/evaluation-seed inference, with separate exact numeric checks."""

from __future__ import annotations

import hashlib
from fractions import Fraction
from typing import Any

import numpy as np
from experiment_ops.core import Refused, read

from f21_lr_retention import storage
from f21_lr_retention.protocol import SCIENCE, game_seed, models, task_keys

METRICS = ("rank", "joint_first", "score_margin")


def rows(m: dict[str, Any], split: str) -> list[dict[str, Any]]:
    result = []
    for model, table, index in task_keys(split):
        directory = storage.run_root(m) / "evaluation" / split / f"{model}_{table}_{index:03}"
        receipt = storage.verify(m, directory)
        expected = {
            "split": split,
            "model": model,
            "table": table,
            "seed_index": index,
            "games": 4,
            "data_file": receipt["identity"]["data_file"],
            "binding": m["binding"],
        }
        if receipt["identity"] != expected:
            raise Refused("evaluation transaction identity differs")
        data = read(directory / receipt["identity"]["data_file"])["rows"]
        if len(data) != 4 or {r["seat"] for r in data} != set(range(4)):
            raise Refused("four-seat evaluation block incomplete")
        for row in data:
            if (row["model"], row["table"], row["seed_index"], row["split"], row["seed"]) != (
                model,
                table,
                index,
                split,
                game_seed(split, index),
            ):
                raise Refused("evaluation row key differs")
            if any(type(row[k]) is not int for k in METRICS) or not 1 <= row["rank"] <= 4:
                raise Refused("non-integer evaluation outcome")
            if row["joint_first"] not in (0, 1) or row["joint_first"] != int(row["rank"] == 1):
                raise Refused("first-place/rank inconsistency")
        result.extend(data)
    expected_keys = {
        (model, table, index, seat) for model, table, index in task_keys(split) for seat in range(4)
    }
    actual = {(r["model"], r["table"], r["seed_index"], r["seat"]) for r in result}
    if len(result) != len(expected_keys) or actual != expected_keys:
        raise Refused("evaluation missing/duplicate keys")
    return result


def linear(values: np.ndarray[Any, Any], probability: Fraction) -> float:
    ordered = sorted(float(x) for x in values)
    position = probability * (len(ordered) - 1)
    low = position.numerator // position.denominator
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return float((1 - weight) * Fraction(ordered[low]) + weight * Fraction(ordered[high]))


def summarize(data: list[dict[str, Any]], *, split: str = "HOLDOUT") -> dict[str, Any]:
    n = 8 if split == "DEV" else 128
    expected = {(model, table, i, s) for model, table, i in task_keys(split) for s in range(4)}
    keys = [(r["model"], r["table"], r["seed_index"], r["seat"]) for r in data]
    if len(keys) != len(expected) or set(keys) != expected:
        raise Refused("statistics requires complete unique frozen evaluation")
    values: dict[tuple[str, str, str], np.ndarray[Any, Any]] = {}
    means = {}
    by_key = {key: row for key, row in zip(keys, data, strict=True)}
    for model in models():
        for table in SCIENCE["tables"]:
            summary = {}
            for metric in METRICS:
                raw = np.asarray(
                    [[by_key[model, table, i, s][metric] for s in range(4)] for i in range(n)],
                    dtype=np.int64,
                )
                exact = Fraction(sum(int(x) for x in raw.flat), n * 4)
                values[model, table, metric] = raw.mean(axis=1)
                if float(exact) != float(raw.mean()):
                    raise Refused("independent Fraction mean differs")
                summary[metric] = {
                    "mean": float(exact),
                    "exact": str(exact),
                    "per_seat": [float(x) for x in raw.mean(axis=0)],
                }
            means[model + "/" + table] = summary
    result: dict[str, Any] = {
        "status": "PASS",
        "split": split,
        "games": len(data),
        "means": means,
        "promotion_status": "NOT_AUTHORIZED",
    }
    if split == "DEV":
        return result
    rng = np.random.default_rng(SCIENCE["statistics_seed"])
    train_draws = rng.integers(0, 3, size=(10000, 3))
    eval_draws = rng.integers(0, n, size=(10000, n))
    # The audit computes equivalent weighted sums, rather than using the direct indexing path.
    train_counts = np.stack([(train_draws == i).sum(axis=1) for i in range(3)], axis=1)
    eval_counts = np.stack([(eval_draws == i).sum(axis=1) for i in range(n)], axis=1)
    effects: dict[str, Any] = {}
    for contrast in ("B_vs_A", "A_vs_F21", "B_vs_F21"):
        for metric in METRICS:
            tables = []
            for table in SCIENCE["tables"]:
                paired = []
                for rep in range(3):
                    a = "s" + str(rep) + ("A" if contrast == "A_vs_F21" else "B")
                    b = "s" + str(rep) + "A" if contrast == "B_vs_A" else "F21"
                    v = values[a, table, metric] - values[b, table, metric]
                    paired.append(-v if metric == "rank" else v)
                tables.append(np.stack(paired))
            for table, v in zip(
                ("strategic", "experts", "equal_tables"),
                (*tables, (tables[0] + tables[1]) / 2),
                strict=True,
            ):
                direct = v[train_draws[:, :, None], eval_draws[:, None, :]].mean(axis=(1, 2))
                audit = np.einsum("nr,ri,ni->n", train_counts, v, eval_counts) / (3 * n)
                if not np.allclose(direct, audit, rtol=0, atol=1e-12):
                    raise Refused("independent crossed-bootstrap audit differs")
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
    primary = effects["B_vs_A/rank/strategic"]
    consistency = (
        sum(x > 0 for x in primary["per_training_seed"]) >= 2
        and min(primary["per_training_seed"]) >= -0.10
    )
    retention = all(
        effects[f"{c}/{metric}/experts"]["ci95"][0] > -margin
        for c in ("B_vs_A", "B_vs_F21")
        for metric, margin in (("rank", 0.10), ("joint_first", 0.05))
    )
    gates = {
        "primary": primary["gain"] >= 0.10 and primary["ci95"][0] > 0,
        "consistency": consistency,
        "retention": retention,
    }
    result.update(
        effects=effects,
        gates=gates,
        method_positive_signal=all(gates.values()),
        bootstrap=10000,
        statistics_seed=SCIENCE["statistics_seed"],
        independent_numeric_audit=True,
        independent_training_pairs=3,
        paired_evaluation_seed_blocks=128,
        seats_per_block=4,
        draws_sha256=hashlib.sha256(train_draws.tobytes() + eval_draws.tobytes()).hexdigest(),
    )
    return result
