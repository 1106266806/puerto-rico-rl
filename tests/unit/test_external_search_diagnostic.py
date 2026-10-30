"""Forced-action compression must preserve exact underlying transitions."""

import random

from scripts.external_search_bridge import ForwardModel
from scripts.external_search_diagnostic import CompressedModel

from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv


def test_compression_matches_explicit_unique_continuations() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=19312)
    plain = ForwardModel(env)
    compressed = CompressedModel(plain.clone().env)
    rng = random.Random(17)
    for _ in range(10000):
        if plain.is_terminal():
            break
        legal = plain.legal_actions()
        assert legal == compressed.legal_actions()
        choice = rng.choice(legal)
        plain.step(choice)
        while not plain.is_terminal() and len(plain.legal_actions()) == 1:
            plain.step(plain.legal_actions()[0])
        compressed.step(choice)
        assert state_hash(plain.env.state) == state_hash(compressed.env.state)
        assert plain.env._micro == compressed.env._micro
    assert plain.is_terminal() and compressed.is_terminal()
