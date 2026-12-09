"""Aggregate the frozen confirmation panel as complete matched seed blocks."""

from __future__ import annotations

import random
from collections import Counter
from typing import Any

import numpy as np

from run_n08y_builder import (
    ARMS,
    CONFIRM_COUNT,
    MAIN_TABLES,
    PASS,
    TABLES,
    TRAIN_COUNT,
    case_path,
    read_case,
    spec_for,
)


def verified_case(commit: str, split: str, table: str, index: int, seat: int) -> dict[str, Any]:
    path = case_path(split, table, index, seat)
    case = read_case(path)
    if not case or case["commit"] != commit or case["spec"] != spec_for(split, table, index, seat):
        raise ValueError(f"missing or mismatched evidence: {path}")
    return case


def measure(summary: Counter[str], game: dict[str, Any]) -> None:
    for decision in game["builder_decisions"]:
        old, new = decision["original"], decision["actual"]
        scores = decision["scores"]
        summary["opportunities"] += 1
        summary["only_pass"] += len(scores) == 1
        summary["voluntary_pass"] += len(scores) > 1 and new == PASS
        summary["buy_to_pass"] += old != PASS and new == PASS
        summary["pass_to_buy"] += old == PASS and new != PASS
        summary["different_purchase"] += old != PASS and new != PASS and old != new
        summary["public_end"] += decision["public_end"]
        if new not in [row[0] for row in scores] or PASS not in [row[0] for row in scores]:
            raise ValueError("record omits a chosen action or legal Pass")
    for purchase in game["purchases"]:
        summary[f"purchase_{purchase['building']}"] += 1
        if purchase["good"] is not None:
            summary["production_purchases"] += 1
            summary["production_without_output"] += purchase["produced_after_purchase"] == 0
            summary[f"barrels_after_purchase_{purchase['good']}"] += purchase[
                "produced_after_purchase"
            ]


def interval(samples: np.ndarray, alpha: float) -> list[float]:
    return np.quantile(samples, [alpha / 2, 1 - alpha / 2], method="linear").tolist()


