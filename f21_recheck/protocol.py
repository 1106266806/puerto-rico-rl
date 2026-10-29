"""Independent task universe and immutable inference protocol."""

from __future__ import annotations

import itertools
import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, read, sha
from f21_lr_retention.protocol import environment as environment
from f21_mixed_repair.protocol import MODELS as MODELS
from f21_mixed_repair.protocol import digest as digest
from f21_mixed_repair_continuation.protocol import WINDOW as WINDOW

PROTOCOL = "F21_MIXED_REPAIR_RECHECK_01"
TABLES = {
    "E": ("SLD_v3", "QB_v3", "HHE_v3"),
    "M2": ("Strategic", "SLD_v3", "QB_v3"),
    "S": ("Strategic",) * 3,
}
SPLITS = {"qualification": 6, "DEV": 6, "HOLDOUT": 72}
QUAL_MODELS = ("F21", "s0A", "s0C", "s0M")
SCIENCE = {
    "models": list(MODELS),
    "tables": TABLES,
    "splits": SPLITS,
    "seats": 4,
    "bootstrap": 10000,
    "statistics_seed": 2026103001,
    "rank_margin": 0.10,
    "first_margin": 0.05,
    "primary_gain": 0.10,
    "training_updates": 0,
    "promotion_status": "NOT_AUTHORIZED",
}


def game_seed(split: str, index: int) -> int:
    if split not in SPLITS or type(index) is not int or not 0 <= index < SPLITS[split]:
        raise Refused("unregistered split/seed")
    return {
        "qualification": 30_000_000_000_000,
        "DEV": 31_000_000_000_000,
        "HOLDOUT": 32_000_000_000_000,
    }[split] + index


def order(table: str, index: int) -> tuple[str, ...]:
    if table not in TABLES or type(index) is not int or not 0 <= index < 72:
        raise Refused("unregistered table/order")
    base = TABLES[table]
    return (
        tuple(base[k] for k in tuple(itertools.permutations(range(3)))[index % 6])
        if table == "M2"
        else base
    )


def random_seed(split: str, table: str, index: int, seat: int, slot: int) -> int:
    game_seed(split, index)
    order(table, index)
    if seat not in range(4) or slot not in range(3):
        raise Refused("unregistered seat/slot")
    return int(digest([PROTOCOL, split, table, index, seat, slot]), 16)


def keys(
    split: str, tables: tuple[str, ...] = tuple(TABLES), *, qualified: bool = False
) -> list[tuple[str, str, int]]:
    if (
        split not in SPLITS
        or not tables
        or len(set(tables)) != len(tables)
        or any(t not in TABLES for t in tables)
    ):
        raise Refused("unregistered task universe")
    return [
        (name, table, i)
        for i in range(SPLITS[split])
        for table in tables
        for name in (QUAL_MODELS if qualified else MODELS)
    ]


def binding(m: dict[str, Any]) -> str:
    return digest(
        {
            k: m[k]
            for k in (
                "protocol",
                "science",
                "inputs",
                "source_hashes",
                "domain",
                "window",
                "diagnostic_spec",
            )
        }
    )


def load(path: Path, fingerprint: str) -> dict[str, Any]:
    m = read(checked(path, fingerprint))
    # JSON normalizes tuples; compare their canonical content.
    if (
        m.get("protocol") != PROTOCOL
        or digest(m["science"]) != digest(SCIENCE)
        or m["window"] != WINDOW
    ):
        raise Refused("frozen science/window differs")
    if m["domain"] not in ("main", "qualification") or m["binding"] != binding(m):
        raise Refused("execution identity differs")
    roots = [Path(m[k]).resolve() for k in ("primary", "backup", "evidence")]
    if any(not p.is_absolute() for p in roots) or any(
        a == b or a.is_relative_to(b) or b.is_relative_to(a)
        for i, a in enumerate(roots)
        for b in roots[i + 1 :]
    ):
        raise Refused("distinct non-nested absolute roots required")
    if set(m["inputs"]) != {"ppo_config.json", *(n + ".pt" for n in MODELS)}:
        raise Refused("complete ten endpoint inputs required")
    for name, h in m["source_hashes"].items():
        checked(Path(m["repository"]) / name, h)
    for root in roots[:2]:
        for name, h in m["inputs"].items():
            checked(root / "inputs" / name, h)
    checked(Path(m["diagnostic_spec"]["path"]), m["diagnostic_spec"]["sha256"])
    return m


def command(path: Path, action: str, *args: str) -> list[str]:
    return [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "-m",
        "f21_recheck",
        action,
        "--manifest",
        str(path),
        "--sha256",
        sha(path),
        *args,
    ]
