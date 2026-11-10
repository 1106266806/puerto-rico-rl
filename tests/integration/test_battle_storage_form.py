"""Captain full-form validation and recovery through the v2 API."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_battle_session import FakeRegistry, config, cursor

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.server.app import create_app
from puerto_rico.server.battle_session import BattleSession, BattleSessionStore
from puerto_rico.server.corrections import public_correction_board


def storage_game(directory: Path) -> tuple[TestClient, BattleSession, str]:
    registry = FakeRegistry()
    store = BattleSessionStore(directory, registry, test_mode=True)
    game = store.create(config("H3_A1", [0, 2, 3]), seed=171)
    game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
    board = public_correction_board(game.env)
    player = board["players"][3]
    for good in ("corn", "indigo"):
        player["goods"][good] = 2
        board["goods_supply"][good] -= 2
    for ship, good in zip(board["cargo_ships"], ("sugar", "tobacco", "coffee"), strict=True):
        ship.update(good=good, load=ship["capacity"])
        board["goods_supply"][good] -= ship["capacity"]
    player["buildings"].append({"kind": "small_warehouse", "colonists": 1})
    board["building_supply"]["small_warehouse"] -= 1
    board["colonist_supply"] -= 1
    patch = {
        key: board[key]
        for key in ("players", "goods_supply", "cargo_ships", "building_supply", "colonist_supply")
    }
    branch = game.fork(
        {
            **cursor(game, "fixture-fork"),
            "checkpoint_seq": 0,
            "patch": patch,
            "reason": "TEST with full ships and an occupied small warehouse",
            "submitter": "REFEREE",
        }
    )
    game = store.get(branch["child_game_id"])
    game.mutate("RESUME", {**cursor(game, "resume"), "submitter": "REFEREE"})
    endpoint = f"/api/v2/human-games/{game.identifier}"
    client = TestClient(create_app(battle_store=store))
    captain = client.post(
        endpoint + "/actions",
        json={
            **cursor(game, "captain"),
            "actor": 3,
            "action_id": ActionCodec.encode(ChooseRole(Role.CAPTAIN)),
        },
    )
    assert captain.status_code == 200, captain.text
    assert captain.json()["storage"]["actor"] == 3
    return client, game, endpoint


def test_storage_form_validates_whole_plan_and_retries_exactly_once(tmp_path: Path) -> None:
    client, game, endpoint = storage_game(tmp_path)
    storage = client.get(endpoint).json()["storage"]
    assert storage["goods"] == ["corn", "indigo", "sugar", "tobacco", "coffee"]
    assert storage["current"] == [2, 2, 0, 0, 0]
    assert storage["index"] == 0 and storage["can_submit"]
    assert [2, 1, 0, 0, 0] in storage["plans"]
    assert [2, 2, 0, 0, 0] not in storage["plans"]
    assert client.get(endpoint + "/requests/captain").json()["snapshot"]["storage"] == storage

    before = game.sequence
    rejected = client.post(
        endpoint + "/storage-plan",
        json={**cursor(game, "invalid"), "actor": 3, "kept": [2, 2, 0, 0, 0]},
    )
    assert rejected.status_code == 409 and rejected.json()["terminal"]
    assert game.sequence == before

    body = {**cursor(game, "form"), "actor": 3, "kept": [2, 1, 0, 0, 0]}
    result = client.post(endpoint + "/storage-plan", json=body)
    assert result.status_code == 200, result.text
    result_view = result.json()
    assert result_view["storage"] is None and result_view["decision_seq"] == before + 6
    assert result_view["receipt"]["request_id"] == "form"
    assert result_view["receipt"]["semantic_complete"]
    assert result_view["view"]["players"][3]["goods"] == dict(
        zip(storage["goods"], body["kept"], strict=True)
    )
    assert client.post(endpoint + "/storage-plan", json=body).json() == result_view
    assert game.sequence == before + 6
    changed = client.post(endpoint + "/storage-plan", json={**body, "kept": [1, 2, 0, 0, 0]})
    assert changed.status_code == 409
    assert client.get(endpoint + "/requests/form").json()["status"] == "COMMITTED"


def test_storage_form_respects_a_legacy_saved_prefix(tmp_path: Path) -> None:
    client, game, endpoint = storage_game(tmp_path)
    legacy = client.post(
        endpoint + "/actions",
        json={
            **cursor(game, "legacy-corn"),
            "actor": 3,
            "action_id": ActionCodec.storage_set_base + 1,
        },
    )
    assert legacy.status_code == 200, legacy.text
    storage = legacy.json()["storage"]
    assert storage["index"] == 1 and storage["values"][0] == 1
    assert all(plan[0] == 1 for plan in storage["plans"])
    invalid = client.post(
        endpoint + "/storage-plan",
        json={**cursor(game, "mismatch"), "actor": 3, "kept": [0, 2, 0, 0, 0]},
    )
    assert invalid.status_code == 409
    allowed = client.post(
        endpoint + "/storage-plan",
        json={**cursor(game, "compatible"), "actor": 3, "kept": [1, 2, 0, 0, 0]},
    )
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["view"]["players"][3]["goods"]["indigo"] == 2


@pytest.mark.parametrize("pause_before_retry", [False, True])
def test_storage_form_recovers_after_an_interrupted_micro_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pause_before_retry: bool
) -> None:
    client, game, endpoint = storage_game(tmp_path)
    body = {**cursor(game, "retry-form"), "actor": 3, "kept": [2, 1, 0, 0, 0]}
    before = game.sequence
    journal_index = game.journal_sequence
    commit = game.journal.commit

    def interrupted(record: dict[str, Any], result: dict[str, Any]) -> None:
        if record["sequence"] == journal_index + 1:
            raise OSError("TEST interruption after a storage intent")
        commit(record, result)

    monkeypatch.setattr(game.journal, "commit", interrupted)
    failed = client.post(endpoint + "/storage-plan", json=body)
    assert failed.status_code == 503 and game.recovery_required
    resumed = client.get(endpoint).json()
    assert resumed["decision_seq"] == before + 2
    assert resumed["view"]["players"][3]["goods"]["indigo"] == 2
    assert resumed["storage"]["index"] == 2 and resumed["storage"]["values"][:2] == [2, 1]
    assert client.get(endpoint + "/requests/retry-form").json()["status"] == "NOT_FOUND"

    if pause_before_retry:
        pause = client.post(
            endpoint + "/pause",
            json=cursor(game.store.get(game.identifier), "pause-mid-form"),
        )
        assert pause.status_code == 200 and not pause.json()["storage"]["can_submit"]
        retry = client.post(endpoint + "/storage-plan", json=body)
        assert retry.status_code == 409 and retry.json()["terminal"]
        assert client.get(endpoint + "/requests/retry-form").json()["status"] == "REJECTED"
        assert client.get(endpoint).json()["decision_seq"] == before + 2
        return

    retry = client.post(endpoint + "/storage-plan", json=body)
    assert retry.status_code == 200, retry.text
    assert retry.json()["decision_seq"] == before + 6
    assert retry.json()["view"]["players"][3]["goods"]["indigo"] == 1
    assert client.get(endpoint + "/requests/retry-form").json()["status"] == "COMMITTED"
