"""Freeze, qualify and dispatch the N03 paired Builder experiment."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, read, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

SHARED = Path("F:/puertorico/runs/final_project_20261214/night02")
STUDY = SHARED / "n03"
OPERATOR = STUDY / "operator"
PROTOCOL = "pr-final-20261202-build-once-n3"
ID = "FINAL_PROJECT_20261214_N03_BUILDER_ONCE"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
AUDIT = "n03-seed-audit.json"
AUDIT_SHA = "e1129cc6771fe9a0fe16a94ae23abccf5a14c0b2eececa9e450dc590427770d4"
PROMPT = "prompts/prompt204_N03_BUILDER_ONCE_DEV.md"
RUNNER = "scripts/n03_builder_once.py"
SOURCE_NAMES = [
    "scripts/n03_builder_operator.py",
    RUNNER,
    "scripts/n03_builder_gate.py",
    "scripts/n03_builder_summary.py",
    "scripts/n02_s0m_replication.py",
    "scripts/final_night01_dev.py",
    PROMPT,
]
TABLES = ("T_X", "T_S", "T_E6", "T_E")
CUTOFF = datetime.fromisoformat("2026-12-02T07:30:00+08:00").timestamp()
UNIT_SECONDS = 255
QUAL_SECONDS = 240
GIB = 1 << 30
START_GIB = 9
RESERVE_GIB = 1
WRAPPER_BYTES = GIB // 8

Chunk = tuple[str, int, int]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, timeout=20).strip()


def chunks() -> list[Chunk]:
    pilots = [(table, 0, 0) for table in TABLES]
    return pilots + [(table, i, min(i + 2, 47)) for i in range(1, 48, 3) for table in TABLES]


def freeze(commit: str) -> dict[str, Any]:
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-f21-m-product-screen"
    ):
        raise ValueError("N03 requires the exact current commit on the expected development branch")
    evidence_tests = git("ls-files", "--", "tests/*builder*gate*").splitlines()
    sources = SOURCE_NAMES + evidence_tests
    for name in sources:
        git("cat-file", "-e", f"{commit}:{name}")
    if git(
        "status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, *evidence_tests
    ):
        raise ValueError("N03 execution scope differs from the local commit")
    for evidence in (SHARED, *(root / "evidence" for root in ROOTS)):
        checked(evidence / AUDIT, AUDIT_SHA)
    record = {
        "study": ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in sources},
        "roots": [str(root) for root in ROOTS],
        "seed_audit_sha256": AUDIT_SHA,
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "budget": {"games": 1536, "pairs": 768, "blocks": 192, "chunks": 68},
        "chunk_plan": [list(chunk) for chunk in chunks()],
        "startup_available_gib": START_GIB,
        "worker_reserve_gib": RESERVE_GIB,
        "runtime_floor_gib": 6,
        "maximum_workers_before_all_first_blocks_and_after": [3, 4],
        "unit_ceiling_seconds": UNIT_SECONDS,
        "qualification_ceiling_seconds": QUAL_SECONDS,
    }
    manifest = STUDY / "execution-manifest.json"
    publish(manifest, record)
    for root in ROOTS:
        copy_verified(manifest, root / "evidence" / manifest.name)
    print("FROZEN", manifest, sha(manifest), flush=True)
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    print(stamp, message, flush=True)
    with (SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {stamp} N03 {message}\n")


def qualified(manifest: dict[str, Any]) -> tuple[Path, str]:
    primary, backup = (root / "evidence" / "qualification.json" for root in ROOTS)
    digest = sha(primary)
    checked(backup, digest)
    receipt = read(primary)
    if (
        receipt["status"] != "PASS"
        or receipt["protocol"] != PROTOCOL
        or receipt["source_commit"] != manifest["source_commit"]
        or not receipt["triggering_pair"]
    ):
        raise ValueError("N03 engineering qualification is absent or from a different protocol")
    return backup, digest


def run_qualification(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        existing = [root / "evidence" / "qualification.json" for root in ROOTS]
        if all(path.is_file() for path in existing):
            receipt, digest = qualified(manifest)
            note(f"已核验现有工程资格 {receipt} SHA256={digest}。")
            return
        paused = False
        while safe_new_workers() == 0:
            if (OPERATOR / "STOP").exists() or time.time() + QUAL_SECONDS + 10 >= CUTOFF:
                raise SystemExit("N03 engineering qualification had no resource-qualified slot")
            if not paused:
                free = {
                    drive: round(shutil.disk_usage(drive).free / GIB, 3)
                    for drive in ("C:/", "D:/", "F:/")
                }
                ram = round(psutil.virtual_memory().available / GIB, 3)
                note(f"工程资格等待资源。可用空间 GiB {free}，可用内存 {ram} GiB。")
                paused = True
            time.sleep(15)
        command = [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(ROOT / RUNNER),
            "qualify",
            "--table",
            "T_X",
            "--seed-index",
            "0",
            "--seat",
            "0",
            "--unit-seconds",
            str(QUAL_SECONDS),
        ]
        note(f"工程资格实际启动。命令及退出原件 {OPERATOR / 'qualification'}。")
        checked(ROOT / RUNNER, manifest["sources"][RUNNER])
        result = run(command, ROOT, OPERATOR / "qualification", CUTOFF, QUAL_SECONDS)
        if result["exit_code"] != 0:
            raise ValueError(f"N03 engineering qualification job failed: {result}")
        receipt, digest = qualified(manifest)
        note(f"独立真实配对工程资格 PASS {receipt} SHA256={digest}。")


def safe_new_workers() -> int:
    if any(
        shutil.disk_usage(drive).free < reserve * GIB
        for drive, reserve in (("C:/", 15), ("D:/", 30), ("F:/", 15))
    ):
        return 0
    return max(0, (psutil.virtual_memory().available - START_GIB * GIB) // (RESERVE_GIB * GIB))


def seed_paths(table: str, index: int) -> tuple[Path, Path]:
    relative = Path("dev") / table / f"seed{index:02d}.json"
    return ROOTS[0] / relative, ROOTS[1] / relative


def complete_chunk(selection: Chunk, commit: str) -> bool:
    table, start, end = selection
    for index in range(start, end + 1):
        primary, backup = seed_paths(table, index)
        if not primary.is_file() or not backup.is_file():
            return False
        checked(primary, sha(backup))
        row = read(primary)
        if row.get("source_commit") != commit or row.get("protocol") != PROTOCOL:
            raise ValueError(f"N03 block belongs to a different study: {primary}")
    return True


def checked_worker_limit(commit: str) -> int:
    if not all(complete_chunk((table, 0, 0), commit) for table in TABLES):
        return 3
    peak = max(
        read(seed_paths(table, 0)[0])["resources"]["maximum"]["tree_rss"] for table in TABLES
    )
    return 4 if peak + WRAPPER_BYTES <= RESERVE_GIB * GIB else 3


def dispatch(selection: Chunk, manifest: dict[str, Any]) -> dict[str, Any]:
    table, start, end = selection
    checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(ROOT / RUNNER),
        "play-block",
        "--table",
        table,
        "--seed-index",
        str(start),
        "--last-index",
        str(end),
        "--unit-seconds",
        str(UNIT_SECONDS),
    ]
    scope = OPERATOR / "units" / f"{table}-{start:02d}-{end:02d}"
    return run(command, ROOT, scope, CUTOFF, UNIT_SECONDS)


def supervise(manifest: dict[str, Any]) -> None:
    qualified(manifest)
    commit = manifest["source_commit"]
    stopped = OPERATOR / "STOP"
    passed = 0
    failed = []
    with controller_lock(OPERATOR), ThreadPoolExecutor(max_workers=4) as pool:
        pending = deque(item for item in chunks() if not complete_chunk(item, commit))
        skipped = len(chunks()) - len(pending)
        active: dict[Future[dict[str, Any]], Chunk] = {}
        note(f"生产开始，已有 {skipped} 个完整单元，待派 {len(pending)}。")
        firsts_verified = False
        while active or (
            pending and not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF
        ):
            limit = 4 if firsts_verified else checked_worker_limit(commit)
            if limit == 4 and not firsts_verified:
                firsts_verified = True
                note("四桌首块齐全，实测工作进程树与包装合计余量 ≤1 GiB，允许按门槛至多四并行。")
            if not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF:
                count = min(limit - len(active), safe_new_workers(), len(pending))
                if count > 0:
                    selections = [pending.popleft() for _ in range(count)]
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                    publish(
                        OPERATOR / "dispatch" / f"{stamp}.json",
                        {
                            "available_bytes": psutil.virtual_memory().available,
                            "active_units": list(active.values()),
                            "new_units": selections,
                            "worker_limit": limit,
                        },
                    )
                    active.update(
                        {pool.submit(dispatch, item, manifest): item for item in selections}
                    )
            if not active:
                time.sleep(15)
                continue
            completed, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in completed:
                selection = active.pop(future)
                try:
                    result = future.result()
                    if result["exit_code"] != 0 or not complete_chunk(selection, commit):
                        raise RuntimeError(str(result))
                    passed += 1
                    note(f"{selection} 双盘完成。原生关闭凭证 {result['directory']}。")
                except Exception as error:
                    failed.append({"unit": selection, "error": repr(error)})
                    note(f"{selection} 待按原身份核查。{error!r}")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"dispatch-result-{stamp}.json",
            {
                "passed": passed,
                "resumed_complete": skipped,
                "failed": failed,
                "pending": list(pending),
            },
        )
    if failed or pending:
        raise SystemExit("N03 has unfinished units; inspect native closures before resuming")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "qualify", "supervise"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "qualify":
        run_qualification(manifest)
    elif args.action == "supervise":
        supervise(manifest)


if __name__ == "__main__":
    main()
