"""Identity, dual storage, inherited evidence and conservative step ledger."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import hashlib  # noqa: E402
import json  # noqa: E402

import psutil  # noqa: E402
from experiment_ops.core import checked, read, sha  # noqa: E402
from experiment_ops.native import controller_lock, register  # noqa: E402

from scripts import e6_student_rev02_ops as old  # noqa: E402
from scripts import generalist_ops as store  # noqa: E402
from scripts.critic_binding import bind  # noqa: E402

TASK = "E6_GUIDANCE_ENTRY_DIAG_01"
WINDOW = "E6_ENTRY_20261109_20261110_0830"
PRIMARY = old.PRIMARY.parent / TASK
BACKUP = old.BACKUP.parent / TASK
CONTROL = ROOT / "runs/engineering_validation/e6_guidance_entry_diag_01"
EXPERTS, EXPERT_BACKUP, PYTHON = old.EXPERTS, old.EXPERT_BACKUP, old.PYTHON
AUTH = "prompts/prompt177_E6_GUIDANCE_ENTRY_DIAG_EXECUTION.md"
SPEC = "docs/e6-guidance-entry-scientific-review.md"
DATA_SHA = "45ab66320074b629cf6b635361bd95191fc49b16b8eaac909101bff6586e9637"
PARENT_SHA = (
    "feb08aa9454bca91a968fd9a670e7cd8b28f05aebab11cd61de0ff72cb50f97a",
    "4419534f250a7c66b92dc443b1bf638b2f0dd1a941ac20e808fd03b9022c354d",
    "e2f02bd9720af8b25dcea3bfa2bce37f27a9d9f45d98f49e1e08f5940230c070",
)
git = old.git


def cutoff(clock):
    return datetime.fromisoformat(f"2026-11-10T{clock}:00+08:00").timestamp()


def guard():
    if time.time() >= cutoff("08:10"):
        raise TimeoutError("E6 entry writer cutoff")
    for drive, minimum in (("C:/", 15), ("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free < minimum * 2**30:
            raise OSError(f"E6 entry disk reserve: {drive}")


_store = bind(store, CONTROL=CONTROL, PRIMARY=PRIMARY, BACKUP=BACKUP, guard=guard)
_store.authority_path.__defaults__ = (PRIMARY,)
put, get, save, load = _store.put, _store.get, _store.save, _store.load
authority_sha = _store.authority_sha


def seed(*labels):
    raw = json.dumps([TASK, 10700000, *labels], separators=(",", ":"), ensure_ascii=False)
    return int.from_bytes(hashlib.sha256(raw.encode("utf8")).digest()[:4], "big") & 0x7FFFFFFF


def old_read(name):
    p, f = old.PRIMARY / name, old.BACKUP / name
    checked(f, sha(p))
    if os.path.samestat(p.stat(), f.stat()):
        raise ValueError(f"Old replicas alias: {name}")
    return read(f)


def inherited_evidence():
    seal = old_read("control/seal.json")
    if seal["status"] != "SEALED_G0_PRIVATE_LEARNABILITY_NOT_QUALIFIED" or seal["dispatch_allowed"]:
        raise ValueError("Expected sealed REV02 failure")
    rows = {}
    for name in (
        "parity_complete_attempt06",
        "student_complete",
        "probes",
        "coverage",
        "boundary_acceptance",
        "overfit",
        "overfit_diagnosis",
        "resume_plan",
    ):
        path = f"qualification/{name}.json"
        value = old_read(path)
        if (
            name
            in {
                "parity_complete_attempt06",
                "student_complete",
                "probes",
                "coverage",
                "boundary_acceptance",
            }
            and value["status"] != "PASS"
        ):
            raise ValueError(f"Required inherited evidence failed: {name}")
        if name == "overfit" and value["status"] != "FAIL":
            raise ValueError("Expected old overfit failure")
        rows[path] = sha(old.BACKUP / path)
    name = f"control/freeze_versions/{seal['authority']['freeze']}.json"
    checked(old.BACKUP / name, seal["authority"]["freeze"])
    for row in old_read(name)["files"]:
        checked(ROOT / row["path"], row["sha256"])
    history = old_read("control/inherited_history.json")
    return dict(
        seal_sha256=sha(old.BACKUP / "control/seal.json"),
        sources=rows,
        sealed_freeze=seal["authority"]["freeze"],
        inherited_history=history,
    )


def verify_inputs():
    inventory = old_read("control/input_inventory.json")
    parents = {row["name"]: row["sha256"] for row in inventory["parents"]}
    if parents != {f"P{i}": digest for i, digest in enumerate(PARENT_SHA)}:
        raise ValueError("Parent registry differs from scientific specification")
    for row in inventory["parents"]:
        name = f"inputs/{row['name']}.pkl.gz"
        for root in (old.PRIMARY, old.BACKUP):
            checked(root / name, row["sha256"])
        if os.path.samestat((old.PRIMARY / name).stat(), (old.BACKUP / name).stat()):
            raise ValueError(f"Parent replicas alias: {name}")
    for row in inventory["experts"]:
        p, f = EXPERTS / row["path"], EXPERT_BACKUP / row["path"]
        for path in (p, f):
            checked(path, row["sha256"])
        if os.path.samestat(p.stat(), f.stat()):
            raise ValueError(f"Expert replicas alias: {row['path']}")
    return inventory


def prepare():
    from scripts.role_window_control import actual_context

    context = actual_context()
    guard()
    if (
        time.time() >= cutoff("07:00")
        or git("branch", "--show-current") != "codex/next-generation-ai"
    ):
        raise ValueError("Preparation cutoff or development branch mismatch")
    if git("diff", "--name-only", "HEAD", "--", "src", "scripts", "experiment_ops", AUTH, SPEC):
        raise ValueError("Execution sources or protocol differ from HEAD")
    names = [
        n
        for n in git("ls-files", "src", "scripts", "experiment_ops").splitlines()
        if n.endswith(".py")
    ]
    required = set(p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts").glob("e6_entry_*.py"))
    if not required <= set(names):
        raise ValueError("Uncommitted entry execution files")
    evidence = inherited_evidence()
    inputs = verify_inputs()
    if any(p.exists() for p in (PRIMARY, BACKUP, CONTROL)):
        raise ValueError("Entry identity already exists")
    for p in (PRIMARY, BACKUP, CONTROL):
        p.mkdir(parents=True, exist_ok=False)
    register(CONTROL / "prepare")
    with controller_lock(CONTROL):
        commit = git("rev-parse", "HEAD")
        put(
            "control/freeze.json",
            dict(commit=commit, files={name: sha(ROOT / name) for name in [*names, AUTH, SPEC]}),
        )
        put("control/input_inventory.json", inputs)
        put("control/inherited_evidence.json", evidence)
        put(
            "control/manifest.json",
            dict(
                task=TASK,
                window=WINDOW,
                thread=os.environ["CODEX_THREAD_ID"],
                context=context,
                primary=str(PRIMARY),
                backup=str(BACKUP),
                control=str(CONTROL),
                commit=commit,
                authorization_sha256=sha(ROOT / AUTH),
                protocol_sha256=sha(ROOT / SPEC),
                freeze_sha256=authority_sha("freeze"),
                d0=300,
                actual_limit=324,
                engineering_limit=24,
                guidance={"root_games": 384, "roots": 96, "continuations": 768},
                cuts={t: cutoff(t) for t in ("07:00", "07:30", "08:00", "08:10", "08:20", "08:30")},
            ),
        )
        put("control/status.json", {"stage": "PREPARED", "dispatch_allowed": True})


def admit(stage, check_sources=True):
    guard()
    if time.time() >= cutoff("07:30") or (PRIMARY / "control/seal.json").exists():
        raise ValueError("Entry dispatch closed")
    row = get("control/manifest.json")
    if (
        row["task"],
        row["window"],
        row["thread"],
        row["primary"],
        row["backup"],
        row["control"],
    ) != (TASK, WINDOW, os.environ["CODEX_THREAD_ID"], str(PRIMARY), str(BACKUP), str(CONTROL)):
        raise ValueError("Entry authority identity mismatch")
    if (row["actual_limit"], row["engineering_limit"], row["d0"]) != (324, 24, 300):
        raise ValueError("Entry budget mismatch")
    if (
        row["freeze_sha256"] != authority_sha("freeze")
        or row["authorization_sha256"] != sha(ROOT / AUTH)
        or row["protocol_sha256"] != sha(ROOT / SPEC)
    ):
        raise ValueError("Entry frozen authority changed")
    if check_sources:
        freeze = get("control/freeze.json")
        if (
            freeze["commit"] != row["commit"]
            or git("branch", "--show-current") != "codex/next-generation-ai"
        ):
            raise ValueError("Entry frozen source identity changed")
        for path, digest in freeze["files"].items():
            checked(ROOT / path, digest)
    if stage in {"collect", "paired"}:
        qualification = get("qualification/teacher_interface_admission.json")
        if (
            qualification["status"] != "PASS"
            or qualification["private_fit_target_required"] is not False
            or qualification["manifest_sha256"] != authority_sha("manifest")
            or qualification["freeze_sha256"] != authority_sha("freeze")
            or len(qualification["fixtures"]) != 4
        ):
            raise ValueError("Independent teacher interface has not qualified")


def refreeze_repair(kind):
    """Keep the same budget and preserve the previous frozen authority."""
    from scripts.role_window_control import actual_context

    if time.time() >= cutoff("07:00"):
        raise TimeoutError("New repair cutoff")
    actual_context()
    with controller_lock(CONTROL):
        admit("repair", check_sources=False)
        status = get("control/status.json")
        if status["stage"] != "DEPENDENCY_STOP":
            raise ValueError("Expected an exited dependency stop")
        work = reservations()
        if kind == "preflight":
            if (
                "immutable content conflict" not in status["reason"]
                or "dispatch.json" not in status["reason"]
                or work
                or any((PRIMARY / p).exists() for p in ("d0", "guidance"))
            ):
                raise ValueError("Expected the witnessed zero-update ticket failure")
            repair = "01_immutable_entry_receipts"
            allowed = {
                "scripts/e6_entry_control.py",
                "scripts/e6_entry_d0.py",
                "scripts/e6_entry_ops.py",
                "tests/training/test_e6_entry.py",
            }
        elif kind == "g1-restore":
            if (
                "g1_qualification" not in status["reason"]
                or len(work) != 308
                or get("d0/result.json")["status"] != "REPRODUCED"
                or (PRIMARY / "qualification/g1").exists()
                or (PRIMARY / "guidance/collection").exists()
            ):
                raise ValueError("Expected the isolated G1 restore comparator failure")
            repair = "02_g1_compare_complete_decoded_state"
            allowed = {
                "scripts/e6_entry_g1.py",
                "scripts/e6_entry_ops.py",
                "tests/training/test_e6_entry.py",
            }
        else:
            raise ValueError("Unregistered engineering repair")
        freeze = get("control/freeze.json")
        manifest = get("control/manifest.json")
        old_sha = authority_sha("freeze")
        commit = git("rev-parse", "HEAD")
        changed = set(git("diff", "--name-only", freeze["commit"], commit).splitlines())
        if not changed or not changed <= allowed or git("diff", "--name-only", "HEAD"):
            raise ValueError("Unexpected source changes in entry repair")
        for path, digest in freeze["files"].items():
            if path not in changed:
                checked(ROOT / path, digest)
        put(
            f"control/repairs/{repair}.json",
            dict(
                root_cause=repair,
                attempt=1,
                previous=old_sha,
                previous_manifest=authority_sha("manifest"),
                failure_status_sha256=authority_sha("status"),
                replacement_commit=commit,
                reserved_updates=len(work),
                games=0,
                paths=sorted(changed),
            ),
        )
        put(
            "control/freeze.json",
            dict(commit=commit, files={path: sha(ROOT / path) for path in freeze["files"]}),
        )
        manifest.update(commit=commit, freeze_sha256=authority_sha("freeze"))
        put("control/manifest.json", manifest)
        put(
            "control/status.json",
            {"stage": "PREPARED_AFTER_ENGINEERING_REPAIR", "dispatch_allowed": True},
        )


def reservations():
    """Reserve before stepping. An interrupted call is conservatively charged."""
    primary = sorted((PRIMARY / "budget").glob("*.json"))
    backup = sorted((BACKUP / "budget").glob("*.json"))
    if [p.name for p in primary] != [p.name for p in backup]:
        raise ValueError("Optimizer reservation replicas diverged")
    entries = [get(f"budget/{p.name}") for p in primary]
    if [v["number"] for v in entries] != list(range(1, len(entries) + 1)):
        raise ValueError("Optimizer reservation sequence gap")
    return entries


def reserve_step(stage, logical):
    if time.time() >= cutoff("07:30"):
        raise TimeoutError("Optimizer cutoff")
    entries = reservations()
    engineering = sum(row["stage"] == "qualification" for row in entries)
    if (
        stage not in {"qualification", "d0"}
        or len(entries) >= 324
        or (stage == "qualification" and engineering >= 24)
        or (stage == "d0" and not 1 <= logical <= 300)
    ):
        raise ValueError("Optimizer step budget exhausted or invalid")
    if stage == "d0" and len(entries) + 301 - logical > 324:
        raise ValueError("D0_PARTIAL_BUDGET")
    number = len(entries) + 1
    put(
        f"budget/{number:03}.json",
        dict(number=number, stage=stage, logical=logical, at=time.time()),
    )


if __name__ == "__main__":
    command = sys.argv[1:]
    if command == ["prepare"]:
        prepare()
    elif command == ["refreeze-preflight"]:
        refreeze_repair("preflight")
    elif command == ["refreeze-g1-restore"]:
        refreeze_repair("g1-restore")
    else:
        raise SystemExit("Expected prepare or refreeze-preflight")
