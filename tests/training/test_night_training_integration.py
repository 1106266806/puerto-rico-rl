"""Actual restore regressions; no collectors, PPO updates or experiments are run."""

from __future__ import annotations

import copy
import json
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from scripts import night_process
from scripts.audit_training_recovery import restore_copy
from scripts.night_recovery import Supervisor, digest, load_plan
from scripts.night_rehearsal import prepare
from scripts.night_resume import consume_resume, verify_resume, verify_task_runtime
from scripts.training_recovery_checks import validate_complete_payload

from puerto_rico.rl.ppo import require_torch
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state
from puerto_rico.rl.stage_f4 import capture_f4_rng_state, restore_f4_rng_state

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / "runs/ppo_baseline/stage_f33_f35_curriculum_confirmation"


@pytest.mark.parametrize("key", ["python", "numpy", "torch_cpu_b64"])
def test_missing_rng_never_silently_resumes_or_partially_mutates(key: str) -> None:
    before = capture_rng_state()
    damaged = copy.deepcopy(before)
    damaged.pop(key)
    with pytest.raises(ValueError, match="complete"):
        restore_rng_state(damaged)
    assert capture_rng_state() == before


def test_malformed_late_rng_does_not_mutate_earlier_streams() -> None:
    saved = capture_rng_state()
    random.random()
    before = capture_rng_state()
    saved["torch_cpu_b64"] = "invalid!"
    with pytest.raises(ValueError):
        restore_rng_state(saved)
    assert capture_rng_state() == before


@pytest.mark.parametrize("damage", ["missing", "short", "none"])
def test_active_environment_rng_must_be_complete(damage: str) -> None:
    lanes = [
        SimpleNamespace(env=SimpleNamespace(state=SimpleNamespace(rng=random.Random(i))))
        for i in range(4)
    ]
    before = capture_f4_rng_state(lanes)
    saved = copy.deepcopy(before)
    if damage == "missing":
        saved.pop("environment_rng")
    elif damage == "short":
        saved["environment_rng"].pop()
    else:
        saved["environment_rng"][0] = None
    with pytest.raises(ValueError):
        restore_f4_rng_state(saved, lanes)
    assert capture_f4_rng_state(lanes) == before


def test_all_rng_next_values_exact() -> None:
    state = capture_rng_state()

    def draw() -> tuple[Any, ...]:
        return random.random(), np.random.random(), require_torch().rand(4).tolist()

    expected = draw()
    restore_rng_state(state)
    assert draw() == expected


def checkpoint(run_id: str, update: int = 256) -> tuple[Path, str, int]:
    path = HISTORY / "formal" / run_id / "latest.json"
    if not path.exists():
        pytest.skip("local historical checkpoint unavailable; no training fixture is generated")
    pointer = json.loads(path.read_bytes())["current"]
    if update != 256:
        receipt = json.loads((path.parent / "receipts" / f"update_{update:06d}.json").read_bytes())
        pointer = {
            "relative_path": f"milestone_{update * 2048:09d}.pt",
            "sha256": receipt["sha256"],
        }
    seed = json.loads((HISTORY / "seed_manifest.json").read_bytes())
    return (
        path.parent / pointer["relative_path"],
        pointer["sha256"].lower(),
        seed["namespaces"]["TRAIN_s0"]["count"],
    )


@pytest.mark.parametrize("run_id", ["s0B", "s0C"])
def test_real_checkpoint_restores_all_components_without_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run_id: str
) -> None:
    from scripts import train_stage_f34 as runner
    from scripts.f34_curriculum import BalancedPPORollout
    from scripts.stage_f24 import F24PPORollout

    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("no training permitted during recovery review")

    monkeypatch.setattr(require_torch().optim.Adam, "step", forbidden)
    monkeypatch.setattr(F24PPORollout, "collect", forbidden)
    monkeypatch.setattr(BalancedPPORollout, "collect", forbidden)
    monkeypatch.setattr(runner, "execute_one_update", forbidden)
    path, sha, namespace = checkpoint(run_id)
    copy_path = tmp_path / "copy.pt"
    shutil.copyfile(path, copy_path)
    first = restore_copy(copy_path, sha, namespace)
    second = restore_copy(copy_path, sha, namespace)
    assert first == second
    assert first["updates"] == 256 and first["training_updates_executed"] == 0
    assert digest(path) == sha == digest(copy_path)


