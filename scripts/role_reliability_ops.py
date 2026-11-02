"""Independent immutable IO and exact candidate definitions for reliability confirmation."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import json
import os
import pickle
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish_bytes, read, sha

from scripts import role_ident_ops as source
from scripts.role_ident_stats import exact_records, reward

ID = "EXPERT_POOL_ROLE_RELIABILITY_01"
BASE_CONTROL = ROOT / "runs/engineering_validation/expert_pool_role_reliability_01"
REVISION = os.environ.get("ROLE_RELIABILITY_REVISION", "")
if REVISION not in ("", "revision02"):
    raise ValueError("unregistered engineering revision")
CONTROL = BASE_CONTROL / REVISION
PRIMARY = Path("D:/PuertoRicoArtifacts") / ID
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / ID
TABLES = tuple(f"T{i}" for i in range(1, 7))
MAIN = tuple(t for t in TABLES if t != "T5")
cutoff = source.cutoff
git = source.git
digest = source.digest
__all__ = ["source"]


def admin_path(relative: str) -> str:
    fixed = {
        "manifest.json",
        "candidates.json",
        "seeds.json",
        "historical_profile.json",
        "input_inventory.json",
        "contracts.json",
        "qualification_inheritance.json",
        "inherited_history.json",
        "preflight_history.json",
    }
    if (
        REVISION
        and relative.startswith("control/")
        and relative.removeprefix("control/") not in fixed
    ):
        return "control/" + REVISION + "/" + relative.removeprefix("control/")
    return relative


def canonical_game(game: Any) -> Any:
    """Use the existing archive wire format only after an episode has completed."""
    return json.loads(encoded(game))


def seed(*labels: Any) -> int:
    data = json.dumps([ID, 9800000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:4], "big") & 0x7FFFFFFF


def put(relative: str, value: Any, raw: bool = False) -> str:
    relative = admin_path(relative)
    import time

    if time.time() >= cutoff("08:10"):
        raise TimeoutError("writer cutoff")
    data = value if raw else encoded(value)
    for base in (PRIMARY, BACKUP):
        publish_bytes(base / relative, data)
    checked(BACKUP / relative, sha(PRIMARY / relative))
    if os.path.samestat(io(PRIMARY / relative).stat(), io(BACKUP / relative).stat()):
        raise ValueError("aliased replicas")
    return str(sha(PRIMARY / relative))


def get(relative: str) -> Any:
    relative = admin_path(relative)
    checked(BACKUP / relative, sha(PRIMARY / relative))
    return read(PRIMARY / relative)


def unit(relative: str) -> Any:
    receipt = get("receipts/" + relative + ".json")
    if receipt["payload"] != relative:
        raise ValueError("unit receipt identity")
    for base in (PRIMARY, BACKUP):
        checked(base / relative, receipt["sha256"])
    return json.loads(gzip.decompress(io(BACKUP / relative).read_bytes()))


def commit(relative: str, value: Any, seconds: float) -> None:
    receipt = "receipts/" + relative + ".json"
    if (PRIMARY / receipt).exists() or (BACKUP / receipt).exists():
        if encoded(unit(relative)) != encoded(value):
            raise ValueError("committed transaction changed")
        return
    data = gzip.compress(encoded(value), mtime=0)
    h = put(relative, data, raw=True)
    put(receipt, dict(payload=relative, sha256=h, seconds=seconds))


def load_root(domain: str, table: str, index: int, seat: int, backup: bool = True) -> Any:
    row = source.payload(f"collection/{domain}/{table}/{index:02}.json")["roots"][seat]
    blob = row["blob"]
    for base in (source.SOURCE, source.SOURCE_BACKUP):
        checked(base / blob["path"], blob["sha256"])
    base = source.SOURCE_BACKUP if backup else source.SOURCE
    return pickle.loads(gzip.decompress(io(base / blob["path"]).read_bytes()))


def selected() -> list[tuple[str, int, int]]:
    return [(t, i, i // 2) for t in TABLES for i in range(8)]


def candidates(root: Any, records: Any) -> Any:
    games = exact_records(root, records)
    seat = root["seat"]
    alternatives = sorted(set(root["legal"]) - {root["greedy"]})
    values: dict[str, dict[int, Fraction | int]] = {}
    for name, repeats in (("R2", range(2)), ("R4", range(4))):
        values[name] = {
            a: sum((reward(games[r, a]["ranking_groups"], seat) for r in repeats), Fraction())
            / len(repeats)
            for a in alternatives
        }
    values["M4"] = {
        a: sum(
            3 * games[r, a]["scores"][str(seat)]
            - sum(v for k, v in games[r, a]["scores"].items() if int(k) != seat)
            for r in range(4)
        )
        for a in alternatives
    }
    result: Any = {
        n: min(a for a, v in q.items() if v == max(q.values())) for n, q in values.items()
    }
    result["exact_values"] = {n: {str(a): str(v) for a, v in q.items()} for n, q in values.items()}
    floats = {
        a: sum(float(reward(games[r, a]["ranking_groups"], seat)) for r in range(2)) / 2
        for a in alternatives
    }
    result["original_float"] = min(a for a, v in floats.items() if v == max(floats.values()))
    return result


def freeze_check() -> None:
    import time

    f = get("control/freeze.json")
    if git("rev-parse", f["commit"]) != f["commit"]:
        raise ValueError("missing execution commit")
    for n, h in f["files"].items():
        checked(ROOT / n, h)
    checked(PRIMARY / "control/candidates.json", f["candidates_sha256"])
    checked(PRIMARY / "control/manifest.json", f["manifest_sha256"])
    if time.time() >= cutoff("07:30"):
        raise TimeoutError("compute cutoff")


def relative(domain: str, table: str, index: int, seat: int) -> str:
    return f"units/{domain}/{table}/{index:02}_{seat}.json.gz"
