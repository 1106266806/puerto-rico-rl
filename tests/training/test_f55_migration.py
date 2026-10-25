"""Real migration inventory, provenance and bound child-entry regression."""

from __future__ import annotations

import copy
import os
import sys
import time
import uuid
from pathlib import Path

import pytest
from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE
from scripts.f55_migration import (
    BINDING_SHA,
    EVIDENCE,
    OLD,
    PATCHED,
    complete_inventory,
    derive_binding,
    read,
    retained,
    sha,
    verify_migrated_source,
    verify_original,
)
from scripts.f55_native import run_command
from scripts.f55_protocol import verify_source


def test_original_qualification_and_failure_evidence_retained():
    result = retained()
    assert result["q1_tests"] == 1820 and result["q1_events"] == 5460
    assert result["bank_games"] == 512 and result["pilot_samples"] == 196608
    assert result["old_cal_committed_transactions"] == 0
    assert not result["new_entry_qualified_by_old_Q1"]


def test_migration_preserves_all_non_gate_algorithms():
    source = verify_original()
    changed = {name for name, h in source["files"].items() if sha(WORKSPACE / name) != h}
    assert changed == PATCHED


def test_complete_source_set_includes_night_and_control_packages():
    names = set(complete_inventory())
    assert {
        "scripts/night_recovery.py",
        "scripts/night_resume.py",
        "scripts/f55_migration.py",
        "scripts/f55_migration_rehearsal.py",
        "f55_night_preparation/adapter.py",
        "f55_migration_bootstrap.py",
    } <= names
    assert len(names) > 733
    verify_source()


@pytest.mark.parametrize(
    "fault",
    [
        "missing_source",
        "extra_source",
        "source_hash",
        "missing_artifact",
        "extra_artifact",
        "artifact_hash",
        "old_identity",
        "runtime",
    ],
)
def test_migration_keeps_strict_complete_set_and_hash_rejection(fault):
    value = copy.deepcopy(read(RUN_ROOT / "source_manifest.json"))
    if fault == "missing_source":
        value["files"].pop(next(iter(value["files"])))
    elif fault == "extra_source":
        value["files"]["scripts/not_qualified.py"] = "0" * 64
    elif fault == "source_hash":
        value["files"][next(iter(value["files"]))] = "0" * 64
    elif fault == "missing_artifact":
        value["artifacts"].pop(next(iter(value["artifacts"])))
    elif fault == "extra_artifact":
        value["artifacts"]["runs/unqualified.json"] = "0" * 64
    elif fault == "artifact_hash":
        value["artifacts"][next(iter(value["artifacts"]))] = "0" * 64
    elif fault == "old_identity":
        value["original_source_sha256"] = "0" * 64
    else:
        value["runtime"]["python"] = "unqualified"
    with pytest.raises(ValueError):
        verify_migrated_source(value, sha(RUN_ROOT / "source_manifest.json"))


def test_absolute_routes_relocated_without_mutating_old_binding():
    path = EVIDENCE / "original_binding_manifest.json"
    original = read(path)
    before = sha(path)
    derived = derive_binding(original)
    assert sha(path) == before == BINDING_SHA
    assert derived["current_root"] == str(WORKSPACE)
    for row in derived["modules"].values():
        if "path" in row:
            assert not Path(row["path"]).resolve().is_relative_to(OLD.resolve())
    assert Path(derived["modules"]["scripts.f55_context"]["path"]).parent.parent == WORKSPACE


@pytest.mark.parametrize("fault", ["none", "source_literal", "binding_literal", "root", "formal"])
def test_real_bound_bootstrap_child(fault):
    source = sha(RUN_ROOT / "source_manifest.json")
    binding = sha(ENGINEERING / "source_binding_manifest.json")
    root = str(WORKSPACE) if fault != "root" else str(OLD)
    command = [
        sys.executable,
        "-I",
        "-B",
        str(WORKSPACE / "f55_migration_bootstrap.py"),
        root,
        ("0" * 64 if fault == "source_literal" else source),
        ("0" * 64 if fault == "binding_literal" else binding),
        "scripts.f55_migration",
        ("formal" if fault == "formal" else "verify"),
    ]
    label = "migration_boot_" + fault + "_" + uuid.uuid4().hex
    if fault == "none":
        run_command(command, label, time.time() + 120, dict(os.environ))
    else:
        with pytest.raises(RuntimeError, match="ordinary command failure"):
            run_command(command, label, time.time() + 120, dict(os.environ))
    receipt = read(ENGINEERING / "commands" / label / "exit.json")
    assert receipt["exit_kind"] == "NATIVE_NORMAL_EXIT"
    assert (receipt["returncode"] == 0) == (fault == "none")


