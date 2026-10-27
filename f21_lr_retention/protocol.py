"""Explicit immutable scientific inputs, execution identity and seed domains."""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, encoded, read

PROTOCOL = "F21_LR_RETENTION_01"
PARENT = "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349"
CONFIG = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
WINDOW = dict(
    zip(
        ("network_end", "compute_end", "content_end", "writer_end", "observer_end", "hard_end"),
        (1793230200, 1793231100, 1793232000, 1793232600, 1793233200, 1793233800),
        strict=True,
    )
)
SCIENCE: dict[str, Any] = {
    "arms": {"A": 0.0003, "B": 0.0001},
    "replicates": 3,
    "updates": 512,
    "samples_per_update": 2048,
    "training_table": "strategic",
    "reward": "terminal_rank",
    "dev_seeds": 8,
    "holdout_seeds": 128,
    "seats": 4,
    "tables": ["strategic", "experts"],
    "experts": ["SLD_v3", "QB_v3", "HHE_v3"],
    "bootstrap": 10000,
    "statistics_seed": 2026102901,
    "primary_rank_gain": 0.10,
    "retention_rank_margin": 0.10,
    "retention_first_margin": 0.05,
    "promotion_status": "NOT_AUTHORIZED",
}


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def load(path: Path, fingerprint: str, *, verify_sources: bool = True) -> dict[str, Any]:
    checked(path, fingerprint)
    m = read(path)
    if m.get("schema") != 1 or m.get("protocol") != PROTOCOL:
        raise Refused("explicit independent F21 protocol required")
    if m["science"] != SCIENCE or m["window"] != WINDOW:
        raise Refused("scientific protocol/deadline changed")
    roots = [Path(m[n]).resolve() for n in ("primary", "backup", "evidence")]
    if any(not Path(m[n]).is_absolute() for n in ("primary", "backup", "evidence")):
        raise Refused("absolute asset/evidence roots required")
    if any(a == b or a.is_relative_to(b) for a in roots for b in roots if a != b):
        raise Refused("asset roots must be distinct and non-nested")
    if len(set(roots)) != 3 or m["domain"] not in ("qualification", "main"):
        raise Refused("independent domain/roots required")
    if m["inputs"] != {"f21.pt": PARENT, "ppo_config.json": CONFIG}:
        raise Refused("input model/config identity changed")
    expected = digest(
        {
            "science": SCIENCE,
            "source_hashes": m["source_hashes"],
            "inputs": m["inputs"],
            "domain": m["domain"],
        }
    )
    if m["binding"] != expected:
        raise Refused("execution binding changed")
    if verify_sources:
        repo = Path(m["repository"])
        for name, value in m["source_hashes"].items():
            checked(repo / name, value)
        for root in roots[:2]:
            for name, value in m["inputs"].items():
                checked(root / "inputs" / name, value)
    return m


def training_seed(domain: str, replicate: int) -> int:
    if domain not in ("qualification", "main") or replicate not in range(3):
        raise Refused("invalid training seed key")
    return 280110000 + 101 * replicate + (10000 if domain == "qualification" else 0)


def game_seed(split: str, index: int) -> int:
    limits = {"DEV": 8, "HOLDOUT": 128, "qualification": 8}
    if split not in limits or not 0 <= index < limits[split]:
        raise Refused("invalid evaluation seed key")
    return {
        "DEV": 6_000_000_000_000,
        "HOLDOUT": 7_000_000_000_000,
        "qualification": 8_000_000_000_000,
    }[split] + index


def models() -> list[str]:
    return ["F21", *(f"s{r}{a}" for r in range(3) for a in ("A", "B"))]


def task_keys(split: str) -> list[tuple[str, str, int]]:
    count = SCIENCE["dev_seeds" if split == "DEV" else "holdout_seeds"]
    return [
        (model, table, i) for model in models() for table in SCIENCE["tables"] for i in range(count)
    ]


def command(path: Path, fingerprint: str, action: str, *extra: str) -> list[str]:
    return [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "-m",
        "f21_lr_retention",
        action,
        "--manifest",
        str(path),
        "--sha256",
        fingerprint,
        *extra,
    ]


def environment(repository: Path) -> None:
    for key in ("OPS_REGISTER_ROOT", "OPS_EXECUTION_MANIFEST", "OPS_SEED_DOMAIN"):
        os.environ.pop(key, None)
    os.environ.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONPATH=str(repository) + os.pathsep + str(repository / "src"),
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        GIT_OPTIONAL_LOCKS="0",
    )


def storage_budget(m: dict[str, Any], measured_state_bytes: int) -> dict[str, Any]:
    if measured_state_bytes <= 0:
        raise Refused("actual checkpoint size required")
    # All formal states are retained; qualification, logs and action transcripts add headroom.
    required = math.ceil(measured_state_bytes * 3072 * 1.25) + 3 * 1024**3
    free = {n: shutil.disk_usage(m[n]).free for n in ("primary", "backup")}
    return {
        "status": "PASS" if min(free.values()) >= required + 10 * 1024**3 else "FAIL",
        "required_bytes_each": required,
        "reserve_bytes_each": 10 * 1024**3,
        "free_bytes": free,
        "physical_device_independence": "NOT_ESTABLISHED",
    }
