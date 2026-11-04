"""Frozen generalist factorial definitions; no model or engine execution."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from typing import Any

TASK = "EXPERT_POOL_GENERALIST_FACTORIAL_01"
WINDOW = "GENERALIST_20261105_20261106_0830"
CONTRACT = "generalist-factorial-training-v1"
ARMS = ("MF", "MS", "TF", "TS")
UPDATES = 96
E = ("E6", "E1973", "E1996", "E1910")
M = ("s0M", "s1M", "s2M")
P = ("P0", "P1", "P2")
TEMPLATE = ("strong", "history", "mixed_e", "current", "old_m", "history", "mixed", "current")
FAMILIES = (("D1", "D2"), ("D3", "D4"), ("D5", "D6", "D7", "D8"))


def seed(*labels: Any) -> int:
    raw = json.dumps([TASK, 10200000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def kind(arm: str) -> str:
    if arm not in ARMS:
        raise ValueError("unregistered factorial arm")
    return "A" if arm[0] == "M" else "B"


def pool(
    arm: str,
    completed: int,
    snapshots: dict[str, Any],
    s: int | None = None,
    domain: str | None = None,
) -> dict[str, Any]:
    kind(arm)
    if not 0 <= completed <= UPDATES:
        raise ValueError("invalid committed update")
    generations = [u for u in (32, 48, 64, 80) if u <= completed]
    current = generations[-1] if arm.endswith("S") and generations else None
    historical = [] if current is None else [u for u in generations if u < current][-4:]
    required = ([] if current is None else [current]) + historical
    for u in required:
        r = snapshots.get(str(u))
        if not r or not r.get("sha256") or r.get("committed") is not True:
            raise ValueError("uncommitted/missing generation")
        if s is not None and (r.get("arm"), r.get("seed"), r.get("domain"), r.get("update")) != (
            arm,
            s,
            domain,
            u,
        ):
            raise ValueError("cross-run generation identity")
    return dict(
        current=None if current is None else snapshots[str(current)],
        history=[snapshots[str(u)] for u in historical],
        version=current or 0,
    )


def fixed(table: str) -> list[tuple[str, ...]]:
    if table == "strong":
        return sorted(itertools.combinations(E, 3))
    if table == "mixed_e":
        return sorted((e, m, "Strategic") for e in E for m in M)
    if table == "old_m":
        return [M]
    if table == "mixed":
        return sorted((m, "Strategic", "Random") for m in M)
    raise ValueError(table)


def episode(
    index: int, arm: str, s: int, domain: str, generations: dict[str, Any], bindings: dict[str, Any]
) -> dict[str, Any]:
    """Bind a four-seat group once; future generation changes cannot rewrite it."""
    if type(index) is not int or index < 0 or s not in range(3):
        raise ValueError("invalid episode/seed")
    kind(arm)
    group, seat = divmod(index, 4)
    key = str(group)
    if key not in bindings:
        table = TEMPLATE[group % 8]
        occurrence = (group // 8) * TEMPLATE.count(table) + TEMPLATE[: group % 8].count(table)
        rng = random.Random(seed(domain, "opponents", s, group))
        if table == "current":
            opponents = [generations["current"] or f"P{s}"] * 3
        elif table == "history":
            opponents = []
            for _ in range(3):
                own = generations["history"]
                choices = own if own and rng.random() < 0.5 else list(P)
                opponents.append(rng.choice(choices))
        else:
            choices = fixed(table)
            c = occurrence % len(choices)
            permutation = (occurrence // len(choices)) % 6
            opponents = list(list(itertools.permutations(choices[c]))[permutation])
        bindings[key] = dict(table=table, opponents=opponents, pool_version=generations["version"])
    bound = bindings[key]
    return dict(
        **bound,
        episode=index,
        seat=seat,
        group=group,
        seed=seed(domain, "game", s, group),
        stream=f"{TASK}/{domain}/{s}",
    )


def combinations(table: str) -> list[tuple[str, ...]]:
    dev = ("E59", "E469")
    test = ("E1611", "E1239")
    if table == "D1":
        return sorted(itertools.combinations(E, 3))
    if table == "D2":
        return [(dev[0], dev[0], dev[1]), (dev[0], dev[1], dev[1])]
    if table == "D3":
        return [M]
    if table == "D4":
        return [("Strategic",) * 3]
    if table == "D5":
        return sorted((*mm, e) for mm in itertools.combinations(M, 2) for e in E)
    if table == "D6":
        return sorted((m, *ee) for m in M for ee in itertools.combinations(E, 2))
    if table == "D7":
        return sorted((p, m, "Strategic") for p in P for m in M)
    if table == "D8":
        return sorted((e, p, m) for e in dev for p in P for m in M)
    if table == "X1":
        return [(test[0], test[0], test[1]), (test[0], test[1], test[1])]
    if table == "X2":
        return sorted((e, p, m) for e in test for p in P for m in M)
    if table == "X3":
        return sorted((*pp, "Strategic") for pp in itertools.combinations(P, 2))
    raise ValueError(table)


def scenarios(table: str, mode: str = "H_role") -> int:
    if table.startswith("X"):
        return 64 if table == "X1" else 32
    return (32 if table == "D2" else 8) if mode == "H_role" else 4


def evaluation(table: str, i: int, seat: int, mode: str = "H_role") -> dict[str, Any]:
    n = scenarios(table, mode)
    if not 0 <= i < n or seat not in range(4) or mode not in ("H_role", "sample", "argmax"):
        raise ValueError("invalid evaluation identity")
    choices = combinations(table)
    c = min(len(choices) - 1, int((i + 0.5) * len(choices) // n))
    opponents = list(list(itertools.permutations(choices[c]))[i % 6])
    return dict(
        table=table,
        episode=i * 4 + seat,
        seat=seat,
        opponents=opponents,
        seed=seed("test" if table.startswith("X") else "dev", "game", table, i),
        stream=f"{TASK}/evaluation/{table}/{mode}",
    )
