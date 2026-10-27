"""Production-layout regression and inherited engineering revision accounting."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from ops_reliability.assets import copy_verified
from ops_reliability.common import PRIMARY, PROTOCOL, ROOT, bound_environment, publish, read, sha
from ops_reliability.control import git
from ops_reliability.control02 import inventory_ready, prepare
from ops_reliability.entry import source_inventory
from scripts.night_process import run_tree
from scripts.night_recovery import RecoveryBlocked, load_plan
from scripts.night_recovery_v2 import check_attempt


def prepared(tmp_path: Path) -> tuple[Path, Path, Path]:
    repository, backup = tmp_path / "data", tmp_path / "backup"
    for n in ("f21.pt", "ppo_config.json"):
        copy_verified(PRIMARY / "inputs" / n, repository / "inputs" / n)
    for name in ("rehearsal01", "rehearsal02"):
        child = repository / name
        child.mkdir()
        git(child, "init", "-b", "codex/fixture")
        (child / "marker.txt").write_text("isolated qualification repository", encoding="utf8")
    manifest = tmp_path / "source_manifest.json"
    publish(manifest, {"protocol": PROTOCOL, "source_hashes": source_inventory()})
    plan = prepare(
        repository,
        backup,
        manifest,
        [{"id": "one", "kind": "train", "replicate": 0, "case": "one", "target": 1}],
        fixture=True,
    )
    return repository, backup, plan


def test_actual_parent_layout_accepts_only_registered_rehearsals(tmp_path: Path) -> None:
    repository, _, _ = prepared(tmp_path)
    inventory = inventory_ready(repository)
    assert len(inventory) == 9
    assert not any(n.startswith("rehearsal") for n in inventory)
    assert (repository / "rehearsal01/.git/HEAD").exists()
    stranger = repository / "unregistered_repo"
    stranger.mkdir()
    git(stranger, "init", "-b", "codex/unregistered")
    (stranger / "marker").write_text("must not silently ignore", encoding="utf8")
    with pytest.raises(ValueError, match="engineering inventory revision"):
        inventory_ready(repository)


def test_inventory_refusal_occurs_before_unique_claim(tmp_path: Path) -> None:
    import os

    repository, backup, plan = prepared(tmp_path)
    stranger = repository / "unregistered_repo"
    stranger.mkdir()
    git(stranger, "init", "-b", "codex/unregistered")
    (stranger / "marker").write_text("must reject before claim", encoding="utf8")
    context = read(Path(os.environ["OPS_EXECUTION_MANIFEST"]))
    context.update(
        primary=str(repository),
        backup=str(backup),
        evidence=str(tmp_path / "ops_reliability02_evidence"),
        qualification_only=True,
    )
    path = tmp_path / "execution.json"
    publish(path, context)
    env = dict(bound_environment())
    env.update(
        OPS_EXECUTION_MANIFEST=str(path),
        OPS_REGISTER_ROOT=context["evidence"],
        OPS_SEED_DOMAIN="qualification",
    )
    manifest = Path(read(repository / "ops_control.json")["manifest"])
    code = (
        "from pathlib import Path;import sys;"
        "from ops_reliability.entry02 import run_layer;"
        "raise SystemExit(run_layer('run',Path(sys.argv[1]),sys.argv[2]))"
    )
    directory = tmp_path / "native"
    assert (
        run_tree(
            [sys.executable, "-X", "utf8", "-B", "-c", code, str(manifest), sha(manifest)],
            ROOT,
            directory,
            time.time() + 60,
            env,
        )
        == 1
    )
    assert "engineering inventory revision required" in (directory / "stderr.log").read_text(
        encoding="utf8"
    )
    assert not (Path(context["evidence"]) / "launch_claim.json").exists()
    assert not (repository / "runs/training").exists()
    assert read(directory / "closed.json")["all_job_processes_exited"]
    assert sha(plan) == sha(repository / "night_plan.json")


def test_revision_ledger_cannot_return_root_cause_attempts() -> None:
    plan = {
        "issues": {"same": {"impact": "ENGINEERING"}},
        "max_attempts_per_issue": 10,
        "inherited_attempts_by_issue": {"same": 9},
    }
    check_attempt(plan, [], "same")
    with pytest.raises(RecoveryBlocked, match="exhausted"):
        check_attempt(plan, [{"kind": "REPAIR_STARTED", "issue_id": "same"}], "same")


def test_changed_inherited_history_is_refused(tmp_path: Path) -> None:
    repository, _, plan = prepared(tmp_path)
    history = repository / "inputs/engineering_revision.json"
    publish(
        history,
        {
            "status": "PASS",
            "attempts_by_issue": {"control_inventory_namespace": 2},
            "repair_seconds": 4.0,
        },
    )
    value = read(plan)
    value.update(
        inherited_history_file="inputs/engineering_revision.json",
        inherited_attempts_by_issue={"control_inventory_namespace": 1},
        inherited_repair_seconds=4.0,
    )
    value["protected_files"]["inputs/engineering_revision.json"] = sha(history)
    target = repository / "revision_checked_plan.json"
    publish(target, value)
    with pytest.raises(RecoveryBlocked, match="inheritance differs"):
        load_plan(target)


@pytest.mark.parametrize("enabled,changed", [(True, False), (False, False), (True, True)])
def test_plain_engineering_revision_signal_preserves_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, enabled: bool, changed: bool
) -> None:
    from scripts import night_recovery_v2, night_resume
    from scripts.night_recovery import EngineeringRevisionRequired, Supervisor

    from ops_reliability import agent_bridge

    controller = object.__new__(agent_bridge.ChatSupervisor)
    controller.root, controller.repo = tmp_path / "runs/night", tmp_path
    controller.path, controller.sha = tmp_path / "plan.json", "a" * 64
    controller.plan = {
        "allow_engineering_revision": enabled,
        "agent_thread_id": "fixture",
        "issues": {},
        "production_repair_files": [],
    }
    controller.stage, controller.issue_id = {"id": "fixture"}, ""
    controller.last_directory, controller.diagnosis_context = tmp_path / "failed", None
    controller.diagnosed_resume, controller.resume, controller.events = None, {}, []
    controller.cutoff = time.time() + 30
    monkeypatch.setattr(Supervisor, "protected", lambda _: None)
    calls = []

    def inventory(_: object) -> dict[str, str]:
        calls.append(1)
        return {"file": "changed"} if changed and len(calls) > 1 else {}

    monkeypatch.setattr(Supervisor, "inventory", inventory)
    monkeypatch.setattr(Supervisor, "remaining", lambda _: 10)
    monkeypatch.setattr(Supervisor, "event", lambda *args, **kwargs: None)
    monkeypatch.setattr(night_recovery_v2, "state_inventory", lambda _: {})
    monkeypatch.setattr(night_resume, "verify_resume", lambda *args: None)

    def reply(_: float) -> None:
        path = next((controller.root / "agent_requests").glob("*/request.json"))
        context = {"thread_id": "fixture", "model": "gpt-6.1-sol", "effort": "xhigh"}
        publish(path.parent / "claim.json", {"context": context})
        publish(
            path.parent / "response.json",
            {
                "context": context,
                "request_sha256": sha(path),
                "claim_sha256": sha(path.parent / "claim.json"),
                "responded_at": time.time(),
                "status": "ENGINEERING_REVISION_REQUIRED",
                "impact": "ENGINEERING",
                "reason": "ordinary unregistered layout defect; preserve and revise",
            },
        )

    monkeypatch.setattr("ops_reliability.agent_bridge.time.sleep", reply)
    if enabled and not changed:
        with pytest.raises(EngineeringRevisionRequired):
            controller.adapter("diagnose")
    else:
        with pytest.raises(RecoveryBlocked) as error:
            controller.adapter("diagnose")
        assert not isinstance(error.value, EngineeringRevisionRequired)
