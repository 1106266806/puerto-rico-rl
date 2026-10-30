"""Shared-core adapter legality, isolation, replay and population contracts."""

from __future__ import annotations

import copy
import random
from collections import Counter
from pathlib import Path

import pytest
from scripts.evolver_port.adapter import EvolverPolicy
from scripts.external_mixed_eval import LABELS, schedule
from scripts.external_search_bridge import ForwardModel, advance, determinize
from scripts.external_tag_bridge import action_value

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind, Role
from puerto_rico.core.replay import state_hash
from puerto_rico.core.visibility import rules_visible_observation
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv


def test_fast_advance_matches_existing_env_through_terminal() -> None:
    first, second = PuertoRicoEnv(), PuertoRicoEnv()
    first.reset(seed=813990)
    second.reset(seed=813990)
    rng = random.Random(22)
    steps = 0
    while not first.done:
        mask = first.action_mask()
        assert second.action_mask() == mask
        action = rng.choice([i for i, allowed in enumerate(mask) if allowed])
        first.step(action)
        advance(second, action)
        assert first.done == second.done
        assert first.state is not None and second.state is not None
        assert state_hash(first.state) == state_hash(second.state)
        assert first._micro == second._micro
        steps += 1
        assert steps < 10000


def test_determinization_cannot_observe_private_order_rng_or_vp() -> None:
    first = PuertoRicoEnv()
    first.reset(seed=291)
    second = copy.deepcopy(first)
    assert second.state is not None
    second.state.seed = 777
    second.state.rng.seed(778)
    second.state.plantation_deck.reverse()
    for player in second.state.players:
        player.secret_vp = 999
        player.vp_chips_acquired = 999
        player.vp_overflow = 999
    a, b = determinize(first, 1234), determinize(second, 1234)
    assert a.state is not None and b.state is not None
    assert state_hash(a.state) == state_hash(b.state)
    assert a.state.rng.getstate() == b.state.rng.getstate()
    model = ForwardModel(a)
    left, right = model.clone(), model.clone()
    left.step(left.legal_actions()[0])
    assert right.env.state is not None
    assert state_hash(right.env.state) == state_hash(a.state)


def test_balanced_hundred_game_population() -> None:
    tasks = [schedule(i) for i in range(100)]
    assert len({x["seed"] for x in tasks}) == 25
    assert set(Counter(x["seed"] for x in tasks).values()) == {4}
    for seat in range(4):
        assert Counter(x["order"][seat] for x in tasks) == dict.fromkeys(LABELS, 25)
    assert not {x["seed"] for x in tasks} & {
        schedule(i, engineering=True)["seed"] for i in range(100)
    }


def test_tag_role_cash_formula_kept() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=0)
    assert env.state is not None
    player = env.state.players[env.agent_selection]
    player.doubloons = 1
    env.state.role_bonuses[Role.CRAFTSMAN] = 4
    action = ActionCodec.encode(ChooseRole(Role.CRAFTSMAN))
    assert action_value(env, action) == 21.0


@pytest.fixture
def build_path() -> Path:
    path = Path("runs/evolver_port/build07")
    if not (path / "manifest.json").exists():
        pytest.skip("licensed local Evolver assets are not distributed in Git")
    return path


def test_evolver_rejects_omniscient_input(build_path: Path) -> None:
    env = PuertoRicoEnv()
    env.reset(seed=0)
    assert env.state is not None
    policy = EvolverPolicy(build_path)
    view = rules_visible_observation(env.state, 0)
    view["players"][1]["secret_vp"] = 8
    with pytest.raises(ValueError, match="secret VP"):
        policy.synchronize(view, 0)


def test_evolver_phase_updates_on_another_players_role_boundary(build_path: Path) -> None:
    env = PuertoRicoEnv()
    env.reset(seed=0)
    assert env.state is not None
    policy = EvolverPolicy(build_path)
    for seat in range(1, 5):
        policy.set("strcomputer_phase_list", "740098000000", seat)
    policy.observe_role_boundary(rules_visible_observation(env.state, 2), 2)
    assert policy.engine.globals["intcomputer_phase"].ref([1]).value == 1
    env.state.colonist_supply = 73
    policy.observe_role_boundary(rules_visible_observation(env.state, 2), 2)
    assert policy.engine.globals["intcomputer_phase"].ref([1]).value == 2


@pytest.mark.parametrize("seed", [9100400, 9100401, 9100402, 9100403])
def test_evolver_shared_core_game_and_replay(build_path: Path, seed: int) -> None:
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    policies = [EvolverPolicy(build_path, seat) for seat in range(4)]
    for _ in range(10000):
        if env.done:
            break
        assert env.state is not None and env.state.pending_decision is not None
        seat = env.agent_selection
        if env.state.pending_decision.kind == DecisionKind.CHOOSE_ROLE:
            for policy in policies:
                policy.observe_role_boundary(rules_visible_observation(env.state, seat), seat)
        action = policies[seat].act(
            rules_visible_observation(env.state, seat),
            env.state.pending_decision,
            env.action_mask(),
        )
        advance(env, action)
    assert env.done and env.state is not None
    replay = new_game(seed=seed)
    for action in env.state.semantic_actions:
        apply_action(replay, action)
    assert state_hash(replay) == state_hash(env.state)
    assert any(p.calls["reallocate_colonists"] for p in policies)
    assert any(p.calls["strdecide_on_shipping"] for p in policies)
