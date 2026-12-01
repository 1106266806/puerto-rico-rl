"""Real frozen-policy human sessions, persistence faults, and HTTP boundaries."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import MayorAllocationMicroState, StorageMicroState
from puerto_rico.server.app import create_app
from puerto_rico.server.frozen_policy import (
    CHECKPOINT,
    CHECKPOINT_SHA256,
    FrozenPolicyProvider,
    file_hash,
)
from puerto_rico.server.human_session import HumanSessionStore, SessionConflict
from puerto_rico.server.session_journal import canonical, read_verified, write_once


@pytest.fixture(scope="module")
def provider() -> FrozenPolicyProvider:
    result = FrozenPolicyProvider()
    result.get()
    return result


class SeededStore(HumanSessionStore):
    def create(self, seed: int | None = None) -> Any:
        return super().create(42 if seed is None else seed)


def test_real_model_api_full_game_and_semantic_replay(
    tmp_path: Path, provider: FrozenPolicyProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    from puerto_rico.rl.ppo import PPOUpdater, require_torch

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("human session must not train or save checkpoints")

    monkeypatch.setattr(require_torch().optim.Adam, "step", forbidden)
    monkeypatch.setattr(require_torch(), "save", forbidden)
    monkeypatch.setattr(PPOUpdater, "update", forbidden)
    store = SeededStore(tmp_path, provider)
    client = TestClient(create_app(human_store=store))
    created = client.post("/api/human-games", json={})
    assert created.status_code == 200, created.text
    current = created.json()
    identifier = current["game_id"]
    seen_micro: set[str] = set()
    human = StrategicHeuristicBot()
    for _ in range(5000):
        assert "seed" not in current
        assert "plantation_deck" not in current["view"]
        assert current["model"]["checkpoint_sha256"] == CHECKPOINT_SHA256
        if current["view"]["game_over"]:
            break
        for player in current["view"]["players"][1:]:
            assert player["secret_vp"] is None
        if current["bot_pending"]:
            current = client.get(f"/api/human-games/{identifier}").json()
            continue
        if current["micro"]:
            seen_micro.add(current["micro"]["kind"])
        environment = store.get(identifier).env
        assert environment.state is not None and environment.state.pending_decision is not None
        chosen = human.act(
            environment.observe(0), environment.state.pending_decision, environment.action_mask(0)
        )
        response = client.post(
            f"/api/human-games/{identifier}/actions",
            json={
                "request_id": f"test-{current['decision_seq']}",
                "decision_seq": current["decision_seq"],
                "action_id": chosen,
            },
        )
        assert response.status_code == 200, response.text
        current = response.json()
    else:
        pytest.fail("real model game did not terminate")
    assert seen_micro == {"mayor", "storage"}
    assert current["view"]["final_scores"]
    exported = client.get(f"/api/human-games/{identifier}/replay")
    assert exported.status_code == 200
    session = store.get(identifier)
    payload = exported.json()
    assert payload["manifest"]["training_consumed"] is False
    assert {item["source"] for item in payload["decisions"]} == {"HUMAN", "MODEL"}
    rebuilt = new_game(
        seed=payload["replay"]["seed"], governor=payload["replay"]["requested_governor"]
    )
    for action in session.semantic_actions:
        apply_action(rebuilt, action)
    assert session.env.state is not None
    for version in ("ruleset_version", "action_schema_version", "observation_schema_version"):
        assert (
            payload["manifest"][version]
            == payload["replay"][version]
            == getattr(session.env.state.config, version)
        )
    assert payload["replay"]["ruleset_version"] == "basic-4p-v2"
    assert payload["replay"]["engine_version"] == session.env.state.config.engine_version
    assert payload["replay"]["state_hash"] == state_hash(rebuilt)
    assert state_hash(rebuilt) == state_hash(session.env.state)
    restored = HumanSessionStore(tmp_path, provider).get(identifier)
    assert restored.fingerprint() == session.fingerprint()
    assert restored.sequence == session.sequence
    assert file_hash(CHECKPOINT) == CHECKPOINT_SHA256


def test_duplicate_stale_illegal_requests_and_annotations(
    tmp_path: Path, provider: FrozenPolicyProvider
) -> None:
    store = SeededStore(tmp_path, provider)
    client = TestClient(create_app(human_store=store))
    current = client.post("/api/human-games", json={}).json()
    identifier = current["game_id"]
    while current["bot_pending"]:
        current = client.get(f"/api/human-games/{identifier}").json()
    move = {
        "request_id": "same-request",
        "decision_seq": current["decision_seq"],
        "action_id": current["actions"][0]["action_id"],
    }
    endpoint = f"/api/human-games/{identifier}/actions"
    first = client.post(endpoint, json=move)
    assert first.status_code == 200
    count = store.get(identifier).sequence
    assert client.post(endpoint, json=move).status_code == 200
    assert store.get(identifier).sequence == count
    assert client.post(endpoint, json={**move, "action_id": 999999}).status_code == 409
    assert client.post(endpoint, json={**move, "request_id": "new-stale"}).status_code == 409
    assert client.post(endpoint, json={**move, "action_id": True}).status_code == 422
    assert client.post(endpoint, json={**move, "extra": 1}).status_code == 422
    annotation = {
        "request_id": "note",
        "decision_seq": move["decision_seq"],
        "text": "我选市长以准备下轮生产",
    }
    url = f"/api/human-games/{identifier}/annotations"
    assert client.post(url, json=annotation).status_code == 200
    assert client.post(url, json=annotation).status_code == 200
    assert len(store.get(identifier).annotations()) == 1
    assert client.post(url, json={**annotation, "text": "改写已保存批注"}).status_code == 400


def test_fixed_view_rejects_debug_other_seats_and_early_replay(
    tmp_path: Path, provider: FrozenPolicyProvider
) -> None:
    client = TestClient(create_app(human_store=SeededStore(tmp_path, provider)))
    current = client.post("/api/human-games", json={}).json()
    identifier = current["game_id"]
    for suffix in ("?debug=true", "?viewer=1", "?seed=42"):
        rejected = client.get(f"/api/human-games/{identifier}{suffix}")
        assert rejected.status_code == 400
        assert "seed" not in rejected.text
        assert "plantation_deck" not in rejected.text
    assert client.get(f"/api/human-games/{identifier}/replay").status_code == 409
    assert client.get(f"/api/games/{identifier}?debug=true").status_code == 404
    assert client.post("/api/human-games", json={"seed": 42}).status_code == 400


@pytest.mark.parametrize("micro_type", [MayorAllocationMicroState, StorageMicroState])
def test_micro_action_recovery_and_cross_process_reentry(
    tmp_path: Path, provider: FrozenPolicyProvider, micro_type: type[Any]
) -> None:
    store = SeededStore(tmp_path, provider)
    session = store.create()
    human = StrategicHeuristicBot()
    for _ in range(4000):
        if session.env.done:
            pytest.fail("requested micro-decision was not reached")
        session.pump()
        if session.env.done:
            pytest.fail("requested micro-decision was not reached")
        if session.env.agent_selection != 0:
            continue
        mask = session.env.action_mask(0)
        action = human.act(session.env.observe(0), session.env.state.pending_decision, mask)
        if isinstance(session.env._micro, micro_type):
            session.apply(action, "HUMAN", f"human-{session.sequence}", session.sequence)
            if isinstance(session.env._micro, micro_type) and session.env._micro.index > 0:
                break
        else:
            session.apply(action, "HUMAN", f"human-{session.sequence}", session.sequence)
    else:
        pytest.fail("micro-decision prefix was not produced")
    original = session.fingerprint()
    resumed = HumanSessionStore(tmp_path, provider).get(session.manifest["session_id"])
    assert resumed.fingerprint() == original
    assert resumed.view()["micro"] == session.view()["micro"]
    code = (
        "from pathlib import Path; "
        "from puerto_rico.server.human_session import HumanSessionStore; "
        "import sys; s=HumanSessionStore(Path(sys.argv[1])).get(sys.argv[2]); "
        "print(s.fingerprint())"
    )
    process = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path), session.manifest["session_id"]],
        capture_output=True,
        text=True,
        timeout=45,
        env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
    )
    assert process.returncode == 0, process.stderr
    assert process.stdout.strip() == original


@pytest.mark.parametrize("boundary", ["intent", "after_step", "after_commit"])
def test_crash_recovery_commits_action_exactly_once(
    tmp_path: Path, provider: FrozenPolicyProvider, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    store = SeededStore(tmp_path, provider)
    session = store.create()
    while session.env.agent_selection != 0:
        session.pump()
    action = session.view()["actions"][0]["action_id"]
    start = session.sequence

    def crash(*args: Any, **kwargs: Any) -> Any:
        raise OSError("injected interrupted persistence")

    target = session if boundary in {"intent", "after_commit"} else session.journal
    method = {"intent": "execute", "after_step": "commit", "after_commit": "accept"}[boundary]
    monkeypatch.setattr(target, method, crash)
    with pytest.raises(OSError):
        session.apply(action, "HUMAN", "durable-move", start)
    assert session.recovery_required
    restored = HumanSessionStore(tmp_path, provider).get(session.manifest["session_id"])
    assert restored.sequence == start + 1
    fingerprint = restored.fingerprint()
    restored.apply(action, "HUMAN", "durable-move", start)
    assert restored.sequence == start + 1
    assert restored.fingerprint() == fingerprint
    assert read_verified(restored.journal.path(start, "commit"))["intent_sha256"]


def test_committed_corruption_and_wrong_manifest_are_rejected(
    tmp_path: Path, provider: FrozenPolicyProvider
) -> None:
    session = SeededStore(tmp_path, provider).create()
    while session.env.agent_selection != 0:
        session.pump()
    session.apply(session.view()["actions"][0]["action_id"], "HUMAN", "saved", session.sequence)
    committed = session.journal.path(session.sequence - 1, "commit")
    committed.write_text("{}", encoding="utf-8")
    before = session.sequence
    with pytest.raises(ValueError):
        session.verify_head()
    assert session.sequence == before and session.recovery_required
    with pytest.raises(ValueError):
        HumanSessionStore(tmp_path, provider).get(session.manifest["session_id"])


def test_immutable_json_does_not_rewrite_and_rejects_nonfinite(tmp_path: Path) -> None:
    path = tmp_path / "identity.json"
    write_once(path, {"tables": ("a", "b"), "number": 1})
    stamp = path.stat().st_mtime_ns
    original = path.read_bytes()
    write_once(path, {"number": 1, "tables": ["a", "b"]})
    assert path.stat().st_mtime_ns == stamp and path.read_bytes() == original
    with pytest.raises(ValueError):
        write_once(path, {"tables": ["b", "a"], "number": 1})
    with pytest.raises(ValueError):
        write_once(path, {"tables": ["a", "b"], "number": True})
    with pytest.raises(ValueError):
        canonical(float("nan"))


def test_checkpoint_hash_failure_never_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    import puerto_rico.server.frozen_policy as frozen

    monkeypatch.setattr(frozen, "CHECKPOINT_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="hash mismatch"):
        FrozenPolicyProvider().get()


def test_illegal_action_does_not_create_intent(
    tmp_path: Path, provider: FrozenPolicyProvider
) -> None:
    session = SeededStore(tmp_path, provider).create()
    while session.env.agent_selection != 0:
        session.pump()
    before = session.sequence
    with pytest.raises(ValueError):
        session.apply(999999, "HUMAN", "invalid", before)
    assert session.sequence == before
    assert not session.journal.path(before, "intent").exists()
    with pytest.raises(SessionConflict):
        session.apply(session.view()["actions"][0]["action_id"], "MODEL", "wrong-source", before)


def test_concurrent_requests_cannot_play_twice(
    tmp_path: Path, provider: FrozenPolicyProvider
) -> None:
    session = SeededStore(tmp_path, provider).create()
    while session.env.agent_selection != 0:
        session.pump()
    before = session.sequence
    action = session.view()["actions"][0]["action_id"]

    def submit(request_id: str) -> bool:
        try:
            session.apply(action, "HUMAN", request_id, before)
        except SessionConflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        result = list(workers.map(submit, ["parallel-1", "parallel-2"]))
    assert sum(result) == 1
    assert session.sequence == before + 1


def test_wrong_protocol_identity_is_rejected_before_loading_policy(
    tmp_path: Path, provider: FrozenPolicyProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from puerto_rico.server.session_journal import digest

    session = SeededStore(tmp_path, provider).create()
    manifest = dict(session.manifest, protocol="wrong-protocol")
    path = session.directory / "manifest.json"
    path.write_text(json.dumps({"payload": manifest, "sha256": digest(manifest)}), encoding="utf-8")

    def forbidden() -> Any:
        raise AssertionError("bad identity must fail before policy load")

    monkeypatch.setattr(provider, "get", forbidden)
    with pytest.raises(ValueError, match="identity differs"):
        HumanSessionStore(tmp_path, provider).get(session.manifest["session_id"])


def test_legacy_api_still_works_without_optional_rl_dependencies() -> None:
    code = """
import importlib.abc
import sys
class NoRL(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('numpy', 'torch'):
            raise ModuleNotFoundError('RL dependencies deliberately unavailable')
sys.meta_path.insert(0, NoRL())
from fastapi.testclient import TestClient
from puerto_rico.server.app import create_app
client = TestClient(create_app())
assert client.get('/health').status_code == 200
assert client.post('/api/games', json={'seed':42}).status_code == 200
assert client.post('/api/human-games', json={}).status_code == 503
print('legacy-without-rl PASS')
"""
    process = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
    )
    assert process.returncode == 0, process.stderr
    assert process.stdout.strip() == "legacy-without-rl PASS"
