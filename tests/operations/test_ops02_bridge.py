"""Boundary and request tests; these fixtures are not the real Sol rehearsal."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from ops_reliability.common import ROOT, publish, read, sha
from ops_reliability.execution import load_execution
from scripts.night_recovery import RecoveryBlocked

from ops_reliability import agent_bridge


def context(tmp_path: Path) -> Path:
    path = tmp_path / "execution.json"
    publish(
        path,
        {
            "schema": 2,
            "protocol": "OPS_RELIABILITY_02",
            "primary": str(tmp_path / "primary"),
            "backup": str(tmp_path / "backup"),
            "evidence": str(tmp_path / "evidence"),
            "window": dict(
                zip(
                    (
                        "network_end",
                        "compute_end",
                        "delivery_end",
                        "writer_end",
                        "observer_end",
                        "hard_end",
                    ),
                    (1793230200, 1793231100, 1793232000, 1793232600, 1793233200, 1793233800),
                    strict=True,
                )
            ),
        },
    )
    return path


def request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(agent_bridge, "NETWORK_END", time.time() + 120)
    monkeypatch.setattr(
        agent_bridge,
        "actual_context",
        lambda: {"thread_id": "fixture", "model": "gpt-6.1-sol", "effort": "xhigh"},
    )
    monkeypatch.setattr(agent_bridge, "register", lambda _: {})
    path = tmp_path / "request.json"
    publish(
        path,
        {
            "thread_id": "fixture",
            "expires_at": time.time() + 60,
            "issues": {"path": {}},
            "role": "repair",
        },
    )
    return path


def test_execution_explicit_new_identity(tmp_path: Path) -> None:
    path = context(tmp_path)
    value = load_execution(path)
    assert value["protocol"] == "OPS_RELIABILITY_02"
    assert value["execution_sha256"] == sha(path)


@pytest.mark.parametrize("change", ["deadline", "nesting", "identity", "nonfinite"])
def test_execution_refuses_unsafe_context(tmp_path: Path, change: str) -> None:
    path = context(tmp_path)
    value = read(path)
    if change == "deadline":
        value["window"]["hard_end"] += 1
    elif change == "nesting":
        value["backup"] = value["primary"] + "/nested"
    elif change == "identity":
        value["protocol"] = "OPS_RELIABILITY_01"
    else:
        value["window"]["compute_end"] = float("nan")
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError):
        load_execution(path)


def test_claim_idempotent_same_chat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = request(tmp_path, monkeypatch)
    a = agent_bridge.claim(path)
    before = sha(tmp_path / "claim.json")
    assert agent_bridge.claim(path) == a
    assert sha(tmp_path / "claim.json") == before


def test_conflicting_chat_cannot_claim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = request(tmp_path, monkeypatch)
    monkeypatch.setattr(agent_bridge, "actual_context", lambda: {"thread_id": "foreign"})
    with pytest.raises(RecoveryBlocked, match="foreign"):
        agent_bridge.claim(path)
    assert not (tmp_path / "claim.json").exists()


def test_response_binds_claim_and_is_exclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = request(tmp_path, monkeypatch)
    agent_bridge.claim(path)
    agent_bridge.respond(path, "path", "verified actual boundary failure")
    value = read(tmp_path / "response.json")
    assert value["request_sha256"] == sha(path)
    assert value["claim_sha256"] == sha(tmp_path / "claim.json")
    with pytest.raises(ValueError, match="conflict"):
        agent_bridge.respond(path, "path", "different response cannot overwrite")


def test_expired_response_and_unknown_root_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = request(tmp_path, monkeypatch)
    agent_bridge.claim(path)
    with pytest.raises(RecoveryBlocked, match="stable"):
        agent_bridge.respond(path, "renamed_cause", "not registered")
    value = read(path)
    value["expires_at"] = time.time() - 1
    path.write_text(json.dumps(value), encoding="utf8")
    with pytest.raises(RecoveryBlocked):
        agent_bridge.respond(path, "path", "cannot resurrect expired request")


def test_final_cli_status_is_readonly_and_routes_before_import(tmp_path: Path) -> None:
    path = context(tmp_path)
    before = {str(p): sha(p) for p in tmp_path.rglob("*") if p.is_file()}
    env = {
        **os.environ,
        "OPS_EXECUTION_MANIFEST": "",
        "OPS_REGISTER_ROOT": "",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(ROOT / "scripts/ops_reliability.py"),
            "status",
            "--execution-manifest",
            str(path),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode()
    assert json.loads(result.stdout)["phase"] == "NOT_STARTED"
    assert before == {str(p): sha(p) for p in tmp_path.rglob("*") if p.is_file()}


def test_formal_stage_specification_and_fault_separation() -> None:
    from ops_reliability.control02 import stages

    selected = stages()
    assert sum(s["kind"] == "eval" for s in selected) == 128
    assert len({s["id"] for s in selected}) == len(selected)
    for rep in range(3):
        group = [s for s in selected if s.get("replicate") == rep]
        assert [s["target"] for s in group if s["kind"] == "train"] == [8, 4, 8, 4, 8]
        assert sum("support" in s for s in group) == 1


@pytest.mark.parametrize("issue", ["manifest_path", "output_encoding", "startup_argv"])
def test_registered_faults_fail_real_boundary(tmp_path: Path, issue: str) -> None:
    from ops_reliability.control02 import FAULTY, SUPPORT, support_check

    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs/f21.pt").write_bytes(b"not loaded by outer boundary")
    path = tmp_path / SUPPORT[issue]
    path.parent.mkdir()
    path.write_text(FAULTY[issue], encoding="utf8")
    with pytest.raises((ValueError, UnicodeError)):
        support_check(tmp_path, issue, regression=True)


def test_forced_simultaneous_claims_share_one_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = request(tmp_path, monkeypatch)
    barrier = Barrier(2)

    def compete() -> dict[str, object]:
        barrier.wait(timeout=5)
        return agent_bridge.claim(path)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [f.result() for f in [pool.submit(compete), pool.submit(compete)]]
    assert first == second == read(tmp_path / "claim.json")


def test_waiting_has_no_child_timeout_or_extra_repair_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.night_recovery import Supervisor

    monkeypatch.setattr(agent_bridge, "NETWORK_END", time.time() + 0.2)
    controller = object.__new__(agent_bridge.ChatSupervisor)
    controller.root = tmp_path / "runs/night"
    controller.repo = tmp_path
    controller.path = tmp_path / "plan.json"
    controller.sha = "a" * 64
    controller.plan = {
        "agent_thread_id": "fixture",
        "issues": {"path": {}},
        "production_repair_files": [],
        "diagnosis_state_roots": ["inputs"],
    }
    controller.stage = {"id": "fixture"}
    controller.issue_id = ""
    controller.last_directory = tmp_path / "failed"
    controller.diagnosis_context = None
    controller.diagnosed_resume = None
    controller.resume = {}
    controller.events = []
    controller.cutoff = time.time() + 10
    monkeypatch.setattr(Supervisor, "protected", lambda _: None)
    monkeypatch.setattr(Supervisor, "inventory", lambda _: {})
    monkeypatch.setattr(Supervisor, "remaining", lambda _: 1.0)
    monkeypatch.setattr(
        Supervisor,
        "event",
        lambda self, kind, **fields: self.events.append({"kind": kind, **fields}),
    )
    monkeypatch.setattr(Supervisor, "adapter", lambda *_: pytest.fail("waiting spawned a child"))
    with pytest.raises(TimeoutError, match="expired"):
        controller.adapter("diagnose")
    assert [r["kind"] for r in controller.events] == ["AGENT_REQUEST"]
    assert len(list((controller.root / "agent_requests").glob("*/request.json"))) == 1


def test_actual_argv_worker_preserves_real_ppo_update(tmp_path: Path) -> None:
    import torch
    from ops_reliability.assets import copy_verified
    from ops_reliability.common import PRIMARY, bound_environment
    from ops_reliability.control import git
    from ops_reliability.control02 import prepare
    from ops_reliability.entry import source_inventory
    from ops_reliability.training import decoded_state, equal, progress, run_training
    from scripts.night_process import run_tree

    manifest = tmp_path / "source_manifest.json"
    from ops_reliability.common import PROTOCOL

    publish(manifest, {"protocol": PROTOCOL, "source_hashes": source_inventory()})
    repository, backup = tmp_path / "data", tmp_path / "mirror"
    for name in ("f21.pt", "ppo_config.json"):
        copy_verified(PRIMARY / "inputs" / name, repository / "inputs" / name)
    plan = prepare(
        repository,
        backup,
        manifest,
        [
            {
                "id": "argv_training",
                "kind": "train",
                "replicate": 0,
                "case": "transported",
                "target": 1,
                "support": "startup_argv",
            }
        ],
        fixture=True,
    )
    # Healthy transport is fixture setup, not a scripted repair or Sol evidence.
    (repository / "scripts/support_argv.py").write_text(
        "def prepare(value):\n    return list(value)\n", encoding="utf8"
    )
    git(repository, "add", "scripts/support_argv.py")
    git(repository, "commit", "-m", "test: initialize healthy actual argv transport")
    value = read(plan)
    value["baseline_commit"] = git(repository, "rev-parse", "HEAD")
    selected = repository / "checked_plan.json"
    publish(selected, value)
    code = (
        "from pathlib import Path;import sys;"
        "from ops_reliability.agent_bridge import ChatSupervisor;"
        "raise SystemExit(ChatSupervisor(Path(sys.argv[1])).execute())"
    )
    assert (
        run_tree(
            [sys.executable, "-X", "utf8", "-B", "-c", code, str(selected)],
            ROOT,
            tmp_path / "native",
            time.time() + 180,
            bound_environment(),
        )
        == 0
    )
    child = list((repository / "runs/night/commands").glob("task_*/startup_child/closed.json"))
    assert len(child) == 1 and read(child[0])["all_job_processes_exited"]
    run_training(
        repository / "runs/training/oracle",
        0,
        1,
        primary=repository,
        backup=backup,
        cutoff=time.time() + 120,
    )
    states = []
    for name in ("transported", "oracle"):
        count, checkpoint = progress(repository / "runs/training" / name, repository, backup)
        assert count == 1 and checkpoint is not None
        states.append(decoded_state(torch.load(checkpoint, map_location="cpu", weights_only=False)))
    equal(states[0], states[1])
