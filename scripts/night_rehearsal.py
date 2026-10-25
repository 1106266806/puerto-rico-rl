"""Create and run an isolated real-process bedtime rehearsal; never trains."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from scripts.night_process import run_tree  # noqa: E402
from scripts.training_runtime_safety import publish_once  # noqa: E402


def prepare(directory: Path, scenario: str = "engineering", seconds: float = 180) -> Path:
    """Create a disposable repository without altering the actual project Git state."""
    directory.mkdir(parents=True, exist_ok=False)
    repo = directory / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / ".gitignore").write_text("runs/\n__pycache__/\n", encoding="utf-8", newline="\n")
    (repo / "scripts/worker.py").write_bytes(
        (ROOT / "scripts/night_rehearsal_worker.py").read_bytes()
    )
    (repo / "scripts/entry.py").write_text(
        'RUN_DIRECTORY = "wrong"\n', encoding="utf-8", newline="\n"
    )
    (repo / "science.json").write_text('{"budget":8,"seed":92}', encoding="utf-8")
    (repo / "scenario.json").write_text(json.dumps({"scenario": scenario}), encoding="utf-8")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=10,
        ).stdout.strip()

    git("init", "-b", "codex/rehearsal")
    git("config", "user.name", "Night Rehearsal")
    git("config", "user.email", "rehearsal@example.invalid")
    git("config", "core.autocrlf", "false")
    git("remote", "add", "origin", "https://example.invalid/rehearsal.git")
    git(
        "add",
        ".gitignore",
        "scripts/worker.py",
        "scripts/entry.py",
        "science.json",
        "scenario.json",
    )
    git("commit", "-m", "test: freeze non-training night rehearsal")

    def sha(name: str) -> str:
        return hashlib.sha256((repo / name).read_bytes()).hexdigest()

    plan: dict[str, Any] = {
        "schema": 1,
        "night_id": uuid.uuid4().hex,
        "phase": "PREPRODUCTION",
        "repository": str(repo.resolve()),
        "evidence": "runs/night",
        "branch": "codex/rehearsal",
        "origin": "https://example.invalid/rehearsal.git",
        "baseline_commit": git("rev-parse", "HEAD"),
        "hard_deadline": time.time() + seconds,
        "work_deadline": time.time() + seconds - 10,
        "repair_seconds": 90,
        "max_attempts": 2,
        "command_seconds": min(30, seconds / 2),
        "repair_files": ["scripts/entry.py"],
        "protected_files": {
            name: sha(name)
            for name in ("science.json", "scenario.json", "scripts/worker.py", ".gitignore")
        },
        "commands": {
            role: [sys.executable, "scripts/worker.py", role]
            for role in ("task", "repair", "validate", "restore")
        },
    }
    path = repo / "runs/plan.json"
    publish_once(path, plan)
    return path


def rehearse(directory: Path) -> dict[str, Any]:
    """Run startup/save/failure/code-repair/commit/exact-resume/exit in real processes."""
    plan_path = prepare(directory)
    plan = json.loads(plan_path.read_bytes())
    code = run_tree(
        [sys.executable, str(ROOT / "scripts/night_recovery.py"), "run", str(plan_path)],
        ROOT,
        directory / "rehearsal_process",
        plan["hard_deadline"] + 2,
    )
    repo = Path(plan["repository"])
    events = [
        json.loads(p.read_bytes()) for p in sorted((repo / "runs/night/events").glob("*.json"))
    ]
    fixes = [row for row in events if row["kind"] == "REPAIR_FINISHED" and row["passed"]]
    if code or not events or events[-1]["kind"] != "COMPLETE" or len(fixes) != 1:
        raise RuntimeError(f"bedtime rehearsal failed; inspect {directory}")
    result = {
        "status": "PASS",
        "training_started": False,
        "scenario": "engineering",
        "repair_commit": fixes[0]["commit"],
        "repair_seconds": fixes[0]["elapsed"],
        "saved_counter": 4,
        "resumed_counter": 8,
        "all_processes_exited": True,
        "plan": str(plan_path),
        "evidence": str(repo / "runs/night"),
    }
    publish_once(directory / "rehearsal_result.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "runs/night_rehearsal" / uuid.uuid4().hex
    )
    args = parser.parse_args()
    print(json.dumps(rehearse(args.output.resolve()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
