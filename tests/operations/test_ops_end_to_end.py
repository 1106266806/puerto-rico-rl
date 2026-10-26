"""Real interrupted games and two process windows with inherited repair use."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import torch
from ops_reliability.assets import copy_verified, inherit_committed, verify_transaction
from ops_reliability.common import PRIMARY, ROOT, bound_environment, publish, read, sha
from ops_reliability.control import prepare_repository
from ops_reliability.entry import source_inventory
from ops_reliability.evaluation import replay_game
from ops_reliability.training import decoded_state, equal, progress
from scripts.night_process import run_tree


def inputs(repository: Path, mirror: Path) -> None:
    for name in ("f21.pt", "ppo_config.json"):
        copy_verified(PRIMARY / "inputs" / name, repository / "inputs" / name)
        copy_verified(repository / "inputs" / name, mirror / "inputs" / name)


def run_python(code: str, args: list[str], directory: Path, seconds: float = 180) -> int:
    return run_tree(
        [sys.executable, "-X", "utf8", "-B", "-c", code, *args],
        ROOT,
        directory,
        time.time() + seconds,
        bound_environment(),
    )


def test_true_game_commit_crashes_and_recovery(tmp_path: Path) -> None:
    primary, backup = tmp_path / "data", tmp_path / "backup"
    inputs(primary, backup)
    code = (
        "from pathlib import Path;import sys;"
        "from ops_reliability.evaluation import transaction;"
        "transaction('f21','strategic',0,primary=Path(sys.argv[1]),backup=Path(sys.argv[2]),"
        "namespace=sys.argv[3],fail_at=sys.argv[4])"
    )
    assert run_python(code, [str(primary), str(backup), "oracle", ""], tmp_path / "oracle") == 0
    for fault in ("before_commit", "after_commit"):
        arguments = [str(primary), str(backup), fault, fault]
        assert run_python(code, arguments, tmp_path / (fault + "_failure")) == 1
        directory = primary / "runs" / fault / "f21_strategic_000"
        assert (directory / "receipt.json").exists() == (fault == "after_commit")
        previous = (
            sha(directory / "receipt.json") if (directory / "receipt.json").exists() else None
        )
        assert run_python(code, [*arguments[:3], ""], tmp_path / (fault + "_restore")) == 0
        if previous is not None:
            assert sha(directory / "receipt.json") == previous
        actual = verify_transaction(directory, primary_root=primary, backup_root=backup)
        oracle_dir = primary / "runs/oracle/f21_strategic_000"
        oracle = verify_transaction(oracle_dir, primary_root=primary, backup_root=backup)
        expected = read(oracle_dir / oracle["identity"]["data_file"])
        assert read(directory / actual["identity"]["data_file"]) == expected
    from ops_reliability.common import Lease

    for row in expected["rows"]:
        replay_game(row, Lease(30))


def test_two_real_windows_preserve_counter_state_and_repair_budget(tmp_path: Path) -> None:
    source_manifest = tmp_path / "manifest.json"
    publish(
        source_manifest,
        {
            "protocol": "OPS_RELIABILITY_01",
            "source_hashes": source_inventory(),
            "qualification_status": "DEVELOPMENT",
        },
    )
    a, a_backup = tmp_path / "A", tmp_path / "A_backup"
    inputs(a, a_backup)
    plan_a = prepare_repository(
        a,
        a_backup,
        source_manifest,
        sha(source_manifest),
        [
            {
                "id": "segment_a",
                "kind": "fault_train",
                "replicate": 0,
                "case": "same_science",
                "target": 1,
                "fault_after": 1,
            }
        ],
        mode="qualification_window_a",
        ready_value=False,
        cutoff=time.time() + 180,
    )
    code = (
        "from pathlib import Path;import sys;from scripts.night_recovery import Supervisor;"
        "raise SystemExit(Supervisor(Path(sys.argv[1])).execute())"
    )
    assert run_python(code, [str(plan_a)], tmp_path / "A_process") == 0
    assert read(tmp_path / "A_process/closed.json")["all_job_processes_exited"]
    a_window_sha = sha(a / "window.json")
    a_plan_sha = sha(plan_a)
    a_events = [read(p) for p in sorted((a / "runs/night/events").glob("*.json"))]
    a_repairs = [r for r in a_events if r["kind"] == "REPAIR_FINISHED"]
    assert len(a_repairs) == 1 and a_repairs[0]["passed"]
    assert a_events[-1]["kind"] == "COMPLETE"
    a_event_hashes = {p.name: sha(p) for p in (a / "runs/night/events").glob("*.json")}
    b, b_backup = tmp_path / "B", tmp_path / "B_backup"
    inputs(b, b_backup)
    inherit_committed(a, a_backup, b, b_backup)
    inherited = {
        "parent_plan_sha256": a_plan_sha,
        "parent_window_sha256": a_window_sha,
        "used_attempts": 1,
        "used_seconds": a_repairs[0]["elapsed"],
        "remaining_attempts": 1,
        "repository": str(a),
        "exit_receipt": str(tmp_path / "A_process/closed.json"),
        "exit_sha256": sha(tmp_path / "A_process/closed.json"),
        "parent_final_event_sha256": sha(a / "runs/night/events" / f"{len(a_events) - 1:04}.json"),
    }
    plan_b = prepare_repository(
        b,
        b_backup,
        source_manifest,
        sha(source_manifest),
        [{"id": "segment_b", "kind": "train", "replicate": 0, "case": "same_science", "target": 2}],
        mode="qualification_window_b",
        ready_value=False,
        cutoff=time.time() + 180,
        seconds=5400 - a_repairs[0]["elapsed"],
        max_attempts=1,
        parent_window=inherited,
    )
    assert read(plan_b)["max_attempts"] == 1
    assert run_python(code, [str(plan_b)], tmp_path / "B_process") == 0
    assert read(tmp_path / "B_process/closed.json")["all_job_processes_exited"]
    assert progress(b / "runs/training/same_science", b, b_backup)[0] == 2
    b_events = [read(p) for p in sorted((b / "runs/night/events").glob("*.json"))]
    assert len([r for r in b_events if r["kind"] == "REPAIR_FINISHED"]) == 1
    assert sha(a / "window.json") == a_window_sha and sha(plan_a) == a_plan_sha
    assert {p.name: sha(p) for p in (a / "runs/night/events").glob("*.json")} == a_event_hashes
    # Same final scientific state as an uninterrupted run, not just matching counters.
    oracle, oracle_backup = tmp_path / "oracle", tmp_path / "oracle_backup"
    inputs(oracle, oracle_backup)
    train_code = (
        "from pathlib import Path;import sys;from ops_reliability.training import run_training;"
        "a=Path(sys.argv[1]);b=Path(sys.argv[2]);"
        "run_training(a/'runs/training/same_science',0,2,primary=a,backup=b)"
    )
    assert (
        run_python(train_code, [str(oracle), str(oracle_backup)], tmp_path / "oracle_process") == 0
    )
    _, p = progress(b / "runs/training/same_science", b, b_backup)
    _, q = progress(oracle / "runs/training/same_science", oracle, oracle_backup)
    assert p is not None and q is not None
    equal(
        decoded_state(torch.load(p, map_location="cpu", weights_only=False)),
        decoded_state(torch.load(q, map_location="cpu", weights_only=False)),
    )
    assert os.path.exists(a / "runs/night/events")


def test_real_expert_table_for_both_focal_policies(tmp_path: Path) -> None:
    primary, backup = tmp_path / "data", tmp_path / "backup"
    inputs(primary, backup)
    code = (
        "from pathlib import Path;import sys;from ops_reliability.evaluation import transaction;"
        "transaction(sys.argv[3],'experts',1,primary=Path(sys.argv[1]),backup=Path(sys.argv[2]))"
    )
    for policy in ("f21", "strategic"):
        assert run_python(code, [str(primary), str(backup), policy], tmp_path / policy) == 0
        directory = primary / "runs/evaluation" / f"{policy}_experts_001"
        receipt = verify_transaction(directory, primary_root=primary, backup_root=backup)
        rows = read(directory / receipt["identity"]["data_file"])["rows"]
        assert [r["seat"] for r in rows] == list(range(4))
        assert all(r["table"] == "experts" and r["policy"] == policy for r in rows)


def test_relative_manifest_survives_actual_asset_working_directory(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    publish(
        manifest,
        {
            "protocol": "OPS_RELIABILITY_01",
            "source_hashes": source_inventory(),
            "qualification_status": "DEVELOPMENT",
        },
    )
    repository, backup = tmp_path / "asset_cwd", tmp_path / "asset_backup"
    inputs(repository, backup)
    relative = Path(os.path.relpath(manifest, Path.cwd()))
    assert not relative.is_absolute()
    plan = prepare_repository(
        repository,
        backup,
        relative,
        sha(manifest),
        [{"id": "relative_path", "kind": "train", "replicate": 0, "case": "path", "target": 1}],
        mode="qualification_relative_path",
        cutoff=time.time() + 180,
    )
    frozen = read(repository / "ops_control.json")
    assert frozen["manifest"] == str(manifest.resolve())
    code = (
        "from pathlib import Path;import sys;from scripts.night_recovery import Supervisor;"
        "raise SystemExit(Supervisor(Path(sys.argv[1])).execute())"
    )
    assert run_python(code, [str(plan)], tmp_path / "actual_changed_cwd") == 0
    assert progress(repository / "runs/training/path", repository, backup)[0] == 1
    assert read(tmp_path / "actual_changed_cwd/closed.json")["all_job_processes_exited"]
