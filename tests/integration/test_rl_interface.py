import copy
import random
from dataclasses import replace

from puerto_rico.core.actions import SubmitColonistAllocation
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, Role
from puerto_rico.core.model import BuildingInstance, GameState
from puerto_rico.rl.action_codec import (
    MAYOR_CONFIRM_ID,
    MAYOR_SET_BASE,
    MAYOR_VALUE_RANGE,
    STORAGE_CONFIRM_ID,
    STORAGE_SET_BASE,
    ActionCodec,
    StorageMicroState,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation import (
    OBSERVATION_SCHEMA_VERSION,
    POLICY_OBSERVATION_SPEC,
    observe,
    policy_observation,
)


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
            actual_ids = {action_id for action_id, is_legal in enumerate(mask) if is_legal}
            assert actual_ids == expected_ids
            for action_id in actual_ids:
                decoded = ActionCodec.decode(action_id, state)
                assert ActionCodec.encode(decoded) == action_id
            apply_action(state, chooser.choice(actions))


def test_policy_observation_has_fixed_shape_dtype_and_metadata() -> None:
    env = PuertoRicoEnv()
    observation, info = env.reset(seed=23)

    assert info["action_schema_version"] == ActionCodec.schema_version
    assert info["observation_schema_version"] == OBSERVATION_SCHEMA_VERSION
    assert info["ruleset_version"] == "basic-4p-v2"
    assert observation["players"].shape == (4, 12)
    assert observation["players"].dtype.name == "int32"
    assert observation["action_mask"].shape == (ActionCodec.action_space_size,)
    assert observation["action_mask"].dtype.name == "bool"
    assert observation["observation_schema_version"].tolist() == [OBSERVATION_SCHEMA_VERSION]


def test_policy_observation_is_canonical_for_all_viewers() -> None:
    state = new_game(seed=24, governor=0)

    observations = [policy_observation(state, viewer) for viewer in range(4)]
    for observation in observations:
        assert observation["players"][:, 0].tolist() == [0, 1, 2, 3]
        assert observation["global_features"][3] in range(4)


def test_structured_observation_rotates_absolute_seats_for_all_viewers() -> None:
    state = new_game(seed=241, governor=0)

    for viewer in range(4):
        structured = observe(state, viewer)
        assert [player["absolute_seat"] for player in structured["players"]] == [
            (viewer + offset) % 4 for offset in range(4)
        ]
        assert [player["relative_seat"] for player in structured["players"]] == [0, 1, 2, 3]
        assert structured["players"][0]["seat"] == viewer


def _rotated_state(state: GameState, offset: int) -> GameState:
    rotated = copy.deepcopy(state)
    original_players = copy.deepcopy(state.players)
    rotated.players = [
        next(player for player in original_players if player.seat == (seat - offset) % 4)
        for seat in range(4)
    ]
    for seat, player in enumerate(rotated.players):
        player.seat = seat
    for field in ("governor", "initial_governor", "current_actor"):
        value = getattr(state, field)
        if value is not None:
            setattr(rotated, field, (value + offset) % 4)
    if rotated.pending_decision is not None:
        rotated.pending_decision = replace(
            rotated.pending_decision,
            actor=(rotated.pending_decision.actor + offset) % 4,
        )
    return rotated


def test_policy_observation_is_equivalent_under_absolute_seat_rotation() -> None:
    state = new_game(seed=242, governor=0)
    rotated = _rotated_state(state, offset=2)

    for viewer in range(4):
        expected = policy_observation(state, viewer)
        actual = policy_observation(rotated, (viewer + 2) % 4)
        assert expected.keys() == actual.keys()
        for field in expected:
            assert expected[field].shape == actual[field].shape
            assert expected[field].dtype == actual[field].dtype
            assert expected[field].tolist() == actual[field].tolist()


def test_policy_observation_has_no_hidden_information() -> None:
    state = new_game(seed=243, governor=0)
    state.players[0].secret_vp = 12
    state.players[1].secret_vp = 27

    structured = observe(state, 0)
    policy = policy_observation(state, 0)
    assert "plantation_deck" not in structured
    assert policy["players"][0, 2] == 12
    assert policy["players"][1:, 2].tolist() == [-1, -1, -1]
    assert policy["players"][1:, 3].tolist() == [1, 1, 1]


def test_policy_observation_contract_is_stable_across_random_seeds() -> None:
    expected_fields = set(POLICY_OBSERVATION_SPEC.shapes)
    expected_shapes = dict(POLICY_OBSERVATION_SPEC.shapes)
    expected_dtypes = dict(POLICY_OBSERVATION_SPEC.dtypes)

    for seed in range(5):
        state = new_game(seed=seed, governor=None)
        observation = policy_observation(state, seed % 4)
        assert set(observation) == expected_fields
        assert {name: value.shape for name, value in observation.items()} == expected_shapes
        assert {name: str(value.dtype) for name, value in observation.items()} == expected_dtypes


def test_step_info_retains_schema_metadata() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=244)
    action_id = next(index for index, allowed in enumerate(env.action_mask()) if allowed)

    _, _, terminated, truncated, info = env.step(action_id)

    assert not terminated
    assert not truncated
    assert info["action_schema_version"] == ActionCodec.schema_version
    assert info["observation_schema_version"] == OBSERVATION_SCHEMA_VERSION
    assert info["ruleset_version"] == "basic-4p-v2"