@pytest.mark.parametrize("damage", ["rng", "adam", "moment", "cursor", "telemetry"])
def test_real_payload_rejects_incomplete_state(damage: str) -> None:
    path, sha, _ = checkpoint("s0B")
    assert digest(path) == sha
    payload = require_torch().load(path, map_location="cpu", weights_only=False)
    if damage == "rng":
        payload["stage_f24_state"]["collector_state"]["rng_state"].pop("python")
    elif damage == "adam":
        payload["optimizer_state"]["state"] = {}
    elif damage == "moment":
        next(iter(payload["optimizer_state"]["state"].values())).pop("exp_avg")
    elif damage == "cursor":
        payload["episode_cursor"] += 1
    else:
        payload["stage_f24_state"]["telemetry"]["completed_games"] += 1
    with pytest.raises(ValueError):
        validate_complete_payload(payload)


def test_resume_receipt_is_bound_to_current_plan_stage_and_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = tmp_path / "state.pt"
    artifact.write_bytes(b"fixture")
    resume = {"artifacts": {"state.pt": digest(artifact)}, "cursor": {"run": 2048}}
    row = {"plan_sha256": "plan", "stage": "train", "resume": resume}
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps(row))
    for key, value in {
        "NIGHT_RESTORE_RECEIPT": str(receipt),
        "NIGHT_RESTORE_SHA256": digest(receipt),
        "NIGHT_PLAN_SHA256": "plan",
        "NIGHT_STAGE": "train",
        "NIGHT_DEADLINE": str(time.time() + 60),
    }.items():
        monkeypatch.setenv(key, value)
    assert consume_resume(tmp_path)[1] == resume
    artifact.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="artifact"):
        consume_resume(tmp_path)
    with pytest.raises(ValueError, match="artifacts"):
        verify_resume(tmp_path, {})


