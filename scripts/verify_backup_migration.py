"""Read both backup trees and publish a complete SHA inventory before retirement."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiment_ops.core import io, publish, sha  # noqa: E402


def compare_file(source: Path, target: Path) -> dict[str, Any]:
    a, b = source.stat(), target.stat()
    if os.path.samestat(a, b) or a.st_size != b.st_size:
        raise ValueError("replica alias or size mismatch: " + str(source))
    digest = sha(source)
    if digest != sha(target):
        raise ValueError("migration SHA mismatch: " + str(source))
    for path, before in ((source, a), (target, b)):
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("file changed during verification: " + str(path))
    return dict(bytes=a.st_size, sha256=digest, source_mtime_ns=a.st_mtime_ns)


def verify(source: Path, target: Path, evidence: Path) -> dict[str, Any]:
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("migration trees must be disjoint")
    evidence.mkdir(parents=True, exist_ok=False)
    a, b = io(source), io(target)
    names = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
    targets = {p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file()}
    if not names or set(names) != targets:
        raise ValueError("missing or extra migration files")
    manifest = evidence / "files.jsonl.gz"
    total = 0
    with gzip.open(manifest, "xt", encoding="utf8") as output, ThreadPoolExecutor(4) as pool:
        for begin in range(0, len(names), 256):
            chunk = names[begin : begin + 256]
            rows = list(pool.map(lambda n: compare_file(a / n, b / n), chunk))
            for name, row in zip(chunk, rows, strict=True):
                total += row["bytes"]
                output.write(json.dumps(dict(path=name, **row), ensure_ascii=False) + "\n")
            if begin % (256 * 20) == 0:
                print("VERIFIED", begin + len(chunk), "/", len(names), flush=True)
    # Detect additions/removals while the verifier was running.
    if set(names) != {p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file()}:
        raise ValueError("source population changed during migration")
    row = dict(
        status="PASS",
        source=str(source),
        target=str(target),
        files=len(names),
        bytes=total,
        manifest=str(manifest.resolve()),
        manifest_sha256=sha(manifest),
        source_deleted=False,
        all_payload_sha_verified=True,
        at=time.time(),
    )
    publish(evidence / "verified.json", row)
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                Path("C:/Users/Lenovo/PuertoRicoArtifactBackup"),
                Path("F:/PuertoRicoArtifactBackup"),
                args.evidence,
            ),
            ensure_ascii=True,
        ),
        flush=True,
    )
