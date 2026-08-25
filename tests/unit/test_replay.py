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
    assert payload["replay_schema_version"] == 2
    assert payload["action_schema_version"] == 3
    assert payload["observation_schema_version"] == 2
    assert payload["seed"] == 5
    assert payload["requested_governor"] == 0
    assert payload["ranking_groups"] == []


def test_random_governor_replay_same_process_preserves_initial_market() -> None:
    original = new_game(seed=51, governor=None)
    replay = Replay.from_state(original)
    restored = new_game(seed=replay.seed, governor=replay.requested_governor)

    assert replay.requested_governor is None
    assert restored.initial_governor == original.initial_governor
    assert restored.face_up_plantations == original.face_up_plantations
    assert state_hash(restored) == state_hash(original)


def test_explicit_governor_replay_remains_distinguishable() -> None:
    random_governor = new_game(seed=52, governor=None)
    explicit_governor = new_game(seed=52, governor=random_governor.initial_governor)

    assert Replay.from_state(random_governor).requested_governor is None
    assert (
        Replay.from_state(explicit_governor).requested_governor
        == explicit_governor.initial_governor
    )
    assert state_hash(random_governor) != state_hash(explicit_governor)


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
