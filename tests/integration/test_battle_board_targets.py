"""The local table exposes stable display targets for its legal actions."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_battle_session import FakeRegistry, config, cursor

from puerto_rico.core.actions import BuildBuilding, ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.server.app import create_app
from puerto_rico.server.battle_session import BattleSessionStore


@pytest.mark.parametrize(
    ("role", "area"), [(Role.SETTLER, "plantations"), (Role.BUILDER, "buildings")]
)
def test_legal_action_targets_follow_the_current_public_board(
    tmp_path: Path, role: Role, area: str
) -> None:
    registry = FakeRegistry()
    store = BattleSessionStore(tmp_path, registry, test_mode=True)
    request = config(human_seats=[3])
    game = store.create(request, seed=171)
    endpoint = f"/api/v2/human-games/{game.identifier}"
    with TestClient(create_app(battle_store=store)) as client:
        created = client.post("/api/v2/human-games", json=request)
        assert created.status_code == 200, created.text
        role_actions = created.json()["actions"]
        assert len(role_actions) == len(Role)
        assert all(action["target"]["area"] == "roles" for action in role_actions)
        assert client.get(endpoint).json()["actions"] == role_actions
        assert game.sequence == registry.provider.calls == 0

        chosen = client.post(
            f"{endpoint}/actions",
            json={
                **cursor(game, "choose-role"),
                "actor": 3,
                "action_id": ActionCodec.encode(ChooseRole(role)),
            },
        )
        assert chosen.status_code == 200, chosen.text
        snapshot = chosen.json()
        options = snapshot["actions"]
        assert len(options) > 1 and all(action["target"]["area"] == area for action in options)
        assert [
            dict(action_id=action["action_id"], label=action["label"]) for action in options
        ] == (game.view()["actions"])
        if role is Role.SETTLER:
            crops = snapshot["view"]["visible_plantations"]
            assert crops[0] == crops[3] == "sugar"
            targets = {action["target"]["key"]: action["action_id"] for action in options}
            assert targets["0"] != targets["3"]
            assert "quarry" in targets
        else:
            for action in options:
                decoded = ActionCodec.decode(action["action_id"])
                target = decoded.building.value if isinstance(decoded, BuildBuilding) else "pass"
                assert action["target"]["key"] == target

        paused = client.post(f"{endpoint}/pause", json=cursor(game, "pause"))
        assert paused.status_code == 200, paused.text
        assert paused.json()["actions"] == []
        assert game.sequence == 1 and registry.provider.calls == 0