def test_stale_failed_cal_manifest_not_reissued():
    assert not (RUN_ROOT / "cal_task_manifest.json").exists()
    assert (OLD / "runs/ppo_baseline/stage_f55s_lease_recovery/cal_task_manifest.json").is_file()


def test_actual_engineering_root_and_foreign_root_guard():
    from scripts.f55_migration_rehearsal import CASE_ROOT
    from scripts.f55_training import guard_root_stage

    guard_root_stage(CASE_ROOT / "continuous", "INSTRUMENT")
    with pytest.raises(ValueError):
        guard_root_stage(EVIDENCE / "foreign", "INSTRUMENT")


def test_real_opponent_pickle_memo_changes_without_changing_policy_state():
    import pickle

    from scripts.f55_migration_rehearsal import decoded_opponents
    from scripts.train_stage_f20 import _digest

    from puerto_rico.rl.ppo import require_torch

    path = ENGINEERING / "migration01/rehearsal01/resumed/instrument/s0U"
    pointer = read(path / "latest.json")
    payload = require_torch().load(
        path / pointer["current"]["relative_path"], map_location="cpu", weights_only=False
    )
    saved = payload["stage_f24_state"]["opponents"]
    repickled = [
        {
            seat: {
                **row,
                "state": pickle.dumps(pickle.loads(row["state"]), protocol=pickle.HIGHEST_PROTOCOL)
                if row["state"] is not None
                else None,
            }
            for seat, row in lane.items()
        }
        for lane in saved
    ]
    assert _digest(saved) != _digest(repickled)
    assert _digest(decoded_opponents(saved)) == _digest(decoded_opponents(repickled))
    changed = decoded_opponents(saved)
    first = next(
        row["state"] for lane in changed for row in lane.values() if row["state"] is not None
    )
    first.last_explanation = {"deliberate": "wrong policy state"}
    assert _digest(changed) != _digest(decoded_opponents(saved))


def test_real_ready_publication_requires_unique_attempt_paths():
    from scripts.f55_migration_rehearsal import CASE_ROOT, worker_progress
    from scripts.f55_training import FileChannel

    first = worker_progress(CASE_ROOT / "continuous", "s0U", 4096)
    second = worker_progress(CASE_ROOT / "continuous", "s0U", 4096)
    assert first != second
    channel = FileChannel(first)
    channel.send({"status": "READY", "engineering_only": True})
    ready = first.with_suffix(".ready.json")
    before = ready.read_bytes()
    with pytest.raises(FileExistsError):
        channel.send({"status": "READY", "engineering_only": True})
    assert ready.read_bytes() == before
    FileChannel(second).send({"status": "READY", "engineering_only": True})
    assert second.with_suffix(".ready.json").is_file()


def test_changed_archive_is_pinned_to_authenticated_frozen_source():
    import hashlib

    original = read(EVIDENCE / "original_binding_manifest.json")
    frozen = read(EVIDENCE / "original_source_manifest.json")["files"]
    routed = derive_binding(original)
    changed = set()
    for name, row in original["modules"].items():
        if row.get("authority") != "ARCHIVE_READ_ONLY" or sha(Path(row["path"])) == row["sha256"]:
            continue
        selected = routed["modules"][name]
        relative = Path(selected["path"]).relative_to(WORKSPACE)
        assert selected["authority"] == "MIGRATED_AUTHENTICATED_FROZEN_SOURCE"
        assert selected["sha256"] == frozen[relative.as_posix()]
        raw = Path(selected["path"]).read_bytes()
        lf = raw.replace(b"\r\n", b"\n")
        assert row["sha256"] in {
            hashlib.sha256(data).hexdigest().upper()
            for data in (raw, lf, lf.replace(b"\n", b"\r\n"))
        }
        changed.add(name)
    assert changed == {
        "puerto_rico.rl.stage_f",
        "puerto_rico.rl.stage_f4",
        "scripts.stage_f34",
        "scripts.train_stage_f34",
    }
