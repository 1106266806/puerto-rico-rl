"""Focused Stage E.2 diagnostic and HHE contract tests."""

from __future__ import annotations

from pathlib import Path

from puerto_rico.bots.expert_bots import HaciendaHospiceExpansionBot
from puerto_rico.bots.expert_tactics import legal_action_ids
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import _group_for_label
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_e1 import validate_seed_namespaces
from puerto_rico.rl.stage_e2 import (
    ECOLOGIES,
    LEARNER_ALIASES,
    _role_bucket,
    assignment_balance,
    ecology_assignments,
    load_config,
)


def _observation(seed: int = 44000) -> dict[str, object]:
    state = new_game(seed=seed)
    return {key: value.copy() for key, value in policy_observation(state, state.governor).items()}


def _set_building(
    observation: dict[str, object], building: BuildingKind, *, count: int, occupied: int = 0
) -> None:
    index = list(BUILDING_CATALOG).index(building)
    buildings = observation["buildings"]
    buildings[0, index, 0] = count  # type: ignore[index]
    buildings[0, index, 1] = occupied  # type: ignore[index]
    buildings[0, index, 2] = BUILDING_CATALOG[building].colonist_slots  # type: ignore[index]


def _set_plantation(
    observation: dict[str, object], plantation: PlantationType, *, count: int, occupied: int = 0
) -> None:
    index = list(PlantationType).index(plantation)
    island = observation["island"]
    island[0, index, 0] = count  # type: ignore[index]
    island[0, index, 1] = occupied  # type: ignore[index]


def test_e2_config_has_disjoint_seed_namespaces_and_balanced_ecologies() -> None:
    config = load_config("configs/ppo_stage_e2_behavior_diagnosis.json")
    assert validate_seed_namespaces(config["seed_sets"])["status"] == "PASS"
    expected_counts = {"D0_cubed": 4, "SSS": 4, "ABC": 24, "S_D0_A": 24, "SS_D0": 12}
    for learner in LEARNER_ALIASES:
        for ecology in ECOLOGIES:
            assignments = ecology_assignments(ecology, learner)
            assert len(assignments) == expected_counts[ecology]
            assert assignment_balance(assignments, learner)["balanced"]


def test_e2_phase_normalization_has_four_non_overlapping_buckets() -> None:
    assert [_role_bucket(index, 13) for index in (1, 4, 7, 10, 13)] == [
        "early",
        "early",
        "mid",
        "late",
        "endgame",
    ]


def test_hhe_is_deterministic_and_does_not_read_hidden_fields() -> None:
    state = new_game(seed=44001)
    first = policy_observation(state, state.governor)
    decision = state.pending_decision
    assert decision is not None
    mask = ActionCodec.legal_action_mask(state, decision)
    bot = HaciendaHospiceExpansionBot()
    first_action = bot.act(first, decision, mask)
    state.players[(state.governor + 1) % 4].secret_vp = 99
    state.plantation_deck.reverse()
    second = policy_observation(state, state.governor)
    assert all((first[key] == second[key]).all() for key in first)
    assert first_action == bot.act(second, decision, mask)
    assert mask[first_action]
    assert bot.strategy_id == "HHE"


def test_hhe_quarry_policy_is_first_high_second_conditional_third_low() -> None:
    bot = HaciendaHospiceExpansionBot()
    opening = _observation()
    first = bot._score_quarry(opening)
    one = _observation()
    _set_plantation(one, PlantationType.QUARRY, count=1)
    second_without_combo = bot._score_quarry(one)
    _set_building(one, BuildingKind.HACIENDA, count=1, occupied=1)
    _set_building(one, BuildingKind.HOSPICE, count=1, occupied=1)
    _set_building(one, BuildingKind.SMALL_MARKET, count=1)
    one["players"][0, 1] = 6  # type: ignore[index]
    second_with_combo = bot._score_quarry(one)
    two = _observation()
    _set_plantation(two, PlantationType.QUARRY, count=2, occupied=2)
    _set_building(two, BuildingKind.HACIENDA, count=1, occupied=1)
    _set_building(two, BuildingKind.HOSPICE, count=1, occupied=1)
    two["players"][0, 1] = 8  # type: ignore[index]
    third = bot._score_quarry(two)
    assert first > second_with_combo > third
    assert second_with_combo > second_without_combo


