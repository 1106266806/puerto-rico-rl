"""Immutable identities and paired transactions for the role-value experiment."""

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
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, io, publish, publish_bytes, read, sha

ID = "EXPERT_POOL_ROLE_VALUE_01"
CONTROL = ROOT / "runs/engineering_validation/expert_pool_role_value_01"
OLD = ROOT / "runs/engineering_validation/expert_pool_role_diag_01/rev02"
TABLES = tuple(f"T{i}" for i in range(1, 7))
ARMS = tuple(f"{a}_{s}" for a in ("Bias", "Context") for s in range(3))
MODES = ("argmax", "H_role", "sample", *ARMS)
EXPECTED = "daf4a65e0ee20095045dd8ac44d5e830cbe8c1f25cb0c1aa1188102b047d2460"


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-03T{clock}:00+08:00").timestamp()


def seed(*labels: Any) -> int:
    raw = json.dumps([ID, 9600000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def manifest() -> Any:
    return read(CONTROL / "manifest.json")


def write_bytes(relative: str, raw: bytes) -> str:
    if time.time() >= cutoff("08:10"):
        raise TimeoutError("role value writer cutoff")
    m = manifest()
    paths = [Path(m[k]) / relative for k in ("primary", "backup")]
    for p in paths:
        publish_bytes(p, raw)
    checked(paths[1], sha(paths[0]))
    if os.path.samestat(io(paths[0]).stat(), io(paths[1]).stat()):
        raise ValueError("aliased replicas")
    return str(sha(paths[0]))


def put(relative: str, value: Any) -> str:
    return write_bytes(relative, encoded(value))


def get(relative: str) -> Any:
    paths = [Path(manifest()[k]) / relative for k in ("primary", "backup")]
    checked(paths[1], sha(paths[0]))
    return read(paths[0])


def exists(relative: str) -> bool:
    return bool(io(Path(manifest()["primary"]) / relative).exists())


def save_blob(relative: str, value: Any) -> dict[str, Any]:
    raw = gzip.compress(pickle.dumps(value, protocol=5), mtime=0)
    return dict(path=relative, sha256=write_bytes(relative, raw), bytes=len(raw))


def load_blob(row: Any, backup: bool = True) -> Any:
    m = manifest()
    for k in ("primary", "backup"):
        checked(Path(m[k]) / row["path"], row["sha256"])
    return pickle.loads(
        gzip.decompress(io(Path(m["backup" if backup else "primary"]) / row["path"]).read_bytes())
    )


def commit_payload(relative: str, value: Any, started: float) -> Any:
    digest = put(relative, value)
    receipt = dict(payload=relative, sha256=digest, seconds_with_save=time.perf_counter() - started)
    put("receipts/" + relative, receipt)
    return receipt


def payload(relative: str) -> Any:
    row = get("receipts/" + relative)
    if row["payload"] != relative:
        raise ValueError("receipt identity mismatch")
    checked(Path(manifest()["primary"]) / relative, row["sha256"])
    return get(relative)


def check_freeze() -> Any:
    e = get("control/execution.json")
    checked(CONTROL / "manifest.json", e["manifest_sha256"])
    for n, h in e["files"].items():
        checked(ROOT / n, h)
    return e


def prepare() -> None:
    from experiment_ops.native import verify_exit

    from scripts.followup_ops import context

    if CONTROL.exists():
        raise ValueError("task already registered")
    old = read(OLD / "manifest.json")
    # A resumed desktop chat can have a new rollout file; bind the actual current turn.
    ctx = context(sys.argv[2])
    proof = verify_exit(
        [OLD], [dict(path=str(OLD / "controller.lock"), sha256=sha(OLD / "controller.lock"))]
    )
    if proof["status"] != "PASS":
        raise ValueError("parent processes alive")
    for k in ("primary", "backup"):
        seal = Path(old[k]) / "control/delivery_seal.json"
        checked(seal, sha(Path(old["primary"]) / "control/delivery_seal.json"))
        if read(seal)["status"] != "SEALED":
            raise ValueError("parent unsealed")
    source = old["sources"]["C1M_128"]
    if source["sha256"] != EXPECTED:
        raise ValueError("wrong mother policy")
    for p in source["paths"].values():
        checked(Path(p), EXPECTED)
    inventory = []
    expert_backup = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01")
    for p in sorted((Path(old["experts"]) / "inputs").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"):
            b = expert_backup / p.relative_to(Path(old["experts"]))
            h = sha(p)
            checked(b, h)
            if os.path.samestat(p.stat(), b.stat()):
                raise ValueError("expert backup alias")
            inventory.append(dict(primary=str(p), backup=str(b), sha256=h, bytes=p.stat().st_size))
    if not inventory:
        raise ValueError("empty expert inputs")
    m = dict(
        protocol=ID,
        created_at=time.time(),
        context=ctx,
        source=source,
        experts=old["experts"],
        primary=f"D:/PuertoRicoArtifacts/{ID}",
        backup=f"C:/Users/Lenovo/PuertoRicoArtifactBackup/{ID}",
        parent_manifest_sha256=sha(OLD / "manifest.json"),
        parent_seal_sha256=sha(Path(old["primary"]) / "control/delivery_seal.json"),
        authorization_sha256=sha(
            ROOT / "prompts/prompt151_EXPERT_POOL_ROLE_VALUE_IMPLEMENTATION.md"
        ),
        protocol_sha256=sha(ROOT / "docs/expert-pool-role-value-protocol.md"),
        optimizer_seeds=[seed("optimizer", s) for s in range(3)],
        window={
            k: cutoff(v)
            for k, v in dict(
                engineering_end="07:00",
                compute_end="07:30",
                report_end="08:00",
                writer_end="08:10",
                verify_end="08:20",
                hard_end="08:30",
            ).items()
        },
    )
    publish(CONTROL / "manifest.json", m)
    put("control/manifest.json", m)
    put("control/parent_exit.json", proof)
    put("control/input_inventory.json", dict(files=inventory, source=source))
    put(
        "control/inherited_history.json",
        read(Path(old["primary"]) / "control/inherited_history00.json"),
    )
    put(
        "control/initial_git.json",
        dict(
            branch=subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=ROOT, text=True
            ).strip(),
            status=subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True),
            automation_id="automation",
        ),
    )
    print("REGISTERED", ID, flush=True)


def freeze() -> None:
    if time.time() >= cutoff("07:00"):
        raise TimeoutError("engineering cutoff")
    if subprocess.check_output(["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True).strip():
        raise ValueError("execution source uncommitted")
    files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    selected = [
        n
        for n in files
        if n.endswith(".py") and n.startswith(("scripts/", "src/", "experiment_ops/"))
    ]
    put(
        "control/execution.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            manifest_sha256=sha(CONTROL / "manifest.json"),
            files={n: sha(ROOT / n) for n in selected},
        ),
    )


if __name__ == "__main__":
    {"prepare": prepare, "freeze": freeze}[sys.argv[1]]()
