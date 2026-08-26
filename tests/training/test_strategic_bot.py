import pytest

pytest.importorskip("torch")

from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.env import PuertoRicoEnv


def test_strategic_bot_is_deterministic_and_returns_a_legal_action() -> None:
    env = PuertoRicoEnv()
    observation, _ = env.reset(seed=0)
    bot = StrategicHeuristicBot()
    decision = env.state.pending_decision  # type: ignore[union-attr]
    assert decision is not None
    mask = env.action_mask(env.agent_selection)
    first = bot.act(observation, decision, mask)
    second = bot.act(observation, decision, mask)
    assert first == second
    assert mask[first]


def test_strategic_bot_can_finish_a_seeded_game_against_random_bots() -> None:
    env = PuertoRicoEnv()
    strategic = StrategicHeuristicBot()
    random_bots = {seat: RandomBot(seed=seat) for seat in range(1, 4)}
    env.reset(seed=7)

    # This smoke loop exercises ordinary and bounded composite decisions.
    while not env.done:
        actor = env.agent_selection
        decision = env.state.pending_decision  # type: ignore[union-attr]
        assert decision is not None
        policy = strategic if actor == 0 else random_bots[actor]
        action = policy.act(env.observe(actor), decision, env.action_mask(actor))
        env.step(action)

    assert env.final_scores
