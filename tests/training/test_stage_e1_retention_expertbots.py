import json
from pathlib import Path

import pytest

from puerto_rico.bots.expert_bots import QuarryBuildingBot, SingleLuxuryDiversifiedBot
from puerto_rico.bots.expert_tactics import SharedTacticalLayer
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import _group_for_label
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_e1 import (
    BUCKET_A,
    BUCKET_C,
    E1CurriculumScheduler,
    bucket_sample_shares,
    early_stop_guard,
    select_best_checkpoint,
    validate_bucket_minimums,
    validate_seed_namespaces,
)


def _config() -> dict[str, object]:
    return json.loads(
        Path("configs/ppo_stage_e1_retention_repair.json").read_text(encoding="utf-8")
    )


def _scenario_observation(seed: int = 31013) -> dict[str, object]:
    state = new_game(seed=seed)
    return {
        key: value.copy() for key, value in policy_observation(state, state.governor).items()
    }


def _set_building(
    observation: dict[str, object],
    building: BuildingKind,
    *,
    count: int,
    occupied: int = 0,
) -> None:
    buildings = observation["buildings"]
    index = list(BUILDING_CATALOG).index(building)
    buildings[0, index, 0] = count  # type: ignore[index]
    buildings[0, index, 1] = occupied  # type: ignore[index]


def _set_plantation(
    observation: dict[str, object], plantation: PlantationType, *, count: int, occupied: int = 0
) -> None:
    island = observation["island"]
    index = list(PlantationType).index(plantation)
    island[0, index, 0] = count  # type: ignore[index]
    island[0, index, 1] = occupied  # type: ignore[index]


def test_e1_scheduler_has_required_interleaved_mix_and_balanced_seats() -> None:
    scheduler = E1CurriculumScheduler()
    manifest = scheduler.sequence_manifest()
    assert len(scheduler.compositions) == 20
    assert manifest["slot_shares"] == {
        "historical_self_play": 0.35,
        "mixed_strategic": 0.35,
        "strategic_heavy": 0.3,
    }
    assignments = [scheduler.assignment(index) for index in range(80)]
    assert {item.bucket for item in assignments} == {BUCKET_A, "mixed_strategic", BUCKET_C}
    assert [item.assignment.ppo_seat for item in assignments].count(0) == 20
    assert [item.assignment.ppo_seat for item in assignments].count(3) == 20
    assert assignments == [scheduler.assignment(index) for index in range(80)]


def test_e1_sample_shares_and_minimums() -> None:
    distribution = {
        "total_samples": 100,
        "compositions": {
            "D0+A+B": {"sample_count": 35},
            "D0+S+R": {"sample_count": 35},
            "S+S+S": {"sample_count": 30},
        },
    }
    shares = bucket_sample_shares(distribution)
    assert shares[BUCKET_A] == pytest.approx(0.35)
    assert shares[BUCKET_C] == pytest.approx(0.30)
    assert validate_bucket_minimums(shares)["status"] == "PASS"


def test_e1_seed_namespaces_are_disjoint() -> None:
    payload = _config()
    result = validate_seed_namespaces(payload["seed_sets"])  # type: ignore[arg-type]
    assert result["status"] == "PASS"
    assert result["overlap"] == {}


def test_e1_early_stop_requires_two_consecutive_strategic_failures() -> None:
    safe = {"strategic_delta": {"first_place_delta": 0.0, "average_rank_improvement": 0.0}}
    fail = {"strategic_delta": {"first_place_delta": -0.06, "average_rank_improvement": -0.3}}
    assert early_stop_guard([fail, safe, fail])["triggered"] is False
    guarded = early_stop_guard([safe, fail, fail])
    assert guarded["triggered"] is True
    assert guarded["triggered_milestone_index"] == 2


