"""Dispatch restartable N02 evaluation chunks through the Windows native Job runner."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, read, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

HERE = ROOT / "scripts"
SHARED = Path("F:/puertorico/runs/final_project_20261214/night02")
ID = "FINAL_PROJECT_20261214_N02_S0M_REPLICATION"
PRIMARY = Path("D:/PuertoRicoArtifacts") / ID
BACKUP = Path("F:/puertorico/PuertoRicoArtifactBackup") / ID
SEED_AUDIT = "e4d3508a67eebfb73ceb03678da2d1d2578d9d9f60e38256fb77b98e2fe020e9"
PROMPT = ROOT / "prompts/prompt203_S0M_NEW_SEED_REPLICATION.md"
FILES = [HERE / f"{name}.py" for name in ("n02_operator", "n02_s0m_replication", "n02_s0m_summary")]
TABLES = ("T_S", "T_X", "T_E")
COMPUTE_END = datetime.fromisoformat("2026-12-02T06:30:00+08:00").timestamp()
UNIT_SECONDS = 180
GIB = 1 << 30


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, timeout=20).strip()


def freeze(commit: str) -> dict[str, Any]:
    if git("rev-parse", "HEAD") != commit:
        raise ValueError("N02 must start from the exact committed execution tree")
    if git("branch", "--show-current") != "codex/final-f21-m-product-screen":
        raise ValueError("N02 requires the development branch")
    sources = [str(path.relative_to(ROOT).as_posix()) for path in (*FILES, PROMPT)]
    for name in sources:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", sources[-1]):
        raise ValueError("execution scope differs from local commit")
    for root in (PRIMARY / "evidence", BACKUP / "evidence", SHARED):
        checked(root / "seed-audit.json", SEED_AUDIT)
    record = {
        "study": ID,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in sources},
        "seed_audit_sha256": SEED_AUDIT,
        "primary": str(PRIMARY),
        "backup": str(BACKUP),
        "compute_end": COMPUTE_END,
        "hard_end": datetime.fromisoformat("2026-12-02T07:00:00+08:00").timestamp(),
        "maximum_parallel_native_workers": 3,
        "normal_start_available_gib": 9,
        "worker_reserve_gib": 1,
        "running_available_gib": 6,
        "samples": {"blocks": 72, "games": 576, "paired_seat_cases": 288},
        "chunk_plan": [list(chunk) for chunk in chunks()],
        "git_remote_is_independent_of_dispatch": True,
    }
    manifest = SHARED / "execution-manifest.json"
    publish(manifest, record)
    for root in (PRIMARY, BACKUP):
        copy_verified(manifest, root / "evidence" / manifest.name)
    print("FROZEN", manifest, sha(manifest), flush=True)
    return record


def chunks() -> list[tuple[str, int, int]]:
    first = [(table, 0, 0) for table in TABLES]
    return first + [(table, i, min(i + 2, 23)) for i in range(1, 24, 3) for table in TABLES]


def safe_parallelism() -> int:
    if any(
        shutil.disk_usage(drive).free < reserve * GIB
        for drive, reserve in (("C:/", 15), ("D:/", 30), ("F:/", 15))
    ):
        return 0
    return max(0, min(3, (psutil.virtual_memory().available - 9 * GIB) // GIB))


def note(line: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    print(stamp, line, flush=True)
    with (SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {stamp} {line}\n")


def dispatch(selection: tuple[str, int, int], execution: dict[str, Any]) -> dict[str, Any]:
    table, start, end = selection
    script = HERE / "n02_s0m_replication.py"
    checked(script, execution["sources"][f"scripts/{script.name}"])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(script),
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
    evidence = SHARED / "operator" / "units" / f"{table}-{start:02d}-{end:02d}"
    return run(command, ROOT, evidence, COMPUTE_END, UNIT_SECONDS)


def supervise(execution: dict[str, Any]) -> None:
    waiting = deque(chunks())
    native = SHARED / "operator"
    passed = failed = 0
    with controller_lock(native), ThreadPoolExecutor(max_workers=3) as pool:
        note(
            f"源提交 {execution['source_commit']}。按实测余量选择最多三个独立原生任务。"
            f"命令和退出原件 {native}。"
        )
        while waiting and time.time() + UNIT_SECONDS + 10 < COMPUTE_END:
            if (native / "STOP").exists():
                break
            parallel = safe_parallelism()
            if not parallel:
                time.sleep(15)
                continue
            selections = [waiting.popleft() for _ in range(min(parallel, len(waiting)))]
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            publish(
                native / "waves" / f"{stamp}.json",
                {
                    "available_ram_at_dispatch_bytes": psutil.virtual_memory().available,
                    "units": selections,
                    "unit_deadline_seconds": UNIT_SECONDS,
                },
            )
            wave = [(item, pool.submit(dispatch, item, execution)) for item in selections]
            for item, task in wave:
                try:
                    result = task.result()
                    if result["exit_code"] != 0:
                        raise RuntimeError(str(result))
                    passed += 1
                    note(
                        f"{item[0]} seed{item[1]:02d}–{item[2]:02d} 双模型分块完成。"
                        f"已关闭的原生进程凭证 {result['directory']}。"
                    )
                except Exception as error:
                    failed += 1
                    note(f"{item[0]} seed{item[1]:02d}–{item[2]:02d} 需要按原身份检查。{error!r}")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            native / f"dispatch-result-{stamp}.json",
            {"passed_chunks": passed, "failed_chunks": failed, "unlaunched_chunks": len(waiting)},
        )
    if failed or waiting:
        raise SystemExit("N02 needs original-identity recovery or has unlaunched chunks")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "supervise"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        freeze(args.source_commit)
    else:
        execution = read(SHARED / "execution-manifest.json")
        if execution != freeze(args.source_commit):
            raise ValueError("registered execution manifest changed")
        supervise(execution)


if __name__ == "__main__":
    main()
