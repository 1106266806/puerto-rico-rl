"""Immutable identities and bounded IO for the five-arm noon probe."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import itertools
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish_bytes, read, sha

ID = "EXPERT_POOL_ROLE_ECONOMY_PROBE_01"
CONTROL = ROOT / "runs/engineering_validation/expert_pool_role_economy_probe_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / ID
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / ID
TABLES = tuple(f"T{i}" for i in range(1, 7))
ARMS = ("B", "S", "R", "E", "J")
PROMPT = ROOT / "prompts/prompt154_EXPERT_POOL_ROLE_ECONOMY_PROBE_IMPLEMENTATION.md"
REPORT = ROOT / "reports/report214_EXPERT_POOL_ROLE_ECONOMY_PROBE_FINAL_REPORT.md"


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-03T{clock}:00+08:00").timestamp()


def seed(*labels: Any) -> int:
    raw = json.dumps([ID, 9900000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def put(name: str, value: Any, raw: bool = False) -> str:
    if time.time() >= cutoff("11:45"):
        raise TimeoutError("writer cutoff")
    data = value if raw else encoded(value)
    for base in (PRIMARY, BACKUP):
        publish_bytes(base / name, data)
    checked(BACKUP / name, sha(PRIMARY / name))
    if os.path.samestat(io(PRIMARY / name).stat(), io(BACKUP / name).stat()):
        raise ValueError("aliased replicas")
    return str(sha(PRIMARY / name))


def get(name: str) -> Any:
    checked(BACKUP / name, sha(PRIMARY / name))
    return read(PRIMARY / name)


def manifest() -> Any:
    return get("control/manifest.json")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def spec(domain: str, table: str, index: int) -> Any:
    from puerto_rico.rl.expert_pool_credit import choices

    if (
        domain not in ("P", "Q")
        or table not in TABLES
        or not 0 <= index < (8 if domain == "P" else 1)
    ):
        raise ValueError("unregistered scenario")
    pool = choices(table)
    count = 8 if domain == "P" else 1
    combination = int((index + 0.5) * len(pool) // count)
    seat = index % 4 if domain == "P" else (int(table[1:]) - 1) % 4
    return dict(
        episode=index,
        table=table,
        seat=seat,
        opponents=list(itertools.permutations(pool[combination]))[index % 6],
        combination=combination,
        permutation=index % 6,
        seed=seed(domain, "game", table, index),
        stream=f"{ID}/{domain}",
    )


def schedule() -> list[tuple[str, int]]:
    return [(TABLES[(j + i) % 6], i) for i in range(8) for j in range(6)]


def relative(domain: str, table: str, index: int) -> str:
    return f"units/{domain}/{table}/{index:02}.json.gz"


def unit(domain: str, table: str, index: int) -> Any:
    name = relative(domain, table, index)
    receipt = get("receipts/" + name + ".json")
    if receipt["payload"] != name:
        raise ValueError("receipt identity")
    for base in (PRIMARY, BACKUP):
        checked(base / name, receipt["sha256"])
    return json.loads(gzip.decompress(io(BACKUP / name).read_bytes()))


def freeze_check() -> None:
    if time.time() >= cutoff("11:25"):
        raise TimeoutError("compute cutoff")
    f = get("control/freeze02.json")
    if git("rev-parse", f["commit"]) != f["commit"]:
        raise ValueError("missing local commit")
    for name, digest in f["files"].items():
        checked(ROOT / name, digest)
    checked(PRIMARY / "control/manifest.json", f["manifest_sha256"])
    checked(PRIMARY / "control/scenarios.json", f["scenarios_sha256"])


def input_check() -> None:
    for row in get("control/input_inventory.json")["files"]:
        for path in row["paths"]:
            checked(Path(path), row["sha256"])


def routed(arm: str, kind: str, first: bool) -> bool:
    if arm not in ARMS:
        raise ValueError("unknown arm")
    role = kind == "choose_role"
    return (
        arm == "J" or (role and (arm == "R" or (arm == "S" and first))) or (not role and arm == "E")
    )


def dispatch_allowed(now: float, audit_reserve: float = 600) -> bool:
    return now + 300 + 120 + max(600, audit_reserve) < cutoff("11:25")
