"""Streaming preservation of stopped operating evidence; no Torch or game execution."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import stat
import sys
import tarfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, BinaryIO, cast

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import copy_verified, encoded, io, publish, sha
from experiment_ops.native import register

from scripts import role_learn_ops as ops

SCOPE = ROOT / "runs/engineering_validation/role_learn_delivery_rev02_20261104"
GIB = 2**30


def guard() -> None:
    import psutil  # type: ignore[import-untyped]

    if time.time() >= ops.parent.cutoff("08:10"):
        raise TimeoutError("original writer cutoff")
    if psutil.virtual_memory().available < 6 * GIB:
        raise MemoryError("original system memory reserve")
    for drive, minimum in (("C", 15), ("D", 30), ("F", 15)):
        if shutil.disk_usage(drive + ":/").free < minimum * GIB:
            raise OSError("original disk reserve: " + drive)


class DigestReader:
    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.digest = hashlib.sha256()
        self.count = 0

    def read(self, length: int = -1) -> bytes:
        data = self.stream.read(length)
        self.digest.update(data)
        self.count += len(data)
        return data


def paths(root: Path) -> Iterator[tuple[Path, str]]:
    for directory, directories, files in os.walk(io(root), followlinks=False):
        directories.sort()
        for name in directories:
            child = Path(directory) / name
            if child.is_symlink() or child.is_junction():
                raise ValueError("unexpected operating-evidence link: " + str(child))
        for name in sorted(files):
            path = Path(directory) / name
            if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("nonregular operating evidence: " + str(path))
            yield path, path.relative_to(io(root)).as_posix()


def pack(root: Path, archive: Path, manifest: Path) -> dict[str, Any]:
    count = total = 0
    names = hashlib.sha256()
    with (
        archive.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=1) as compressed,
        tarfile.open(fileobj=compressed, mode="w|") as tar,
        gzip.open(manifest, "xt", encoding="utf8", compresslevel=1) as records,
    ):
        for path, relative in paths(root):
            if count % 100 == 0:
                guard()
            before = path.stat()
            info = tarfile.TarInfo(relative)
            info.size, info.mtime, info.mode = before.st_size, int(before.st_mtime), 0o600
            with path.open("rb") as source:
                reader = DigestReader(source)
                tar.addfile(info, reader)
            # Streaming writes need no in-memory index of hundreds of thousands of headers.
            cast(list[tarfile.TarInfo], vars(tar)["members"]).clear()
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ino,
            ) or reader.count != before.st_size:
                raise ValueError("evidence changed while archiving: " + relative)
            row = dict(
                path=relative,
                bytes=reader.count,
                sha256=reader.digest.hexdigest(),
                mtime_ns=before.st_mtime_ns,
            )
            records.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            names.update(
                encoded(dict(path=relative, bytes=reader.count, mtime_ns=before.st_mtime_ns))
            )
            count += 1
            total += reader.count
            if count % 10000 == 0:
                print("ARCHIVED", count, "BYTES", total, flush=True)
    observed = hashlib.sha256()
    second_count = 0
    for path, relative in paths(root):
        stamp = path.stat()
        observed.update(
            encoded(dict(path=relative, bytes=stamp.st_size, mtime_ns=stamp.st_mtime_ns))
        )
        second_count += 1
    if observed.digest() != names.digest() or second_count != count:
        raise ValueError("operating evidence inventory changed after archive")
    return dict(files=count, bytes=total, stable_names_sizes_mtimes_sha256=names.hexdigest())


def verify_archive(archive: Path, manifest: Path) -> dict[str, Any]:
    count = total = 0
    with (
        tarfile.open(io(archive), "r|gz") as tar,
        gzip.open(io(manifest), "rt", encoding="utf8") as rows,
    ):
        for item in tar:
            if count % 100 == 0:
                guard()
            row = json.loads(next(rows))
            relative = Path(item.name)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not item.isfile()
                or item.name != row["path"]
                or item.size != row["bytes"]
            ):
                raise ValueError("archive entry identity mismatch")
            stream = tar.extractfile(item)
            if stream is None:
                raise ValueError("missing archive entry")
            with stream:
                # ExFileObject supports readinto; the external stub narrows it to IO[bytes].
                digest = hashlib.file_digest(cast(Any, stream), "sha256").hexdigest()
            # Iteration advances through file offsets; retain no completed header cache.
            cast(list[tarfile.TarInfo], vars(tar)["members"]).clear()
            if digest != row["sha256"]:
                raise ValueError("archive entry SHA mismatch: " + item.name)
            count += 1
            total += item.size
        if rows.read():
            raise ValueError("extra manifest entries")
    return dict(files=count, bytes=total, per_entry_sha256="PASS")


def archive() -> None:
    attempt = os.environ.get("ROLE_LEARN_ARCHIVE_ATTEMPT", "01")
    if attempt not in ("01", "02"):
        raise ValueError("unregistered archive preservation attempt")
    suffix = "" if attempt == "01" else attempt
    own = register(SCOPE / ("archive_writer" + suffix))
    execution_commit = ops.parent.git("rev-parse", "HEAD")
    guard()
    ops.freeze_check()
    ops.input_check()
    evidence = SCOPE / ("window_control_evidence" + suffix + ".tar.gz")
    manifest = SCOPE / ("window_control_manifest" + suffix + ".jsonl.gz")
    evidence_name = "window_control_evidence.tar.gz"
    manifest_name = "window_control_manifest.jsonl.gz"
    result = pack(ops.parent.CONTROL, evidence, manifest)
    for path, name in ((evidence, evidence_name), (manifest, manifest_name)):
        for base in (ops.PRIMARY, ops.BACKUP):
            copy_verified(path, base / "delivery" / name)
    actual = verify_archive(
        ops.BACKUP / "delivery" / evidence_name, ops.BACKUP / "delivery" / manifest_name
    )
    if actual["files"] != result["files"] or actual["bytes"] != result["bytes"]:
        raise ValueError("physical F archive differs")
    row = dict(
        status="PASS",
        archive_attempt=attempt,
        execution_commit=execution_commit,
        identity=own,
        source=str(ops.parent.CONTROL),
        archive="delivery/" + evidence_name,
        archive_sha256=sha(evidence),
        manifest="delivery/" + manifest_name,
        manifest_sha256=sha(manifest),
        physical_backup=str(ops.BACKUP.resolve()),
        scope="all stopped window control, including old failures and unfinished restore",
        source_inventory=result,
        actual_F_read=actual,
        new_games=0,
        new_updates=0,
        at=time.time(),
    )
    ops.put("control/final_control_archive.json", row)
    publish(SCOPE / ("archive_complete" + suffix + ".json"), row)
    print("ARCHIVE_COMPLETE", json.dumps(row), flush=True)


def inventory() -> None:
    own = register(SCOPE / "inventory_writer")
    guard()
    # Preserve missing forensic replicas without overwriting any conflicting file.
    left = {name for _, name in paths(ops.PRIMARY)}
    right = {name for _, name in paths(ops.BACKUP)}
    copied = []
    for name in sorted(left ^ right):
        guard()
        source, target = (ops.PRIMARY, ops.BACKUP) if name in left else (ops.BACKUP, ops.PRIMARY)
        copied.append(
            dict(path=name, source=str(source), sha256=copy_verified(source / name, target / name))
        )
    ops.put(
        "control/final_replica_completion.json",
        dict(copies=copied, overwrite=False, at=time.time()),
    )
    rows = []
    for number, (path, relative) in enumerate(paths(ops.PRIMARY)):
        if number % 100 == 0:
            guard()
        other = io(ops.BACKUP / relative)
        digest = sha(path)
        if sha(other) != digest or os.path.samestat(path.stat(), other.stat()):
            raise ValueError("replica SHA or independent-file check failed: " + relative)
        rows.append(dict(path=relative, bytes=path.stat().st_size, sha256=digest))
        if number % 5000 == 0:
            print("INVENTORIED", number, flush=True)
    if {name for _, name in paths(ops.PRIMARY)} != {name for _, name in paths(ops.BACKUP)}:
        raise ValueError("primary/backup path sets differ")
    payload = dict(
        files=rows,
        independent_file_checks=len(rows),
        physical_backup=str(ops.BACKUP.resolve()),
        writer=own,
        at=time.time(),
        late_metadata_bound_by="control/window_delivery_seal.json",
    )
    ops.put(
        "control/window_final_inventory.json.gz", gzip.compress(encoded(payload), mtime=0), raw=True
    )
    print("INVENTORY_COMPLETE", len(rows), "BYTES", sum(r["bytes"] for r in rows), flush=True)


if __name__ == "__main__":
    dict(archive=archive, inventory=inventory)[sys.argv[1]]()
