"""Immutable evaluation universe, balanced opponent order and independent random streams."""

from __future__ import annotations

import hashlib
import itertools
import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, encoded, read
from f21_lr_retention.protocol import WINDOW, environment

PROTOCOL = "F21_MIXED_REPAIR_01"
TABLES = {
    "M2": ("Strategic", "SLD_v3", "QB_v3"),
    "E": ("SLD_v3", "QB_v3", "HHE_v3"),
    "S": ("Strategic", "Strategic", "Strategic"),
    "U": ("Strategic", "QB_v3", "HHE_v3"),
}
PARENTS = ("F21", "s0A", "s1A", "s2A")
MODELS = (*PARENTS, *(f"s{r}{a}" for r in range(3) for a in ("C", "M")))
QUAL_MODELS = ("F21", "s0A", "s0C", "s0M")
SPLITS = {"qualification": 6, "DEV": 6, "HOLDOUT": 24}
SCIENCE: dict[str, Any] = {
    "models": list(MODELS),
    "tables": {k: list(v) for k, v in TABLES.items()},
    "arms": {"C": {"S": 1.0}, "M": {"S": 0.5, "M2": 0.25, "E": 0.25}},
    "learning_rate": 0.0003,
    "updates": 64,
    "samples_per_update": 2048,
    "replicates": 3,
    "parent_updates": 512,
    "new_samples": 786432,
    "dev_seeds": 6,
    "holdout_seeds": 24,
    "seats": 4,
    "bootstrap": 10000,
    "statistics_seed": 2026102903,
    "primary_rank_gain": 0.10,
    "retention_rank_margin": 0.10,
    "retention_first_margin": 0.05,
    "reward": "terminal_rank",
    "promotion_status": "NOT_AUTHORIZED",
    "fork": "parent model and complete Adam; paired new environments and RNG",
    "lane_tables": {"C": ["S"] * 4, "M": ["S", "S", "M2", "E"]},
}


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def game_seed(split: str, index: int) -> int:
    if split not in SPLITS or type(index) is not int or not 0 <= index < SPLITS[split]:
        raise Refused("unregistered split/seed")
    return {
        "qualification": 20_000_000_000_000,
        "DEV": 22_000_000_000_000,
        "HOLDOUT": 23_000_000_000_000,
    }[split] + index


def order(table: str, index: int) -> tuple[str, ...]:
    if table not in TABLES or not 0 <= index < 24:
        raise Refused("unregistered opponent order")
    base = TABLES[table]
    if table in ("E", "S"):
        return base
    # Permute labelled slots, then resolve their actual strategies. M1 has three unique orders.
    slots = tuple(itertools.permutations(range(3)))[index % 6]
    return tuple(base[i] for i in slots)


def random_seed(split: str, table: str, index: int, seat: int, slot: int) -> int:
    game_seed(split, index)
    order(table, index)
    if seat not in range(4) or slot not in range(3):
        raise Refused("unregistered seat/slot")
    return int(digest([PROTOCOL, split, table, index, seat, slot, "opponent_rng"]), 16)


def keys(
    split: str, tables: tuple[str, ...] = tuple(TABLES), *, qualified: bool = False
) -> list[tuple[str, str, int]]:
    if split not in SPLITS or any(t not in TABLES for t in tables):
        raise Refused("unregistered task universe")
    names = QUAL_MODELS if qualified else MODELS
    return [(model, table, i) for i in range(SPLITS[split]) for table in tables for model in names]


def binding(m: dict[str, Any]) -> str:
    return digest({k: m[k] for k in ("protocol", "science", "inputs", "source_hashes", "domain")})


def load(path: Path, fingerprint: str) -> dict[str, Any]:
    checked(path, fingerprint)
    m = read(path)
    if m.get("schema") != 1 or m.get("protocol") != PROTOCOL or m["science"] != SCIENCE:
        raise Refused("independent immutable scientific protocol required")
    if m["window"] != WINDOW or m["domain"] not in ("main", "qualification"):
        raise Refused("window/domain differs")
    roots = [Path(m[k]).resolve() for k in ("primary", "backup", "evidence")]
    if any(not Path(m[k]).is_absolute() for k in ("primary", "backup", "evidence")):
        raise Refused("absolute roots required")
    if len(set(roots)) != 3 or any(a.is_relative_to(b) for a in roots for b in roots if a != b):
        raise Refused("distinct non-nested roots required")
    if set(m["inputs"]) != {"ppo_config.json", *(x + ".pt" for x in PARENTS)}:
        raise Refused("four fixed parent assets required")
    if m["binding"] != binding(m):
        raise Refused("execution binding differs")
    for name, value in m["source_hashes"].items():
        checked(Path(m["repository"]) / name, value)
    for root in roots[:2]:
        for name, value in m["inputs"].items():
            checked(root / "inputs" / name, value)
    return m


def command(path: Path, action: str, *extra: str) -> list[str]:
    from experiment_ops.core import sha

    return [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "-m",
        "f21_mixed_repair",
        action,
        "--manifest",
        str(path),
        "--sha256",
        sha(path),
        *extra,
    ]


__all__ = ["environment"]


def training_seed(domain: str, replicate: int) -> int:
    if domain not in ("main", "qualification") or replicate not in range(3):
        raise Refused("invalid paired training stream")
    return (290110000 if domain == "main" else 290120000) + replicate * 101


def training_game_seed(domain: str, replicate: int, lane: int, episode: int) -> int:
    training_seed(domain, replicate)
    if lane not in range(4) or not 0 <= episode < 100000000:
        raise Refused("invalid lane/episode stream")
    return (
        (21_000_000_000_000 if domain == "main" else 20_100_000_000_000)
        + replicate * 10000000000
        + lane * 100000000
        + episode
    )
