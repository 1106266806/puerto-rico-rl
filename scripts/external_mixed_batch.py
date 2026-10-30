"""Two-worker evaluation using the existing native Job/deadline/receipt helpers."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, copy_verified, publish, read
from experiment_ops.native import controller_lock, run

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from scripts.external_mixed_eval import schedule


def validate_game(
    path: Path, config: dict[str, Any], index: int, engineering: bool
) -> dict[str, Any]:
    """Check task identity and semantic replay before accepting any saved result."""
    result = read(path)
    for key, value in schedule(index, engineering=engineering).items():
        if result.get(key) != value:
            raise ValueError(f"wrong task identity: {key}")
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    if result["config_sha256"] != fingerprint or not result["replay_verified"]:
        raise ValueError("wrong configuration or replay status")
    replay = new_game(seed=result["seed"])
    for payload in result["actions"]:
        apply_action(replay, action_from_dict(payload))
    if not replay.game_over or state_hash(replay) != result["state_hash"]:
        raise ValueError("saved game does not replay exactly")
    if {str(k): v for k, v in replay.final_scores.items()} != result["scores"]:
        raise ValueError("saved scores differ")
    if [list(g) for g in replay.ranking_groups] != result["ranking_groups"]:
        raise ValueError("saved ranking differs")
    return result


def accept_game(
    root: Path, backup: Path, config: dict[str, Any], index: int, engineering: bool
) -> None:
    """Recover or commit a complete game; backup failure prevents a new receipt."""
    relative = Path("games") / f"game{index:03}.json"
    result = validate_game(root / relative, config, index, engineering)
    digest = copy_verified(root / relative, backup / relative)
    receipt = {
        "index": index,
        "sha256": digest,
        "config_sha256": result["config_sha256"],
        "engineering": engineering,
        "file": str(relative),
    }
    name = Path("receipts") / f"game{index:03}.json"
    publish(backup / name, receipt)
    publish(root / name, receipt)


def preflight(config: dict[str, Any], *, engineering: bool) -> None:
    """Verify all registered input bytes and the locally committed source closure."""
    repo = Path(config["repository"])
    for path, fingerprint in config.get("assets", {}).items():
        checked(Path(path), fingerprint)
    for relative, fingerprint in config.get("source_files", {}).items():
        path = repo / relative
        checked(path, fingerprint)
        if not engineering:
            blob = subprocess.run(
                ["git", "show", f"{config['commit']}:{relative}"],
                cwd=repo,
                capture_output=True,
                check=True,
                timeout=10,
            ).stdout
            # Git checkout may normalize LF to CRLF on Windows.
            if blob.replace(b"\r\n", b"\n") != path.read_bytes().replace(b"\r\n", b"\n"):
                raise ValueError(f"working source differs from commit: {relative}")
    if not engineering and (not config.get("assets") or not config.get("source_files")):
        raise ValueError("formal execution requires frozen input and source manifests")


def batch(
    config_path: Path,
    root: Path,
    backup: Path,
    window: dict[str, Any],
    *,
    engineering: bool = False,
    indices: list[int] | None = None,
) -> dict[str, Any]:
    """Resume only replay-verified original tasks, without changing the population."""
    config = read(config_path)
    cutoff = float(window["compute_end"])
    maximum = float(window["game_max_seconds"])
    workers = int(window["workers"])
    if workers not in (1, 2) or not 0 < maximum <= 900 or time.time() >= cutoff:
        raise ValueError("invalid or expired execution window")
    if root.resolve() == backup.resolve():
        raise ValueError("backup must be independent")
    root.mkdir(parents=True, exist_ok=True)
    selected = list(range(100)) if indices is None else indices
    if len(set(selected)) != len(selected) or any(i not in range(100) for i in selected):
        raise ValueError("invalid population")
    window_id = window["window_id"]
    with controller_lock(root):
        if (root / "windows" / f"{window_id}_closed.json").exists():
            raise ValueError("closed windows cannot restart")
        preflight(config, engineering=engineering)
        copy_verified(config_path, root / "config.json")
        copy_verified(config_path, backup / "config.json")
        publish(root / "windows" / f"{window_id}.json", window)
        publish(backup / "windows" / f"{window_id}.json", window)
        completed, pending = [], []
        for index in selected:
            path = root / "games" / f"game{index:03}.json"
            receipt_path = root / "receipts" / f"game{index:03}.json"
            if receipt_path.exists():
                checked(path, read(receipt_path)["sha256"])
            if path.exists():
                accept_game(root, backup, config, index, engineering)
                completed.append(index)
            else:
                pending.append(index)
        failures: list[dict[str, Any]] = []

        def unit(index: int) -> tuple[int, dict[str, Any]]:
            output = root / "games" / f"game{index:03}.json"
            command = [
                sys.executable,
                "-m",
                "scripts.external_mixed_eval",
                str(config_path),
                "--index",
                str(index),
                "--deadline",
                str(cutoff - 5),
                "--output",
                str(output),
            ]
            if engineering:
                command.append("--engineering")
            evidence = run(
                command,
                Path(config["repository"]),
                root / "attempts" / window_id / f"game{index:03}",
                cutoff,
                maximum,
            )
            if evidence["exit_code"] != 0:
                raise RuntimeError(f"worker failed: {evidence}")
            accept_game(root, backup, config, index, engineering)
            return index, evidence

        with ThreadPoolExecutor(max_workers=workers) as pool:
            active: dict[Any, int] = {}
            while active or pending:
                while (
                    pending
                    and not failures
                    and len(active) < workers
                    and time.time() + maximum + 10 < cutoff
                ):
                    index = pending.pop(0)
                    active[pool.submit(unit, index)] = index
                if not active:
                    break
                done, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    index = active.pop(future)
                    try:
                        finished, evidence = future.result()
                        completed.append(finished)
                        print(
                            json.dumps(
                                {"completed": len(completed), "index": index, "evidence": evidence}
                            ),
                            flush=True,
                        )
                    except Exception as exc:
                        failures.append({"index": index, "error": repr(exc)})
        status = (
            "FAILED" if failures else "COMPLETE" if len(completed) == len(selected) else "PARTIAL"
        )
        result = {
            "window_id": window_id,
            "status": status,
            "completed": sorted(completed),
            "remaining": sorted(set(selected) - set(completed)),
            "failures": failures,
            "all_units_returned_and_jobs_closed": True,
            "closed_at": time.time(),
            "engineering": engineering,
            "promotion_status": "NOT_REQUESTED",
        }
        publish(root / "windows" / f"{window_id}_closed.json", result)
        publish(backup / "windows" / f"{window_id}_closed.json", result)
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("--window-id", default="window_" + uuid.uuid4().hex)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    parser.add_argument("--game-max-seconds", type=float, default=300)
    parser.add_argument("--engineering", action="store_true")
    parser.add_argument("--indices", type=int, nargs="+")
    args = parser.parse_args()
    window = {
        "window_id": args.window_id,
        "compute_end": args.deadline,
        "workers": args.workers,
        "game_max_seconds": args.game_max_seconds,
        "timezone": "Asia/Shanghai",
        "opened_at": time.time(),
    }
    print(
        json.dumps(
            batch(
                args.config.resolve(),
                args.root.resolve(),
                args.backup.resolve(),
                window,
                engineering=args.engineering,
                indices=args.indices,
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
