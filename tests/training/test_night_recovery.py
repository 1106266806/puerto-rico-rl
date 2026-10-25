"""Fault injection with real Git repos/processes; no training or historical writes."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts import training_process_safety as native
from scripts.night_process import run_tree
from scripts.night_recovery import RecoveryBlocked, Supervisor, digest, exclusive, load_plan, status
from scripts.night_rehearsal import prepare, rehearse

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="native Windows night supervision")


def change_plan(path: Path, **updates: Any) -> None:
    plan = json.loads(path.read_bytes())
    plan.update(updates)
    path.write_text(json.dumps(plan), encoding="utf-8")


def events(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(p.read_bytes()) for p in sorted((path.parent / "night/events").glob("*.json"))
    ]


def test_real_bedtime_rehearsal_and_completed_restart_is_noop(tmp_path: Path) -> None:
    result = rehearse(tmp_path / "bedtime")
    assert result["status"] == "PASS" and result["training_started"] is False
    path = Path(result["plan"])
    before = {p: p.read_bytes() for p in (path.parent / "toy").glob("*")}
    assert Supervisor(path).execute() == 0
    assert before == {p: p.read_bytes() for p in (path.parent / "toy").glob("*")}
    rows = events(path)
    assert [r["failure_kind"] for r in rows if r["kind"] == "FAILURE"] == ["ENGINEERING"]
    assert sum(r["kind"] == "REPAIR_STARTED" for r in rows) == 1
    assert rows[-1]["kind"] == "COMPLETE"


def test_transient_restores_without_source_commit_or_repair(tmp_path: Path) -> None:
    path = prepare(tmp_path / "transient", "transient")
    original = load_plan(path)["baseline_commit"]
    assert Supervisor(path).execute() == 0
    rows = events(path)
    assert rows[-1]["commit"] == original
    assert not any(r.get("role") == "repair" for r in rows)


def test_failed_repair_is_revalidated_and_continues_without_confirmation(tmp_path: Path) -> None:
    path = prepare(tmp_path / "retry", "validation_then_success")
    assert Supervisor(path).execute() == 0
    rows = events(path)
    assert [r["passed"] for r in rows if r["kind"] == "REPAIR_FINISHED"] == [False, True]
    assert rows[-1]["kind"] == "COMPLETE"


def test_new_evidence_directory_cannot_reset_authorized_night(tmp_path: Path) -> None:
    path = prepare(tmp_path / "registry")
    controller = Supervisor(path)
    controller.load_events()
    change_plan(path, evidence="runs/another_directory")
    with pytest.raises(RuntimeError, match="immutable evidence conflict"):
        Supervisor(path).execute()


def test_status_is_readonly_and_rejects_modified_chain(tmp_path: Path) -> None:
    path = prepare(tmp_path / "readonly")
    assert status(path)["status"] == "NOT_STARTED"
    assert not (path.parent / "night").exists()
    controller = Supervisor(path)
    controller.load_events()
    controller.event("BLOCKED", reason="fixture")
    before = {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in controller.root.rglob("*") if p.is_file()
    }
    assert status(path)["reason"] == "fixture"
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in controller.root.rglob("*") if p.is_file()
    }
    event_path = controller.root / "events/0000.json"
    row = json.loads(event_path.read_bytes())
    row["previous_sha256"] = "bad"
    event_path.write_text(json.dumps(row))
    with pytest.raises(RecoveryBlocked, match="journal chain"):
        status(path)


@pytest.mark.parametrize(
    "scenario,fragment,attempts",
    [
        ("unknown", "missing bound receipt", 0),
        ("integrity", "integrity/scientific", 0),
        ("scope", "protected input changed", 1),
        ("checkpoint", "missing bound receipt", 1),
        ("validation", "budget exhausted", 2),
        ("repeated", "budget exhausted", 2),
    ],
)
def test_fail_closed_and_no_budget_reset(
    tmp_path: Path, scenario: str, fragment: str, attempts: int
) -> None:
    path = prepare(tmp_path / scenario, scenario)
    # Repeated failure is transient; validate the corrected entry in its baseline.
    if scenario == "repeated":
        repo = path.parent.parent
        (repo / "scripts/entry.py").write_text(
            'RUN_DIRECTORY = "runs/toy"\n', encoding="utf-8", newline="\n"
        )
        subprocess.run(
            ["git", "commit", "-am", "test: valid transient source"],
            cwd=repo,
            check=True,
            capture_output=True,
            timeout=10,
        )
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, timeout=10)
        change_plan(path, baseline_commit=commit.decode().strip())
    assert Supervisor(path).execute() == 2
    rows = events(path)
    assert fragment in rows[-1]["reason"]
    assert sum(r["kind"] == "REPAIR_STARTED" for r in rows) == attempts
    assert not (path.parent / "toy/complete.json").exists()
    assert Supervisor(path).execute() == 2
    assert rows == events(path)


@pytest.mark.parametrize(
    "updates",
    [
        {"repair_seconds": 5401},
        {"max_attempts": 3},
        {"max_attempts": True},
        {"repair_seconds": float("nan")},
        {"hard_deadline": float("inf")},
        {"branch": "main"},
        {"branch": "release/test"},
        {"repair_files": ["src/puerto_rico/core/engine.py"]},
        {"repair_files": ["scripts/../science.json"]},
        {"repair_files": ["scripts/worker.py"]},
        {"evidence": "../elsewhere"},
    ],
)
def test_reject_invalid_plan_without_execution(tmp_path: Path, updates: dict[str, Any]) -> None:
    path = prepare(tmp_path / "plan")
    change_plan(path, **updates)
    with pytest.raises(RecoveryBlocked):
        load_plan(path)
    assert not (path.parent / "toy").exists()


def test_original_deadline_and_changed_plan_cannot_reset(tmp_path: Path) -> None:
    path = prepare(tmp_path / "expired")
    change_plan(path, work_deadline=time.time() - 1)
    assert Supervisor(path).execute() == 2
    assert "cutoff" in events(path)[-1]["reason"]
    change_plan(path, hard_deadline=time.time() + 500, work_deadline=time.time() + 490)
    with pytest.raises(RuntimeError, match="immutable evidence conflict"):
        Supervisor(path).execute()


def test_production_rejects_engineering_patch(tmp_path: Path) -> None:
    path = prepare(tmp_path / "production")
    change_plan(path, phase="PRODUCTION")
    assert Supervisor(path).execute() == 2
    assert "cannot hot-patch" in events(path)[-1]["reason"]
    assert not any(r.get("role") == "repair" for r in events(path))


def test_production_can_repair_explicitly_isolated_runtime_and_resume(tmp_path: Path) -> None:
    path = prepare(tmp_path / "isolated_runtime")
    change_plan(path, phase="PRODUCTION", production_repair_files=["scripts/entry.py"])
    science = path.parent.parent / "science.json"
    original = science.read_bytes()
    assert Supervisor(path).execute() == 0
    assert science.read_bytes() == original
    assert events(path)[-1]["kind"] == "COMPLETE"


def test_production_transient_recovery_does_not_need_source_edit_permission(tmp_path: Path) -> None:
    path = prepare(tmp_path / "production_transient", "transient")
    change_plan(path, phase="PRODUCTION")
    assert Supervisor(path).execute() == 0
    assert not any(r.get("role") == "repair" for r in events(path))


def test_dirty_and_staged_user_work_not_committed(tmp_path: Path) -> None:
    path = prepare(tmp_path / "dirty")
    repo = path.parent.parent
    (repo / "scripts/entry.py").write_text("USER_WORK = 1\n")
    subprocess.run(["git", "add", "scripts/entry.py"], cwd=repo, check=True, timeout=10)
    assert Supervisor(path).execute() == 2
    assert "staged work" in events(path)[-1]["reason"]
    assert (repo / "scripts/entry.py").read_text() == "USER_WORK = 1\n"


def test_untracked_user_work_preserved(tmp_path: Path) -> None:
    path = prepare(tmp_path / "user")
    repo = path.parent.parent
    (repo / "notes.txt").write_text("my notes\n")
    assert Supervisor(path).execute() == 0
    assert (repo / "notes.txt").read_text() == "my notes\n"
    assert (
        subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, timeout=10).strip()
        == b"?? notes.txt"
    )


def test_exclusive_lock_and_release_after_exception(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    with pytest.raises(ValueError):
        with exclusive(path):
            with pytest.raises(RecoveryBlocked, match="another supervisor"):
                with exclusive(path):
                    pytest.fail("double owner")
            raise ValueError("injected")
    with exclusive(path):
        pass


def test_incomplete_repair_is_not_forgotten_on_restart(tmp_path: Path) -> None:
    path = prepare(tmp_path / "interrupted")
    controller = Supervisor(path)
    controller.load_events()
    controller.event("START", inventory=controller.inventory())
    controller.event("REPAIR_STARTED", remaining_budget=1, repair_deadline=time.time() + 1)
    assert Supervisor(path).execute() == 2
    assert "interrupted repair" in events(path)[-1]["reason"]


def test_repair_budget_is_shared_and_timeout_leaves_evidence(tmp_path: Path) -> None:
    path = prepare(tmp_path / "slow", "repair_hang")
    change_plan(path, repair_seconds=2)
    before = digest(path)
    assert Supervisor(path).execute() == 2
    assert digest(path) == before
    rows = events(path)
    assert rows[-1]["error_type"] == "TimeoutError"
    repairs = list((path.parent / "night/commands").glob("repair_*/closed.json"))
    assert len(repairs) == 1 and json.loads(repairs[0].read_bytes())["all_job_processes_exited"]


def test_timeout_reaps_grandchild_and_preserves_sibling(tmp_path: Path) -> None:
    child_script = tmp_path / "fork.py"
    pid_path = tmp_path / "child_pid"
    child_script.write_text(
        "import subprocess,sys,time\nfrom pathlib import Path\n"
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'])\n"
        f"Path({str(pid_path)!r}).write_text(str(p.pid))\ntime.sleep(60)\n",
        encoding="utf-8",
    )
    sibling = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        with pytest.raises(TimeoutError):
            run_tree(
                [sys.executable, str(child_script)], tmp_path, tmp_path / "command", time.time() + 2
            )
        assert sibling.poll() is None
        assert native.identity(int(pid_path.read_text())) is None
        assert json.loads((tmp_path / "command/closed.json").read_bytes())[
            "all_job_processes_exited"
        ]
    finally:
        sibling.kill()
        sibling.wait(timeout=5)


def test_stages_share_budget_and_completed_work_is_not_repeated(tmp_path: Path) -> None:
    path = prepare(tmp_path / "stages")
    change_plan(
        path,
        stages=[
            {"id": "task", "phase": "PREPRODUCTION"},
            {"id": "report", "phase": "MAINTENANCE"},
            {"id": "archive", "phase": "MAINTENANCE"},
        ],
    )
    assert Supervisor(path).execute() == 2
    rows = events(path)
    assert "budget exhausted" in rows[-1]["reason"]
    assert [r["stage"] for r in rows if r["kind"] == "STAGE_FINISHED"] == ["task", "report"]
    assert sum(r["kind"] == "REPAIR_STARTED" for r in rows) == 2
    assert (path.parent / "toy/complete.json").exists()


def test_stages_cannot_reenter_preproduction(tmp_path: Path) -> None:
    path = prepare(tmp_path / "backwards")
    change_plan(
        path,
        stages=[
            {"id": "train", "phase": "PRODUCTION"},
            {"id": "fake_preflight", "phase": "PREPRODUCTION"},
        ],
    )
    with pytest.raises(RecoveryBlocked, match="backwards"):
        load_plan(path)


def test_stage_cutoff_cannot_be_extended(tmp_path: Path) -> None:
    path = prepare(tmp_path / "phase_cutoff")
    change_plan(
        path, stages=[{"id": "task", "phase": "PREPRODUCTION", "deadline": time.time() - 1}]
    )
    assert Supervisor(path).execute() == 2
    assert not (path.parent / "toy").exists()


def test_resume_later_stage_does_not_reapply_expired_completed_cutoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.night_recovery import GATES

    path = prepare(tmp_path / "later_stage")
    change_plan(
        path,
        stages=[
            {"id": "task", "phase": "PREPRODUCTION", "deadline": time.time() - 1},
            {"id": "report", "phase": "MAINTENANCE"},
        ],
    )
    controller = Supervisor(path)
    controller.load_events()
    controller.event("START", inventory=controller.inventory())
    controller.event("STAGE_FINISHED", stage="task", commit=controller.plan["baseline_commit"])
    resumed = Supervisor(path)
    calls: list[tuple[str, str]] = []

    def adapter(role: str) -> tuple[int, dict[str, Any]]:
        calls.append((resumed.stage["id"], role))
        return 0, {"status": "COMPLETE", "checks": dict.fromkeys(GATES.get(role, ()), True)}

    monkeypatch.setattr(resumed, "adapter", adapter)
    assert resumed.execute() == 0
    assert calls == [("report", "restore"), ("report", "task"), ("report", "restore")]


def test_interrupted_adapter_does_not_look_like_known_transient(tmp_path: Path) -> None:
    path = prepare(tmp_path / "unknown_interrupt")
    controller = Supervisor(path)
    controller.load_events()
    controller.event("START", inventory=controller.inventory())
    controller.event("ADAPTER_STARTED", role="task", stage="task")
    assert Supervisor(path).execute() == 2
    assert "unclassified adapter interruption" in events(path)[-1]["reason"]


def test_owner_death_closes_job_and_reaps_its_child(tmp_path: Path) -> None:
    # Unlike a command timeout, this kills the owner without running its finally.
    from scripts.night_rehearsal import ROOT

    pid_path = tmp_path / "child_pid"
    child_source = (
        "from pathlib import Path; import os,time; "
        f"Path({str(pid_path)!r}).write_text(str(os.getpid())); time.sleep(60)"
    )
    holder_source = (
        "from pathlib import Path; import sys,time; from scripts.night_process import run_tree; "
        f"run_tree([sys.executable,'-c',{child_source!r}],Path({str(ROOT)!r}),"
        f"Path({str(tmp_path / 'owned')!r}),time.time()+30)"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", holder_source], cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW
    )
    child_identity = None
    try:
        deadline = time.monotonic() + 15
        while not pid_path.exists() and holder.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert pid_path.exists()
        child_identity = native.identity(int(pid_path.read_text()))
        assert child_identity is not None
        holder.kill()
        holder.wait(timeout=5)
        deadline = time.monotonic() + 5
        while native.identity(child_identity.pid) == child_identity and time.monotonic() < deadline:
            time.sleep(0.05)
        assert native.identity(child_identity.pid) != child_identity
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=5)
        if child_identity is not None and native.identity(child_identity.pid) == child_identity:
            native.terminate(child_identity, time.time() + 2)
