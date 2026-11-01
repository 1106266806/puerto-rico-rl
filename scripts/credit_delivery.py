"""Forensic preservation and complete long-path dual-copy inventory for final delivery."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import (
    checked,
    copy_verified,
    encoded,
    io,
    publish,
    publish_bytes,
    read,
    sha,
)
from experiment_ops.native import register, verify_exit

from scripts.credit_ops import CONTROL, check_freeze, manifest, put
from scripts.p2_native import WindowBudget

ORPHAN = (
    "runs/qualification/transaction01/C0S/checkpoints/0000_32100d3a09724e2d842e9ebbb90aac8d.pt.gz"
)
LATE = {
    "control/final_inventory01.json.gz",
    "control/final_inventory_receipt01.json",
    "control/external_exit_final01.json",
    "control/delivery_seal01.json",
    "control/automation_deleted01.json",
    "control/late_admin_receipt01.json",
}
LATE_PREFIX = "delivery/control/finalization/delivery/"


def files(root: Path) -> dict[str, Path]:
    base = io(root)
    return {p.relative_to(base).as_posix(): p for p in base.rglob("*") if p.is_file()}


def check_difference(a: set[str], b: set[str]) -> None:
    if a - b != {ORPHAN} or b - a:
        raise ValueError(
            f"unexpected artifact set difference: D-only={sorted(a - b)}, C-only={sorted(b - a)}"
        )


def resources() -> None:
    if psutil.virtual_memory().available < 6 * 2**30:
        raise MemoryError("delivery system memory reserve")
    if psutil.Process().memory_info().rss > 6 * 2**30:
        raise MemoryError("delivery memory envelope")
    for drive, reserve in [("C:/", 15), ("D:/", 30)]:
        if psutil.disk_usage(drive).free < reserve * 2**30:
            raise OSError("delivery disk reserve")


def preserve_orphan() -> dict[str, Any]:
    m = manifest()
    a, b = [Path(m[k]) for k in ("primary", "backup")]
    check_difference(set(files(a)), set(files(b)))
    marker = read(a / "qualification/transaction_faults01.json")
    checked(
        b / "qualification/transaction_faults01.json",
        sha(a / "qualification/transaction_faults01.json"),
    )
    committed = read(a / "runs/qualification/transaction01/C0S/receipts/0000.json")
    if marker["orphan_primary_retained"] is not True or committed["checkpoint"] == ORPHAN:
        raise ValueError("unmatched file is not the declared uncommitted fault fixture")
    destination = "forensics/intentional_uncommitted01/" + Path(ORPHAN).name
    digest = sha(a / ORPHAN)
    for root in (a, b):
        copy_verified(a / ORPHAN, root / destination)
    if io(b / ORPHAN).exists():
        raise ValueError("original missing-side fault fixture was changed")
    value = dict(
        status="FORENSIC_BYTES_PRESERVED_NOT_A_VALID_CHECKPOINT",
        original_relative=ORPHAN,
        original_primary_exists=True,
        original_backup_exists=False,
        sha256=digest,
        forensic_relative=destination,
        marker_sha256=sha(a / "qualification/transaction_faults01.json"),
        original_layout_unchanged=True,
        at=time.time(),
    )
    put("control/intentional_orphan_evidence01.json", value)
    return value


def backup() -> dict[str, Any]:
    check_freeze()
    m = manifest()
    budget = WindowBudget(m["window"]["writer_end"] - 120)
    orphan = preserve_orphan()
    count = 0
    root = io(CONTROL)
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative.startswith("finalization/delivery/"):
            continue
        budget.check()
        if count % 100 == 0:
            resources()
        for key in ("primary", "backup"):
            copy_verified(path, Path(m[key]) / "delivery/control" / relative)
        count += 1
    for name in [
        "scripts/credit_analysis_export.py",
        "scripts/credit_final_audit.py",
        "scripts/credit_delivery.py",
        "tests/training/test_credit_analysis_export.py",
        "tests/training/test_credit_final_audit.py",
        "tests/training/test_credit_delivery.py",
        "prompts/prompt147_EXPERT_POOL_CREDIT_FINAL_DELIVERY.md",
    ]:
        for key in ("primary", "backup"):
            copy_verified(ROOT / name, Path(m[key]) / "delivery/current_sources" / name)
    value = dict(status="PASS", control_files=count, forensic_orphan=orphan, at=time.time())
    put("control/final_control_backup01.json", value)
    return value


def source_archive() -> dict[str, Any]:
    m = manifest()
    if time.time() >= m["window"]["writer_end"]:
        raise TimeoutError("source archive cutoff")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    changed = subprocess.check_output(
        ["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True
    ).strip()
    if changed:
        raise ValueError("working source differs from source archive commit")
    data = gzip.compress(
        subprocess.check_output(["git", "archive", "--format=tar", commit], cwd=ROOT), mtime=0
    )
    relative = f"delivery/source_commit_{commit}.tar.gz"
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / relative, data)
    a, b = [Path(m[k]) / relative for k in ("primary", "backup")]
    checked(b, sha(a))
    value = dict(
        status="PASS",
        commit=commit,
        relative=relative,
        sha256=sha(a),
        untracked_user_files_excluded=True,
    )
    put("control/source_archive_final01.json", value)
    return value


def inventory() -> dict[str, Any]:
    m = manifest()
    roots = [Path(m[k]) for k in ("primary", "backup")]
    a, b = [files(root) for root in roots]
    check_difference(set(a), set(b))
    orphan = read(roots[0] / "control/intentional_orphan_evidence01.json")
    checked(a[ORPHAN], orphan["sha256"])
    budget = WindowBudget(m["window"]["writer_end"] - 120)
    entries: list[dict[str, Any]] = []
    for name in sorted(set(a) & set(b)):
        if name in LATE or name.startswith(LATE_PREFIX):
            continue
        budget.check()
        if len(entries) % 100 == 0:
            resources()
        left, right = a[name].stat(), b[name].stat()
        digest = sha(a[name])
        checked(b[name], digest)
        if left.st_size != right.st_size or os.path.samestat(left, right):
            raise ValueError("size mismatch or aliased artifact")
        if (
            a[name].stat().st_mtime_ns != left.st_mtime_ns
            or b[name].stat().st_mtime_ns != right.st_mtime_ns
        ):
            raise ValueError("artifact changed during inventory")
        entries.append(
            dict(
                relative=name,
                size=left.st_size,
                sha256=digest,
                primary_identity=[str(left.st_dev), str(left.st_ino)],
                backup_identity=[str(right.st_dev), str(right.st_ino)],
            )
        )
    value = dict(
        status="PASS_WITH_REGISTERED_UNCOMMITTED_FAULT_FIXTURE",
        normal_pairs=len(entries),
        bytes_per_replica=sum(row["size"] for row in entries),
        entries=entries,
        exact_set_exception=orphan,
        unknown_missing_or_conflicting_files=[],
        late_administrative_receipts=sorted(LATE),
        late_writer_evidence_prefix=LATE_PREFIX,
        late_receipts_verified_individually_by_canonical_dual_publish=True,
        at=time.time(),
    )
    data = gzip.compress(encoded(value), mtime=0)
    for root in roots:
        publish_bytes(root / "control/final_inventory01.json.gz", data)
    result = {key: v for key, v in value.items() if key != "entries"}
    result["inventory_sha256"] = sha(roots[0] / "control/final_inventory01.json.gz")
    put("control/final_inventory_receipt01.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["backup", "source", "inventory"])
    mode = parser.parse_args().mode
    proof = verify_exit([CONTROL], [])
    if proof["status"] != "PASS":
        raise ValueError("a prior owned process is still alive")
    scope = CONTROL / "finalization/delivery" / mode
    if scope.exists():
        raise ValueError("delivery attempt namespace already used")
    own = register(scope)
    publish(scope / "identity.json", own)
    result = {"backup": backup, "source": source_archive, "inventory": inventory}[mode]()
    publish(
        scope / "write_complete.json",
        dict(
            status="WRITES_COMPLETE_PROCESS_EXIT_PENDING",
            identity=own,
            result=result,
            at=time.time(),
        ),
    )
    print({key: value for key, value in result.items() if key not in ("entries", "files")})


if __name__ == "__main__":
    main()
