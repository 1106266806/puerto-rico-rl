"""H real-model full games, registry selection, old-session recovery and API errors."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.integration.test_human_policy_session import SeededStore

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import state_hash
from puerto_rico.server.app import create_app
from puerto_rico.server.frozen_policy import FrozenPolicyProvider, resolve_session_provider
from puerto_rico.server.human_session import HumanSessionStore

H_SHA = "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA"


@pytest.fixture(scope="module")
def provider() -> FrozenPolicyProvider:
    result = FrozenPolicyProvider("F32_s0U")
    result.get()
    return result


def test_h_model_api_full_game_and_semantic_replay(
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
        assert current["model"]["checkpoint_sha256"] == H_SHA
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
    assert state_hash(rebuilt) == state_hash(session.env.state)
    restored = HumanSessionStore(tmp_path, provider).get(identifier)
    assert restored.fingerprint() == session.fingerprint()
    assert restored.sequence == session.sequence
    assert provider.identity()["checkpoint_sha256"] == H_SHA


def test_registered_models_and_persistent_choice(tmp_path: Path) -> None:
    store = HumanSessionStore(tmp_path)
    client = TestClient(create_app(human_store=store))
    listing = client.get("/api/human-games/models")
    assert listing.status_code == 200
    models = listing.json()["models"]
    assert {m["model_id"] for m in models} == {"F21_r0A", "F32_s0U"}
    assert [m["model_id"] for m in models if m["default"]] == ["F21_r0A"]
    assert all(m["available"] for m in models)
    assert all("path" not in str(m).lower() for m in models)
    h = client.post("/api/human-games", json={"model_id": "F32_s0U"})
    assert h.status_code == 200, h.text
    identifier = h.json()["game_id"]
    restored = HumanSessionStore(tmp_path).get(identifier)
    assert restored.manifest["model_identity"]["model_id"] == "F32_s0U"
    legacy = client.post("/api/human-games", json={})
    assert legacy.status_code == 200
    assert legacy.json()["model"]["model_id"] == "F21_r0A"
    assert (
        HumanSessionStore(tmp_path).get(identifier).manifest["model_identity"]["checkpoint_sha256"]
        == H_SHA
    )
    bad_values: list[Any] = ["unknown", "../../checkpoint.pt", None, [], {}]
    for bad in bad_values:
        assert client.post("/api/human-games", json={"model_id": bad}).status_code == 400
    for bad_payload in [{"model_id": "F32_s0U", "checkpoint": "x"}, {"seed": 123}]:
        assert client.post("/api/human-games", json=bad_payload).status_code == 400


def test_saved_identity_mismatch_refused(provider: FrozenPolicyProvider) -> None:
    identity = provider.identity()
    with pytest.raises(ValueError):
        resolve_session_provider(
            {"model_identity": {**identity, "checkpoint_sha256": "0" * 64}}, {"F32_s0U": provider}
        )
    with pytest.raises(ValueError):
        resolve_session_provider({"model_identity": identity}, {})


def test_h_resume_in_a_fresh_process(tmp_path: Path) -> None:
    import json
    import os
    import subprocess
    import sys

    store = HumanSessionStore(tmp_path)
    session = store.create(seed=41, model_id="F32_s0U")
    expected = session.fingerprint()
    command = [
        sys.executable,
        "-c",
        "import json,sys;from pathlib import Path;"
        "from puerto_rico.server.human_session import HumanSessionStore;"
        "print(json.dumps(HumanSessionStore(Path(sys.argv[1])).get(sys.argv[2]).fingerprint(),sort_keys=True))",
        str(tmp_path),
        session.manifest["session_id"],
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=30,
        env={
            **os.environ,
            "PYTHONUTF8": "1",
            "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == expected


def test_real_loopback_http_model_selection(tmp_path: Path) -> None:
    import json
    import socket
    import threading
    import time
    import urllib.request

    import uvicorn

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(human_store=HumanSessionStore(tmp_path)), log_level="error")
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    finish = time.time() + 10
    try:
        while not server.started and time.time() < finish:
            time.sleep(0.05)
        assert server.started
        base = f"http://127.0.0.1:{port}/api/human-games"
        with urllib.request.urlopen(base + "/models", timeout=5) as response:
            listing = json.load(response)
        assert {m["model_id"] for m in listing["models"]} == {"F21_r0A", "F32_s0U"}
        request = urllib.request.Request(
            base,
            data=json.dumps({"model_id": "F32_s0U"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            game = json.load(response)
        assert game["model"]["model_id"] == "F32_s0U"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
    assert not thread.is_alive()
