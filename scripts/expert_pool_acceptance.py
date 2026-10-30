"""Recompute descriptive P0/P1 tables from committed, dual-copy receipts only."""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "runs/engineering_validation/expert_pool_p0p1_01"
PRIMARY = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load(kind: str) -> list[tuple[str, dict[str, Any]]]:
    records = []
    for path in sorted((PRIMARY / "results" / kind).rglob("receipt.json")):
        relative = path.relative_to(PRIMARY)
        assert sha(path) == sha(BACKUP / relative)
        receipt = read(path)
        data = PRIMARY / receipt["data"]
        assert sha(data) == receipt["data_sha256"] == sha(BACKUP / receipt["data"])
        records.append((path.parent.name, read(data)))
    return records


def baseline() -> dict[str, Any]:
    records = load("baseline")
    assert len(records) == 1344
    grouped = defaultdict(list)
    coverage: dict[str, Counter] = defaultdict(Counter)
    raw = []
    for _, record in records:
        seat = record["seat"]
        rank = next(i + 1 for i, group in enumerate(record["ranking_groups"]) if seat in group)
        # Competition rank: tied players take the first rank in their group.
        rank = 1 + sum(len(group) for group in record["ranking_groups"][: rank - 1])
        win = 1 / len(record["ranking_groups"][0]) if seat in record["ranking_groups"][0] else 0
        row = {
            "expert": record["focal"],
            "table": record["table"],
            "seed": record["seed"],
            "seat": seat,
            "rank": rank,
            "fractional_win": win,
            "score": record["scores"][str(seat)],
            "seconds": record["seconds"],
        }
        assert record["replay_verified"]
        raw.append(row)
        grouped[(row["expert"], row["table"])].append(row)
        for key, count in record["coverage"].items():
            expert, kind = key.split(":")
            coverage[expert][kind] += count
    # Seed, rather than seat/game, is the independent descriptive resampling unit.
    rng = np.random.default_rng(9103901)
    summaries = []
    seed_blocks = []
    for (expert, table), rows in sorted(grouped.items()):
        assert len(rows) == 48 and len({r["seed"] for r in rows}) == 12
        blocks = []
        for seed in sorted({r["seed"] for r in rows}):
            block = [r for r in rows if r["seed"] == seed]
            assert {r["seat"] for r in block} == set(range(4))
            values = {
                k: statistics.mean(r[k] for r in block)
                for k in ("rank", "fractional_win", "score", "seconds")
            }
            seed_blocks.append({"expert": expert, "table": table, "seed": seed, **values})
            blocks.append(values["fractional_win"])
        estimates = np.asarray(blocks)[rng.integers(0, 12, size=(10000, 12))].mean(axis=1)
        summaries.append(
            {
                "expert": expert,
                "table": table,
                "games": 48,
                **{
                    k: statistics.mean(r[k] for r in rows)
                    for k in ("rank", "fractional_win", "score", "seconds")
                },
                "fractional_win_seed_bootstrap_95": np.quantile(estimates, [0.025, 0.975]).tolist(),
            }
        )
    return {
        "rows": raw,
        "seed_blocks": seed_blocks,
        "summary": summaries,
        "coverage": {key: dict(value) for key, value in coverage.items()},
    }


def performance() -> dict[str, Any]:
    pipeline = load("pipeline")
    synthetic = load("synthetic")
    assert len(pipeline) == 36 and len(synthetic) == 24
    grouped = defaultdict(list)
    for key, value in pipeline:
        grouped[key.rsplit("_", 1)[0]].append(value)
    pipe = []
    for key, values in sorted(grouped.items()):
        assert len(values) == 3 and all(v["games"] == 12 for v in values)
        pipe.append(
            {
                "configuration": key,
                **{
                    field: statistics.median(v[field] for v in values)
                    for field in (
                        "games_per_second",
                        "decisions_per_second",
                        "micro_steps_per_second",
                        "batch_latency_p50",
                        "batch_latency_p95",
                        "ipc_wait_seconds",
                    )
                },
                "max_tree_rss_gib": max(v["resources"]["tree_rss"] for v in values) / 2**30,
            }
        )
    grouped.clear()
    for key, value in synthetic:
        grouped[key.rsplit("_", 1)[0]].append(value)
    synth = []
    for key, values in sorted(grouped.items()):
        assert len(values) == 3
        synth.append(
            {
                "configuration": key,
                **{
                    field: statistics.median(v[field] for v in values)
                    for field in ("updates_per_second", "p50", "p95")
                },
            }
        )
    resources = [v["resources"] for _, v in pipeline + synthetic]
    # Availability was stored as a maximum in the original sampler; never call it a minimum.
    peaks = {
        key: max(v.get(key, 0) for v in resources) / 2**30
        for key in ("tree_rss", "cuda_allocated", "cuda_reserved")
    }
    fixed = {
        key: {
            k: {field: value for field, value in v.items() if field != "first_logits"}
            for k, v in values.items()
        }
        for key, values in load("fixed")
    }
    summary = load("performance")
    assert len(summary) == 1
    engineering_steps = sum(
        v.get("synthetic_cpu", {}).get("optimizer_steps", 0)
        + v.get("synthetic_gpu", {}).get("optimizer_steps", 0)
        for _, v in load("engineering")
    )
    return {
        "pipeline": pipe,
        "synthetic": synth,
        "fixed": fixed,
        "frozen_summary": summary[0][1],
        "resource_peaks_gib": peaks,
        "formal_synthetic_steps": sum(v["optimizer_steps"] for _, v in synthetic),
        "recorded_preflight_synthetic_steps": engineering_steps,
        "game_policy_updates": 0,
    }


def main() -> None:
    out = CONTROL / "acceptance_analysis"
    out.mkdir(exist_ok=False)
    b = baseline()
    p = performance()
    for name, data in (("baseline", b), ("performance", p)):
        (out / f"{name}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    for name, rows in (
        ("baseline_games", b["rows"]),
        ("baseline_seed_blocks", b["seed_blocks"]),
        ("baseline_summary", b["summary"]),
        ("pipeline", p["pipeline"]),
        ("synthetic", p["synthetic"]),
    ):
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(
        json.dumps(
            {
                "output": str(out),
                "baseline_groups": len(b["summary"]),
                "pipeline_cells": len(p["pipeline"]),
                "synthetic_steps": p["formal_synthetic_steps"]
                + p["recorded_preflight_synthetic_steps"],
            }
        )
    )


if __name__ == "__main__":
    main()
