"""Other-stage native restrictions preserve our authoritative rule boundary."""

import random

import pytest
from scripts.external_native_actions import NativeModel
from scripts.external_search_bridge import advance
from scripts.external_stage_eval import task
from scripts.external_stage_model import StageModel

from puerto_rico.core import actions as a
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, PlantationType, Role
from puerto_rico.core.model import BuildingInstance
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv


def decision_env(kind):
    env = PuertoRicoEnv()
    env.reset(seed=818)
    env.state.current_actor = 0
    env.state.pending_decision = DecisionRequest(0, kind, 1)
    env._micro = None
    return env


@pytest.mark.parametrize("dialect", ["competition", "tag"])
def test_production_removes_adapter_introduced_pass(dialect):
    env = decision_env(DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION)
    assert len(NativeModel(env, dialect).legal_actions()) == 2
    assert StageModel(env, dialect).legal_actions() == [env.codec.encode(a.ProduceGoods())]
    # Engine still offers the legal optional action to all other policies.
    assert env.action_mask()[env.codec.encode(a.PassOptionalAction())]


@pytest.mark.parametrize(
    "kind,action",
    [
        (DecisionKind.HOSPICE_OPTION, a.UseHospice()),
        (DecisionKind.UNIVERSITY_OPTION, a.UseUniversity()),
    ],
)
def test_tag_auto_benefits_do_not_change_competition(kind, action):
    env = decision_env(kind)
    assert StageModel(env, "tag").legal_actions() == [env.codec.encode(action)]
    assert len(StageModel(env, "competition").legal_actions()) == 2


def test_settler_deduplicates_crop_not_quarry_or_pass():
    env = PuertoRicoEnv()
    env.reset(seed=818)
    env.state.face_up_plantations[:] = [PlantationType.CORN] * 3 + [PlantationType.INDIGO] * 2
    advance(env, env.codec.encode(a.ChooseRole(Role.SETTLER)))
    model = StageModel(env)
    actions = [env.codec.decode(i, env.state) for i in model.legal_actions()]
    assert sum(isinstance(x, a.ChoosePlantation) and not x.take_quarry for x in actions) == 2
    assert any(isinstance(x, a.ChoosePlantation) and x.take_quarry for x in actions)
    assert any(isinstance(x, a.PassOptionalAction) for x in actions)


def test_tag_native_build_and_hacienda_weights():
    env = decision_env(DecisionKind.CHOOSE_BUILDING_OR_PASS)
    model = StageModel(env, "tag")
    assert model.action_value(env.codec.encode(a.BuildBuilding(BuildingKind.SMALL_MARKET))) == 3
    assert model.action_value(env.codec.encode(a.BuildBuilding(BuildingKind.SMALL_WAREHOUSE))) == 3
    env.state.pending_decision = DecisionRequest(0, DecisionKind.HACIENDA_OPTION, 1)
    assert model.action_value(env.codec.encode(a.UseHacienda())) == 10
    env.state.players[0].buildings.append(BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT))
    assert model.action_value(env.codec.encode(a.UseHacienda())) == 40


@pytest.mark.parametrize("dialect", ["competition", "tag"])
def test_stage_random_game_replay_and_restrictions(dialect):
    env = PuertoRicoEnv()
    env.reset(seed=8122)
    model = StageModel(env, dialect)
    rng = random.Random(9)
    for _ in range(10000):
        if env.done:
            break
        assert (
            set(model.legal_actions()).issubset(
                NativeModel(model.clone().env, dialect).legal_actions()
            )
            if model.partial is None
            else True
        )
        model.step(rng.choice(model.legal_actions()))
    assert env.done
    replay = new_game(seed=8122)
    for action in env.state.semantic_actions:
        apply_action(replay, action)
    assert state_hash(replay) == state_hash(env.state)
    env.state.validate_basic_invariants()


def test_factorial_changes_one_target_and_crosses_budgets_with_adapters():
    from collections import Counter

    cells = Counter((task(i)["target"], task(i)["repaired"], task(i)["seconds"]) for i in range(16))
    assert len(cells) == 8 and set(cells.values()) == {2}
    for extra, original in ((16, 5), (17, 14)):
        a, b = task(extra), task(original)
        assert a["target_depth"] == 100 and b["target_depth"] == 40
        for key in ("seed", "order", "seconds", "repaired", "target"):
            assert a[key] == b[key]
