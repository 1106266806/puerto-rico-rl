"""P3-A schedules and limits, separate from all previous experiment domains."""

from __future__ import annotations

import itertools
from typing import Any

from puerto_rico.rl import expert_pool_p2, generalist_spec

TASK = "P3_PUBLIC_HISTORY_01"
MIDTERM_TASK = "P3_MIDTERM_PUBLIC_HISTORY_01"
UPDATES = 128
MIDTERM_UPDATES = 16
BARRIERS = 512
ARMS = ("A", "B")
CONDITIONS = (*ARMS, "P")
PARENTS = generalist_spec.P
DEV = {f"D{i}": 32 if i == 2 else 8 for i in range(1, 9)}
MIDTERM_DEV = dict.fromkeys(("D1", "D3", "D7"), 8)
TEST = {f"T{i}": 24 for i in range(1, 7)}
CAPS = {"train": 808, "dev": 3232, "test": 5248, "qualification": 24, "q_eval": 16}
MIDTERM_CAPS = {"train": 102, "dev": 880, "qualification": 24, "q_eval": 16}
TRAIN_DOMAINS = ("train", "qualification", "midterm_train", "midterm_qualification")


def task(domain: str) -> str:
    return MIDTERM_TASK if domain.startswith("midterm_") else TASK


def seed(*labels: Any) -> int:
    return generalist_spec.seed(task(str(labels[0])), *labels)


def training_scene(index: int, parent: int, domain: str = "train") -> dict[str, Any]:
    if domain not in TRAIN_DOMAINS:
        raise ValueError("invalid P3 training domain")
    # MF has a fixed pool. The P3 domain is part of every seed and stream
    # derived by the existing scheduler, with no dependence on the P3 arm.
    return generalist_spec.episode(
        index,
        "MF",
        parent,
        f"{task(domain)}/{domain}",
        dict(current=None, history=[], version=0),
        {},
    )


def _test_combinations(table: str, holdout: tuple[str, str]) -> list[tuple[str, ...]]:
    unavailable = (*generalist_spec.E, *generalist_spec.M, *PARENTS, "E59", "E469")
    a, b = holdout
    if a == b or any(
        not name.startswith("E") or not name[1:].isdecimal() or name in unavailable
        for name in holdout
    ):
        raise ValueError("P3 TEST requires two separately registered held-out experts")
    if table == "T5":
        return [(a, a, b), (a, b, b)]
    if table == "T6":
        return generalist_spec.combinations("X3")
    return expert_pool_p2.combinations(table, "test")


def evaluation_scene(
    split: str, table: str, index: int, seat: int, holdout: tuple[str, str] | None = None
) -> dict[str, Any]:
    if split in ("dev", "midterm_dev", "qualification", "midterm_qualification"):
        counts = {
            "dev": DEV,
            "midterm_dev": MIDTERM_DEV,
            "qualification": {"D1": 1, "D3": 1},
            "midterm_qualification": {"D1": 1, "D3": 1},
        }[split]
    elif split == "test" and holdout is not None:
        counts = TEST
    else:
        raise ValueError("unknown P3 evaluation domain or missing TEST roster")
    if table not in counts or not 0 <= index < counts[table] or not 0 <= seat < 4:
        raise ValueError("P3 evaluation scene is outside the registered schedule")
    pool = (
        _test_combinations(table, holdout)
        if split == "test" and holdout is not None
        else generalist_spec.combinations(table)
    )
    combination = index % len(pool)
    permutation = (index // len(pool) + combination) % 6
    return {
        "table": table,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(itertools.permutations(pool[combination]))[permutation],
        "seed": seed(split, "game", table, index),
        "stream": f"{task(split)}/{split}/{table}/H_role",
    }
