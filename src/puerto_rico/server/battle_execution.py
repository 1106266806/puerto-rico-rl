"""Identify the actual source needed to reconstruct a local v2 game.

The worktree commit is not enough: a developer can start a dirty checkout.
This hashes only game/recovery/inference dependencies, never experiment files.
"""

import hashlib
from pathlib import Path
from typing import Any

from puerto_rico.server.session_journal import digest


def execution_identity() -> dict[str, Any]:
    """Return a path-independent identity for v2's frozen execution semantics."""
    package = Path(__file__).resolve().parents[1]
    files = sorted((package / "core").rglob("*.py"))
    files += [package / "rl" / name for name in ("env.py", "action_codec.py", "observation.py")]
    files += [
        package / "server" / name
        for name in (
            "battle_execution.py",
            "battle_session.py",
            "battle_allocation.py",
            "battle_display.py",
            "corrections.py",
            "session_journal.py",
            "human_session.py",
            "frozen_policy.py",
            "model_registry.py",
            "windows_lpac.py",
            "isolated_policy_worker.py",
            "isolated_windows_events.py",
        )
    ]
    sources = {
        path.relative_to(package).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }
    return {
        "contract": "local_battle_execution_v1",
        "source_sha256": digest(sources),
        "modules": sources,
    }