def test_supervisor_rejects_task_that_ignores_verified_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = tmp_path / "checkpoint.pt"
    artifact.write_bytes(b"committed state")
    restore = tmp_path / "restore.json"
    restore.write_text('{"verified":"domain gate"}')
    directory = tmp_path / "task_token"
    directory.mkdir()
    (directory / "receipt.json").write_text(
        json.dumps({"plan_sha256": "bound-plan", "token": "task_token", "status": "COMPLETE"})
    )
    controller = object.__new__(Supervisor)
    controller.plan = {"workload": "TRAINING", "commands": {"task": ["fixture"]}}
    controller.repo, controller.sha = tmp_path, "bound-plan"
    controller.stage = {"id": "train"}
    controller.restore_receipt, controller.restore_sha = restore, digest(restore)
    controller.resume = {"artifacts": {"checkpoint.pt": digest(artifact)}, "cursor": {"run": 2048}}
    monkeypatch.setattr(controller, "protected", lambda: None)
    monkeypatch.setattr(controller, "event", lambda *args, **kwargs: None)
    monkeypatch.setattr(controller, "command", lambda *args: (0, directory))
    with pytest.raises(RuntimeError, match="did not consume"):
        controller.adapter("task")


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows jobs")
@pytest.mark.parametrize("corrupt", [False, True])
def test_real_process_repair_and_resume_from_actual_checkpoint(
    tmp_path: Path, corrupt: bool
) -> None:
    path, sha, count = checkpoint("s0B", 32)
    plan_path = prepare(tmp_path / "real", seconds=240)
    plan = load_plan(plan_path)
    repo = Path(plan["repository"])
    shutil.copyfile(path, repo / "runs/checkpoint.pt")
    expected = restore_copy(repo / "runs/checkpoint.pt", sha, count)
    (repo / "scripts/worker.py").write_bytes(
        (ROOT / "scripts/night_training_rehearsal_worker.py").read_bytes()
    )
    fixture = {
        "implementation": str(ROOT),
        "checkpoint_sha256": sha,
        "namespace_count": count,
        "expected": expected,
        "corrupt_during_repair": corrupt,
        "implementation_hashes": {
            str(p.relative_to(ROOT)).replace("\\", "/"): digest(p)
            for base in (ROOT / "scripts", ROOT / "src")
            for p in base.rglob("*.py")
        },
    }
    (repo / "fixture.json").write_text(json.dumps(fixture), encoding="utf-8")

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

    (repo / "window.json").write_text(
        json.dumps({"stop_at": plan["hard_deadline"], "compute_finish_at": plan["work_deadline"]})
    )
    git("add", "scripts/worker.py", "fixture.json", "window.json")
    git("commit", "-m", "test: bind real recovery fixture without training")
    plan.update(
        workload="TRAINING",
        training_window_file="window.json",
        phase="PRODUCTION",
        stages=[{"id": "task", "phase": "PRODUCTION"}],
        production_repair_files=["scripts/entry.py"],
        baseline_commit=git("rev-parse", "HEAD"),
        command_seconds=40,
        repair_seconds=150,
    )
    plan["protected_files"].update(
        {name: digest(repo / name) for name in ("scripts/worker.py", "fixture.json", "window.json")}
    )
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    code = night_process.run_tree(
        [sys.executable, str(ROOT / "scripts/night_recovery.py"), "run", str(plan_path)],
        ROOT,
        tmp_path / "owner",
        plan["hard_deadline"],
    )
    rows = [json.loads(p.read_bytes()) for p in sorted((repo / "runs/night/events").glob("*.json"))]
    if corrupt:
        assert code == 2 and rows[-1]["kind"] == "BLOCKED"
        assert "resume artifact" in rows[-1]["reason"]
        assert not (repo / "runs/resumed.json").exists()
    else:
        assert code == 0 and rows[-1]["kind"] == "COMPLETE"
        assert json.loads((repo / "runs/first_restored.json").read_bytes()) == expected
        assert json.loads((repo / "runs/resumed.json").read_bytes()) == expected
        assert sum(r["kind"] == "REPAIR_FINISHED" for r in rows) == 1
        assert git("rev-parse", "HEAD") != plan["baseline_commit"]
        assert Supervisor(plan_path).execute() == 0  # No duplicate task publication.
    assert digest(path) == sha


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows jobs")
def test_cutoff_during_suspended_start_never_executes_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = night_process.publish_once
    deadline = time.time() + 0.5

    def slow_publish(path: Path, value: Any) -> None:
        original(path, value)
        if path.name == "launch.json":
            time.sleep(max(0, deadline - time.time()) + 0.03)

    monkeypatch.setattr(night_process, "publish_once", slow_publish)
    with pytest.raises(TimeoutError, match="before resume"):
        night_process.run_tree(
            [sys.executable, "-c", "from pathlib import Path; Path('ran').touch()"],
            tmp_path,
            tmp_path / "command",
            deadline,
        )
    assert not (tmp_path / "ran").exists()
    assert (tmp_path / "command/closed.json").exists()


def test_historical_closed_window_cannot_resume() -> None:
    from scripts import train_stage_f34 as runner

    if not HISTORY.exists():
        pytest.skip("historical evidence unavailable")
    with pytest.raises(runner.NeedsHandoff, match="cannot create a new window"):
        runner.ensure_window(HISTORY, None, True)


