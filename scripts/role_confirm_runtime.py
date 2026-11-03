"""New-window confirmation context; historical probe contexts remain immutable."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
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
from experiment_ops.core import checked, encoded, io, publish_bytes, read, sha, within

from scripts import role_economy_confirm as science

ID = science.ID
WINDOW = "ROLE_ECONOMY_20261103_20261105_0830"
CONTROL = ROOT / "runs/engineering_validation/role_economy_window_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / ID
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / ID
TABLES, ARMS = science.TABLES, science.ARMS
SPEC = science.load_spec()


def cutoff(clock: str) -> float:
    """All runtime boundaries belong to the newly approved November 5 window."""
    return datetime.fromisoformat(f"2026-11-05T{clock}:00+08:00").timestamp()


def seed(*labels: Any) -> int:
    return science.seed(SPEC, *labels)


def spec(domain: str, table: str, index: int) -> Any:
    row = science.scenario(SPEC, domain, table, index)
    # EvaluationLane expects the original episode/specification shape.
    return {
        k: row[k]
        for k in (
            "episode",
            "table",
            "seat",
            "opponents",
            "combination",
            "permutation",
            "seed",
            "stream",
        )
    }


def schedule() -> list[tuple[str, int]]:
    return science.schedule(SPEC)


def put(name: str, value: Any, raw: bool = False) -> str:
    """Immutable dual publication with independent file identities."""
    if time.time() >= cutoff("08:10"):
        raise TimeoutError("new window writer cutoff")
    data = value if raw else encoded(value)
    for base in (PRIMARY, BACKUP):
        publish_bytes(within(base, name), data)
    checked(BACKUP / name, sha(PRIMARY / name))
    if os.path.samestat(io(PRIMARY / name).stat(), io(BACKUP / name).stat()):
        raise ValueError("aliased replicas")
    return str(sha(PRIMARY / name))


def get(name: str) -> Any:
    a, b = within(PRIMARY, name), within(BACKUP, name)
    checked(b, sha(a))
    return read(a)


def manifest() -> Any:
    return get("control/manifest.json")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def relative(domain: str, table: str, index: int) -> str:
    science.scenario(SPEC, domain, table, index)
    return f"units/{domain}/{table}/{index:02}.json.gz"


def unit(domain: str, table: str, index: int) -> Any:
    name = relative(domain, table, index)
    receipt = get("receipts/" + name + ".json")
    if receipt["payload"] != name or receipt["task"] != ID or receipt["window"] != WINDOW:
        raise ValueError("transaction receipt identity")
    for base in (PRIMARY, BACKUP):
        checked(base / name, receipt["sha256"])
    value = json.loads(gzip.decompress(io(BACKUP / name).read_bytes()))
    if (value["domain"], value["table"], value["index"], value["seat"]) != (
        domain,
        table,
        index,
        spec(domain, table, index)["seat"],
    ) or set(value["outcomes"]) != set(ARMS):
        raise ValueError("transaction scientific domain")
    if value["supervised_updates"] or value["ppo_updates"]:
        raise ValueError("confirmation contains optimization")
    return value


def freeze_check() -> None:
    if time.time() >= cutoff("07:30"):
        raise TimeoutError("new window compute cutoff")
    name = os.environ.get("ROLE_CONFIRM_FREEZE", "control/freeze01.json")
    f = get(name)
    if f["task"] != ID or f["window"] != WINDOW:
        raise ValueError("freeze identity")
    if git("rev-parse", f["commit"]) != f["commit"]:
        raise ValueError("missing local commit")
    for name, digest in f["files"].items():
        checked(ROOT / name, digest)
    if subprocess.run(
        ["git", "diff", "--quiet", f["commit"], "--", *f["files"]], cwd=ROOT
    ).returncode:
        raise ValueError("execution sources differ from local committed backup")
    for name, digest in f["inputs"].items():
        for base in (PRIMARY, BACKUP):
            checked(base / name, digest)


def input_check() -> None:
    for row in get("control/input_inventory.json")["files"]:
        for path in row["paths"]:
            checked(Path(path), row["sha256"])


def routed(arm: str, kind: str, first: bool) -> bool:
    if arm not in ARMS:
        raise ValueError("unknown arm")
    role = kind == "choose_role"
    return arm == "J" or role and (arm == "R" or arm == "S" and first) or not role and arm == "E"


def dispatch_allowed(now: float, audit_reserve: float = 600) -> bool:
    return now + 300 + 120 + max(600, audit_reserve) < cutoff("07:30")
