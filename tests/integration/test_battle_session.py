"""V2 durable local-table behavior using an explicitly fake, CPU-only policy."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from puerto_rico.server.app import create_app
from puerto_rico.server.battle_session import BattleSessionStore, OperationRejected
from puerto_rico.server.session_journal import SessionConflict, canonical, read_verified


class FakeProvider:
    def __init__(self, model_id: str = "F21_r0A") -> None:
        self.model_id = model_id
        self.calls = 0
        self.hook: Any = None

    def identity(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "checkpoint_sha256": "TEST_ONLY",
            "config_sha256": "TEST_ONLY",
            "inference_mode": "deterministic",
        }

    def act(self, observation: dict[str, Any], legal_action_mask: tuple[bool, ...]) -> int:
        import numpy as np

        self.calls += 1
        assert "seed" not in observation and "plantation_deck" not in observation
        assert all(type(value) is np.ndarray for value in observation.values())
        assert np.all(observation["players"][1:, 2] == -1)
        assert np.all(observation["players"][1:, 3] == 1)
        if self.hook is not None:
            self.hook()
        return next(i for i, allowed in enumerate(legal_action_mask) if allowed)


class FakeRegistry:
    def __init__(self, provider: FakeProvider | None = None) -> None:
        self.provider = provider or FakeProvider()

    def list_models(self) -> list[dict[str, Any]]:
        return [{"model_id": self.provider.model_id, "label": "TEST ONLY", "available": True}]

    def resolve(self, model_id: str, frozen_identity: Any = None) -> FakeProvider:
        if model_id != self.provider.model_id:
            raise ValueError("unknown TEST model")
        if frozen_identity is not None and canonical(frozen_identity) != canonical(
            self.provider.identity()
        ):
            raise ValueError("frozen TEST identity differs")
        return self.provider


def config(mode: str = "H1_A3", human_seats: list[int] | None = None) -> dict[str, Any]:
    return {
        "request_id": "create",
        "mode": mode,
        "human_seats": human_seats if human_seats is not None else [0],
        "seat_names": ["甲", "乙", "丙", "丁"],
        "model_id": "F21_r0A",
    }


def cursor(game: Any, request_id: str) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "branch_id": game.manifest["branch_id"],
        "revision": game.revision,
        "decision_seq": game.sequence,
    }


def advance_one(game: Any, request_id: str) -> dict[str, Any]:
    if game.manifest["seat_sources"][game.env.agent_selection] == "HUMAN":
        allocation = game.view()["allocation"]
        if allocation is not None:
            remaining = allocation["total"]
            placements = []
            for target in allocation["targets"]:
                amount = min(remaining, target["capacity"])
                placements.append({"target_id": target["target_id"], "amount": amount})
                remaining -= amount
            body = {
                **cursor(game, request_id),
                "actor": game.env.agent_selection,
                "placements": placements,
                "submitter": "REFEREE",
            }
            game.human_allocation(body)
            return body
        action_id = next(i for i, yes in enumerate(game.env.action_mask()) if yes)
        body = {
            **cursor(game, request_id),
            "actor": game.env.agent_selection,
            "action_id": action_id,
            "submitter": "REFEREE",
        }
        game.human_action(body)
    else:
        body = {**cursor(game, request_id), "submitter": "SYSTEM"}
        game.advance(body)
    return body


@pytest.mark.parametrize("human_seat", range(4))
@pytest.mark.parametrize("mode", ["H1_A3", "H3_A1"])
def test_any_human_seat_both_modes_and_read_has_no_progress(
    tmp_path: Path,
    human_seat: int,
    mode: str,
) -> None:
    seats = [human_seat] if mode == "H1_A3" else [s for s in range(4) if s != human_seat]
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config(mode, seats), seed=171)
    client = TestClient(create_app(battle_store=store))
    before = game.fingerprint()
    for _ in range(2):
        response = client.get(f"/api/v2/human-games/{game.identifier}")
        assert response.status_code == 200
        view = response.json()
        assert view["display_mode"] == "OPEN_VP"
        assert all(
            p["secret_vp"] == 0 and not p["secret_vp_hidden"] for p in view["view"]["players"]
        )
        assert "seed" not in view and "plantation_deck" not in view["view"]
    assert game.sequence == 0 and registry.provider.calls == 0
    assert game.fingerprint() == before
    for i in range(12):
        actor = game.env.agent_selection
        body = advance_one(game, f"move-{i}")
        assert game.sequence == i + 1
        history = game.history()["history"][-1]
        assert history["actor"] == actor
        assert history["source"] == game.manifest["seat_sources"][actor]
        assert history["submitter"] == ("REFEREE" if actor in seats else "SYSTEM")
        if actor in seats:
            if "placements" in body:
                game.human_allocation(body)
            else:
                game.human_action(body)
        else:
            game.advance(body)
        assert game.sequence == i + 1
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.fingerprint() == game.fingerprint()
    assert restored.sequence == game.sequence
    assert restored.receipt("move-0")["status"] == "COMMITTED"
    assert restored.view()["data_labels"] == ["TEST"]


def test_strict_http_creation_idempotency_actor_and_rejected_receipt(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    client = TestClient(create_app(battle_store=store))
    created = client.post("/api/v2/human-games", json=config())
    assert created.status_code == 200, created.text
    identifier = created.json()["game_id"]
    assert "match_report" not in created.json()
    assert not (tmp_path / "战报").exists()
    assert client.post("/api/v2/human-games", json=config()).json()["game_id"] == identifier
    assert client.post("/api/v2/human-games", json={**config(), "seed": 123}).status_code == 422
    game = store.get(identifier)
    body = {
        **cursor(game, "wrong-actor"),
        "actor": (game.env.agent_selection + 1) % 4,
        "action_id": 0,
        "submitter": "REFEREE",
    }
    endpoint = f"/api/v2/human-games/{identifier}/actions"
    result = client.post(endpoint, json=body)
    assert result.status_code == 409, result.text
    assert result.json()["request_status"] == "REJECTED"
    assert (
        client.get(f"/api/v2/human-games/{identifier}/requests/wrong-actor").json()["status"]
        == "REJECTED"
    )
    assert game.sequence == 0
    assert client.post(endpoint, json={**body, "actor": True}).status_code == 422
    assert client.post(endpoint, json={**body, "other": 1}).status_code == 422
    assert client.get(f"/api/v2/human-games/{identifier}?debug=true").status_code == 400
    assert client.get("/api/v2/models").json()["models"][0]["model_id"] == "F21_r0A"


def test_pause_during_inference_discards_result_and_is_durable(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    # Arrange a model-owned initial actor without mutating the engine state.
    base = store.create(config(), seed=171)
    actor = base.env.agent_selection
    human_seat = (actor + 1) % 4
    other = {**config(human_seats=[human_seat]), "request_id": "model-start"}
    game = store.create(other, seed=171)
    starting = game.fingerprint()
    body = {**cursor(game, "inflight"), "submitter": "SYSTEM"}
    pause = {**cursor(game, "pause"), "submitter": "REFEREE"}
    registry.provider.hook = lambda: game.mutate("PAUSE", pause)
    with pytest.raises(OperationRejected, match="变化"):
        game.advance(body)
    assert game.paused and game.revision == 1 and game.sequence == 0
    assert game.fingerprint() == starting
    assert game.receipt("inflight")["status"] == "REJECTED"
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.paused and restored.revision == 1
    assert restored.receipt("pause")["status"] == "COMMITTED"
    restored.mutate("RESUME", {**cursor(restored, "resume"), "submitter": "REFEREE"})
    with pytest.raises(OperationRejected):
        restored.advance({**body, "request_id": "old-page"})
    assert restored.sequence == 0


@pytest.mark.parametrize("boundary", ["intent", "after_step", "after_commit"])
def test_interrupted_action_recovers_exactly_once_with_same_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    initial = store.create(config(), seed=171)
    actor = initial.env.agent_selection
    game = store.create({**config(human_seats=[actor]), "request_id": "fault"}, seed=171)
    body = {
        **cursor(game, "fault-move"),
        "actor": actor,
        "action_id": next(i for i, yes in enumerate(game.env.action_mask()) if yes),
        "submitter": "HUMAN",
    }

    def crash(*args: Any, **kwargs: Any) -> None:
        raise OSError("injected persistence interruption")

    target = game.journal if boundary == "after_step" else game
    method = {"intent": "execute", "after_step": "commit", "after_commit": "accept"}[boundary]
    monkeypatch.setattr(target, method, crash)
    with pytest.raises(OSError):
        game.human_action(body)
    assert game.recovery_required
    restored = store.get(game.identifier)
    assert restored is not game and restored.lock is game.lock
    assert restored.sequence == 1
    fingerprint = restored.fingerprint()
    restored.human_action(body)
    assert restored.sequence == 1 and restored.fingerprint() == fingerprint
    assert restored.receipt("fault-move")["status"] == "COMMITTED"
    changed = {**body, "action_id": 999999}
    with pytest.raises(SessionConflict, match="内容不同"):
        restored.human_action(changed)


def test_referee_fork_keeps_parent_and_rebuilds_after_restart(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    for i in range(8):
        advance_one(game, f"parent-{i}")
    original_fingerprint = game.fingerprint()
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    board = game.correction_board(0)["board"]
    board["players"][1]["doubloons"] = 9
    body = {
        **cursor(game, "fork"),
        "checkpoint_seq": 0,
        "patch": board,
        "reason": "裁判更正记录",
        "submitter": "REFEREE",
    }
    preview = game.preview(body)
    assert preview["changes"] == [{"path": "/players/1/doubloons", "before": 3, "after": 9}]
    result = game.fork(body)
    child = store.get(result["child_game_id"])
    assert game.fingerprint() == original_fingerprint and game.sequence == 8 and game.paused
    assert child.env.state is not None
    assert child.paused and child.sequence == 0 and child.env.state.players[1].doubloons == 9
    assert child.manifest["parent"]["game_id"] == game.identifier
    assert read_verified(child.directory / "parent_evidence.json")["records"]
    assert game.fork(body)["child_game_id"] == child.identifier
    assert game.receipt("fork")["snapshot"]["game_id"] == child.identifier
    restored_store = BattleSessionStore(tmp_path, registry, test_mode=True)
    restored = restored_store.get(child.identifier)
    assert restored.fingerprint() == child.fingerprint() and restored.paused
    assert (
        restored_store.get(game.identifier).receipt("fork")["snapshot"]["game_id"]
        == child.identifier
    )
    with pytest.raises(OperationRejected):
        restored.human_action(
            {
                **cursor(game, "wrong-branch"),
                "actor": restored.env.agent_selection,
                "action_id": 0,
                "submitter": "REFEREE",
            }
        )
    exported = restored.export()
    assert "seed" not in exported["manifest"] and "origin_steps" not in exported["manifest"]
    assert exported["training_consumed"] is False and exported["evaluation_eligible"] is False


def test_micro_checkpoint_rewinds_to_group_start(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    for i in range(400):
        advance_one(game, f"micro-{i}")
        if game.env._micro is not None and game.env._micro.index > 0:
            break
    else:
        pytest.fail("no micro-decision reached")
    requested = game.sequence
    index = game.env._micro.index
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    board = game.correction_board(requested)
    assert board["rewound_micro_group"]
    assert board["checkpoint_seq"] == requested - index
    body = {
        **cursor(game, "micro-fork"),
        "checkpoint_seq": requested,
        "patch": {},
        "reason": "回退组合分配",
        "submitter": "REFEREE",
    }
    child = store.get(game.fork(body)["child_game_id"])
    assert child.env._micro is None or child.env._micro.index == 0
    assert child.manifest["parent"]["checkpoint_seq"] == requested - index
    assert (
        BattleSessionStore(tmp_path, registry, test_mode=True).get(child.identifier).fingerprint()
        == child.fingerprint()
    )


@pytest.mark.parametrize("boundary", ["intent", "after_child", "after_commit"])
def test_fork_transaction_recovers_frozen_child_before_later_parent_actions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    board = game.correction_board(0)["board"]
    board["players"][0]["doubloons"] = 8
    body = {
        **cursor(game, "fork-fault"),
        "checkpoint_seq": 0,
        "patch": board,
        "reason": "检验事务恢复",
        "submitter": "REFEREE",
    }

    def crash(*args: Any, **kwargs: Any) -> None:
        raise OSError("interrupted fork transaction")

    target = game.journal if boundary == "after_child" else game
    method = {"intent": "execute", "after_child": "commit", "after_commit": "accept"}[boundary]
    monkeypatch.setattr(target, method, crash)
    with pytest.raises(OSError):
        game.fork(body)
    restored = store.get(game.identifier)
    child_id = restored.receipt("fork-fault")["snapshot"]["game_id"]
    child = store.get(child_id)
    assert child.env.state is not None
    assert child.env.state.players[0].doubloons == 8
    child_manifest = canonical(child.manifest)
    restored.mutate("RESUME", {**cursor(restored, "resume"), "submitter": "REFEREE"})
    advance_one(restored, "later-action")
    restored.mutate("PAUSE", {**cursor(restored, "pause-again"), "submitter": "REFEREE"})
    assert restored.fork(body)["child_game_id"] == child_id
    assert canonical(store.get(child_id).manifest) == child_manifest


def test_h1_rejects_correction_and_exports_incremental_events_jsonl(tmp_path: Path) -> None:
    import json

    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config(), seed=171)
    advance_one(game, "move")
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    body = {
        **cursor(game, "fork"),
        "checkpoint_seq": 0,
        "patch": {},
        "reason": "不能在单真人模式修订",
        "submitter": "REFEREE",
    }
    with pytest.raises(SessionConflict, match="三真人"):
        game.preview(body)
    client = TestClient(create_app(battle_store=store))
    base = f"/api/v2/human-games/{game.identifier}"
    events = client.get(base + "/events?after_seq=-1&limit=1").json()
    assert len(events["events"]) == 1
    later = client.get(base + f"/events?after_seq={events['next_seq']}").json()
    assert all(event["sequence"] > events["next_seq"] for event in later["events"])
    exported = client.get(base + "/replay.jsonl")
    assert exported.status_code == 200
    lines = [json.loads(line) for line in exported.text.splitlines()]
    assert lines[0]["manifest"]["data_labels"] == ["TEST"]
    assert lines[-1]["record_type"] == "terminal"
    assert not any(
        '"seed"' in line or '"plantation_deck"' in line for line in exported.text.splitlines()
    )


def test_model_identity_is_frozen_and_corruption_stops_recovery(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config(), seed=171)
    advance_one(game, "move")
    with pytest.raises(ValueError):
        BattleSessionStore(tmp_path, FakeRegistry(FakeProvider("other")), test_mode=True).get(
            game.identifier
        )
    with pytest.raises(ValueError, match="source identity"):
        BattleSessionStore(
            tmp_path, registry, test_mode=True, execution_identity={"kind": "changed"}
        ).get(game.identifier)
    commit = game.journal.path(0, "commit")
    commit.write_text('{"payload":{},"sha256":"bad"}', encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)


def test_inflight_same_request_retry_never_gets_false_final_rejection(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    initial = store.create(config(), seed=171)
    human_seat = (initial.env.agent_selection + 1) % 4
    game = store.create({**config(human_seats=[human_seat]), "request_id": "model-first"}, seed=171)
    body = {**cursor(game, "retry-inflight"), "submitter": "SYSTEM"}

    def retry() -> None:
        with pytest.raises(SessionConflict, match="推理请求"):
            game.advance(body)
        assert game.receipt("retry-inflight")["status"] == "NOT_FOUND"

    registry.provider.hook = retry
    game.advance(body)
    assert game.receipt("retry-inflight")["status"] == "COMMITTED"
    assert game.sequence == 1 and registry.provider.calls == 1


@pytest.mark.parametrize("mode", ["H1_A3", "H3_A1"])
def test_complete_fake_game_terminal_export_and_exact_recovery(
    tmp_path: Path, mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from puerto_rico.server import battle_match_report

    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config(mode, [0] if mode == "H1_A3" else [0, 1, 2]), seed=171)
    for i in range(4000):
        if game.env.done:
            break
        last_move = advance_one(game, f"complete-{i}")
    else:
        pytest.fail("fake complete game did not finish")
    assert game.env.final_scores and game.env.ranking_groups
    exported = game.export()
    assert (
        len([r for r in exported["records"] if r["kind"] in {"ACTION", "ALLOCATION"}])
        == game.sequence
    )
    assert exported["terminal"]["final_scores"] == game.env.final_scores
    client = TestClient(create_app(battle_store=store))
    base = f"/api/v2/human-games/{game.identifier}"
    # A lost terminal response can be requested again, even after a partial disk write.
    reports = tmp_path / "战报"
    summary = reports / f"{game.identifier}.txt"
    details = reports / f"{game.identifier}.json"
    before = game.fingerprint(), game.sequence, registry.provider.calls
    endpoint = "/actions" if "action_id" in last_move else "/advance"
    if "placements" in last_move:
        endpoint = "/colonist-allocation"
    publish = battle_match_report._publish

    def fail_text(path: Path, data: bytes) -> None:
        if path == summary:
            raise OSError("cannot write summary")
        publish(path, data)

    with monkeypatch.context() as patch:
        if mode == "H3_A1":
            patch.setattr(battle_match_report, "_publish", fail_text)
        retry = client.post(base + endpoint, json=last_move)
    assert retry.status_code == 200, retry.text
    assert retry.json()["receipt"]["committed"]
    assert retry.json()["match_report"] == ("failed" if mode == "H3_A1" else "saved")
    assert summary.exists() == (mode != "H3_A1")
    assert details.exists()
    written = details.stat().st_mtime_ns
    assert client.get(base).json()["match_report"] == "saved"
    assert (game.fingerprint(), game.sequence, registry.provider.calls) == before
    assert details.stat().st_mtime_ns == written
    assert sorted(reports.iterdir()) == [details, summary]
    text = summary.read_text(encoding="utf-8-sig")
    assert "建筑面分" in text and "大建筑奖励" in text and "第 1 轮" in text
    for seat, score in game.env.final_scores.items():
        assert f"{seat + 1} 席 {game.manifest['seat_names'][seat]}" in text
        assert f"{score} 分" in text
    public_json = client.get(base + "/replay")
    assert public_json.status_code == 200
    raw = details.read_text(encoding="utf-8")
    report = json.loads(raw)
    full = public_json.json()
    assert report["protocol"] == "local_battle_match_report_v1"
    assert report["manifest"] == full["manifest"]
    assert report["terminal"] == full["terminal"]
    assert report["state_fingerprint"] == full["state_fingerprint"]
    assert len(report["score_breakdown"]) == 4
    for entry in report["score_breakdown"]:
        total = entry["vp_chips"] + entry["printed_building_vp"] + entry["large_building_bonus"]
        assert entry["total_vp"] == total == game.env.final_scores[entry["seat"]]
    for r, original in zip(report["records"], full["records"], strict=True):
        for field in ("observation", "model_identity"):
            original["payload"].pop(field, None)
        assert r == original
    assert len(details.read_bytes()) < len(public_json.content) / 2
    assert '"seed":' not in raw and '"plantation_deck":' not in raw
    public_jsonl = client.get(base + "/replay.jsonl")
    assert public_jsonl.status_code == 200, public_jsonl.text
    terminal_line = json.loads(public_jsonl.text.splitlines()[-1])
    assert terminal_line["record_type"] == "terminal"
    assert terminal_line["terminal"] == public_json.json()["terminal"]
    assert terminal_line["terminal"]["final_scores"] == {
        str(seat): score for seat, score in game.env.final_scores.items()
    }
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.fingerprint() == game.fingerprint()
    assert restored.env.final_scores == game.env.final_scores
    assert restored.env.ranking_groups == game.env.ranking_groups
    assert list(game.directory.glob("terminal-*.json"))
    # A later annotation must refresh its public JSON without changing the game state.
    note = {
        **cursor(restored, "annotate-result"),
        "target_seq": restored.view()["human_decisions"][0]["sequence"],
        "text": "复盘备注",
        "submitter": "HUMAN",
    }
    fresh = TestClient(create_app(battle_store=restored.store))
    annotated = fresh.post(base + "/annotations", json=note)
    assert annotated.status_code == 200 and annotated.json()["match_report"] == "saved"
    assert json.loads(details.read_bytes())["annotations"][-1]["text"] == "复盘备注"
    assert restored.fingerprint() == before[0]
    with pytest.raises(OperationRejected):
        restored.human_action(
            {
                **cursor(restored, "after-terminal"),
                "actor": 0,
                "action_id": 0,
                "submitter": "REFEREE",
            }
        )


def test_v1_dummy_provider_preserves_fixed_seat_visibility_and_recovery(tmp_path: Path) -> None:
    from puerto_rico.server.human_session import HumanSessionStore

    class DummyLegacyPolicy:
        def act(self, observation: dict[str, Any], decision: Any, mask: tuple[bool, ...]) -> int:
            assert decision is not None
            assert "seed" not in observation and "plantation_deck" not in observation
            return next(i for i, allowed in enumerate(mask) if allowed)

    class DummyLegacyProvider:
        def identity(self) -> dict[str, Any]:
            return {
                "model_id": "TEST_V1",
                "checkpoint_sha256": "TEST_ONLY",
                "config_sha256": "TEST_ONLY",
                "inference_mode": "deterministic",
            }

        def get(self) -> DummyLegacyPolicy:
            return DummyLegacyPolicy()

    class SeededLegacyStore(HumanSessionStore):
        def create(self, seed: int | None = None) -> Any:
            return super().create(171 if seed is None else seed)

    provider = DummyLegacyProvider()
    store = SeededLegacyStore(tmp_path / "v1-test-only", provider)
    client = TestClient(create_app(human_store=store))
    created = client.post("/api/human-games", json={})
    assert created.status_code == 200, created.text
    snapshot = created.json()
    identifier = snapshot["game_id"]
    game = store.get(identifier)
    assert game.manifest["protocol"] == "human_frozen_policy_session_v1"
    assert game.manifest["ruleset_version"] == game.env.ruleset_version == "basic-4p-v2"
    assert game.manifest["seat_sources"] == ["HUMAN", "MODEL", "MODEL", "MODEL"]
    assert snapshot["view"]["players"][0]["secret_vp"] is not None
    assert all(
        player["secret_vp"] is None and player["secret_vp_hidden"]
        for player in snapshot["view"]["players"][1:]
    )
    assert "seed" not in snapshot and "plantation_deck" not in snapshot["view"]
    for invalid in ({"human_seats": [3]}, {"mode": "H3_A1"}, {"model_id": "other"}):
        assert client.post("/api/human-games", json=invalid).status_code == 400
    assert client.get(f"/api/human-games/{identifier}?viewer=3").status_code == 400
    assert client.get(f"/api/human-games/{identifier}?debug=true").status_code == 400
    while snapshot["bot_pending"]:
        snapshot = client.get(f"/api/human-games/{identifier}").json()
    assert game.env.agent_selection == 0
    body = {
        "request_id": "legacy-human",
        "decision_seq": snapshot["decision_seq"],
        "action_id": snapshot["actions"][0]["action_id"],
    }
    assert (
        client.post(f"/api/human-games/{identifier}/actions", json={**body, "actor": 3}).status_code
        == 422
    )
    submitted = client.post(f"/api/human-games/{identifier}/actions", json=body)
    assert submitted.status_code == 200, submitted.text
    before_sequence = game.sequence
    before_fingerprint = game.fingerprint()
    restored = SeededLegacyStore(tmp_path / "v1-test-only", provider).get(identifier)
    assert restored.sequence == before_sequence
    assert restored.fingerprint() == before_fingerprint
    assert restored.manifest == game.manifest
    restored.apply(body["action_id"], "HUMAN", body["request_id"], body["decision_seq"])
    assert restored.sequence == before_sequence
    assert restored.fingerprint() == before_fingerprint


def test_terminal_jsonl_serializes_integer_score_keys_at_http_boundary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    store = BattleSessionStore(tmp_path, FakeRegistry(), test_mode=True)
    game = store.create(config(), seed=171)
    terminal = {
        "final_scores": {0: 34, 1: 28, 2: 21, 3: 18},
        "ranking_groups": [[0], [1], [2], [3]],
    }
    exported = {
        "manifest": {"data_labels": ["TEST"]},
        "origin_steps": [],
        "records": [],
        "terminal": terminal,
        "state_fingerprint": "TEST_FINGERPRINT",
    }
    monkeypatch.setattr(game, "export", lambda: exported)
    client = TestClient(create_app(battle_store=store))
    base = f"/api/v2/human-games/{game.identifier}"
    public_json = client.get(base + "/replay")
    public_jsonl = client.get(base + "/replay.jsonl")
    assert public_json.status_code == 200
    assert public_jsonl.status_code == 200, public_jsonl.text
    lines = [json.loads(line) for line in public_jsonl.text.splitlines()]
    assert lines[-1]["terminal"] == public_json.json()["terminal"]
    assert lines[-1]["terminal"]["final_scores"] == {"0": 34, "1": 28, "2": 21, "3": 18}
    assert all(type(key) is int for key in terminal["final_scores"])


def human_mayor(game: Any, *, existing: bool = False) -> dict[str, Any]:
    for i in range(500):
        allocation = game.view()["allocation"]
        if allocation is not None and (
            not existing or any(t["current"] for t in allocation["targets"])
        ):
            assert isinstance(allocation, dict)
            return allocation
        advance_one(game, f"reach-mayor-{game.sequence}-{i}")
    pytest.fail("human Mayor decision was not reached")


def allocation_body(game: Any, request_id: str) -> dict[str, Any]:
    allocation = game.view()["allocation"]
    assert allocation is not None
    remaining = allocation["total"]
    placements = []
    for target in allocation["targets"]:
        amount = min(remaining, target["capacity"])
        placements.append({"target_id": target["target_id"], "amount": amount})
        remaining -= amount
    return {
        **cursor(game, request_id),
        "actor": allocation["actor"],
        "submitter": "REFEREE",
        "placements": placements,
    }


def test_human_allocation_preserves_layout_and_is_one_durable_action(tmp_path: Path) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    metadata = human_mayor(game, existing=True)
    assert game.manifest["protocol"] == "local_table_session_v3"
    assert game.view()["actions"] == [] and game.view()["micro"] is None
    assert (
        sum(t["initial"] for t in metadata["targets"]) + metadata["received"] == metadata["total"]
    )
    assert all(t["current"] == t["initial"] for t in metadata["targets"])
    original_key = metadata["allocation_key"]
    game.mutate("PAUSE", {**cursor(game, "pause-form"), "submitter": "REFEREE"})
    assert game.view()["allocation"]["allocation_key"] == original_key
    assert game.view()["allocation"]["can_submit"] is False
    game.mutate("RESUME", {**cursor(game, "resume-form"), "submitter": "REFEREE"})
    assert game.view()["allocation"]["allocation_key"] == original_key
    body = allocation_body(game, "form")
    # Target order is a transport detail; the server compiles its own canonical order.
    body["placements"].reverse()
    before_sequence, before_journal = game.sequence, game.journal_sequence
    result = game.human_allocation(body)
    assert game.sequence == before_sequence + 1 and game.journal_sequence == before_journal + 1
    assert result["semantic_action"]["action_type"] == "submit_colonist_allocation"
    assert result["semantic_complete"] and not result["micro_step"]
    labels = {target["target_id"]: target["label"] for target in metadata["targets"]}
    assert all(
        detail["label"] == labels[detail["target_id"]] for detail in result["allocation_details"]
    )
    record = game.records[-1]
    assert record["request"]["kind"] == "ALLOCATION"
    assert record["request"]["payload"]["entry_mode"] == "ATOMIC_FORM_COMPILED_MICRO"
    assert "observation" in record["request"]["payload"]
    assert len(record["request"]["payload"]["internal_action_ids"]) == len(metadata["targets"]) + 1
    game.human_allocation(body)
    assert game.sequence == before_sequence + 1
    actor = body["actor"]
    assert game.view()["last_actions"][actor]["sequence"] == before_sequence
    assert game.history()["history"][-1]["sequence"] == before_sequence
    game.mutate(
        "ANNOTATION",
        {
            **cursor(game, "form-note"),
            "submitter": "REFEREE",
            "target_seq": before_sequence,
            "text": "整单分配理由",
        },
    )
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.fingerprint() == game.fingerprint()
    assert restored.view()["last_actions"] == game.view()["last_actions"]
    assert restored.annotations()[-1]["target_seq"] == before_sequence


@pytest.mark.parametrize("invalid", ["sum", "san_juan", "duplicate", "unknown", "bool"])
def test_invalid_allocation_cannot_mutate_live_state_or_leave_intent(
    tmp_path: Path,
    invalid: str,
) -> None:
    store = BattleSessionStore(tmp_path, FakeRegistry(), test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    metadata = human_mayor(game)
    body = allocation_body(game, invalid)
    if invalid == "sum":
        body["placements"][0]["amount"] += 1
    elif invalid == "san_juan":
        for p in body["placements"]:
            p["amount"] = metadata["total"] if p["target_id"] == "san_juan" else 0
    elif invalid == "duplicate":
        body["placements"][0]["target_id"] = "san_juan"
    elif invalid == "unknown":
        body["placements"][0]["target_id"] = "building:99"
    else:
        body["placements"][0]["amount"] = True
    before = game.fingerprint()
    sequence, journal_sequence = game.sequence, game.journal_sequence
    with pytest.raises(OperationRejected):
        game.human_allocation(body)
    assert game.fingerprint() == before
    assert game.sequence == sequence and game.journal_sequence == journal_sequence
    assert not game.journal.path(journal_sequence, "intent").exists()
    assert not game.recovery_required


@pytest.mark.parametrize("boundary", ["intent", "after_step", "after_commit"])
def test_allocation_crash_recovers_one_complete_transaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    human_mayor(game)
    body = allocation_body(game, "crash-form")
    before = game.sequence

    def crash(*args: Any, **kwargs: Any) -> None:
        raise OSError("interrupted atomic form")

    target = game.journal if boundary == "after_step" else game
    method = {"intent": "execute", "after_step": "commit", "after_commit": "accept"}[boundary]
    monkeypatch.setattr(target, method, crash)
    with pytest.raises(OSError):
        game.human_allocation(body)
    restored = store.get(game.identifier)
    assert restored.sequence == before + 1 and restored.lock is game.lock
    assert restored.receipt("crash-form")["receipt"]["semantic_complete"]
    fingerprint = restored.fingerprint()
    restored.human_allocation(body)
    assert restored.sequence == before + 1 and restored.fingerprint() == fingerprint


def test_allocation_api_blocks_micro_actions_and_replays_in_fork_origin(tmp_path: Path) -> None:
    import json

    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 1, 2]), seed=171)
    human_mayor(game)
    client = TestClient(create_app(battle_store=store))
    base = f"/api/v2/human-games/{game.identifier}"
    action_id = next(i for i, yes in enumerate(game.env.action_mask()) if yes)
    refused = client.post(
        base + "/actions",
        json={
            **cursor(game, "old-micro"),
            "actor": game.env.agent_selection,
            "action_id": action_id,
        },
    )
    assert refused.status_code == 409 and refused.json()["request_status"] == "REJECTED"
    body = allocation_body(game, "api-form")
    assert (
        client.post(base + "/colonist-allocation", json={**body, "actor": True}).status_code == 422
    )
    result = client.post(base + "/colonist-allocation", json=body)
    assert result.status_code == 200, result.text
    assert result.json()["receipt"]["semantic_complete"]
    checkpoint = game.sequence
    last_actions = game.view()["last_actions"]
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    fork = {
        **cursor(game, "fork-form"),
        "checkpoint_seq": checkpoint,
        "patch": {},
        "reason": "整单之后回退分支",
        "submitter": "REFEREE",
    }
    child = store.get(game.fork(fork)["child_game_id"])
    assert any(step["kind"] == "ALLOCATION" for step in child.manifest["origin_steps"])
    assert child.view()["last_actions"] == last_actions
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(child.identifier)
    assert restored.fingerprint() == child.fingerprint()
    assert restored.view()["last_actions"] == last_actions
    jsonl = client.get(f"/api/v2/human-games/{child.identifier}/replay.jsonl")
    assert jsonl.status_code == 200
    lines = [json.loads(line) for line in jsonl.text.splitlines()]
    assert any(
        line["record_type"] == "origin" and line["step"]["kind"] == "ALLOCATION" for line in lines
    )


def test_trading_effects_use_public_sale_and_restore_per_seat_last_action(tmp_path: Path) -> None:
    from puerto_rico.core.actions import ChooseRole, SellGood
    from puerto_rico.core.enums import Good, Role

    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    initial = store.create(config(), seed=171)
    actor = initial.env.agent_selection
    seats = [s for s in range(4) if s != (actor + 1) % 4]
    game = store.create({**config("H3_A1", seats), "request_id": "trade"}, seed=171)
    board = game.correction_board(0)["board"]
    board["players"][actor]["goods"]["corn"] += 1
    board["goods_supply"]["corn"] -= 1
    board["trading_house"] = ["indigo", "sugar", "tobacco"]
    for good in board["trading_house"]:
        board["goods_supply"][good] -= 1
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    child = store.get(
        game.fork(
            {
                **cursor(game, "setup-trade"),
                "checkpoint_seq": 0,
                "patch": board,
                "reason": "构造第四桶交易局面",
                "submitter": "REFEREE",
            }
        )["child_game_id"]
    )
    child.mutate("RESUME", {**cursor(child, "resume"), "submitter": "REFEREE"})
    child.human_action(
        {
            **cursor(child, "choose-trader"),
            "actor": actor,
            "submitter": "HUMAN",
            "action_id": child.env.codec.encode(ChooseRole(Role.TRADER)),
        }
    )
    receipt = child.human_action(
        {
            **cursor(child, "sell-fourth"),
            "actor": actor,
            "submitter": "HUMAN",
            "action_id": child.env.codec.encode(SellGood(Good.CORN)),
        }
    )
    effect = receipt["display_effects"][0]
    assert effect["before"] == ["indigo", "sugar", "tobacco"]
    assert effect["full_contents"] == ["indigo", "sugar", "tobacco", "corn"]
    assert effect["sold_good"] == "corn" and effect["filled_then_cleared"]
    assert effect["after"] == [] and child.view()["view"]["trading_house"] == []
    assert child.view()["last_actions"][actor]["semantic_action"]["action_type"] == "sell_good"
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(child.identifier)
    assert restored.view()["display_effects"] == receipt["display_effects"]
    assert restored.view()["last_actions"] == child.view()["last_actions"]
    historical_trade = child.view()["last_trading_action"]
    assert historical_trade["round"] == receipt["round"]
    advance_one(child, "unrelated-after-sale")
    assert child.view()["last_completed_action"] != historical_trade
    assert child.view()["last_trading_action"] == historical_trade
    assert child.view()["display_effects"] == receipt["display_effects"]
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(child.identifier)
    assert restored.view()["last_trading_action"] == historical_trade
    child.mutate("PAUSE", {**cursor(child, "pause-trade-history"), "submitter": "REFEREE"})
    descendant = store.get(
        child.fork(
            {
                **cursor(child, "trade-history-fork"),
                "checkpoint_seq": child.sequence,
                "patch": {},
                "reason": "保留最近历史交易摘要",
                "submitter": "REFEREE",
            }
        )["child_game_id"]
    )
    assert descendant.view()["last_trading_action"] == historical_trade
    assert descendant.view()["display_effects"] == receipt["display_effects"]
    assert (
        BattleSessionStore(tmp_path, registry, test_mode=True)
        .get(descendant.identifier)
        .view()["last_trading_action"]
        == historical_trade
    )


def test_ai_mayor_micro_retains_last_actions_until_semantic_complete(tmp_path: Path) -> None:
    from puerto_rico.rl.action_codec import MayorAllocationMicroState

    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    initial = store.create(config(), seed=171)
    human_seat = (initial.env.agent_selection + 1) % 4
    game = store.create({**config(human_seats=[human_seat]), "request_id": "ai-mayor"}, seed=171)
    for i in range(500):
        if (
            game.manifest["seat_sources"][game.env.agent_selection] == "MODEL"
            and isinstance(game.env._micro, MayorAllocationMicroState)
            and game.env._micro.index == 0
        ):
            break
        advance_one(game, f"reach-ai-{i}")
    else:
        pytest.fail("AI Mayor micro decision was not reached")
    maximum = game.env._micro.max_steps
    previous = game.view()["last_actions"]
    actor, first_sequence = game.env.agent_selection, game.sequence
    for i in range(maximum):
        receipt = game.advance({**cursor(game, f"ai-group-{i}"), "submitter": "SYSTEM"})
        assert receipt["action_group_start_seq"] == first_sequence
        if receipt["semantic_action"] is not None:
            assert receipt["semantic_complete"] and not receipt["micro_step"]
            break
        assert receipt["micro_step"] and not receipt["semantic_complete"]
        assert game.view()["last_actions"] == previous
    else:
        pytest.fail("bounded AI group did not complete")
    last = game.view()["last_actions"][actor]
    assert last["semantic_action"]["action_type"] == "submit_colonist_allocation"
    assert last["group_start_seq"] == first_sequence
    assert last["allocation_details"]
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.view()["last_actions"] == game.view()["last_actions"]


def test_unverifiable_display_summary_is_explicit_and_cannot_fail_game_replay() -> None:
    from puerto_rico.server.battle_display import trading_house_effects

    effect = trading_house_effects([], [], [{"event_type": "good_sold", "good": "corn"}])
    assert effect[0]["kind"] == "DISPLAY_WARNING"
    assert effect[0]["code"] == "TRADING_TRANSITION_UNVERIFIED"


def test_clear_only_trade_effect_uses_committed_before_after_without_fabricating_sale() -> None:
    from puerto_rico.server.battle_display import trading_house_effects

    before = ["corn", "indigo", "sugar", "tobacco"]
    events = [{"event_type": "action_passed", "actor": 2}]
    effect = trading_house_effects(before, [], events)[0]
    assert effect["kind"] == "TRADING_HOUSE" and effect["cleared"]
    assert effect["sold_good"] is None and effect["full_contents"] == before
    assert not effect["filled_then_cleared"] and effect["after"] == []


def test_long_save_directory_keeps_request_publication_atomic(tmp_path: Path) -> None:
    """A 255-character final path fits Windows even when the full request ID is used."""
    from puerto_rico.server.session_journal import write_once

    parent = tmp_path / ("s" * max(1, 168 - len(str(tmp_path))))
    target = parent / ("r" * 80 + ".json")
    body = {"status": "REJECTED"}
    write_once(target, body)
    write_once(target, body)
    assert read_verified(target) == body
    assert list(parent.iterdir()) == [target]
    with pytest.raises(ValueError, match="immutable"):
        write_once(target, {"status": "changed"})
