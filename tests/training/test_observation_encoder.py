import numpy as np

from puerto_rico.core.engine import new_game
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.ppo import ENCODER_FIELDS, encode_policy_observation, policy_input_size


def test_encoder_is_fixed_and_excludes_secret_fields() -> None:
    state = new_game(seed=17)
    observation = policy_observation(
        state, state.current_actor or 0, ActionCodec.legal_action_mask(state)
    )
    encoded = encode_policy_observation(observation)
    assert encoded.dtype == np.float32
    assert encoded.shape == (policy_input_size(),)
    assert ENCODER_FIELDS[-1] == "rank_by_player"
    assert "plantation_deck" not in ENCODER_FIELDS
    assert "secret_vp" not in ENCODER_FIELDS
