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
