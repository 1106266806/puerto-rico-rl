"""Exact role ties and paired, scene-block descriptive statistics (no policy calls)."""

from __future__ import annotations

import hashlib
import itertools
import json
import statistics
from fractions import Fraction
from typing import Any

import numpy as np

ID = "EXPERT_POOL_ROLE_IDENTIFIABILITY_01"
TABLES = tuple(f"T{i}" for i in range(1, 7))
MAIN = ("T1", "T2", "T3", "T4", "T6")


def seed(label: str, original: bool = False) -> int:
    parts: list[Any] = ["EXPERT_POOL_ROLE_VALUE_01", 9600000, "bootstrap", label]
    if not original:
        parts = [ID, "bootstrap", label]
    raw = json.dumps(parts, separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def reward(groups: list[list[int]], seat: int) -> Fraction:
    """Original dense-group rank reward, kept distinct from competition rank."""
    flat = [x for g in groups for x in g]
    if sorted(flat) != list(range(4)) or any(not g for g in groups):
        raise ValueError("invalid ranking groups")
    pos = next(i for i, g in enumerate(groups) if seat in g)
    return Fraction(1) if len(groups) == 1 else 1 - Fraction(2 * pos, len(groups) - 1)


def mean(values: Any) -> Any:
    return sum(values) / len(values)


def describe(values: list[float]) -> dict[str, float]:
    return dict(
        mean=statistics.mean(values), std=statistics.pstdev(values), range=max(values) - min(values)
    )


def exact_records(root: Any, records: Any) -> dict[tuple[int, int], Any]:
    legal, greedy = root["legal"], root["greedy"]
    if (
        len(legal) < 2
        or len(set(legal)) != len(legal)
        or greedy not in legal
        or any(type(a) is not int or a not in range(7) for a in legal)
    ):
        raise ValueError("invalid legal role domain")
    expected = set(itertools.product(range(4), legal))
    keys = [(r["repeat"], r["role"]) for r in records]
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError("missing/duplicate/unknown continuation")
    return {(r["repeat"], r["role"]): r["game"] for r in records}


def state_statistics(root: Any, records: Any) -> dict[str, Any]:
    games = exact_records(root, records)
    legal, greedy, seat = root["legal"], root["greedy"], root["seat"]
    q = {(r, a): reward(g["ranking_groups"], seat) for (r, a), g in games.items()}
    rank = {(r, a): g["rank"] for (r, a), g in games.items()}
    means = {a: mean([q[r, a] for r in range(4)]) for a in legal}
    best = [a for a in legal if means[a] == max(means.values())]
    ordered = sorted(means.values(), reverse=True)
    role_rows = []
    for a in legal:
        d = [q[r, a] - q[r, greedy] for r in range(4)]
        dr = [rank[r, greedy] - rank[r, a] for r in range(4)]
        role_rows.append(
            dict(
                role=a,
                reward=[float(q[r, a]) for r in range(4)],
                exact_reward=[str(q[r, a]) for r in range(4)],
                rank=[rank[r, a] for r in range(4)],
                reward_summary=describe([float(q[r, a]) for r in range(4)]),
                rank_summary=describe([float(rank[r, a]) for r in range(4)]),
                reward_delta=[float(x) for x in d],
                rank_delta=dr,
                positive=sum(x > 0 for x in d),
                zero=sum(x == 0 for x in d),
                negative=sum(x < 0 for x in d),
            )
        )
    splits = []
    alternatives = [a for a in legal if a != greedy]
    for choose in itertools.combinations(range(4), 2):
        confirm = tuple(r for r in range(4) if r not in choose)
        first = {a: mean([q[r, a] for r in choose]) for a in alternatives}
        last = {a: mean([q[r, a] for r in confirm]) for a in alternatives}
        s = {a for a in alternatives if first[a] == max(first.values())}
        t = {a for a in alternatives if last[a] == max(last.values())}
        a = min(s)
        gain1 = mean([q[r, a] - q[r, greedy] for r in choose])
        gain2 = mean([q[r, a] - q[r, greedy] for r in confirm])
        rank_gain = mean([rank[r, greedy] - rank[r, a] for r in confirm])
        equal_reward = mean([mean([q[r, b] - q[r, greedy] for r in confirm]) for b in s])
        equal_rank = mean([mean([rank[r, greedy] - rank[r, b] for r in confirm]) for b in s])
        uninformative = len(s) == len(alternatives) or len(t) == len(alternatives)
        splits.append(
            dict(
                choose=list(choose),
                confirm=list(confirm),
                candidate=a,
                selection_best=sorted(s),
                confirmation_best=sorted(t),
                selection_tied=len(s) > 1,
                tie_size=len(s),
                selection_reward_gain=float(gain1),
                confirmation_reward_gain=float(gain2),
                optimism=float(gain1 - gain2),
                confirmation_rank_gain=float(rank_gain),
                positive=gain2 > 0,
                zero=gain2 == 0,
                negative=gain2 < 0,
                jaccard=len(s & t) / len(s | t),
                candidate_retained=a in t,
                uninformative=uninformative,
                equal_tie_reward_gain=float(equal_reward),
                equal_tie_rank_gain=float(equal_rank),
            )
        )
    return dict(
        table=root["table"],
        index=root["index"],
        seat=seat,
        legal=legal,
        greedy=greedy,
        parity=root["parity"],
        captain_legal=5 in legal,
        greedy_captain=greedy == 5,
        all_mean_tied=len(best) == len(legal),
        tied_repeats=sum(len({q[r, a] for a in legal}) == 1 for r in range(4)),
        best=best,
        best_size=len(best),
        greedy_in_best=greedy in best,
        top_gap=float(ordered[0] - ordered[1]),
        roles=role_rows,
        splits=splits,
        primary=splits[0],
    )


def block_summary(
    rows: list[Any], field: str, label: str, original: bool = False, ratio: bool = False
) -> Any:
    """Ratios reweight tables equally; retain empty subgroup blocks as missing."""
    cells = [
        [[r[field] for r in rows if r["index"] == i and r["table"] == t] for t in MAIN]
        for i in range(8)
    ]

    def estimate(indices: Any) -> float | None:
        table_values = []
        for t in range(5):
            vals = [float(v) for i in indices for v in cells[int(i)][t]]
            if vals:
                table_values.append(sum(vals) / len(vals))
        return sum(table_values) / len(table_values) if table_values else None

    result: dict[str, Any] = dict(
        mean=estimate(range(8)),
        blocks=[estimate([i]) for i in range(8)],
        n=len(rows),
        numerator=sum(float(r[field]) for r in rows) * ratio_weight(field) if ratio else None,
        denominator=len(rows) * ratio_weight(field) if ratio else None,
    )
    draws = np.random.default_rng(seed(label, original)).integers(0, 8, (10000, 8))
    samples = [x for d in draws if (x := estimate(d)) is not None]
    result["ci95"] = np.quantile(samples, [0.025, 0.975]).tolist() if samples else None
    result["bootstrap_valid"] = len(samples)
    return result


def ratio_weight(field: str) -> int:
    """Counts reflect four role repeats or two confirmation pairs where applicable."""
    if field == "tied_repeat_rate":
        return 4
    return 2 if field in ("same_rank", "same_rank_score_changed", "same_rank_margin_changed") else 1