def test_e1_best_checkpoint_never_selects_latest_or_strategic_failure() -> None:
    records = [
        {
            "global_step": 1325000,
            "strategic_retention_pass": True,
            "deltas": {
                "d0_anchored": {"average_rank_improvement": 0.2},
                "sss": {"first_place_delta": 0.0, "average_rank_improvement": 0.0},
                "rrr": {"first_place_delta": 0.0},
                "abc": {"first_place_delta": 0.0},
            },
            "seat_rank_range": 0.2,
        },
        {
            "global_step": 1350000,
            "strategic_retention_pass": False,
            "deltas": {},
        },
        {
            "global_step": 1500000,
            "strategic_retention_pass": True,
            "deltas": {
                "d0_anchored": {"average_rank_improvement": 1.0},
                "sss": {"first_place_delta": 0.1, "average_rank_improvement": 0.1},
                "rrr": {"first_place_delta": 0.1},
                "abc": {"first_place_delta": 0.1},
            },
            "seat_rank_range": 0.1,
        },
    ]
    selected = select_best_checkpoint(records, latest_step=1500000)
    assert selected is records[0]


def test_tactical_scores_are_conditional_and_role_specific() -> None:
    state = new_game(seed=31010)
    observation = policy_observation(state, state.governor)
    assert SharedTacticalLayer.score_trade_lock(observation) == 0.0
    assert SharedTacticalLayer.score_captain_denial(observation) == 0.0
    trade_scenario = {key: value.copy() for key, value in observation.items()}
    trade_scenario["player_goods"][0, 1] = 2
    trade_scenario["player_goods"][1, 1] = 2
    assert SharedTacticalLayer.score_trade_lock(trade_scenario) > 0.0
    captain_scenario = {key: value.copy() for key, value in observation.items()}
    captain_scenario["player_goods"][1, 4] = 3
    captain_scenario["ships"][0, 1] = 0
    captain_scenario["ships"][0, 3] = 5
    assert SharedTacticalLayer.score_captain_denial(captain_scenario) > 0.0
    mayor_scenario = {key: value.copy() for key, value in observation.items()}
    mayor_scenario["buildings"][0, 0, 0] = 1
    mayor_scenario["buildings"][0, 0, 2] = 1
    assert SharedTacticalLayer.score_mayor_colonist_swing(mayor_scenario) > 0.0
    decision = state.pending_decision
    assert decision is not None and decision.kind is DecisionKind.CHOOSE_ROLE
    trader_id = ActionCodec.encode(ChooseRole(Role.TRADER))
    captain_id = ActionCodec.encode(ChooseRole(Role.CAPTAIN))
    mayor_id = ActionCodec.encode(ChooseRole(Role.MAYOR))
    assert trader_id != captain_id != mayor_id
    assert SharedTacticalLayer.score_action(
        observation,
        decision,
        trader_id,
        SingleLuxuryDiversifiedBot.tendencies,
    ) >= 0.0


def test_expert_bots_are_deterministic_and_return_legal_actions() -> None:
    state = new_game(seed=31011)
    observation = policy_observation(state, state.governor)
    decision = state.pending_decision
    assert decision is not None
    mask = ActionCodec.legal_action_mask(state, decision)
    for bot in (SingleLuxuryDiversifiedBot(), QuarryBuildingBot()):
        first = bot.act(observation, decision, mask)
        second = bot.act(observation, decision, mask)
        assert first == second
        assert mask[first]
        assert "tactical_components" in bot.last_explanation


def test_expert_labels_are_grouped_for_crossplay() -> None:
    assert _group_for_label("SLD") == "SLD"
    assert _group_for_label("QB") == "QB"


def test_expert_policy_observation_does_not_expose_hidden_fields() -> None:
    state = new_game(seed=31012)
    first = policy_observation(state, state.governor)
    state.players[(state.governor + 1) % 4].secret_vp = 99
    state.plantation_deck.reverse()
    second = policy_observation(state, state.governor)
    assert all((first[key] == second[key]).all() for key in first)


