import pytest

fastapi = pytest.importorskip("fastapi")


def test_authoritative_api_create_action_and_replay() -> None:
    from fastapi.testclient import TestClient

    from puerto_rico.server.app import create_app

    client = TestClient(create_app())
    created = client.post("/api/games", json={"seed": 42, "governor": 0})
    assert created.status_code == 200
    payload = created.json()
    game_id = payload["game_id"]
    assert payload["decision"]["actor"] == 0

    legal = client.get(f"/api/games/{game_id}/legal-actions", params={"viewer": 0})
    assert legal.status_code == 200
    action = legal.json()["actions"][0]
    submitted = client.post(f"/api/games/{game_id}/actions", json=action)
    assert submitted.status_code == 200

    replay = client.get(f"/api/games/{game_id}/replay")
    assert replay.status_code == 200
    replay_payload = replay.json()
    assert replay_payload["semantic_actions"]
    assert replay_payload["state_hash"]
    assert "seed" not in replay_payload
    assert "plantation_deck" not in replay_payload
    assert "rng_state" not in replay_payload

    debug_replay = client.get(f"/api/games/{game_id}/replay", params={"debug": True})
    assert debug_replay.status_code == 200
    assert debug_replay.json()["seed"] == 42


def test_api_payload_parser_accepts_new_optional_actions() -> None:
    from puerto_rico.core.actions import PassOptionalAction, ProduceGoods, UseHospice
    from puerto_rico.server.app import _action_from_payload

    assert isinstance(
        _action_from_payload({"action_type": "pass_optional_action"}), PassOptionalAction
    )
    assert isinstance(_action_from_payload({"action_type": "produce_goods"}), ProduceGoods)
    assert isinstance(_action_from_payload({"action_type": "use_hospice"}), UseHospice)


def test_builder_pass_is_available_and_executable_over_http() -> None:
    from fastapi.testclient import TestClient

    from puerto_rico.server.app import create_app

    client = TestClient(create_app())
    created = client.post(
        "/api/games",
        json={"seed": 7, "governor": 0, "human_seat": 0, "bot_seats": [1, 2, 3]},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]

    role_actions = client.get(f"/api/games/{game_id}/legal-actions", params={"viewer": 0}).json()[
        "actions"
    ]
    builder_role = next(action for action in role_actions if action.get("role") == "builder")
    chosen = client.post(f"/api/games/{game_id}/actions", json=builder_role)
    assert chosen.status_code == 200

    builder_actions = client.get(
        f"/api/games/{game_id}/legal-actions", params={"viewer": 0}
    ).json()["actions"]
    pass_action = next(
        action for action in builder_actions if action["action_type"] == "pass_optional_action"
    )
    passed = client.post(f"/api/games/{game_id}/actions", json=pass_action)
    assert passed.status_code == 200

    events = client.get(f"/api/games/{game_id}/events").json()["events"]
    assert any(event["event_type"] == "action_passed" for event in events)


def test_captain_tied_ship_choices_are_exposed_over_http() -> None:
    from puerto_rico.core.decisions import DecisionRequest
    from puerto_rico.core.enums import DecisionKind, Good, Phase, Role
    from puerto_rico.server.api import GameStore
    from puerto_rico.server.app import create_app

    store = GameStore()
    record = store.create(seed=701, governor=0, bot_seats=frozenset())
    record.state.current_role = Role.CAPTAIN
    record.state.phase = Phase.CAPTAIN
    record.state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    record.state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_SHIPMENT,
        round_index=1,
        role=Role.CAPTAIN,
    )
    record.state.players[0].goods[Good.CORN] = 2

    from fastapi.testclient import TestClient

    client = TestClient(create_app(store))
    response = client.get(f"/api/games/{record.game_id}/legal-actions", params={"viewer": 0})
    assert response.status_code == 200
    ship_ids = {
        action["ship_id"]
        for action in response.json()["actions"]
        if action["action_type"] == "ship_goods"
    }
    assert ship_ids == {0, 1, 2}
