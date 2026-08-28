"""Stage F.1 cross-round planning and sample-weighted scheduler contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from puerto_rico.bots.cross_round_planning import (
    P01_RELATIVE_ADVANTAGE,
    P02_NEXT_ROUND_INITIATIVE,
    P03_GOVERNOR_RESERVE,
    P04_CROSS_ROUND_SETUP,
    P05_PRODUCTION_HANDOFF_RISK,
    P06_PRODUCTION_WINDOW_CONTROL,
    P07_GOODS_SUPPLY_PRESSURE,
    CrossRoundSignals,
    cross_round_setup_value,
    goods_exit_safety,
    induced_response_likelihood,
    luxury_protection,
    next_round_positions,
    production_advantage_breakdown,
    production_timing_engine,
    score_cross_round_role,
)
from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBotV4,
    QuarryBuildingBotV4,
    SingleLuxuryDiversifiedBotV4,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.expert_v4 import (
    EXPERT_BOT_LABELS,
    expert_pool_v4_manifest,
    validate_expert_pool_v4_registry,
)
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_f1 import (
    F1_BUCKET_COMPOSITIONS,
    SampleWeightedCurriculumScheduler,
    reproduce_prompt15_historical_failure,
    simulate_sample_weighted_curriculum,
    validate_f1_curriculum_contract,
    validate_scheduler_resume_and_determinism,
    validate_stage_f1_guard_contract,
)
from puerto_rico.rl.stage_f1_scenarios import evaluate_scenario_matrix


def _observation(seed: int = 91101) -> dict[str, Any]:
    state = new_game(seed=seed)
    return {key: value.copy() for key, value in policy_observation(state, state.governor).items()}


def _building(
    observation: dict[str, Any], relative: int, kind: BuildingKind, count: int, occupied: int = 0
) -> None:
    index = list(BuildingKind).index(kind)
    observation["buildings"][relative, index, 0] = count
    observation["buildings"][relative, index, 1] = occupied
    observation["buildings"][relative, index, 2] = BUILDING_CATALOG[kind].colonist_slots


def _plantation(
    observation: dict[str, Any], relative: int, kind: PlantationType, count: int, occupied: int = 0
) -> None:
    index = list(PlantationType).index(kind)
    observation["island"][relative, index, 0] = count
    observation["island"][relative, index, 1] = occupied


def _goods(observation: dict[str, Any], relative: int, good: Good, amount: int) -> None:
    observation["player_goods"][relative, list(Good).index(good)] = amount
    observation["players"][relative, 5] = sum(observation["player_goods"][relative])


def test_next_round_positions_and_named_p01_to_p07_are_public() -> None:
    observation = _observation()
    observation["global_features"][3] = 3
    assert next_round_positions(observation) == (1, 2, 3, 4)
    signals = CrossRoundSignals.from_observation(observation)
    assert signals.next_governor_relative_seat == 0
    assert set(signals.production_timing) >= {
        P01_RELATIVE_ADVANTAGE,
        P02_NEXT_ROUND_INITIATIVE,
        P03_GOVERNOR_RESERVE,
        P04_CROSS_ROUND_SETUP,
        P05_PRODUCTION_HANDOFF_RISK,
        P06_PRODUCTION_WINDOW_CONTROL,
        P07_GOODS_SUPPLY_PRESSURE,
    }


def test_market_reset_setup_requires_induced_response() -> None:
    observation = _observation()
    observation["global_features"][3] = 3
    _plantation(observation, 0, PlantationType.COFFEE, 1, 1)
    _building(observation, 0, BuildingKind.COFFEE_ROASTER, 1, 1)
    _building(observation, 1, BuildingKind.SMALL_MARKET, 1, 1)
    _goods(observation, 0, Good.COFFEE, 1)
    _goods(observation, 1, Good.CORN, 1)
    _goods(observation, 1, Good.SUGAR, 1)
    observation["trading_house"][:] = (2, 3, 5, 0)  # Indigo, Sugar, Coffee; Corn remains legal
    assert induced_response_likelihood(observation) == "HIGH"
    assert cross_round_setup_value(observation) > 0.0

    no_response = {key: value.copy() for key, value in observation.items()}
    no_response["player_goods"][1, :] = 0
    no_response["players"][1, 5] = 0
    assert induced_response_likelihood(no_response) == "LOW"
    assert cross_round_setup_value(no_response) == 0.0


def test_coffee_window_is_not_mechanically_rejected_from_back_seat() -> None:
    observation = _observation(91102)
    observation["global_features"][0] = 5
    observation["global_features"][3] = 0  # own next-round position is 4
    _plantation(observation, 0, PlantationType.COFFEE, 1, 1)
    _building(observation, 0, BuildingKind.COFFEE_ROASTER, 1, 1)
    _plantation(observation, 1, PlantationType.COFFEE, 1, 1)
    _goods(observation, 0, Good.CORN, 1)
    _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1, 1)
    timing = production_timing_engine(observation)
    assert timing["TEMPORARY_PRODUCTION_MONOPOLY"] > 0.0
    assert timing["ONE_PRODUCTION_CYCLE_LEAD"] > 0.0
    assert timing[P05_PRODUCTION_HANDOFF_RISK] > 0.0
    assert timing[P06_PRODUCTION_WINDOW_CONTROL] > 0.0
    assert score_cross_round_role(observation, Role.CRAFTSMAN) > score_cross_round_role(
        observation, Role.PROSPECTOR
    )


def test_goods_token_denial_uses_supply_adjusted_production_and_order() -> None:
    observation = _observation(91103)
    observation["global_features"][3] = 3  # own current production order is first
    _plantation(observation, 0, PlantationType.COFFEE, 3, 3)
    _building(observation, 0, BuildingKind.COFFEE_ROASTER, 1, 3)
    for seat in (1, 2):
        _plantation(observation, seat, PlantationType.COFFEE, 2, 2)
    _goods(observation, 0, Good.COFFEE, 3)
    _goods(observation, 1, Good.COFFEE, 2)
    _goods(observation, 2, Good.COFFEE, 2)
    _goods(observation, 3, Good.COFFEE, 1)
    pressure = production_timing_engine(observation)
    assert pressure["GOODS_TOKEN_DENIAL"] > 0.0
    assert pressure["SUPPLY_ADJUSTED_PRODUCTION"] != pressure["RELATIVE_ADVANTAGE"]
    breakdown = production_advantage_breakdown(observation)
    assert breakdown["supply_adjusted_value"] >= 0.0


def test_goods_exit_safety_distinguishes_warehouse_from_wharf() -> None:
    observation = _observation(91104)
    _goods(observation, 0, Good.COFFEE, 2)
    observation["trading_house"][:] = (5, 0, 0, 0)
    observation["ships"][:, 1] = 0
    observation["ships"][:, 2] = 0
    observation["ships"][:, 3] = 0
    unsafe = goods_exit_safety(observation)
    _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1, 1)
    warehouse_only = goods_exit_safety(observation)
    assert unsafe < warehouse_only < 1.0
    assert luxury_protection(observation) > 0.0
    _building(observation, 0, BuildingKind.WHARF, 1, 1)
    assert goods_exit_safety(observation) == pytest.approx(1.0)


def test_cross_round_layer_does_not_read_hidden_information() -> None:
    first = _observation(91105)
    second = {key: value.copy() for key, value in first.items()}
    second["players"][1, 2] = 999
    second["players"][2, 2] = 1234
    assert production_timing_engine(first) == production_timing_engine(second)


def test_v4_expert_pool_is_separate_from_frozen_v2_pool() -> None:
    assert validate_expert_pool_v4_registry()["status"] == "PASS"
    manifest = expert_pool_v4_manifest()
    assert tuple(manifest["labels"]) == EXPERT_BOT_LABELS
    assert manifest["formal_training_enabled"] is False
    assert set(F1_BUCKET_COMPOSITIONS["HUMAN_EXPERT_STYLES"]) >= {"SLD_v3+QB_v3+HHE_v3"}
    for bot in (
        SingleLuxuryDiversifiedBotV4(),
        QuarryBuildingBotV4(),
        HaciendaHospiceExpansionBotV4(),
    ):
        state = new_game(seed=91106)
        assert state.pending_decision is not None
        mask = ActionCodec.legal_action_mask(state, state.pending_decision)
        action = bot.act(policy_observation(state, state.governor), state.pending_decision, mask)
        assert mask[action]
        assert bot.last_explanation["cross_round_version"] == "v4"


def test_sample_weighted_dry_run_repairs_prompt15_historical_floor() -> None:
    assert validate_f1_curriculum_contract()["status"] == "PASS"
    old = reproduce_prompt15_historical_failure()
    assert old["reproduced"] is True
    result = simulate_sample_weighted_curriculum(200_000)
    assert result["no_ppo_update"] is True
    assert result["validation"]["status"] == "PASS"
    assert result["sample_shares"]["HISTORICAL"] >= 0.20
    assert set(result["bucket_sample_counts"]) == set(F1_BUCKET_COMPOSITIONS)
    assert set(result["bucket_decision_counts"]) == set(F1_BUCKET_COMPOSITIONS)


def test_sample_weighted_scheduler_resume_and_determinism() -> None:
    result = validate_scheduler_resume_and_determinism(first_episodes=17, continuation_episodes=29)
    assert result["status"] == "PASS"
    scheduler = SampleWeightedCurriculumScheduler()
    item = scheduler.next_assignment()
    scheduler.record_episode(item.episode_id, item.expected_samples)
    state = scheduler.state_snapshot()
    assert "bucket_sample_counters" in state
    assert "bucket_decision_counters" in state
    assert "sample_deficit" in state
    assert "rolling_sample_shares" in state
    assert scheduler.rolling_sample_shares() == state["rolling_sample_shares"]
    assert Path(".gitignore").read_text(encoding="utf-8").find("runs/") >= 0


def test_stage_f1_scenario_matrix_passes_all_fifteen_cases() -> None:
    result = evaluate_scenario_matrix()
    assert result["status"] == "PASS"
    assert len(result["scenarios"]) == 15


def test_stage_f2_config_preserves_guards_and_d0_start() -> None:
    import json

    config = json.loads(Path("configs/ppo_stage_f2_cross_round_sample_weighted.json").read_text())
    result = validate_stage_f1_guard_contract(config)
    assert result["status"] == "PASS"
    assert result["training_enabled"] is False
    assert result["latest_not_best_preserved"] is True
