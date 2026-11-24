"""Freeze and reopen the registered P3 pilot sources and exact D/F inputs."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, copy_verified, io, publish, read, sha, within

from puerto_rico.rl import generalist_spec
from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.expert_pool_credit import INPUT_CONTRACT
from puerto_rico.rl.public_history import CONTRACT

BRANCH = "codex/midterm-public-history"
WINDOW = "P3_MIDTERM_20261124_20261126"
DRIVES = (Path("D:/PuertoRicoArtifacts"), Path("F:/PuertoRicoArtifactBackup"))
REVISION = "execution-rev02"
ROOTS = DRIVES[0] / spec.MIDTERM_TASK / REVISION, DRIVES[1] / spec.MIDTERM_TASK / REVISION
EXPERT_SHA = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
PARENT_SHA = (
    "feb08aa9454bca91a968fd9a670e7cd8b28f05aebab11cd61de0ff72cb50f97a",
    "4419534f250a7c66b92dc443b1bf638b2f0dd1a941ac20e808fd03b9022c354d",
    "e2f02bd9720af8b25dcea3bfa2bce37f27a9d9f45d98f49e1e08f5940230c070",
)
EXPERT_POOL = "EXPERT_POOL_P0P1_01"
PARENT_POOL = "EXPERT_POOL_GENERALIST_FACTORIAL_01/inputs"
EXPERT_ROSTER = (*generalist_spec.E, *generalist_spec.M)
COMPUTE_END = datetime.fromisoformat("2026-11-26T19:20:00+08:00").timestamp()
CONTENT_END = datetime.fromisoformat("2026-11-26T19:45:00+08:00").timestamp()
HARD_END = datetime.fromisoformat("2026-11-26T20:00:00+08:00").timestamp()
SOURCES = (
    "src/puerto_rico",
    "experiment_ops",
    "scripts",
    "pyproject.toml",
    "docs/p3-midterm-public-history.md",
)


def identical(left: Path, right: Path, digest: str) -> None:
    checked(left, digest)
    checked(right, digest)
    if io(left).samefile(io(right)):
        raise Refused(f"P3 primary and backup alias: {left}")


def check_output(relative: str) -> None:
    primary, backup = (within(root, relative) for root in ROOTS)
    identical(primary, backup, sha(primary))


def input_inventory() -> dict[str, Any]:
    manifest_name = f"{EXPERT_POOL}/control/expert_manifest.json"
    identical(DRIVES[0] / manifest_name, DRIVES[1] / manifest_name, EXPERT_SHA)
    expert = read(DRIVES[0] / manifest_name)
    if (expert["schema"], expert["protocol"], expert["ruleset"], expert["action_schema"]) != (
        1,
        EXPERT_POOL,
        "basic-4p-v2",
        3,
    ):
        raise Refused("P3 original expert bundle contract differs")
    roster = {row["policy_id"]: row for row in expert["profiles"] if row["split"] == "train"}
    if roster.keys() != set(EXPERT_ROSTER):
        raise Refused("P3 expert training roster differs")
    registered = {
        manifest_name: EXPERT_SHA,
        **{f"{EXPERT_POOL}/{path}": digest for path, digest in expert["files"].items()},
        **{
            f"{PARENT_POOL}/{parent}.pkl.gz": digest
            for parent, digest in zip(spec.PARENTS, PARENT_SHA, strict=True)
        },
    }
    result = {}
    for path, digest in registered.items():
        primary, backup = (within(root, path) for root in DRIVES)
        identical(primary, backup, digest)
        result[path] = {"sha256": digest, "bytes": io(primary).stat().st_size}
    return {"assets": result, "opponent_roster": roster, "original_parents": list(spec.PARENTS)}


def copy_inputs(root: Path, *, cold: bool = False) -> None:
    """Use only checked bytes in the isolated, experiment-owned loading location."""
    existing = input_inventory()
    for relative, row in existing["assets"].items():
        source = checked(within(DRIVES[int(cold)], relative), row["sha256"])
        target = within(root, relative)
        if copy_verified(source, target) != row["sha256"] or io(source).samefile(io(target)):
            raise Refused(f"P3 staged input failed identity check: {relative}")


def asset_references(root: Path) -> tuple[Path, dict[str, dict[str, Any]]]:
    return root / EXPERT_POOL, {
        name: {
            "kind": "A",
            "input_contract": INPUT_CONTRACT,
            "path": str(root / PARENT_POOL / f"{name}.pkl.gz"),
            "sha256": digest,
        }
        for name, digest in zip(spec.PARENTS, PARENT_SHA, strict=True)
    }


def _git(repository: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repository, encoding="utf-8").strip()


def freeze(repository: Path) -> dict[str, Any]:
    if (
        _git(repository, "branch", "--show-current") != BRANCH
        or _git(repository, "status", "--porcelain")
        or _git(repository, "remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise Refused("P3 requires its clean, committed pilot branch and expected remote")
    commit = _git(repository, "rev-parse", "HEAD")
    _git(repository, "cat-file", "-e", f"{commit}^{{commit}}")
    paths = _git(repository, "-c", "core.quotepath=false", "ls-files", "--", *SOURCES).splitlines()
    if len(paths) < 100 or SOURCES[-1] not in paths:
        raise Refused("P3 source inventory is incomplete")
    inventory = {path: sha(within(repository, path)) for path in paths}
    inputs = input_inventory()
    import torch

    value = {
        "task": spec.MIDTERM_TASK,
        "window": WINDOW,
        "execution_revision": REVISION,
        "commit": commit,
        "repository": str(repository),
        "python": str(Path(sys.executable).resolve()),
        "python_version": sys.version,
        "torch": str(torch.__version__),
        "history_contract": CONTRACT,
        "source": inventory,
        "inputs": inputs,
        "updates": spec.MIDTERM_UPDATES,
        "barriers": spec.BARRIERS,
        "dev": spec.MIDTERM_DEV,
        "caps": spec.MIDTERM_CAPS,
        "compute_end": COMPUTE_END,
        "content_end": CONTENT_END,
        "hard_end": HARD_END,
    }
    for root in ROOTS:
        existing = root / "control/manifest.json"
        if existing.is_file() and read(existing) != value:
            raise Refused("P3 frozen manifest has a conflicting run identity")
    for index, root in enumerate(ROOTS):
        for path, digest in inventory.items():
            target = within(root / "source", path)
            source_file = checked(within(repository, path), digest)
            if copy_verified(source_file, target) != digest:
                raise Refused(f"P3 frozen source copy differs: {path}")
        copy_inputs(root / "inputs", cold=bool(index))
        publish(root / "control/manifest.json", value)
    reopened, digest = reopen()
    if reopened != value:
        raise Refused("P3 reopened manifest mismatch")
    return {"manifest_sha256": digest, "commit": commit, "sources": len(inventory)}


def reopen(fingerprint: str | None = None) -> tuple[dict[str, Any], str]:
    primary, backup = (root / "control/manifest.json" for root in ROOTS)
    digest = fingerprint or sha(primary)
    identical(primary, backup, digest)
    value = read(primary)
    if (
        value["task"],
        value["window"],
        value["execution_revision"],
        value["history_contract"],
        value["updates"],
        value["barriers"],
        value["dev"],
        value["caps"],
        value["compute_end"],
        value["content_end"],
        value["hard_end"],
    ) != (
        spec.MIDTERM_TASK,
        WINDOW,
        REVISION,
        CONTRACT,
        spec.MIDTERM_UPDATES,
        spec.BARRIERS,
        spec.MIDTERM_DEV,
        spec.MIDTERM_CAPS,
        COMPUTE_END,
        CONTENT_END,
        HARD_END,
    ):
        raise Refused("P3 frozen plan differs from its registered pilot")
    return value, digest


def confirm(value: dict[str, Any]) -> None:
    import torch

    if (
        os.path.normcase(str(Path(sys.executable).resolve())) != os.path.normcase(value["python"])
        or sys.version != value["python_version"]
        or str(torch.__version__) != value["torch"]
    ):
        raise Refused("P3 frozen Python/PyTorch environment mismatch")
    for path, digest in value["source"].items():
        identical(within(ROOTS[0] / "source", path), within(ROOTS[1] / "source", path), digest)
    for path, row in value["inputs"]["assets"].items():
        identical(
            within(ROOTS[0] / "inputs", path), within(ROOTS[1] / "inputs", path), row["sha256"]
        )
