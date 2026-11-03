"""Conditional learning identity, immutable checkpoints and independent RNG domains."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import json
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish_bytes, read, sha, within

from scripts import role_confirm_runtime as _parent

parent = _parent

ID = "EXPERT_POOL_ROLE_ECONOMY_LEARN_01"


def execution_paths(revision: str) -> tuple[Path, Path, Path]:
    if revision not in ("", "02"):
        raise ValueError("unregistered learning execution revision")
    storage = ID + ("_REV" + revision if revision else "")
    return (
        Path("D:/PuertoRicoArtifacts") / storage,
        Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / storage,
        parent.CONTROL / ("learning_revision" + revision if revision else "learning"),
    )


REVISION = os.environ.get("ROLE_LEARN_REVISION", "")
PRIMARY, BACKUP, CONTROL = execution_paths(REVISION)
WINDOW = parent.WINDOW
MODES = ("H_role", "argmax", "sample")


def seed(*labels: Any) -> int:
    raw = json.dumps([ID, 10100000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def put(name: str, value: Any, raw: bool = False) -> str:
    if (PRIMARY / "control/window_delivery_seal.json").exists():
        raise ValueError("sealed learning execution is immutable; use a new authorized revision")
    if time.time() >= parent.cutoff("08:10"):
        raise TimeoutError("learning writer cutoff")
    data = value if raw else encoded(value)
    for base in (PRIMARY, BACKUP):
        publish_bytes(within(base, name), data)
    checked(BACKUP / name, sha(PRIMARY / name))
    if os.path.samestat(io(PRIMARY / name).stat(), io(BACKUP / name).stat()):
        raise ValueError("learning replicas alias")
    return str(sha(PRIMARY / name))


def get(name: str) -> Any:
    a, b = within(PRIMARY, name), within(BACKUP, name)
    checked(b, sha(a))
    return read(b)


def manifest() -> Any:
    return get("control/manifest.json")


def save_bundle(name: str, payload: Any) -> str:
    return put(
        name,
        gzip.compress(
            pickle.dumps(
                dict(
                    task=ID,
                    window=WINDOW,
                    manifest_sha256=sha(PRIMARY / "control/manifest.json"),
                    payload=payload,
                ),
                protocol=5,
            ),
            compresslevel=1,
            mtime=0,
        ),
        raw=True,
    )


def load_bundle(name: str, expected: str, backup: bool = True) -> Any:
    for base in (PRIMARY, BACKUP):
        checked(within(base, name), expected)
    value = pickle.loads(gzip.decompress(io((BACKUP if backup else PRIMARY) / name).read_bytes()))
    if (value["task"], value["window"], value["manifest_sha256"]) != (
        ID,
        WINDOW,
        sha(PRIMARY / "control/manifest.json"),
    ):
        raise ValueError("learning payload identity mismatch")
    return value["payload"]


def input_check() -> None:
    parent.input_check()
    checked(parent.PRIMARY / "analysis/summary.json", manifest()["confirmation_sha256"])
    if parent.get("analysis/summary.json")["independent_full_audit"]["status"] != "PASS":
        raise ValueError("confirmation audit not passed")
    continuation_check()


def continuation_check() -> None:
    """Storage revision changes neither the scientific ID nor any seed domain."""
    if not REVISION:
        return
    row = get("control/continuation.json")
    if (row["revision"], row["task"], row["window"]) != (REVISION, ID, WINDOW):
        raise ValueError("continuation identity mismatch")
    for field, path in (("primary", PRIMARY), ("backup", BACKUP), ("control", CONTROL)):
        if Path(row[field]).resolve() != path.resolve():
            raise ValueError("continuation storage mismatch")
    checked(ROOT / row["authorization"], row["authorization_sha256"])
    checked(Path(row["parent_seal"]), row["parent_seal_sha256"])
    checked(Path(row["parent_qualification"]), row["parent_qualification_sha256"])
    checked(PRIMARY / "control/qualification.json", row["parent_qualification_sha256"])
    checked(PRIMARY / "control/manifest.json", row["manifest_sha256"])
    checked(PRIMARY / "control/seeds.json", row["seeds_sha256"])


def freeze_check() -> None:
    if time.time() >= parent.cutoff("07:30"):
        raise TimeoutError("learning compute cutoff")
    name = os.environ.get("ROLE_LEARN_FREEZE", "control/freeze01.json")
    f = get(name)
    if f["task"] != ID or f["window"] != WINDOW:
        raise ValueError("wrong learning freeze")
    if (
        subprocess.check_output(["git", "rev-parse", f["commit"]], cwd=ROOT, text=True).strip()
        != f["commit"]
    ):
        raise ValueError("learning local commit missing")
    for name, digest in f["files"].items():
        checked(ROOT / name, digest)
    if subprocess.run(
        ["git", "diff", "--quiet", f["commit"], "--", *f["files"]], cwd=ROOT
    ).returncode:
        raise ValueError("learning source differs from local commit")
    for name, digest in f["inputs"].items():
        for base in (PRIMARY, BACKUP):
            checked(base / name, digest)


def data_spec(domain: str, index: int) -> Any:
    from puerto_rico.rl.expert_pool_credit import training_episode

    count = {"train": 512, "validation": 128, "Q": 8}.get(domain)
    if count is None or type(index) is not int or not 0 <= index < count:
        raise ValueError("unregistered demonstration")
    episode_index = 4 * index + index % 4 if domain == "Q" else index
    value = training_episode(episode_index, seed("demo", domain), "M")
    value["stream"] = f"{ID}/demo/{domain}"
    return value


def evaluation_spec(table: str, index: int) -> Any:
    from itertools import permutations

    from puerto_rico.rl.expert_pool_credit import choices

    if table not in parent.TABLES or type(index) is not int or not 0 <= index < 32:
        raise ValueError("unregistered final evaluation")
    pool = choices(table)
    combination = (2 * index + 1) * len(pool) // 64
    return dict(
        table=table,
        episode=index,
        seat=index % 4,
        opponents=list(permutations(pool[combination]))[index % 6],
        combination=combination,
        permutation=index % 6,
        seed=seed("evaluation", "game", table, index),
        stream=f"{ID}/evaluation",
    )


def run_seed(index: int) -> int:
    if type(index) is not int or index not in (0, 1, 2):
        raise ValueError("unregistered optimization seed")
    return seed("optimizer", index)


def receipt(run: str, stage: str, update: int) -> str:
    return f"runs/{run}/{stage}/receipts/{update:04}.json"


def chain(run: str, stage: str) -> list[Any]:
    directory = io(BACKUP / f"runs/{run}/{stage}/receipts")
    previous = None
    rows: list[Any] = []
    for path in sorted(directory.glob("*.json")):
        row = get(path.relative_to(io(BACKUP)).as_posix())
        if row["run"] != run or row["stage"] != stage or row["previous_sha256"] != previous:
            raise ValueError("learning checkpoint chain mismatch")
        expected = 0 if not rows else rows[-1]["update"] + (100 if stage == "bc" else 1)
        if int(path.stem) != row["update"] or row["update"] != expected:
            raise ValueError("learning checkpoint cursor order")
        previous = sha(path)
        rows.append(row)
    return rows
