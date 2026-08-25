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


def test_public_replay_redacts_seed_but_internal_replay_retains_it() -> None:
    replay = Replay.from_state(new_game(seed=6, governor=0))

    public_payload = replay.to_public_dict()
    internal_payload = replay.to_dict()

    assert "seed" not in public_payload
    assert "plantation_deck" not in public_payload
    assert internal_payload["seed"] == 6


def test_state_hash_includes_rng_checkpoint() -> None:
    first = new_game(seed=7, governor=0)
    second = new_game(seed=7, governor=0)
    second.rng.random()

    assert state_hash(first) != state_hash(second)