def summarize(commit: str) -> dict[str, Any]:
    rng = random.Random(20261209)
    draws = np.asarray(
        [[rng.randrange(CONFIRM_COUNT) for _ in range(CONFIRM_COUNT)] for _ in range(10000)]
    )
    # Each observation already averages the four seats within a single game seed and table.
    scores = np.zeros((CONFIRM_COUNT, len(TABLES), len(ARMS), 3), dtype=np.float64)
    behavior = {table: {arm: Counter() for arm in ARMS} for table in TABLES}
    cases = 0
    tracked = dict(seconds=0.0, minimum_available_ram=None, maximum_worker_rss=0)
    examples: dict[str, Any] = {}

    def track(case: dict[str, Any]) -> None:
        tracked["seconds"] += case["seconds"]
        resources = case["resources"]
        avail = min(resources[key]["available_ram"] for key in ("before", "after"))
        tracked["minimum_available_ram"] = min(tracked["minimum_available_ram"] or avail, avail)
        tracked["maximum_worker_rss"] = max(tracked["maximum_worker_rss"], resources["worker_rss"])

    forks = roots = 0
    train_metrics: dict[str, Any] = {}
    for table in MAIN_TABLES:
        table_roots = table_forks = 0
        choose_pass = Counter()
        for index in range(TRAIN_COUNT):
            for seat in range(4):
                case = verified_case(commit, "train", table, index, seat)
                track(case)
                root = case["root"]
                if root:
                    table_roots += 1
                    table_forks += len(root["fragments"])
                    ranks = {row["action"]: row["terminal"]["rank"] for row in root["fragments"]}
                    original, skipped = ranks[root["original"]], ranks[PASS]
                    choose_pass["better"] += skipped < original
                    choose_pass["same"] += skipped == original
                    choose_pass["worse"] += skipped > original
        forks += table_forks
        roots += table_roots
        train_metrics[table] = dict(
            roots=table_roots, forks=table_forks, skip_vs_original=dict(choose_pass)
        )

    for table_index, table in enumerate(TABLES):
        for index in range(CONFIRM_COUNT):
            for seat in range(4):
                case = verified_case(commit, "confirm", table, index, seat)
                track(case)
                cases += 1
                for arm_index, arm in enumerate(ARMS):
                    game = case["arms"][arm]
                    if not game["replay_verified"]:
                        raise ValueError("missing engine replay verification")
                    measure(behavior[table][arm], game)
                    vp = game["scores"][str(seat)]
                    margin = vp - (sum(game["scores"].values()) - vp) / 3
                    scores[index, table_index, arm_index] += (
                        np.asarray([game["rank"], game["win"], margin]) / 4
                    )
                    if arm == "C":
                        base_rank = case["arms"]["A"]["rank"]
                        for item in game["builder_decisions"]:
                            a, c = item["original"], item["actual"]
                            if base_rank > game["rank"] and a == PASS and c != PASS:
                                kind = "purchase_over_pass_and_higher_finish"
                            elif base_rank < game["rank"] and a != PASS and c == PASS:
                                kind = "pass_over_purchase_and_lower_finish"
                            else:
                                continue
                            examples.setdefault(
                                kind,
                                dict(
                                    table=table,
                                    index=index,
                                    seat=seat,
                                    decision=item,
                                    a_rank=base_rank,
                                    c_rank=game["rank"],
                                    a_hash=case["arms"]["A"]["state_hash"],
                                    c_hash=game["state_hash"],
                                ),
                            )

    def differences(
        table_values: np.ndarray, new: str, old: str, alpha: float = 0.05
    ) -> dict[str, Any]:
        delta = table_values[:, ARMS.index(new)] - table_values[:, ARMS.index(old)]
        delta[:, 0] *= -1
        means = delta[draws].mean(axis=1)
        return {
            name: dict(mean=float(delta[:, j].mean()), ci=interval(means[:, j], alpha))
            for j, name in enumerate(("rank", "first", "vp_margin"))
        }

    def descriptive(values: np.ndarray) -> dict[str, Any]:
        return {
            arm: dict(
                zip(("rank", "first", "vp_margin"), values[:, j].mean(axis=0).tolist(), strict=True)
            )
            for j, arm in enumerate(ARMS)
        }

    groups = {table: scores[:, index] for index, table in enumerate(TABLES)}
    groups["main"] = scores[:, :2].mean(axis=1)
    groups["four_tables"] = scores.mean(axis=1)
    estimates = {
        name: dict(
            arms=descriptive(values),
            C_A=differences(values, "C", "A"),
            C_B=differences(values, "C", "B"),
            B_A=differences(values, "B", "A"),
        )
        for name, values in groups.items()
    }
    against_a = differences(groups["main"], "C", "A", 0.025)["rank"]
    against_b = differences(groups["main"], "C", "B", 0.025)["rank"]
    practical = against_a["mean"] >= 0.10 and against_a["ci"][0] > 0
    architecture = against_b["mean"] >= 0.05 and against_b["ci"][0] > 0
    retention = {
        table: estimates[table]["C_A"]["rank"]["ci"][0] >= -0.10
        and estimates[table]["C_A"]["first"]["ci"][0] >= -0.03
        for table in MAIN_TABLES
    }
    top_two = estimates["main"]["arms"]["C"]["rank"] <= 2.0
    return dict(
        source_commit=commit,
        training=dict(games=TRAIN_COUNT * 8, forks=forks, roots=roots, desks=train_metrics),
        confirm_games=cases * len(ARMS),
        estimates=estimates,
        behavior=behavior,
        examples=examples,
        resources=tracked,
        decision=dict(
            C_A=against_a,
            C_B=against_b,
            practical=practical,
            architecture=architecture,
            retention=retention,
            top_two=top_two,
            passed=practical and architecture and all(retention.values()) and top_two,
        ),
    )
