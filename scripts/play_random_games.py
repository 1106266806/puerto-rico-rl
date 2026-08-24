"""Run full random four-player games and verify deterministic replay."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.replay import state_hash
from puerto_rico.core.visibility import rules_visible_observation


def _assert_invariants(state) -> None:
    state.validate_basic_invariants()
    for player in state.players:
        assert len(player.building_kinds) == len(set(player.building_kinds))
        assert player.city_spaces_used <= 12
        assert player.island_spaces_used <= 12
    loaded_goods = []
    for ship in state.cargo_ships:
        assert 0 <= ship.load <= ship.capacity
        if ship.good is not None:
            loaded_goods.append(ship.good)
    assert len(loaded_goods) == len(set(loaded_goods))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    total_steps = 0
    for index in range(args.games):
        game_seed = args.seed + index
        state = new_game(seed=game_seed, governor=0)
        actions = []
        chooser = random.Random(game_seed)
        while not state.game_over:
            legal = legal_actions(state, state.current_actor)
            if not legal:
                raise RuntimeError(
                    f"no legal action at seed={game_seed}, phase={state.phase}, "
                    f"decision={state.pending_decision}"
                )
            action = chooser.choice(legal)
            actions.append(action)
            apply_action(state, action)
            _assert_invariants(state)
            total_steps += 1
            if total_steps > args.games * 5000:
                raise RuntimeError("rollout exceeded the per-game safety bound")

        replay_state = new_game(seed=game_seed, governor=0)
        for action in actions:
            apply_action(replay_state, action)
        if state_hash(state) != state_hash(replay_state):
            raise RuntimeError(f"deterministic replay mismatch at seed={game_seed}")
        view = rules_visible_observation(state, state.governor)
        assert "plantation_deck" not in view
    print(f"random games={args.games} seed={args.seed} decisions={total_steps} status=PASS")


if __name__ == "__main__":
    main()
