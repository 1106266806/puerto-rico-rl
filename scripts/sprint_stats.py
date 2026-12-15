"""Seat-stratified paired rank intervals for the frozen four-player sprint."""

from __future__ import annotations

import random
from statistics import mean
from typing import Any

Record = dict[str, Any]
SEATS = range(4)
PLAYERS = {str(s) for s in SEATS}


def _check_game(game: Record, arm: str, spec: Record, opponents: Record) -> None:
    seat = spec["seat"]
    if game.get("spec", spec) != spec or game.get("arm", arm) != arm:
        raise ValueError("mismatched scenario or arm")
    if game.get("replay_verified", True) is not True:
        raise ValueError("failed replay")
    if game["rows"] != opponents or set(opponents) != PLAYERS - {str(seat)}:
        raise ValueError("unpaired opponent rows")
    if any(type(row) is not int for row in opponents.values()):
        raise ValueError("missing opponent identity")
    scores = game["scores"]
    if set(scores) != PLAYERS or any(type(x) is not int for x in scores.values()):
        raise ValueError("incomplete VP scores")
    rank, win = game["rank"], game["win"]
    if type(rank) is not int or not 1 <= rank <= 4 or win not in (0, 0.25, 1 / 3, 0.5, 1):
        raise ValueError("invalid rank or first-place share")
    if (rank == 1) != (win > 0):
        raise ValueError("rank and first-place share disagree")
    if "ranking_groups" in game:
        groups = game["ranking_groups"]
        if not all(groups) or sorted(s for group in groups for s in group) != list(SEATS):
            raise ValueError("incomplete ranking groups")
        pos = next(i for i, group in enumerate(groups) if seat in group)
        if rank != 1 + sum(map(len, groups[:pos])) or win != (1 / len(groups[0]) if not pos else 0):
            raise ValueError("inconsistent ranking groups")


def _ordered(cases: list[Record], arms: list[str]) -> list[Record]:
    """Keep the case intact across arms, with a canonical order within each seat."""
    seen: dict[str, set[Any]] = {k: set() for k in ("index", "seed", "namespace")}
    strata: list[list[Record]] = [[] for _ in SEATS]
    tags = [cases[0][arm].get("weights") for arm in arms]
    known = [t for t in tags if t is not None]
    if len(set(known)) != len(known):
        raise ValueError("duplicate policy identities")
    for case in cases:
        if set(case) != {"spec", *arms}:
            raise ValueError("incomplete matched case")
        spec = case["spec"]
        seat = spec["seat"]
        if type(seat) is not int or seat not in SEATS:
            raise ValueError("invalid seat")
        if type(spec["index"]) is not int or type(spec["seed"]) is not int:
            raise ValueError("invalid scenario index or seed")
        if not isinstance(spec["namespace"], str) or not spec["namespace"]:
            raise ValueError("invalid opponent namespace")
        for key, values in seen.items():
            if spec[key] in values:
                raise ValueError(f"repeated scenario {key}")
            values.add(spec[key])
        opponents = case[arms[0]]["rows"]
        for arm, tag in zip(arms, tags, strict=True):
            if case[arm].get("weights") != tag:
                raise ValueError("policy changed within arm")
            _check_game(case[arm], arm, spec, opponents)
        strata[seat].append(case)
    if len({len(group) for group in strata}) != 1:
        raise ValueError("unbalanced seats")
    return [case for group in strata for case in sorted(group, key=lambda c: c["spec"]["index"])]


def _summary(cases: list[Record], arm: str) -> Record:
    games = [c[arm] for c in cases]
    vp = [c[arm]["scores"][str(c["spec"]["seat"])] for c in cases]
    ranks = [game["rank"] for game in games]
    return dict(
        n=len(cases),
        rank=mean(ranks),
        first=mean(game["win"] for game in games),
        vp=mean(vp),
        margin=mean(
            (4 * v - sum(g["scores"].values())) / 3 for v, g in zip(vp, games, strict=True)
        ),
        ranks=[ranks.count(i) for i in range(1, 5)],
    )


def compare(
    cases: list[Record],
    contrasts: list[tuple[str, str]],
    seed: int,
    alpha: float = 0.05,
    draws: int = 20000,
) -> Record:
    """Compare (new, reference) arms, with a Bonferroni family of rank intervals.

    Input rows are complete matched tables with a shared spec and one game per arm.
    Scalar differences favor the new policy when positive. Outcomes count improved,
    unchanged and worse ranks. Seat lists follow 0, 1, 2, 3. Only rank is tested.
    """
    import numpy as np

    if not cases or not contrasts or not 0 < alpha < 1 or type(draws) is not int or draws < 1:
        raise ValueError("missing matched data or invalid interval settings")
    arms = sorted(set(cases[0]) - {"spec"})
    pairs = {frozenset((a, b)) for a, b in contrasts}
    keys = [f"{a}_vs_{b}" for a, b in contrasts]
    if len(pairs) != len(contrasts) or len(set(keys)) != len(contrasts):
        raise ValueError("repeated comparison")
    if any(len(pair) != 2 or not pair.issubset(arms) for pair in pairs):
        raise ValueError("invalid comparison arms")
    try:
        data = _ordered(cases, arms)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("incomplete game or scenario") from exc
    n = len(data) // 4
    by_arm = {a: _summary(data, a) for a in arms}
    for a in arms:
        by_arm[a]["by_seat"] = [_summary(data[i * n : (i + 1) * n], a) for i in SEATS]

    # Every contrast uses exactly the same bootstrap re-draw of whole tables.
    rng = random.Random(seed)
    gains = np.array([[c[b]["rank"] - c[a]["rank"] for c in data] for a, b in contrasts])
    boot = np.empty((len(contrasts), draws))
    offsets = np.repeat(np.arange(4) * n, n)
    for start in range(0, draws, 512):
        count = min(512, draws - start) * len(data)
        samples = np.fromiter((rng.randrange(n) for _ in range(count)), dtype=int, count=count)
        chosen = samples.reshape(-1, len(data)) + offsets
        boot[:, start : start + 512] = gains[:, chosen].mean(axis=2)
    tail = alpha / (2 * len(contrasts))
    bounds = np.quantile(boot, [tail, 1 - tail], axis=1, method="linear")
    results = {}
    for i, (a, b) in enumerate(contrasts):
        delta = gains[i]
        gain = float(delta.mean())
        lo, hi = bounds[:, i].tolist()
        results[keys[i]] = dict(
            gain=gain,
            ci=[lo, hi],
            outcomes=[int((np.sign(delta) == sign).sum()) for sign in (1, 0, -1)],
            first_gain=by_arm[a]["first"] - by_arm[b]["first"],
            vp_gain=by_arm[a]["vp"] - by_arm[b]["vp"],
            margin_gain=by_arm[a]["margin"] - by_arm[b]["margin"],
            gain_by_seat=delta.reshape(4, n).mean(axis=1).tolist(),
            expand=gain >= 0.10 and lo > 0,
        )
    return {"arms": by_arm, "comparisons": results}
