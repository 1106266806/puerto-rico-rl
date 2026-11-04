"""Paired seed/seat-block factorial analysis with preregistered intervals."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from numpy.typing import NDArray

from puerto_rico.rl import generalist_spec as spec
from scripts import generalist_ops as ops


def metrics(game: dict[str, Any]) -> dict[str, float]:
    from scripts.role_economy_delivery import outcome

    seat = game["spec"]["seat"]
    groups = game["ranking_groups"]
    position = next(i for i, g in enumerate(groups) if seat in g)
    rank = 1 + sum(len(g) for g in groups[:position])
    win = 1 / len(groups[0]) if position == 0 else 0.0
    scores = {int(k): v for k, v in game["scores"].items()}
    own = scores[seat]
    other = [v for k, v in scores.items() if k != seat]
    if rank != game["rank"] or abs(win - game["win"]) > 1e-12:
        raise ValueError("independent rank arithmetic mismatch")
    terminal = game["trajectory"]["terminal"]
    if (
        terminal["rank"] != rank
        or terminal["score"] != own
        or terminal["state_hash"] != game["state_hash"]
    ):
        raise ValueError("independent terminal mismatch")
    result = dict(
        rank=float(rank),
        win=win,
        score=float(own),
        margin_mean=own - sum(other) / 3,
        margin_best=own - max(other),
        margin_lowest=own - min(other),
    )
    independent = outcome(dict(game=game, trajectory=game["trajectory"]))
    if any(abs(result[k] - float(independent[k])) > 1e-12 for k in result):
        raise ValueError("independent raw score/tiebreak reconstruction differs")
    return result


def blocks(condition: str, mode: str, table: str) -> dict[str, np.ndarray]:
    values: dict[str, list[float]] = {
        k: [] for k in ("rank", "win", "score", "margin_mean", "margin_best", "margin_lowest")
    }
    for i in range(spec.scenarios(table, mode)):
        name = f"evaluation/{condition}/{mode}/{table}/{i:03}"
        row = ops.get(name + ".json")
        games = ops.load(row["payload"], row["sha256"])
        if len(games) != 4 or [g["spec"]["seat"] for g in games] != list(range(4)):
            raise ValueError("complete four-seat block required")
        expected = spec.evaluation(table, i, 0, mode)
        if any(
            g["spec"]["seed"] != expected["seed"] or g["spec"]["opponents"] != expected["opponents"]
            for g in games
        ):
            raise ValueError("scenario pairing mismatch")
        raw = [metrics(g) for g in games]
        for key in values:
            values[key].append(sum(v[key] for v in raw) / 4)
    return {k: np.array(v, dtype=np.float64) for k, v in values.items()}


def macro(values: dict[str, Any], metric: str = "rank") -> Any:
    return sum(sum(values[t][metric] for t in family) / len(family) for family in spec.FAMILIES) / 3


def interval(point: float, draws: np.ndarray, alpha: float = 0.05) -> dict[str, Any]:
    return dict(
        mean=float(point),
        interval=[
            float(x) for x in np.quantile(draws, [alpha / 2, 1 - alpha / 2], method="linear")
        ],
        alpha=alpha,
    )


def crossplay_summary() -> dict[str, Any]:
    totals = {arm: dict(games=0, rank=0.0, win=0.0, score=0.0) for arm in spec.ARMS}
    for s in range(3):
        for index in range(16):
            row = ops.get(f"crossplay/s{s}/{index:03}.json")
            games = ops.load(row["payload"], row["sha256"])
            if len(games) != 4:
                raise ValueError("incomplete crossplay seat block")
            for game in games:
                metrics(game)
                if sorted(game["arms"]) != sorted(spec.ARMS) or game["spec"]["seed"] != spec.seed(
                    "cross-game", s, index
                ):
                    raise ValueError("crossplay pairing differs")
                for seat, arm in enumerate(game["arms"]):
                    pos = next(i for i, g in enumerate(game["ranking_groups"]) if seat in g)
                    totals[arm]["games"] += 1
                    totals[arm]["rank"] += 1 + sum(len(g) for g in game["ranking_groups"][:pos])
                    totals[arm]["win"] += 1 / len(game["ranking_groups"][0]) if pos == 0 else 0
                    totals[arm]["score"] += game["scores"][str(seat)]
    return dict(
        games=192,
        diagnostic_only=True,
        arms={
            a: {k: (v if k == "games" else v / 192) for k, v in row.items()}
            for a, row in totals.items()
        },
    )


def analyze() -> None:
    ops.freeze_check()
    crossplay = crossplay_summary()
    conditions = (
        [f"{a}_s{s}" for a in spec.ARMS for s in range(3)] + list(spec.P) + ["E6", "Strategic"]
    )
    raw = {c: {f"D{i}": blocks(c, "H_role", f"D{i}") for i in range(1, 9)} for c in conditions}
    rng = np.random.default_rng(spec.seed("bootstrap", "dev"))
    draws = {
        f"D{i}": rng.integers(0, spec.scenarios(f"D{i}"), (10000, spec.scenarios(f"D{i}")))
        for i in range(1, 9)
    }
    seed_draw = rng.integers(0, 3, (10000, 3))
    boot = {
        c: {t: {m: arr[draws[t]].mean(1) for m, arr in cols.items()} for t, cols in tables.items()}
        for c, tables in raw.items()
    }
    mean = {
        c: {t: {m: float(arr.mean()) for m, arr in cols.items()} for t, cols in tables.items()}
        for c, tables in raw.items()
    }
    # Independent four-seat integer arithmetic and linear-quantile interpolation.
    exact_point = {}
    exact_boot = {}
    for c, tables in raw.items():
        point = 0
        vector: NDArray[np.int64] = np.zeros(10000, dtype=np.int64)
        for t, values in tables.items():
            counts = np.rint(values["rank"] * 4).astype(np.int64)
            if np.max(np.abs(values["rank"] * 4 - counts)) > 1e-12:
                raise ValueError("nonintegral four-seat rank sum")
            multiplier = 1 if t == "D2" else 4 if t in ("D1", "D3", "D4") else 2
            point += int(counts.sum()) * multiplier
            vector += counts[draws[t]].sum(1) * multiplier
        exact_point[c] = point
        exact_boot[c] = vector

    def comparison(front: str, back: str, alpha: float) -> dict[str, Any]:
        pairs = [
            (f"{front}_s{s}", f"{back}_s{s}" if back in spec.ARMS else f"P{s}") for s in range(3)
        ]
        seed_effect = [float(macro(mean[b]) - macro(mean[a])) for a, b in pairs]
        matrix = np.stack([macro(boot[b]) - macro(boot[a]) for a, b in pairs], 1)
        samples = np.take_along_axis(matrix, seed_draw, axis=1).mean(1)
        result = interval(sum(seed_effect) / 3, samples, alpha)
        exact_samples = np.take_along_axis(
            np.stack([exact_boot[b] - exact_boot[a] for a, b in pairs], 1), seed_draw, axis=1
        ).sum(1)
        ordered = np.sort(exact_samples)
        limits = []
        for q in (alpha / 2, 1 - alpha / 2):
            position = q * 9999
            lower = int(position)
            upper = min(lower + 1, 9999)
            limits.append(
                float(
                    (ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)) / 2304
                )
            )
        exact_mean = sum(exact_point[b] - exact_point[a] for a, b in pairs) / 2304
        if (
            abs(exact_mean - result["mean"]) > 1e-12
            or max(abs(x - y) for x, y in zip(limits, result["interval"], strict=True)) > 1e-12
        ):
            raise ValueError("independent integer paired statistics differ")
        result["independent_integer_pairing"] = "PASS"
        result["per_seed"] = seed_effect
        result["positive_seeds"] = sum(v > 0 for v in seed_effect)
        result["d2_rank_gain"] = (
            sum(mean[b]["D2"]["rank"] - mean[a]["D2"]["rank"] for a, b in pairs) / 3
        )
        result["d2_per_seed"] = [mean[b]["D2"]["rank"] - mean[a]["D2"]["rank"] for a, b in pairs]
        result["d2_win_gain"] = (
            sum(mean[a]["D2"]["win"] - mean[b]["D2"]["win"] for a, b in pairs) / 3
        )
        result["family_gain"] = [
            sum(
                sum(mean[b][t]["rank"] - mean[a][t]["rank"] for t in family) / len(family)
                for a, b in pairs
            )
            / 3
            for family in spec.FAMILIES
        ]
        result["family_intervals"] = []
        for j, family in enumerate(spec.FAMILIES):
            values = np.stack(
                [
                    sum(boot[b][t]["rank"] - boot[a][t]["rank"] for t in family) / len(family)
                    for a, b in pairs
                ],
                1,
            )
            result["family_intervals"].append(
                interval(
                    result["family_gain"][j], np.take_along_axis(values, seed_draw, axis=1).mean(1)
                )["interval"]
            )
        return result

    mechanisms = {
        f"{a}_vs_{b}": comparison(a, b, 0.05 / 3)
        for a, b in (("TF", "MF"), ("MS", "MF"), ("TS", "TF"))
    }
    for row in mechanisms.values():
        row["supported"] = bool(
            row["mean"] >= 0.10 and row["interval"][0] > 0 and row["positive_seeds"] == 3
        )
    practical = {a: comparison(a, "P", 0.05 / 4) for a in spec.ARMS}
    interaction_matrix = np.stack(
        [
            (macro(boot[f"TF_s{s}"]) - macro(boot[f"TS_s{s}"]))
            - (macro(boot[f"MF_s{s}"]) - macro(boot[f"MS_s{s}"]))
            for s in range(3)
        ],
        1,
    )
    interaction_point = mechanisms["TS_vs_TF"]["mean"] - mechanisms["MS_vs_MF"]["mean"]
    interaction = interval(
        interaction_point, np.take_along_axis(interaction_matrix, seed_draw, axis=1).mean(1)
    )
    interaction["exploratory"] = True
    focus_rng = np.random.default_rng(spec.seed("bootstrap", "sensitivity"))
    focus_draw = {t: focus_rng.integers(0, 4, (10000, 4)) for t in ("D1", "D2", "D3", "D7")}
    sensitivity: dict[str, Any] = {}
    for a in spec.ARMS:
        sensitivity[a] = {}
        for mode in ("sample", "argmax"):
            deltas = []
            d2 = []
            focus_matrix = np.zeros((10000, 3))
            d2_matrix = np.zeros((10000, 3))
            for s in range(3):
                for t in ("D1", "D2", "D3", "D7"):
                    new_values = blocks(f"{a}_s{s}", mode, t)["rank"]
                    old_values = blocks(f"P{s}", mode, t)["rank"]
                    new = new_values.mean()
                    old = old_values.mean()
                    boot_difference = (old_values - new_values)[focus_draw[t]].mean(1)
                    focus_matrix[:, s] += boot_difference / 4
                    deltas.append(float(old - new))
                    if t == "D2":
                        d2.append(float(old - new))
                        d2_matrix[:, s] = boot_difference
            sensitivity[a][mode] = dict(
                mean_gain=sum(deltas) / 12,
                d2_gain=sum(d2) / 3,
                mean_interval=interval(
                    sum(deltas) / 12, np.take_along_axis(focus_matrix, seed_draw, axis=1).mean(1)
                )["interval"],
                d2_interval=interval(
                    sum(d2) / 3, np.take_along_axis(d2_matrix, seed_draw, axis=1).mean(1)
                )["interval"],
            )
        r = practical[a]
        r["eligible"] = bool(
            r["mean"] >= 0.10
            and r["interval"][0] > 0
            and r["positive_seeds"] == 3
            and r["d2_rank_gain"] >= 0.20
            and min(r["d2_per_seed"]) > 0
            and r["d2_win_gain"] >= 0.05
            and min(r["family_gain"]) >= -0.10
            and all(
                v["mean_gain"] >= -0.10 and v["d2_gain"] >= -0.10 for v in sensitivity[a].values()
            )
        )
    eligible = [a for a in spec.ARMS if practical[a]["eligible"]]

    def ordering(a: str) -> tuple[float, float, int]:
        family_ranks = [
            sum(sum(mean[f"{a}_s{s}"][t]["rank"] for t in family) / len(family) for s in range(3))
            / 3
            for family in spec.FAMILIES
        ]
        return (round(max(family_ranks), 12), round(sum(family_ranks) / 3, 12), spec.ARMS.index(a))

    chosen = min(eligible, key=ordering) if eligible else None
    ops.put(
        "analysis/summary.json",
        dict(
            status="COMPLETE",
            mean=mean,
            mechanisms=mechanisms,
            practical=practical,
            sensitivity=sensitivity,
            interaction=interaction,
            bootstrap_repetitions=10000,
            independent_arithmetic="PASS",
            promotion=False,
            shared_anchors=True,
            crossplay=crossplay,
        ),
    )
    ops.put(
        "analysis/selection.json",
        dict(
            eligible=chosen is not None,
            arm=chosen,
            all_seeds_retained=True,
            rule="worst_family_then_macro_then_fixed_arm_order",
        ),
    )


if __name__ == "__main__":
    analyze()
