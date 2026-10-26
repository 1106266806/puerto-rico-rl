"""Real Windows process/Git recovery policy tests, without training or old-run changes."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts.night_process import run_tree
from scripts.night_recovery import RecoveryBlocked, Supervisor, digest, load_plan, status
from scripts.night_recovery_v2 import check_attempt
from scripts.night_rehearsal import prepare

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="native Windows process jobs")

WORKER = r"""
import hashlib, json, os, random, sys
from pathlib import Path

role = sys.argv[1]
scenario = json.loads(Path("scenario.json").read_text())["scenario"]
root = Path("runs/policy")
root.mkdir(parents=True, exist_ok=True)
stage = os.environ["NIGHT_STAGE"]
plan = json.loads(Path(os.environ["NIGHT_PLAN"]).read_bytes())
receipt = {"plan_sha256": os.environ["NIGHT_PLAN_SHA256"], "token": os.environ["NIGHT_TOKEN"]}
state = root / "state.json"
expected = [random.Random(92 + i).randrange(1000000) for i in range(8)]
if state.exists():
    assert json.loads(state.read_text()) == expected
else:
    state.write_text(json.dumps(expected))
count_path = root / "repairs.json"
count = json.loads(count_path.read_text()) if count_path.exists() else 0
fixed = Path("scripts/entry.py").read_text() == 'RUN_DIRECTORY = "runs/toy"\n'
code = 0
if role == "restore":
    if scenario in ("startup", "training_startup") and not fixed:
        Path("wrong/startup-input.json").read_bytes()  # actual failure before any receipt
    receipt["checks"] = dict.fromkeys(("inputs_verified", "complete_state_verified",
        "source_compatible", "counters_verified", "no_duplicate_work", "processes_stopped"), True)
elif role == "task":
    if plan.get("workload") == "TRAINING":
        restore = Path(os.environ["NIGHT_RESTORE_RECEIPT"])
        restore_sha = hashlib.sha256(restore.read_bytes()).hexdigest()
        assert restore_sha == os.environ["NIGHT_RESTORE_SHA256"]
        receipt["restored_from"] = os.environ["NIGHT_RESTORE_SHA256"]
    done = root / (stage + ".done")
    failed = root / (stage + ".failed")
    if scenario == "major":
        receipt.update(failure_kind="NUMERICAL", reason="fixture nonfinite state")
        code = 77
    elif (scenario in ("ten", "unknown", "unresolved", "bad_binding", "damaged", "state_damaged",
                       "context_tamper", "evidence_add")
          or (scenario == "validation_tenth" and count == 0)
          or (scenario == "many" and not failed.exists())):
        failed.write_text("preserved failure")
        if scenario in ("unknown", "unresolved"):
            raise RuntimeError("unclassified fixture exit")
        receipt.update(failure_kind="ENGINEERING", reason="fixture startup failure",
                       processes_stopped=True)
        code = 76
    else:
        with done.open("x") as stream:
            stream.write("one committed task")
        receipt["status"] = "COMPLETE"
elif role == "diagnose":
    context = Path(os.environ["NIGHT_DIAGNOSIS_CONTEXT"])
    receipt["context_sha256"] = hashlib.sha256(context.read_bytes()).hexdigest()
    if scenario == "bad_binding":
        receipt["context_sha256"] = "0" * 64
    if scenario == "damaged":
        Path("science.json").write_text("{}")
    evidence = json.loads(context.read_bytes())
    if scenario == "context_tamper":
        context.write_text(json.dumps({**evidence, "role": "forged"}))
        receipt["context_sha256"] = hashlib.sha256(context.read_bytes()).hexdigest()
    if scenario == "evidence_add":
        (Path(evidence["directory"]) / "forged_receipt.json").write_text("{}")
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == sha
               for p, sha in evidence["artifacts"].items())
    closed = json.loads((Path(evidence["directory"]) / "closed.json").read_bytes())
    assert closed["all_job_processes_exited"]
    assert json.loads(state.read_text()) == expected
    if scenario == "state_damaged":
        state.write_text("[]")
    if scenario in ("startup", "training_startup"):
        assert "FileNotFoundError" in (Path(evidence["directory"]) / "stderr.log").read_text()
        assert not fixed
    if scenario == "unresolved":
        receipt["status"] = "UNRESOLVED"
    else:
        issue = stage if scenario == "many" else "startup_path"
        receipt.update(status="DIAGNOSED", issue_id=issue, reason="isolated fixture cause verified")
        receipt["checks"] = dict.fromkeys(("root_cause_verified", "inputs_verified",
            "scientific_state_verified", "processes_stopped", "repair_scope_verified"), True)
        if scenario == "unknown":
            receipt["checks"]["root_cause_verified"] = False
