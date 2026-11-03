"""Create an isolated execution continuation while keeping scientific seeds fixed."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, io, read, sha
from experiment_ops.native import register, verify_exit

from scripts import role_learn_ops as ops
from scripts.role_learn_night_plan import inherited_history
from scripts.role_window_control import actual_context

AUTHORIZATION = "prompts/prompt159_ROLE_ECONOMY_LEARNING_CONTINUATION.md"
CHANGED = {
    "scripts/role_learn_ops.py",
    "scripts/role_learn_control.py",
    "scripts/role_learn_work.py",
    "scripts/role_learn_night.py",
    "scripts/role_learn_night_plan.py",
    "tests/training/test_role_learn_night.py",
}


def prepare() -> None:
    context = actual_context()
    if ops.REVISION != "02" or time.time() >= ops.parent.cutoff("07:00"):
        raise ValueError("explicit revision02 and original repair window required")
    old = Path("D:/PuertoRicoArtifacts") / ops.ID
    backup = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / ops.ID
    seal = read(old / "control/window_delivery_seal.json")
    if seal["scientific_status"] != "NOT_RUN_BUDGET":
        raise ValueError("unexpected parent terminal")
    checked(
        backup / "control/window_delivery_seal.json", sha(old / "control/window_delivery_seal.json")
    )
    entries = json.loads(
        gzip.decompress(io(old / "control/window_final_inventory.json.gz").read_bytes())
    )["files"]
    for row in entries:
        for base in (old, backup):
            checked(base / row["path"], row["sha256"])
    for name, digest in seal["late_metadata_sha256"].items():
        for base in (old, backup):
            checked(base / name, digest)
    if list((old / "runs").rglob("receipts/*.json")) or any(
        (old / f"data/{d}/index.json").exists() for d in ("train", "validation")
    ):
        raise ValueError("unexpected committed production state")
    freeze = read(old / "control/freeze01.json")
    for name, digest in freeze["files"].items():
        if name not in CHANGED:
            checked(ROOT / name, digest)
    roots = [ops.parent.CONTROL, ROOT / "runs/engineering_validation/role_window_contracts"]
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in roots for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(roots, locks)
    if proof["status"] != "PASS":
        raise ValueError("parent process population still active")
    if any(p.exists() for p in (ops.PRIMARY, ops.BACKUP, ops.CONTROL)):
        raise ValueError("continuation identity already used; preserve original attempt")
    for p in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        p.mkdir(parents=True)
    register(ops.CONTROL / "preparation")
    manifest = read(old / "control/manifest.json")
    manifest.update(primary=str(ops.PRIMARY), backup=str(ops.BACKUP), control=str(ops.CONTROL))
    ops.put("control/manifest.json", manifest)
    ops.put("control/seeds.json", io(old / "control/seeds.json").read_bytes(), raw=True)
    parent_history = inherited_history(
        dict(
            parent=read(old / "control/inherited_history.json"),
            preproduction=read(old / "control/preproduction_history.json"),
            closeout=dict(attempts_by_issue={"closeout_outer_resource_shape": 1}),
        )
    )
    ops.put("control/inherited_history.json", parent_history)
    ops.put(
        "control/preproduction_history.json",
        dict(
            status="PASS",
            attempts_by_issue={},
            repair_seconds=0,
            duration_scope=(
                "new continuation preparation only; "
                "all parent counts and unknown duration retained separately"
            ),
            reset=False,
        ),
    )
    qualification = read(old / "control/qualification.json")
    if qualification["status"] != "PASS":
        raise ValueError("real parent qualification not passed")
    ops.put("control/qualification.json", qualification)
    ops.put(
        "control/continuation.json",
        dict(
            revision=ops.REVISION,
            task=ops.ID,
            window=ops.WINDOW,
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            control=str(ops.CONTROL),
            actual_context=context,
            authorization=AUTHORIZATION,
            authorization_sha256=sha(ROOT / AUTHORIZATION),
            parent_seal=str(old / "control/window_delivery_seal.json"),
            parent_seal_sha256=sha(old / "control/window_delivery_seal.json"),
            parent_qualification=str(old / "control/qualification.json"),
            parent_qualification_sha256=sha(old / "control/qualification.json"),
            parent_frozen_commit=freeze["commit"],
            manifest_sha256=sha(ops.PRIMARY / "control/manifest.json"),
            seeds_sha256=sha(ops.PRIMARY / "control/seeds.json"),
            changed_old_dependencies=sorted(CHANGED),
            unchanged_science_files={n: s for n, s in freeze["files"].items() if n not in CHANGED},
            qualification_inherited=True,
            inheritance_reason=(
                "Only isolated storage selection, authorization binding and time dispatch/advisory "
                "changed; demo/BC/PPO/evaluation numerical functions unchanged. "
                "Full parent real recovery qualification retained."
            ),
            parent_external_exit=proof,
            production_updates_inherited=0,
            time_forecast_policy="ADVISORY_ONLY",
            original_deadlines_unchanged=True,
            host_notifications="UNVERIFIED",
            at=time.time(),
        ),
    )
    ops.input_check()
    print(
        "CONTINUATION PREPARED",
        ops.PRIMARY,
        "original scientific seeds and qualification retained",
        flush=True,
    )


if __name__ == "__main__":
    prepare()
