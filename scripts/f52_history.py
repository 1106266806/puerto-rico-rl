"""Extend immutable historical inventories without replacing any old record."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from scripts.f52_context import ENGINEERING, RUN_ROOT, WORKSPACE, fs_path, read
from scripts.f52_protocol import check, publish, sha


def history_snapshot(finish: float) -> dict[str, Any]:
    base = Path("C:/Users/Lenovo/.codex/worktrees")
    previous = (
        base
        / "f51-context-preflight-reaudit"
        / WORKSPACE.name
        / "runs/ppo_baseline/stage_f51_historical_context_preflight_and_reaudit"
        / "protected_inventory.json"
    )
    old = read(previous)
    files = dict(old["files"])
    inherited = len(files)
    if inherited != 399371:
        raise ValueError(f"F51 inherited count differs: {inherited}")
    additions: set[Path] = set()

    def failed(error: OSError) -> None:
        raise error

    for folder, stem in (
        ("f51-context-preflight-reaudit", "stage_f51_historical_context_preflight_and_reaudit"),
        ("f48-session-path-repair", "stage_f48_session_path_repair_and_reaudit"),
        ("pytest-fault-isolation", None),
        ("f51-context-preflight-reaudit", "stage_f51_historical_context_preflight_and_reaudit"),
    ):
        workspace = base / folder / WORKSPACE.name
        for name in ("runs", "prompts", "reports"):
            for directory, _, names in os.walk(fs_path(workspace / name), onerror=failed):
                additions.update(
                    Path(str(Path(directory) / n).removeprefix(chr(92) * 2 + "?" + chr(92)))
                    for n in names
                )
        if stem:
            manifest = read(workspace / "runs/ppo_baseline" / stem / "source_manifest.json")
            additions.update(workspace / n for n in manifest["files"])
        else:
            additions.update(
                workspace / n
                for n in (
                    "tests/integration/test_session_paths.py",
                    "tests/integration/test_session_fault_evidence.py",
                )
            )
    for path in sorted(additions):
        check(finish)
        if str(path) in files:
            continue
        before = fs_path(path).stat()
        digest = sha(path)
        after = fs_path(path).stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"unstable historical file: {path}")
        files[str(path)] = dict(sha256=digest, size=after.st_size, mtime_ns=after.st_mtime_ns)
    publish(
        RUN_ROOT / "protected_inventory.json",
        dict(
            files=files,
            inherited_original_count=inherited,
            inherited_inventory_sha256=sha(previous),
            original_baseline_preserved=True,
        ),
    )
    result = dict(
        status="INHERITED_AND_EXTENDED_NOT_REAUDITED",
        origin=str(previous),
        sha256=sha(previous),
        inherited=inherited,
        files=len(files),
    )
    publish(ENGINEERING / "inherited_history_receipt.json", result)
    return result


def verify_history(finish: float, *, heavy: bool = True) -> dict[str, Any]:
    start = time.time()
    value = read(RUN_ROOT / "protected_inventory.json")
    for name, record in value["files"].items():
        check(finish)
        path = Path(name)
        info = fs_path(path).stat()
        if (info.st_size, info.st_mtime_ns) != (record["size"], record["mtime_ns"]):
            raise ValueError(f"history.{name}: metadata differs")
        if heavy and sha(path) != record["sha256"]:
            raise ValueError(f"history.{name}: SHA differs")
    return dict(
        status="PASS", files=len(value["files"]), heavy=heavy, wall_seconds=time.time() - start
    )