def test_sld_scenario_scores_cover_opening_competition_and_luxury_commitment() -> None:
    bot = SingleLuxuryDiversifiedBot()
    observation = _scenario_observation()
    assert bot._score_visible_plantation(
        observation, PlantationType.CORN
    ) > bot._score_visible_plantation(observation, PlantationType.COFFEE)
    assert bot._score_quarry(observation) > 0.0
    assert bot._score_violet_building(
        observation, BuildingKind.SMALL_MARKET
    ) > bot._score_violet_building(observation, BuildingKind.LARGE_WAREHOUSE)

    contested = _scenario_observation()
    island = contested["island"]
    indigo_index = list(PlantationType).index(PlantationType.INDIGO)
    island[1, indigo_index, 0] = 3  # type: ignore[index]
    assert bot._score_visible_plantation(
        contested, PlantationType.INDIGO
    ) < bot._score_visible_plantation(contested, PlantationType.SUGAR)

    luxury = _scenario_observation()
    _set_plantation(luxury, PlantationType.COFFEE, count=1, occupied=1)
    _set_building(luxury, BuildingKind.COFFEE_ROASTER, count=1, occupied=1)
    bot._observe_commitment(luxury)
    assert bot._luxury_commitment is Good.COFFEE
    assert bot._score_production_building(
        luxury, BuildingKind.COFFEE_ROASTER, Good.COFFEE
    ) > bot._score_production_building(luxury, BuildingKind.TOBACCO_STORAGE, Good.TOBACCO)

    pre_factory = _scenario_observation()
    pre_factory["player_goods"][0, 3] = 2  # type: ignore[index]
    assert bot._score_role(pre_factory, Role.TRADER) > bot._score_role(pre_factory, Role.CAPTAIN)
    post_factory = _scenario_observation()
    _set_building(post_factory, BuildingKind.FACTORY, count=1, occupied=1)
    post_factory["player_goods"][0, 1:4] = 1  # type: ignore[index]
    assert bot._score_violet_building(
        post_factory, BuildingKind.HARBOR
    ) > bot._score_violet_building(post_factory, BuildingKind.SMALL_MARKET)
    assert bot._score_violet_building(post_factory, BuildingKind.SMALL_WAREHOUSE) > 0.0


def test_qb_scenario_scores_cover_quarries_economy_and_large_building_race() -> None:
    bot = QuarryBuildingBot()
    opening = _scenario_observation()
    assert bot._score_quarry(opening) > bot._score_visible_plantation(
        opening, PlantationType.CORN
    )
    _set_plantation(opening, PlantationType.QUARRY, count=1)
    _set_building(opening, BuildingKind.CONSTRUCTION_HUT, count=1, occupied=1)
    assert bot._score_quarry(opening) == 55.0
    assert bot._score_violet_building(opening, BuildingKind.CONSTRUCTION_HUT) > 0.0
    assert bot._score_visible_plantation(
        opening, PlantationType.CORN
    ) > bot._score_visible_plantation(opening, PlantationType.COFFEE)
    assert bot._score_production_building(
        opening, BuildingKind.SMALL_INDIGO_PLANT, Good.INDIGO
    ) > 0.0

    race = _scenario_observation()
    _set_plantation(race, PlantationType.QUARRY, count=3)
    race["players"][0, 1] = 6  # type: ignore[index]
    race["global_features"][0] = 8  # type: ignore[index]
    assert bot._score_violet_building(race, BuildingKind.GUILD_HALL) > bot._score_violet_building(
        race, BuildingKind.HOSPICE
    )
    fourth = _scenario_observation()
    _set_plantation(fourth, PlantationType.QUARRY, count=4)
    fourth["players"][0, 1] = 6  # type: ignore[index]
    assert bot._score_quarry(race) > bot._score_quarry(fourth)
    late = _scenario_observation()
    _set_plantation(late, PlantationType.QUARRY, count=3)
    late["global_features"][0] = 12  # type: ignore[index]
    assert bot._score_quarry(late) < bot._score_quarry(race)
