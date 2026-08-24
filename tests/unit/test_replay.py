from puerto_rico.core.engine import new_game
from puerto_rico.core.replay import Replay, state_hash
from puerto_rico.core.visibility import rules_visible_observation


def test_same_seed_has_same_full_state_hash_and_public_view() -> None:
    first = new_game(seed=99, governor=1)
    second = new_game(seed=99, governor=1)
    assert state_hash(first) == state_hash(second)
    assert rules_visible_observation(first, 0) == rules_visible_observation(second, 0)


def test_replay_envelope_contains_versioned_fields() -> None:
    replay = Replay.from_state(new_game(seed=5, governor=0))
    payload = replay.to_dict()
    assert payload["action_schema_version"] == 2
    assert payload["observation_schema_version"] == 1
    assert payload["seed"] == 5