elif role == "repair":
    count_path.write_text(json.dumps(count + 1))
    Path("scripts/entry.py").write_text('RUN_DIRECTORY = "runs/toy"\n', newline="\n")
    receipt["status"] = "REPAIRED"
elif role == "validate":
    assert fixed and json.loads(state.read_text()) == expected
    receipt["checks"] = dict.fromkeys(("regression", "full_required_checks",
        "scientific_semantics_unchanged"), True)
    if scenario == "validation_tenth" and count < 10:
        receipt["checks"]["regression"] = False
else:
    raise ValueError(role)
if plan.get("workload") == "TRAINING" and role in ("restore", "diagnose"):
    receipt["stage"] = stage
    receipt["resume"] = {
        "artifacts": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                      for p in ("science.json", "runs/policy/state.json")},
        "cursor": {"fixture": {"count": 8}}
    }
with Path(os.environ["NIGHT_RECEIPT"]).open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream)
sys.exit(code)
"""


def prepared(tmp_path: Path, scenario: str) -> Path:
    path = prepare(tmp_path / scenario, scenario, seconds=360)
    repo = path.parent.parent
    hook = repo / "scripts/policy_hook.py"
    hook.write_text(WORKER, encoding="utf-8")
    subprocess.run(["git", "add", "scripts/policy_hook.py"], cwd=repo, check=True, timeout=10)
    subprocess.run(
        ["git", "commit", "-m", "test: frozen policy hooks"],
        cwd=repo,
        check=True,
        capture_output=True,
        timeout=10,
    )
    plan = json.loads(path.read_bytes())
    plan.update(schema=2, max_attempts_per_issue=10)
    plan["diagnosis_state_roots"] = ["runs/policy"]
    del plan["max_attempts"], plan["repair_seconds"]
    plan["baseline_commit"] = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, timeout=10).decode().strip()
    )
    plan["protected_files"]["scripts/policy_hook.py"] = digest(hook)
    plan["commands"] = {
        role: [sys.executable, "-B", "scripts/policy_hook.py", role]
        for role in ("restore", "task", "diagnose", "repair", "validate")
    }
    if scenario == "training_startup":
        window = repo / "window.json"
        window.write_text(
            json.dumps(
                {"stop_at": plan["hard_deadline"], "compute_finish_at": plan["work_deadline"]}
            )
        )
        subprocess.run(["git", "add", "window.json"], cwd=repo, check=True, timeout=10)
        subprocess.run(
            ["git", "commit", "-m", "test: freeze fixture window"],
            cwd=repo,
            check=True,
            capture_output=True,
            timeout=10,
        )
        plan["baseline_commit"] = (
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, timeout=10)
            .decode()
            .strip()
        )
        plan["protected_files"]["window.json"] = digest(window)
        plan.update(workload="TRAINING", training_window_file="window.json")
    identities = [f"issue_{i}" for i in range(11)] if scenario == "many" else ["startup_path"]
    plan["issues"] = {
        key: {
            "impact": "ENGINEERING",
            "repair_kind": "ENGINEERING",
            "definition": f"isolated fixture {key}",
        }
        for key in identities
    }
    if scenario == "many":
        plan["stages"] = [{"id": key, "phase": "PREPRODUCTION"} for key in identities]
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(p.read_bytes()) for p in sorted((path.parent / "night/events").glob("*.json"))
    ]


def test_startup_missing_receipt_diagnosed_repaired_committed_and_resumed(tmp_path: Path) -> None:
    path = prepared(tmp_path, "startup")
    root = Path(__file__).resolve().parents[2]
    assert (
        run_tree(
            [sys.executable, "-B", str(root / "scripts/night_recovery.py"), "run", str(path)],
            root,
            tmp_path / "outer_owner",
            load_plan(path)["hard_deadline"],
        )
        == 0
    )
    journal = rows(path)
    assert sum(r["kind"] == "REPAIR_STARTED" for r in journal) == 1
    assert any(r["kind"] == "DIAGNOSED" for r in journal)
    assert journal[-1]["kind"] == "COMPLETE"
    assert journal[-1]["commit"] != load_plan(path)["baseline_commit"]
    assert (path.parent / "policy/task.done").read_text() == "one committed task"
    assert Supervisor(path).execute() == 0
    assert rows(path) == journal
    assert all(
        json.loads(p.read_bytes())["all_job_processes_exited"]
        for p in (path.parent / "night/commands").glob("*/closed.json")
    )


def test_training_protocol_binds_diagnosed_state_to_restored_task(tmp_path: Path) -> None:
    # State-protocol fixture only: no game, PPO, model or training samples.
    path = prepared(tmp_path, "training_startup")
    assert Supervisor(path).execute() == 0
    receipts = [
        json.loads(p.read_bytes()) for p in (path.parent / "night/commands").glob("*/receipt.json")
    ]
    diagnosis = next(r for r in receipts if r.get("status") == "DIAGNOSED")
    assert diagnosis["resume"]["cursor"] == {"fixture": {"count": 8}}
    task = next(r for r in receipts if r.get("status") == "COMPLETE")
    assert len(task["restored_from"]) == 64


def test_eleven_distinct_incidents_continue_without_whole_night_cap(tmp_path: Path) -> None:
    path = prepared(tmp_path, "many")
    assert Supervisor(path).execute() == 0
    report = status(path)
    assert report["attempts"] == 11
    assert set(report["attempts_by_issue"].values()) == {1}
    assert len(report["completed_stages"]) == 11


def test_same_cause_stops_after_ten_and_preserves_terminal(tmp_path: Path) -> None:
    path = prepared(tmp_path, "ten")
    assert Supervisor(path).execute() == 2
    assert status(path)["attempts"] == 10
    assert status(path)["status"] == "NEEDS_ASTRA"
    assert "per-issue attempts exhausted" in status(path)["reason"]
    before = rows(path)
    assert Supervisor(path).execute() == 2
    assert rows(path) == before


@pytest.mark.parametrize("scenario,diagnoses", [("major", 0), ("unknown", 1), ("unresolved", 10)])
def test_major_or_unproven_failure_never_blindly_retries(
    tmp_path: Path, scenario: str, diagnoses: int
) -> None:
    path = prepared(tmp_path, scenario)
    assert Supervisor(path).execute() == 2
    assert status(path)["attempts"] == 0
    assert status(path)["status"] == "NEEDS_ASTRA"
    assert sum(r["kind"] == "DIAGNOSIS_STARTED" for r in rows(path)) == diagnoses


def test_counters_include_prior_stages_failed_attempts_and_recurrence(tmp_path: Path) -> None:
    plan = load_plan(prepared(tmp_path, "ten"))
    history = [
        {"kind": "REPAIR_STARTED", "issue_id": "startup_path", "stage": str(i)} for i in range(10)
    ]
    with pytest.raises(RecoveryBlocked, match="per-issue attempts exhausted"):
        check_attempt(plan, history, "startup_path")
    with pytest.raises(RecoveryBlocked, match="unregistered issue"):
        check_attempt(plan, history, "renamed_to_reset")


def test_tenth_validation_can_succeed_without_premature_escalation(tmp_path: Path) -> None:
    path = prepared(tmp_path, "validation_tenth")
    assert Supervisor(path).execute() == 0
    assert status(path)["attempts"] == 10
    assert [r["passed"] for r in rows(path) if r["kind"] == "REPAIR_FINISHED"] == [False] * 9 + [
        True
    ]


@pytest.mark.parametrize(
    "scenario", ["bad_binding", "damaged", "state_damaged", "context_tamper", "evidence_add"]
)
def test_diagnosis_cannot_forge_binding_or_modify_protected_inputs(
    tmp_path: Path, scenario: str
) -> None:
    path = prepared(tmp_path, scenario)
    assert Supervisor(path).execute() == 2
    assert status(path)["status"] == "NEEDS_ASTRA"
    assert status(path)["attempts"] == 0


def test_deadline_stops_even_with_attempts_remaining(tmp_path: Path) -> None:
    path = prepared(tmp_path, "startup")
    plan = json.loads(path.read_bytes())
    plan["work_deadline"] = time.time() - 1
    path.write_text(json.dumps(plan))
    assert Supervisor(path).execute() == 2
    assert status(path)["status"] == "BLOCKED"
    assert status(path)["attempts"] == 0


def test_ninety_minutes_warns_but_does_not_end_the_night(tmp_path: Path) -> None:
    path = prepared(tmp_path, "startup")
    controller = Supervisor(path)
    controller.load_events()
    baseline = controller.inventory()
    controller.event("START", inventory=baseline)
    # Simulate previously accounted fixture time, without sleeping or changing clocks.
    controller.event("REPAIR_STARTED", issue_id="startup_path")
    controller.event(
        "REPAIR_FINISHED",
        commit=controller.plan["baseline_commit"],
        elapsed=5401,
        passed=True,
        inventory=baseline,
    )
    assert Supervisor(path).execute() == 0
    assert status(path)["attempts"] == 2
    assert sum(r["kind"] == "REPAIR_TIME_WARNING" for r in rows(path)) == 1


@pytest.mark.parametrize(
    "key,value",
    [
        ("max_attempts_per_issue", 11),
        ("max_attempts_per_issue", True),
        ("repair_seconds", 5400),
        ("max_attempts", 2),
    ],
)
def test_schema_two_rejects_ambiguous_or_unbounded_policy(
    tmp_path: Path, key: str, value: Any
) -> None:
    path = prepared(tmp_path, "ten")
    plan = json.loads(path.read_bytes())
    plan[key] = value
    path.write_text(json.dumps(plan))
    with pytest.raises(RecoveryBlocked):
        load_plan(path)
