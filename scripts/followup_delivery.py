"""Independent final control backup, canonical source archive and full long-path inventory."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import os
import sys
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, encoded, io, publish, publish_bytes, sha
from experiment_ops.native import register, verify_exit

from scripts import credit_delivery as original
from scripts.followup_op04 import check_operation
from scripts.followup_ops import CONTROL, manifest, put
from scripts.p2_native import WindowBudget

LATE = {
    "control/final_inventory01.json.gz",
    "control/final_inventory_receipt01.json",
    "control/external_exit_final01.json",
    "control/delivery_seal01.json",
    "control/automation_deleted01.json",
    "control/late_admin_receipt01.json",
}
LATE_PREFIX = "delivery/control/finalization/delivery/"


def expected_equal(a: set[str], b: set[str]) -> None:
    if a != b:
        raise ValueError(
            f"unknown asset set mismatch D-only={sorted(a - b)} C-only={sorted(b - a)}"
        )


def backup() -> dict[str, Any]:
    check_operation()
    m = manifest()
    budget = WindowBudget(m["window"]["writer_end"] - 120)
    count = 0
    root = io(CONTROL)
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith("finalization/delivery/"):
            continue
        budget.check()
        if count % 100 == 0:
            original.resources()
        for k in ("primary", "backup"):
            copy_verified(p, Path(m[k]) / "delivery/control" / rel)
        count += 1
    value = dict(status="PASS", control_files=count, at=time.time())
    put("control/final_control_backup01.json", value)
    return value


def inventory() -> dict[str, Any]:
    m = manifest()
    roots = [Path(m[k]) for k in ("primary", "backup")]
    a, b = [original.files(r) for r in roots]
    expected_equal(set(a), set(b))
    entries: list[dict[str, Any]] = []
    budget = WindowBudget(m["window"]["writer_end"] - 120)
    for name in sorted(a):
        if name in LATE or name.startswith(LATE_PREFIX):
            continue
        budget.check()
        if len(entries) % 100 == 0:
            original.resources()
        left, right = a[name].stat(), b[name].stat()
        digest = sha(a[name])
        checked(b[name], digest)
        if left.st_size != right.st_size or os.path.samestat(left, right):
            raise ValueError("size mismatch/alias")
        if (
            a[name].stat().st_mtime_ns != left.st_mtime_ns
            or b[name].stat().st_mtime_ns != right.st_mtime_ns
        ):
            raise ValueError("file changed during inventory")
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
        status="PASS",
        normal_pairs=len(entries),
        bytes_per_replica=sum(r["size"] for r in entries),
        entries=entries,
        unknown_differences=[],
        late_receipts=sorted(LATE),
        late_writer_evidence_prefix=LATE_PREFIX,
        at=time.time(),
    )
    data = gzip.compress(encoded(value), mtime=0)
    for root in roots:
        publish_bytes(root / "control/final_inventory01.json.gz", data)
    result = {k: v for k, v in value.items() if k != "entries"}
    result["inventory_sha256"] = sha(roots[0] / "control/final_inventory01.json.gz")
    put("control/final_inventory_receipt01.json", result)
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["backup", "source", "inventory"])
    mode = p.parse_args().mode
    proof = verify_exit([CONTROL], [])
    if proof["status"] != "PASS":
        raise ValueError("prior owned process still alive")
    scope = CONTROL / "finalization/delivery" / mode
    if scope.exists():
        raise ValueError("attempt already used; preserve it")
    own = register(scope)
    publish(scope / "identity.json", own)
    if mode == "source":
        f = types.FunctionType(
            original.source_archive.__code__,
            {**vars(original), "manifest": manifest, "put": put, "ROOT": ROOT},
            "followup_source_archive",
            original.source_archive.__defaults__,
        )
        result = f()
    else:
        result = {"backup": backup, "inventory": inventory}[mode]()
    publish(
        scope / "write_complete.json",
        dict(
            status="WRITES_COMPLETE_PROCESS_EXIT_PENDING",
            identity=own,
            result=result,
            at=time.time(),
        ),
    )
    print(result)


if __name__ == "__main__":
    main()
