"""Check the actual tabletop targets, server validation and saved decisions after Hacienda."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_battle_session import FakeRegistry, config, cursor

from puerto_rico.core.actions import ChoosePlantation
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.server.app import create_app
from puerto_rico.server.battle_evolver_session import EVOLVER_MODEL_ID, BattleEvolverStore
from puerto_rico.server.battle_session import BattleSession, BattleSessionStore
from puerto_rico.server.session_journal import write_once


def _table(store: BattleSessionStore, actor: int, hut: int | None) -> BattleSession:
    """Use an audited correction at a role boundary so the entire fixture can replay."""
    parent = store.create(config("H3_A1", [3, 0, 1]), seed=171)
    parent.mutate("PAUSE", {**cursor(parent, "pause"), "submitter": "REFEREE"})
    board = parent.correction_board(0)["board"]
    for kind, occupied in [("hacienda", 1), ("construction_hut", hut)]:
        if occupied is not None:
            board["players"][actor]["buildings"].append({"kind": kind, "colonists": occupied})
            board["building_supply"][kind] -= 1
            board["colonist_supply"] -= occupied
    result = parent.fork(
        {
            **cursor(parent, "fixture"),
            "checkpoint_seq": 0,
            "patch": board,
            "reason": "Hacienda and quarry regression",
            "submitter": "REFEREE",
        }
    )
    child = store.get(result["child_game_id"])
    child.mutate("RESUME", {**cursor(child, "resume"), "submitter": "REFEREE"})
    return child


def _targets(snapshot: dict[str, Any]) -> dict[str, int]:
    return {a["target"]["key"]: a["action_id"] for a in snapshot["actions"]}


@pytest.mark.parametrize(
    ("actor", "hut", "eligible"),
    [(3, None, True), (3, 1, True), (0, 1, True), (0, 0, False), (0, None, False)],
)
def test_hacienda_board_and_recovery(
    tmp_path: Path, actor: int, hut: int | None, eligible: bool
) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    game = _table(store, actor, hut)
    endpoint = f"/api/v2/human-games/{game.identifier}"
    quarry = ActionCodec.encode(ChoosePlantation(take_quarry=True))

    with TestClient(create_app(battle_store=store)) as client:

        def click(key: str) -> dict[str, Any]:
            snapshot = client.get(endpoint).json()
            response = client.post(
                endpoint + "/actions",
                json={
                    **cursor(game, f"click-{game.sequence}"),
                    "actor": snapshot["actor"],
                    "action_id": _targets(snapshot)[key],
                },
            )
            assert response.status_code == 200, response.text
            return dict(response.json())

        assert client.get("/api/v2/models").json()["ruleset_version"] == "basic-4p-v2"
        before = click("settler")
        if actor != 3:
            before = click("pass")
        assert before["actor"] == actor
        assert set(_targets(before)) == {"use_hacienda", "pass"}
        after = click("use_hacienda")
        assert after["ruleset_version"] == "basic-4p-v2"
        assert after["actor"] == actor
        visible = after["view"]
        assert visible["visible_plantations"] == before["view"]["visible_plantations"]
        assert len(visible["players"][actor]["plantations"]) == 2
        assert "plantation_deck" not in visible and "plantation_discard" not in visible
        targets = _targets(after)
        assert "pass" in targets and "use_hacienda" not in targets
        assert ("quarry" in targets) == eligible
        assert game.env.action_mask()[quarry] == eligible
        # Reopen the pending normal choice before committing the quarry.
        fresh = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
        assert fresh.fingerprint() == game.fingerprint()
        assert fresh.env.action_mask()[quarry] == eligible
        if eligible:
            assert targets["quarry"] == quarry
            end = click("quarry")
        else:
            fingerprint = game.fingerprint()
            denied = client.post(
                endpoint + "/actions",
                json={**cursor(game, "illegal"), "actor": actor, "action_id": quarry},
            )
            assert denied.status_code in (400, 409)
            assert game.fingerprint() == fingerprint
            end = click("pass")
        assert end["actor"] == (actor + 1) % 4
        assert end["view"]["quarry_supply"] == 8 - int(eligible)
        player = end["view"]["players"][actor]
        assert len(player["quarries"]) == int(eligible)
        assert player["plantations"] == visible["players"][actor]["plantations"]
    restored = BattleSessionStore(tmp_path, registry, test_mode=True).get(game.identifier)
    assert restored.fingerprint() == game.fingerprint()
    assert restored.export()["manifest"]["ruleset_version"] == "basic-4p-v2"
    assert registry.provider.calls == 0


@pytest.mark.parametrize("model", ["F21_r0A", EVOLVER_MODEL_ID])
def test_old_save_rejected_before_loading_policy(tmp_path: Path, model: str) -> None:
    registry = FakeRegistry()
    store = BattleEvolverStore(tmp_path, registry, assets=tmp_path / "missing", test_mode=True)
    original = store.create(config(), seed=171)
    identifier = "battle-" + "b" * 32
    legacy = {
        **original.manifest,
        "model_identity": {"model_id": model},
        "session_id": identifier,
        "ruleset_version": "basic-4p-v1",
    }
    path = tmp_path / identifier / "manifest.json"
    write_once(path, legacy)
    before = path.read_bytes()
    with TestClient(create_app(battle_store=store)) as client:
        response = client.get("/api/v2/human-games/" + identifier)
        assert response.status_code == 409
        assert "规则版本" in response.json()["detail"]
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]
    assert registry.provider.calls == 0