def test_worker_can_advance_only_along_the_admitted_receipt_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = tmp_path / "formal/s0B"
    (run / "checkpoints").mkdir(parents=True)
    (run / "receipts").mkdir()
    checkpoint_path = run / "checkpoints/update_000002.pt"
    checkpoint_path.write_bytes(b"new generation")
    prior = run / "receipts/update_000001.json"
    prior.write_text('{"fixture":"initial committed receipt"}')
    anchor = digest(prior)
    following = run / "receipts/update_000002.json"
    following.write_text(
        json.dumps(
            {
                "update_count": 2,
                "added_samples": 4096,
                "previous_receipt_sha256": anchor.upper(),
                "sha256": digest(checkpoint_path).upper(),
            }
        )
    )
    row = {
        "plan_sha256": "plan",
        "stage": "train",
        "resume": {
            "artifacts": {"old_checkpoint_pruned_after_progress": "not_reread"},
            "cursor": {"s0B": {"added_samples": 2048, "updates": 1, "receipt_sha256": anchor}},
        },
    }
    admission = tmp_path / "restore.json"
    admission.write_text(json.dumps(row))
    for name, value in {
        "NIGHT_WORKLOAD": "TRAINING",
        "NIGHT_RESTORE_RECEIPT": str(admission),
        "NIGHT_RESTORE_SHA256": digest(admission),
        "NIGHT_PLAN_SHA256": "plan",
        "NIGHT_STAGE": "train",
        "NIGHT_DEADLINE": str(time.time() + 60),
    }.items():
        monkeypatch.setenv(name, value)
    verify_task_runtime(tmp_path, "s0B", checkpoint_path, 4096, 2)
    following.write_text(following.read_text().replace(anchor.upper(), "0" * 64))
    with pytest.raises(ValueError, match="not descended"):
        verify_task_runtime(tmp_path, "s0B", checkpoint_path, 4096, 2)
    with pytest.raises(ValueError, match="different committed cursor"):
        verify_task_runtime(tmp_path, "s0B", None, 0, 0)
    monkeypatch.setenv("NIGHT_DEADLINE", "1")
    with pytest.raises(TimeoutError, match="cutoff"):
        verify_task_runtime(tmp_path, "s0B", checkpoint_path, 4096, 2)


def test_actual_generation_store_reconciles_without_duplicate_commit(tmp_path: Path) -> None:
    from scripts.stage_f34 import GenerationStore, RecoveryIdentity

    path, sha, _ = checkpoint("s0B")
    run = path.parent.parent
    pointer = json.loads((run / "latest.json").read_bytes())
    for entry in (pointer["current"], pointer["previous"]):
        destination = tmp_path / entry["relative_path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(run / entry["relative_path"], destination)
    (tmp_path / "latest.json").write_bytes((run / "latest.json").read_bytes())
    (tmp_path / "receipts").mkdir()
    receipt_name = "receipts/update_000256.json"
    shutil.copyfile(run / receipt_name, tmp_path / receipt_name)
    payload = require_torch().load(path, map_location="cpu", weights_only=False)
    store = GenerationStore(
        tmp_path, RecoveryIdentity(**payload["stage_f24_state"]["recovery_identity"])
    )
    first = store.reconcile()
    assert store.reconcile() == first
    assert store.committed_samples() == 524288
    with pytest.raises(ValueError, match="already committed"):
        store.commit(payload, dict(payload["stage_f24_state"]["commit_receipt"]), time.time() + 10)
    assert digest(store.committed_checkpoint()) == sha
    assert digest(path) == sha


@pytest.mark.skipif(sys.platform != "win32", reason="fixture uses native publication")
@pytest.mark.parametrize("field", ["hard_deadline", "work_deadline"])
def test_training_plan_cannot_extend_original_window(tmp_path: Path, field: str) -> None:
    path = prepare(tmp_path / "window")
    plan = load_plan(path)
    repo = Path(plan["repository"])
    window = {"stop_at": plan["hard_deadline"], "compute_finish_at": plan["work_deadline"]}
    window["stop_at" if field == "hard_deadline" else "compute_finish_at"] -= 1
    (repo / "window.json").write_text(json.dumps(window))
    plan.update(
        workload="TRAINING",
        training_window_file="window.json",
        phase="PRODUCTION",
        stages=[{"id": "train", "phase": "PRODUCTION"}],
    )
    plan["protected_files"]["window.json"] = digest(repo / "window.json")
    path.write_text(json.dumps(plan))
    with pytest.raises(RuntimeError, match="extends original"):
        load_plan(path)
