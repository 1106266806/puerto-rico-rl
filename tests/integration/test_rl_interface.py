import random

from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv


def test_rl_environment_runs_to_terminal_with_fixed_action_ids() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=21)
    chooser = random.Random(21)
    decisions = 0
    while not env.done:
        mask = env.action_mask()
        legal_ids = [index for index, is_legal in enumerate(mask) if is_legal]
        assert legal_ids
        env.step(chooser.choice(legal_ids))
        decisions += 1
        assert decisions < 5000
    assert env.terminated
    assert len(env.final_scores) == 4
    assert len(env.ranking) == 4


def test_action_mask_has_no_false_positive_or_false_negative_on_seeded_rollouts() -> None:
    for seed in range(20):
        state = new_game(seed=seed, governor=0)
        chooser = random.Random(seed)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            expected_ids = {ActionCodec.encode(action) for action in actions}
            mask = ActionCodec.legal_action_mask(state)
            actual_ids = {
                action_id for action_id, is_legal in enumerate(mask) if is_legal
            }
            assert actual_ids == expected_ids
            for action_id in actual_ids:
                decoded = ActionCodec.decode(action_id, state)
                assert ActionCodec.encode(decoded) == action_id
            apply_action(state, chooser.choice(actions))
