"""Paired scene-block estimates and independent exact outcome reconstruction."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np

from scripts import role_confirm_runtime as ops

METRICS = ("rank", "win", "reward", "score", "margin_mean", "margin_best", "margin_lowest")


def metrics(game: Any) -> Any:
    groups, seat = game["ranking_groups"], game["spec"]["seat"]
    if sorted(x for g in groups for x in g) != list(range(4)) or any(not g for g in groups):
        raise ValueError("invalid ranking")
    pos = next(i for i, g in enumerate(groups) if seat in g)
    rank = 1 + sum(len(g) for g in groups[:pos])
    win = Fraction(1, len(groups[0])) if pos == 0 else Fraction()
    reward = Fraction(1) if len(groups) == 1 else 1 - Fraction(2 * pos, len(groups) - 1)
    if (
        type(game["rank"]) is not int
        or game["rank"] != rank
        or game["win"] != float(win)
        or abs(game["terminal_rank"] - float(reward)) > 1e-12
    ):
        raise ValueError("rank/win/reward mismatch")
    scores = game["scores"]
    if set(scores) != {"0", "1", "2", "3"} or any(type(v) is not int for v in scores.values()):
        raise ValueError("bad scores wire types")
    own = scores[str(seat)]
    other = [v for k, v in scores.items() if int(k) != seat]
    return dict(
        zip(
            METRICS,
            (
                Fraction(rank),
                win,
                reward,
                Fraction(own),
                Fraction(own) - Fraction(sum(other), 3),
                Fraction(own - max(other)),
                Fraction(own - min(other)),
            ),
            strict=True,
        )
    )


def block_summary(blocks: Any, draws: Any) -> Any:
    a = np.asarray([float(v) for v in blocks])
    bounds = np.quantile(a[draws].mean(axis=1), [0.025, 0.975])
    return dict(
        mean=float(a.mean()),
        ci95=bounds.tolist(),
        blocks=a.tolist(),
        exact_blocks=[str(v) for v in blocks],
        positive_blocks=sum(v > 0 for v in blocks),
    )


def summaries(rows: Any, tables: tuple[str, ...]) -> Any:
    selected = [r for r in rows if r["table"] in tables]
    data = {(r["table"], r["index"]): r for r in selected}
    if len(data) != len(selected):
        raise ValueError("duplicate complete-domain transaction")
    if set(data) != {(t, i) for t in tables for i in range(32)}:
        raise ValueError("missing or duplicate complete domain")
    values = {
        (t, i, a): metrics(data[t, i]["outcomes"][a]["game"])
        for t in tables
        for i in range(32)
        for a in ops.ARMS
    }
    draws = np.random.default_rng(ops.seed("bootstrap")).integers(0, 32, (10000, 32))
    absolute = {
        a: {
            k: float(
                sum(values[t, i, a][k] for t in tables for i in range(32)) / (32 * len(tables))
            )
            for k in METRICS
        }
        for a in ops.ARMS
    }
    comparisons: Any = {}
    for a in ("S", "R", "E", "J"):
        comparisons[a + "_vs_B"] = {}
        for k in METRICS:
            blocks = [
                sum(
                    (values[t, i, a][k] - values[t, i, "B"][k]) * (-1 if k == "rank" else 1)
                    for t in tables
                )
                / len(tables)
                for i in range(32)
            ]
            comparisons[a + "_vs_B"][k] = block_summary(blocks, draws)
    persistent = [
        sum(values[t, i, "S"]["rank"] - values[t, i, "R"]["rank"] for t in tables) / len(tables)
        for i in range(32)
    ]
    interaction = [
        sum(
            values[t, i, "R"]["rank"]
            + values[t, i, "E"]["rank"]
            - values[t, i, "J"]["rank"]
            - values[t, i, "B"]["rank"]
            for t in tables
        )
        / len(tables)
        for i in range(32)
    ]
    # Separate algebra and raw score-ranking path; do not reuse metrics() for this audit.
    independent: dict[str, list[Any]] = {k: [] for k in ("R_vs_S", "interaction")}
    for i in range(32):
        pp, ii = Fraction(), Fraction()
        for t in tables:
            ranks = {}
            for a in ops.ARMS:
                g = data[t, i]["outcomes"][a]["game"]
                scores, seat = g["scores"], g["spec"]["seat"]
                ties = data[t, i]["outcomes"][a]["trajectory"]["terminal"]["tie_resources"]
                own_key = (scores[str(seat)], ties[seat])
                ranks[a] = 1 + sum((v, ties[int(s)]) > own_key for s, v in scores.items())
                if ranks[a] != values[t, i, a]["rank"]:
                    raise ValueError("independent score/tiebreak rank differs")
            pp += ranks["S"] - ranks["R"]
            ii += (ranks["B"] - ranks["J"]) - (ranks["B"] - ranks["R"]) - (ranks["B"] - ranks["E"])
        independent["R_vs_S"].append(pp / len(tables))
        independent["interaction"].append(ii / len(tables))
    if independent["R_vs_S"] != persistent or independent["interaction"] != interaction:
        raise ValueError("independent primary statistics differ")
    economics: Any = {}
    routing: Any = {}
    for arm in ops.ARMS:
        routing[arm] = dict(
            replaced=sum(r["outcomes"][arm]["game"]["replaced"] for r in selected),
            different=sum(r["outcomes"][arm]["game"]["different"] for r in selected),
        )
        economics[arm] = {}
        for boundary in ("phase_end", "round_end", "next_round_end", "terminal"):
            snaps = [
                (r, r["outcomes"][arm]["trajectory"]["boundaries"][boundary]) for r in selected
            ]
            valid = [(r, s) for r, s in snaps if s is not None]
            economics[arm][boundary] = dict(
                valid=len(valid),
                expected=len(selected),
                focal={
                    k: sum(s["players"][r["seat"]]["metrics"][k] for r, s in valid) / len(valid)
                    for k in (
                        "occupied_buildings",
                        "buildings",
                        "produced",
                        "sale_income",
                        "shipped",
                        "public_vp",
                        "building_points",
                        "large_bonus",
                        "score",
                    )
                }
                if valid
                else None,
            )
        economics[arm]["remaining_rounds"] = sum(
            r["outcomes"][arm]["trajectory"]["boundaries"]["terminal"]["completed_round"]
            - r["outcomes"][arm]["trajectory"]["root_round"]
            + 1
            for r in selected
        ) / len(selected)
    return dict(
        tables=tables,
        roots=len(data),
        absolute=absolute,
        comparisons=comparisons,
        primary=dict(
            R_vs_S=block_summary(persistent, draws), interaction=block_summary(interaction, draws)
        ),
        independent_exact="PASS",
        economics=economics,
        routing=routing,
    )


def analyze() -> None:
    ops.freeze_check()
    rows = []
    for t, i in ops.schedule():
        receipt = "receipts/" + ops.relative("P", t, i) + ".json"
        if (ops.PRIMARY / receipt).exists() or (ops.BACKUP / receipt).exists():
            r = ops.unit("P", t, i)
            if (r["table"], r["index"], r["seat"]) != (t, i, i % 4) or set(r["outcomes"]) != set(
                ops.ARMS
            ):
                raise ValueError("transaction domain mismatch")
            rows.append(r)
    if len({(r["table"], r["index"]) for r in rows}) != len(rows):
        raise ValueError("duplicate transaction")
    complete = len(rows) == 192
    result: Any = dict(
        task=ops.ID,
        status="COMPLETE" if complete else "PARTIAL",
        roots=len(rows),
        continuations=5 * len(rows),
        supervised_updates=0,
        ppo_updates=0,
        training_admitted=False,
    )
    if complete:
        result["groups"] = {
            "main": summaries(rows, ("T1", "T2", "T3", "T4", "T6")),
            "without_T6": summaries(rows, ("T1", "T2", "T3", "T4")),
            **{t: summaries(rows, (t,)) for t in ops.TABLES},
        }
    if complete:
        result["learning_gate"] = learning_gate(result["groups"])
        result["independent_full_audit"] = independent_audit(rows, result["groups"])
    ops.put("analysis/summary.json", result)
    ops.put(
        "analysis/validation.json",
        dict(
            status="PASS",
            roots=len(rows),
            semantic_replays=5 * len(rows),
            exact_rank_statistics="PASS" if complete else "INCOMPLETE",
            independent_primary=True,
        ),
    )
    print("ANALYSIS", result["status"], len(rows), result.get("learning_gate"), flush=True)


def learning_gate(groups: Any) -> Any:
    """New-window investment screens; never reinterpret old experiment outcomes."""
    main, four = groups["main"], groups["without_T6"]

    def positive(value: Any) -> bool:
        return bool(value["ci95"][0] > 0)

    r = (
        positive(main["primary"]["R_vs_S"])
        and positive(main["comparisons"]["R_vs_B"]["rank"])
        and positive(four["comparisons"]["R_vs_B"]["rank"])
    )
    j = (
        positive(main["primary"]["interaction"])
        and positive(main["comparisons"]["J_vs_B"]["rank"])
        and positive(four["comparisons"]["J_vs_B"]["rank"])
    )
    return dict(
        R=r,
        J=j,
        P=r or j,
        status="ADMITTED" if r or j else "NO_LEARNING_ADMITTED",
        source="NEW_WINDOW_PREREGISTRATION",
        training_started=False,
    )


def independent_audit(rows: Any, groups: Any) -> Any:
    """Reconstruct every metric from raw terminal scores/resources, separately."""
    from scripts.role_economy_delivery import outcome

    raw = {(r["table"], r["index"], a): outcome(r["outcomes"][a]) for r in rows for a in ops.ARMS}
    maximum = 0.0
    checks = 0
    draws = np.random.default_rng(ops.seed("bootstrap")).integers(0, 32, (10000, 32))
    for group in groups.values():
        tables = group["tables"]
        for a in ops.ARMS:
            for key in METRICS:
                expected = float(
                    sum(raw[t, i, a][key] for t in tables for i in range(32)) / (32 * len(tables))
                )
                difference = abs(expected - group["absolute"][a][key])
                maximum = max(maximum, difference)
                if difference > 1e-12:
                    raise ValueError("independent absolute metric differs")
                checks += 1
        for a in ("S", "R", "E", "J"):
            for key in METRICS:
                blocks = [
                    sum(
                        (raw[t, i, a][key] - raw[t, i, "B"][key]) * (-1 if key == "rank" else 1)
                        for t in tables
                    )
                    / len(tables)
                    for i in range(32)
                ]
                independently = block_summary(blocks, draws)
                actual = group["comparisons"][a + "_vs_B"][key]
                if independently["exact_blocks"] != actual["exact_blocks"]:
                    raise ValueError("independent exact blocks differ")
                for k in ("mean", "ci95", "positive_blocks"):
                    if independently[k] != actual[k]:
                        raise ValueError("independent descriptive statistic differs")
                checks += 1
    return dict(
        status="PASS",
        checks=checks,
        maximum_absolute_difference=maximum,
        raw_terminal_reconstruction=True,
    )


if __name__ == "__main__":
    analyze()
