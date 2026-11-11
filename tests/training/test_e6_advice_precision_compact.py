"""Synthetic terminal contracts reject tampered core, logs, RNG and identities."""

import copy
import pickle
import random
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from scripts import e6_advice_precision_work as work
from scripts.p2_transactions import fingerprint

from puerto_rico.core import scoring
from puerto_rico.rl.env import PuertoRicoEnv


@pytest.fixture
def terminal():
    env = PuertoRicoEnv()
    env.reset(seed=19)
    # A synthetic terminal is adequate for serializer-contract tests; no policy runs.
    env.state.game_over = True
    env.terminated = True
    env.truncated = False
    env.state.final_scores = scoring.final_scores(env.state.players)
    env.state.ranking_groups = scoring.ranking_groups(env.state.players, env.final_scores)
    scene = dict(seed=19, seat=0)
    lane = SimpleNamespace(
        env=env, spec=scene, actions=[], micro_actions=0, expert_actions=0, bots={}
    )
    frame = work.core_frame(lane)
    result = dict(
        spec=scene,
        state_hash=frame["state_hash"],
        replay_verified=True,
        actions=[],
        scores=env.final_scores,
        ranking_groups=env.ranking_groups,
        micro_actions=0,
        expert_actions=0,
    )
    value = dict(
        contract=work.COMPACT_CONTRACT,
        references={},
        first=None,
        terminal_core=frame,
        result=result,
        rng=torch.Generator().manual_seed(99).get_state(),
        terminal_opponents=dict(contract=work.DIGEST_CONTRACT, seats={}),
        arbitrary_midgame_resume=False,
    )
    return value, scene, lane


def test_compact_roundtrip_captures_every_core_field_and_does_not_alias(terminal):
    value, scene, lane = terminal
    assert work.verified_terminal(value, scene) == lane.env.final_scores
    lane.env.state.players[0].doubloons += 1
    assert pickle.loads(value["terminal_core"]["env"]).state.players[0].doubloons != (
        lane.env.state.players[0].doubloons
    )
    decoded = pickle.loads(pickle.dumps(value, protocol=5))
    assert fingerprint(decoded) == fingerprint(value)
    work.verified_terminal(decoded, scene)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda x: x.update(contract="wrong"),
        lambda x: x["terminal_core"].update(core_fingerprint="wrong"),
        lambda x: x["terminal_core"].update(state_hash="wrong"),
        lambda x: x["terminal_core"].update(action_schema_version=999),
        lambda x: x["terminal_core"].update(observation_schema_version=999),
        lambda x: x["result"].update(replay_verified=False),
        lambda x: x["result"].update(scores={0: 999}),
        lambda x: x["result"].update(actions=[{}]),
        lambda x: x["result"].update(micro_actions=1),
        lambda x: x.update(rng=torch.zeros(3)),
        lambda x: x["terminal_opponents"].update(contract="wrong"),
    ],
)
def test_mutated_complete_contract_is_refused(terminal, mutation):
    value, scene, _lane = terminal
    mutation(value)
    with pytest.raises(ValueError):
        work.verified_terminal(value, scene)


def test_nonterminal_or_truncated_full_core_is_rejected_even_with_updated_fingerprint(terminal):
    value, scene, lane = terminal
    lane.env.terminated = False
    value["terminal_core"] = work.core_frame(lane)
    with pytest.raises(ValueError, match="natural terminal"):
        work.verified_terminal(value, scene)


def test_full_and_compact_compare_decoded_env_not_pickle_memo_layout(terminal):
    value, _scene, lane = terminal
    full = dict(first=None, lane={}, result=value["result"], rng=value["rng"])

    def restore(_snapshot):
        return lane

    work.verify_compact(value, full, restore)
    corrupt = copy.deepcopy(value)
    corrupt["terminal_opponents"]["seats"][1] = "wrong"
    with pytest.raises(ValueError, match="core, RNG, digest"):
        work.verify_compact(corrupt, full, restore)


def test_logical_core_image_includes_python_rng_and_numpy_dtype():
    a, b = random.Random(1), random.Random(2)
    assert fingerprint(work._image(a)) != fingerprint(work._image(b))
    assert fingerprint(work._image(np.array([1], dtype=np.int32))) != fingerprint(
        work._image(np.array([1], dtype=np.int64))
    )
