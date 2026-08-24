import random

from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.replay import state_hash


def test_random_rollout_and_replay_for_multiple_seeds() -> None:
    for seed in range(10):
        state = new_game(seed=seed, governor=0)
        actions = []
        chooser = random.Random(seed)
        while not state.game_over:
            legal = legal_actions(state, state.current_actor)
            assert legal
            action = chooser.choice(legal)
            actions.append(action)
            apply_action(state, action)
        replay = new_game(seed=seed, governor=0)
        for action in actions:
            apply_action(replay, action)
        assert state_hash(state) == state_hash(replay)