def test_hhe_hacienda_hospice_combo_and_settler_pressure() -> None:
    bot = HaciendaHospiceExpansionBot()
    hacienda = _observation()
    _set_building(hacienda, BuildingKind.HACIENDA, count=1, occupied=1)
    hospice_only = bot._score_violet_building(hacienda, BuildingKind.HOSPICE)
    combo = _observation()
    _set_building(combo, BuildingKind.HACIENDA, count=1, occupied=1)
    _set_building(combo, BuildingKind.HOSPICE, count=1, occupied=1)
    combo["global_features"][0] = 5  # type: ignore[index]
    assert bot._score_violet_building(hacienda, BuildingKind.HOSPICE) > 0.0
    assert bot._score_role(combo, Role.SETTLER) > bot._score_role(combo, Role.CRAFTSMAN)
    assert bot._score_violet_building(combo, BuildingKind.HACIENDA) < hospice_only


def test_hhe_adapts_production_and_market_factory_choice() -> None:
    bot = HaciendaHospiceExpansionBot()
    sugar = _observation()
    _set_plantation(sugar, PlantationType.SUGAR, count=3, occupied=2)
    assert bot._score_production_building(
        sugar, BuildingKind.SMALL_SUGAR_MILL, Good.SUGAR
    ) > bot._score_production_building(
        sugar, BuildingKind.COFFEE_ROASTER, Good.COFFEE
    )
    no_goods = _observation()
    broad = _observation()
    for good, plantation in (
        (Good.CORN, PlantationType.CORN),
        (Good.INDIGO, PlantationType.INDIGO),
    ):
        _set_plantation(broad, plantation, count=2, occupied=1)
        broad["player_goods"][0, list(Good).index(good)] = 2  # type: ignore[index]
    _set_building(broad, BuildingKind.SMALL_INDIGO_PLANT, count=1, occupied=1)
    assert bot._score_violet_building(broad, BuildingKind.FACTORY) > bot._score_violet_building(
        no_goods, BuildingKind.FACTORY
    )
    market = _observation()
    market["player_goods"][0, list(Good).index(Good.COFFEE)] = 3  # type: ignore[index]
    assert bot._score_violet_building(
        market, BuildingKind.LARGE_MARKET
    ) > bot._score_violet_building(market, BuildingKind.FACTORY)


def test_hhe_mayor_and_large_building_synergy_are_state_dependent() -> None:
    bot = HaciendaHospiceExpansionBot()
    sparse = _observation()
    expanded = _observation()
    _set_building(expanded, BuildingKind.HACIENDA, count=1, occupied=1)
    _set_building(expanded, BuildingKind.HOSPICE, count=1, occupied=1)
    _set_plantation(expanded, PlantationType.CORN, count=5, occupied=1)
    expanded["global_features"][5] = 1  # type: ignore[index]
    assert bot._score_role(expanded, Role.MAYOR) > bot._score_role(sparse, Role.MAYOR)
    assert bot._score_violet_building(
        expanded, BuildingKind.RESIDENCE
    ) > bot._score_violet_building(sparse, BuildingKind.RESIDENCE)
    assert legal_action_ids(ActionCodec.legal_action_mask(new_game(seed=44002)))


def test_track_a_isolation_and_gitignore_contract() -> None:
    diagnostic_source = Path("src/puerto_rico/rl/stage_e2.py").read_text(encoding="utf-8")
    assert "puerto_rico.bots.expert_bots" not in diagnostic_source
    assert "Expert Bot" in Path("docs/architecture.md").read_text(encoding="utf-8")
    gitignore = Path(".gitignore").read_text(encoding="utf-8")
    assert "runs/" in gitignore
    assert _group_for_label("HHE") == "HHE"