def _mayor_micro_fixture() -> tuple[GameState, DecisionRequest]:
    state = new_game(seed=25, governor=0)
    state.current_role = Role.MAYOR
    state.phase = Phase.MAYOR
    state.phase_context = {"mayor_received": {0: 2}}
    state.players[0].buildings.extend(
        [BuildingInstance(BuildingKind.SMALL_MARKET), BuildingInstance(BuildingKind.HACIENDA)]
    )
    decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.COLONIST_ALLOCATION,
        round_index=1,
        role=Role.MAYOR,
        context={
            "received": 2,
            "targets": (
                ("plantation:0", 1),
                ("building:0", 1),
                ("building:1", 1),
                ("san_juan", 10**9),
            ),
        },
    )
    state.pending_decision = decision
    state.current_actor = 0
    return state, decision


def _complete_mayor_plan(
    state: GameState, decision: DecisionRequest, amounts: tuple[int, ...]
) -> SubmitColonistAllocation:
    micro = ActionCodec.begin_micro(state, decision)
    assert micro.max_steps == len(amounts) + 1
    for index, amount in enumerate(amounts):
        action_id = MAYOR_SET_BASE + index * MAYOR_VALUE_RANGE + amount
        assert ActionCodec.micro_action_mask(micro)[action_id]
        assert ActionCodec.apply_micro_action(micro, action_id) is None
    assert ActionCodec.micro_action_mask(micro)[MAYOR_CONFIRM_ID]
    plan = ActionCodec.apply_micro_action(micro, MAYOR_CONFIRM_ID)
    assert isinstance(plan, SubmitColonistAllocation)
    return plan


def test_rl_can_represent_multiple_legal_mayor_allocations() -> None:
    state_a, decision_a = _mayor_micro_fixture()
    state_b, decision_b = _mayor_micro_fixture()

    action_a = _complete_mayor_plan(state_a, decision_a, (1, 1, 0, 0))
    action_b = _complete_mayor_plan(state_b, decision_b, (1, 0, 1, 0))

    assert action_a != action_b
    apply_action(state_a, action_a)
    apply_action(state_b, action_b)
    assert state_a.players[0].buildings[0].colonists == 1
    assert state_b.players[0].buildings[1].colonists == 1


def test_rl_storage_micro_strategy_space_is_complete_and_bounded() -> None:
    state = new_game(seed=26, governor=0)
    state.current_role = Role.CAPTAIN
    state.phase = Phase.CAPTAIN
    state.phase_context = {"storage_order": [0], "storage_cursor": 0}
    state.players[0].goods[Good.INDIGO] = 2
    state.players[0].goods[Good.SUGAR] = 2
    decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.STORAGE_PLAN,
        round_index=1,
        role=Role.CAPTAIN,
    )
    state.pending_decision = decision
    micro = ActionCodec.begin_micro(state, decision)
    assert isinstance(micro, StorageMicroState)
    assert micro.max_steps == 6
    assert len(micro.valid_plans) > 1
    for plan in micro.valid_plans:
        candidate = ActionCodec.begin_micro(state, decision)
        for index, amount in enumerate(plan):
            action_id = STORAGE_SET_BASE + index * 12 + amount
            assert ActionCodec.micro_action_mask(candidate)[action_id]
            assert ActionCodec.apply_micro_action(candidate, action_id) is None
        final = ActionCodec.apply_micro_action(candidate, STORAGE_CONFIRM_ID)
        assert final is not None
        assert final in legal_actions(state, 0)
