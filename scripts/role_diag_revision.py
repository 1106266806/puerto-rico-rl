"""Pre-production JSON-wire comparison repair; preserve the original failed terminal."""

# ruff: noqa: E402
from __future__ import annotations

import ast
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import verify_exit

from scripts.role_diag_ops import CONTROL, cutoff, put


def method(source: str, name: str) -> str:
    return ast.dump(
        next(
            n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name
        ),
        include_attributes=False,
    )


def prepare() -> None:
    prior = CONTROL.parent
    if CONTROL.exists() or time.time() >= cutoff("10:40"):
        raise ValueError("used revision or cutoff")
    old = read(prior / "manifest.json")
    proof = verify_exit(
        [prior], [dict(path=str(prior / "controller.lock"), sha256=sha(prior / "controller.lock"))]
    )
    if proof["status"] != "PASS":
        raise ValueError("failed population still alive")
    failure = read(Path(old["primary"]) / "control/compute_status.json")
    if failure["status"] != "FAILED":
        raise ValueError("original failure not retained")
    original = subprocess.check_output(
        ["git", "show", "e89505d:scripts/role_diag_work.py"], cwd=ROOT
    ).decode("utf-8")
    current = (ROOT / "scripts/role_diag_work.py").read_text(encoding="utf-8")
    for name in ("load_model", "game", "block", "output", "frame_fingerprint"):
        if method(original, name) != method(current, name):
            raise ValueError("qualification computing function changed: " + name)
    qualification = read(Path(old["primary"]) / "control/qualification.json")
    checked(
        Path(old["backup"]) / "control/qualification.json",
        sha(Path(old["primary"]) / "control/qualification.json"),
    )
    for mode in ("argmax", "sample", "H_role", "H_other"):
        for table in ("T2", "T5"):
            rel = f"qualification/{mode}/{table}/00.json"
            for key in ("primary", "backup"):
                checked(Path(old[key]) / rel, sha(Path(old["primary"]) / rel))
            logs = list(
                (prior / f"commands/qualification_{mode}_{table}").glob("command_*/closed.json")
            )
            if (
                len(logs) != 1
                or read(logs[0])["exit_code"] != 0
                or not read(logs[0])["all_job_processes_exited"]
            ):
                raise ValueError("qualification native exit not proven")
    m = {
        **old,
        "primary": old["primary"] + "/rev02",
        "backup": old["backup"] + "/rev02",
        "created_at": time.time(),
        "revision": 2,
        "parent_revision_manifest_sha256": sha(prior / "manifest.json"),
    }
    publish(CONTROL / "manifest.json", m)
    put("control/manifest.json", m)
    put("control/qualification.json", qualification)
    put("control/state_selection.json", read(Path(old["primary"]) / "control/state_selection.json"))
    put(
        "control/inherited_history00.json",
        read(Path(old["primary"]) / "control/inherited_history00.json"),
    )
    put(
        "control/revision.json",
        dict(
            status="ENGINEERING_REQUALIFIED",
            at=time.time(),
            prior_exit=proof,
            original_failure_sha256=sha(Path(old["primary"]) / "control/compute_status.json"),
            cause=(
                "Engine scores use integer player keys; persisted JSON uses string keys. "
                "Canonical wire values, semantic actions and state hash were identical."
            ),
            root="role_diag_terminal_wire_comparison",
            attempts=1,
            windows_temp_access_inherited=8,
            windows_temp_access_new=1,
            windows_temp_access_total=9,
            qualification_inherited_games=32,
            qualification_unchanged_methods=True,
            prior_state_bank_failed_after_first_historical_trajectory=True,
            independent_diagnostic_historical_reconstructions=1,
            original_terminal_preserved=True,
            new_training_steps=0,
            optimizer_updates=0,
            no_change_to_model_experts_rng_scenes_or_thresholds=True,
        ),
    )
    print("REV02 registered; original FAILED retained; 32 qualifications inherited", flush=True)


if __name__ == "__main__":
    prepare()
