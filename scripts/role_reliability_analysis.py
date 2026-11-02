"""Paired scene-block estimates, backed by an independent exact calculation."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import encoded
from experiment_ops.native import register

from scripts import role_reliability_ops as ops
from scripts.role_ident_stats import exact_records, reward

METRICS = ("rank", "reward", "score", "margin_mean", "margin_best", "margin_lowest")


def metrics(game: Any, seat: int) -> dict[str, float]:
    own = game["scores"][str(seat)]
    other = [v for k, v in game["scores"].items() if int(k) != seat]
    return dict(
        rank=game["rank"],
        reward=float(reward(game["ranking_groups"], seat)),
        score=own,
        margin_mean=own - sum(other) / 3,
        margin_best=own - max(other),
        margin_lowest=own - min(other),
    )


def summarize_state(row: Any, old: Any, new: Any) -> Any:
    root = dict(legal=row["legal"], greedy=row["greedy"], seat=row["seat"])
    previous, current = exact_records(root, old), exact_records(root, new)
    if ops.candidates(root, old) != row["candidates"]:
        raise ValueError("frozen candidate changed")
    choices = {n: row["candidates"][n] for n in ("R2", "R4", "M4")}
    choices["greedy"] = row["greedy"]
    values = {(r, a): metrics(g, row["seat"]) for (r, a), g in current.items()}
    avg = {
        a: {k: math.fsum(values[r, a][k] for r in range(4)) / 4 for k in METRICS}
        for a in row["legal"]
    }
    outcomes = {n: avg[a] for n, a in choices.items()}
    deltas = {}
    for name, focal, baseline in (
        ("R4_vs_R2", "R4", "R2"),
        ("M4_vs_R4", "M4", "R4"),
        *((n + "_vs_greedy", n, "greedy") for n in ("R2", "R4", "M4")),
    ):
        deltas[name] = {
            k: (
                outcomes[baseline][k] - outcomes[focal][k]
                if k == "rank"
                else outcomes[focal][k] - outcomes[baseline][k]
            )
            for k in METRICS
        }
    exact = {
        a: sum((reward(current[r, a]["ranking_groups"], row["seat"]) for r in range(4)), Fraction())
        / 4
        for a in row["legal"]
    }
    best = [a for a, v in exact.items() if v == max(exact.values())]
    margin = {
        a: sum(
            3 * current[r, a]["scores"][str(row["seat"])]
            - sum(v for k, v in current[r, a]["scores"].items() if int(k) != row["seat"])
            for r in range(4)
        )
        for a in row["legal"]
    }
    margin_best = [a for a, v in margin.items() if v == max(margin.values())]
    diagnostic = {}
    for n, a in choices.items():
        if n == "greedy":
            continue
        repeats = range(2) if n == "R2" else range(4)
        metric = "margin_mean" if n == "M4" else "reward"
        old_advantage = math.fsum(
            metrics(previous[r, a], row["seat"])[metric]
            - metrics(previous[r, row["greedy"]], row["seat"])[metric]
            for r in repeats
        ) / len(repeats)
        new_advantage = outcomes[n][metric] - outcomes["greedy"][metric]
        tied = len(margin_best if n == "M4" else best) == len(row["legal"])
        diagnostic[n] = dict(
            selection_advantage=old_advantage,
            confirmation_advantage=new_advantage,
            optimism=old_advantage - new_advantage,
            retained=a in (margin_best if n == "M4" else best),
            uninformative=tied,
        )
    return dict(
        **row,
        outcomes=outcomes,
        differences=deltas,
        diagnostics=diagnostic,
        all_reward_tied=len(best) == len(row["legal"]),
        best_roles=best,
        margin_best_roles=margin_best,
        role_results=[
            dict(role=a, mean=avg[a], repeats=[values[r, a] for r in range(4)])
            for a in row["legal"]
        ],
    )


def independent(row: Any, old: Any, new: Any) -> Any:
    """No candidate/reward/metric helper reuse: derive directly from ranks and integers."""
    seat = row["seat"]
    old_by = {(g["repeat"], g["role"]): g["game"] for g in old}
    by = {(g["repeat"], g["role"]): g["game"] for g in new}

    def vector(game: Any) -> Any:
        groups = game["ranking_groups"]
        p = next(i for i, group in enumerate(groups) if seat in group)
        q = Fraction(1) if len(groups) == 1 else Fraction(len(groups) - 1 - 2 * p, len(groups) - 1)
        rank = 1 + sum(len(g) for g in groups[:p])
        own = game["scores"][str(seat)]
        other = [game["scores"][str(s)] for s in range(4) if s != seat]
        if rank != game["rank"] or abs(float(q) - game["terminal_rank"]) > 1e-12:
            raise ValueError("independent rank/reward mismatch")
        return dict(
            rank=Fraction(rank),
            reward=q,
            score=Fraction(own),
            margin_mean=Fraction(3 * own - sum(other), 3),
            margin_best=Fraction(own - max(other)),
            margin_lowest=Fraction(own - min(other)),
        )

    old_values = {k: vector(g) for k, g in old_by.items()}
    current = {k: vector(g) for k, g in by.items()}
    selected = {}
    for name, count, metric in (("R2", 2, "reward"), ("R4", 4, "reward"), ("M4", 4, "margin_mean")):
        pairs = [
            (sum(old_values[r, a][metric] for r in range(count)) / count, -a, a)
            for a in row["legal"]
            if a != row["greedy"]
        ]
        selected[name] = max(pairs)[2]
        if selected[name] != row["candidates"][name]:
            raise ValueError("independent candidate mismatch")
    selected["greedy"] = row["greedy"]
    avg = {
        n: {k: sum(current[r, a][k] for r in range(4)) / 4 for k in METRICS}
        for n, a in selected.items()
    }
    diffs = {}
    for name, a, b in (
        ("R4_vs_R2", "R4", "R2"),
        ("M4_vs_R4", "M4", "R4"),
        *((n + "_vs_greedy", n, "greedy") for n in ("R2", "R4", "M4")),
    ):
        diffs[name] = {
            k: float(avg[b][k] - avg[a][k] if k == "rank" else avg[a][k] - avg[b][k])
            for k in METRICS
        }
    return diffs


def aggregate(rows: Any, tables: Any) -> Any:
    group = [r for r in rows if r["table"] in tables]
    draws = np.random.default_rng(ops.seed("bootstrap", "statistics")).integers(0, 8, (10000, 8))
    result: Any = dict(
        states=len(group),
        tables=list(tables),
        comparisons={},
        all_reward_tied=sum(r["all_reward_tied"] for r in group) / len(group),
    )
    for name in group[0]["differences"]:
        result["comparisons"][name] = {}
        for k in METRICS:
            blocks = [
                math.fsum(r["differences"][name][k] for r in group if r["index"] == i) / len(tables)
                for i in range(8)
            ]
            samples = np.array(blocks)[draws].mean(axis=1)
            result["comparisons"][name][k] = dict(
                mean=math.fsum(blocks) / 8,
                blocks=blocks,
                positive_blocks=sum(b > 0 for b in blocks),
                ci95=np.quantile(samples, [0.025, 0.975]).tolist(),
            )
    result["candidate_changes"] = {
        name: sum(r["candidates"][a] != r["candidates"][b] for r in group) / len(group)
        for name, a, b in (("R4_vs_R2", "R4", "R2"), ("M4_vs_R4", "M4", "R4"))
    }
    result["diagnostics"] = {}
    for n in ("R2", "R4", "M4"):
        informative = [r for r in group if not r["diagnostics"][n]["uninformative"]]
        result["diagnostics"][n] = dict(
            **{
                k: math.fsum(r["diagnostics"][n][k] for r in group) / len(group)
                for k in ("selection_advantage", "confirmation_advantage", "optimism")
            },
            retained=sum(r["diagnostics"][n]["retained"] for r in group),
            denominator=len(group),
            informative_retained=sum(r["diagnostics"][n]["retained"] for r in informative),
            informative_denominator=len(informative),
        )
    return result


def run() -> None:
    register(ops.CONTROL)
    ops.freeze_check()
    rows, checks = [], []
    for row in ops.get("control/candidates.json")["states"]:
        t, i, s = row["table"], row["index"], row["seat"]
        new = ops.unit(ops.relative("A", t, i, s))["records"]
        old = ops.source.payload(f"branches/A/{t}/{i:02}_{s}.json")["records"]
        rows.append(summarize_state(row, old, new))
        checks.append(independent(row, old, new))
    maximum = max(
        abs(row["differences"][n][k] - v[n][k])
        for row, v in zip(rows, checks, strict=True)
        for n in v
        for k in METRICS
    )
    if maximum > 1e-12:
        raise ValueError("independent state statistics mismatch")
    summary = dict(
        task=ops.ID,
        status="COMPLETE_LOCAL_REPEAT_CONFIRMATION",
        states=48,
        continuations=1028,
        main=aggregate(rows, ops.MAIN),
        T5=aggregate(rows, ("T5",)),
        by_table={t: aggregate(rows, (t,)) for t in ops.TABLES},
        new_source_games=0,
        supervised_updates=0,
        ppo_updates=0,
        training_admitted=False,
    )
    # Second aggregation uses exact per-state results and Python fsum for each resample.
    draws = np.random.default_rng(ops.seed("bootstrap", "statistics")).integers(0, 8, (10000, 8))
    for label, tables in (("main", ops.MAIN), ("T5", ("T5",))):
        for name, values in summary[label]["comparisons"].items():
            for metric, output in values.items():
                blocks = [
                    math.fsum(
                        v[name][metric]
                        for row, v in zip(rows, checks, strict=True)
                        if row["table"] in tables and row["index"] == i
                    )
                    / len(tables)
                    for i in range(8)
                ]
                samples = sorted(math.fsum(blocks[int(i)] for i in d) / 8 for d in draws)
                ci = []
                for p in (0.025, 0.975):
                    position = (len(samples) - 1) * p
                    lo = int(position)
                    ci.append(
                        samples[lo]
                        + (samples[min(lo + 1, len(samples) - 1)] - samples[lo]) * (position - lo)
                    )
                maximum = max(
                    maximum, *(abs(a - b) for a, b in zip(ci, output["ci95"], strict=True))
                )
    if maximum > 1e-12:
        raise ValueError("independent bootstrap mismatch")
    ops.put(
        "analysis/state_metrics.jsonl.gz",
        gzip.compress(b"".join(encoded(r) for r in rows), mtime=0),
        raw=True,
    )
    role_rows = [
        dict(table=r["table"], index=r["index"], seat=r["seat"], **v)
        for r in rows
        for v in r["role_results"]
    ]
    if len(role_rows) != 257:
        raise ValueError("role row count")
    ops.put(
        "analysis/role_metrics.jsonl.gz",
        gzip.compress(b"".join(encoded(r) for r in role_rows), mtime=0),
        raw=True,
    )
    ops.put("analysis/summary.json", summary)
    ops.put(
        "analysis/validation.json",
        dict(
            status="PASS",
            maximum_statistic_difference=maximum,
            independent_candidates=48,
            semantic_replays=1028,
            source_unchanged=ops.source.source_inventory()
            == ops.get("control/input_inventory.json"),
        ),
    )
    if not ops.get("analysis/validation.json")["source_unchanged"]:
        raise ValueError("source inventory changed")


if __name__ == "__main__":
    run()
