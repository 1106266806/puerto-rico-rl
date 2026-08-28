"""Synthetic public-information scenarios for the Stage F.1 protocol.

The cases are deliberately constructed from the versioned policy observation,
not from hidden ``GameState`` fields.  They are diagnostic fixtures for the
cross-round layer and do not change the rules engine or PPO observation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from puerto_rico.bots.cross_round_planning import (
    P01_RELATIVE_ADVANTAGE,
    P02_NEXT_ROUND_INITIATIVE,
    P03_GOVERNOR_RESERVE,
    P04_CROSS_ROUND_SETUP,
    P05_PRODUCTION_HANDOFF_RISK,
    P06_PRODUCTION_WINDOW_CONTROL,
    P07_GOODS_SUPPLY_PRESSURE,
    cross_round_breakdown,
    cross_round_setup_value,
    goods_exit_safety,
    induced_response_likelihood,
    luxury_protection,
    next_round_position,
    production_advantage_breakdown,
    production_profiles,
    production_role_scarcity,
    production_timing_engine,
    score_cross_round_role,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.rl.observation import policy_observation

SCENARIO_NAMES: tuple[str, ...] = tuple(f"S{index:02d}" for index in range(1, 16))


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    """One scenario's public metrics and explicit acceptance checks."""

    scenario: str
    description: str
    metrics: dict[str, Any]
    checks: dict[str, bool]

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario,
            "description": self.description,
            "metrics": self.metrics,
            "checks": self.checks,
            "status": "PASS" if self.passed else "FAIL",
        }


def _observation(seed: int) -> dict[str, Any]:
    state = new_game(seed=seed)
    return {key: value.copy() for key, value in policy_observation(state, state.governor).items()}


def _building(
    observation: dict[str, Any],
    relative: int,
    kind: BuildingKind,
    count: int,
    occupied: int = 0,
) -> None:
    index = list(BuildingKind).index(kind)
    observation["buildings"][relative, index, 0] = count
    observation["buildings"][relative, index, 1] = occupied
    observation["buildings"][relative, index, 2] = BUILDING_CATALOG[kind].colonist_slots


def _plantation(
    observation: dict[str, Any],
    relative: int,
    kind: PlantationType,
    count: int,
    occupied: int = 0,
) -> None:
    index = list(PlantationType).index(kind)
    observation["island"][relative, index, 0] = count
    observation["island"][relative, index, 1] = occupied


def _goods(observation: dict[str, Any], relative: int, good: Good, amount: int) -> None:
    observation["player_goods"][relative, list(Good).index(good)] = amount
    observation["players"][relative, 5] = sum(observation["player_goods"][relative])


def _next_position(observation: dict[str, Any], position: int) -> None:
    if position not in range(1, 5):
        raise ValueError("next-round position must be in 1..4")
    observation["global_features"][3] = 4 - position


def _own_production(
    observation: dict[str, Any], *, coffee: int = 0, sugar: int = 0, indigo: int = 0
) -> None:
    if coffee:
        _plantation(observation, 0, PlantationType.COFFEE, coffee, coffee)
        _building(observation, 0, BuildingKind.COFFEE_ROASTER, 1, min(2, coffee))
    if sugar:
        _plantation(observation, 0, PlantationType.SUGAR, sugar, sugar)
        _building(observation, 0, BuildingKind.SMALL_SUGAR_MILL, 1, min(1, sugar))
    if indigo:
        _plantation(observation, 0, PlantationType.INDIGO, indigo, indigo)
        _building(observation, 0, BuildingKind.SMALL_INDIGO_PLANT, 1, min(1, indigo))


def _weak_opponents(observation: dict[str, Any]) -> None:
    for relative in range(1, 4):
        _plantation(observation, relative, PlantationType.CORN, 1, 0)


def _coffee_window(observation: dict[str, Any], *, protected: bool) -> None:
    _next_position(observation, 4)
    _own_production(observation, coffee=1)
    _plantation(observation, 1, PlantationType.COFFEE, 1, 0)
    _building(observation, 1, BuildingKind.COFFEE_ROASTER, 1, 0)
    _goods(observation, 0, Good.CORN, 1)
    if protected:
        _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1, 1)
    else:
        observation["trading_house"][:] = (5, 0, 0, 0)
        observation["ships"][:, 1:] = 0


def _supply_pressure(observation: dict[str, Any], *, own_first: bool, exit_safe: bool) -> None:
    observation["global_features"][3] = 0 if own_first else 1
    _own_production(observation, coffee=3)
    for relative, amount in ((1, 2), (2, 2), (3, 1)):
        _plantation(observation, relative, PlantationType.COFFEE, amount, amount)
        _building(observation, relative, BuildingKind.COFFEE_ROASTER, 1, 2)
        _goods(observation, relative, Good.COFFEE, amount if exit_safe else 1)
    _goods(observation, 0, Good.COFFEE, 3 if not exit_safe else 0)
    if exit_safe:
        _building(observation, 0, BuildingKind.WHARF, 1, 1)
        _goods(observation, 0, Good.CORN, 1)
    else:
        observation["trading_house"][:] = (5, 0, 0, 0)
        observation["ships"][:, 1:] = 0


def build_scenario_observation(name: str, seed: int = 91_100) -> dict[str, Any]:
    """Build one named public-information fixture."""

    if name not in SCENARIO_NAMES:
        raise ValueError(f"unknown Stage F.1 scenario {name!r}")
    observation = _observation(seed + int(name[1:]))
    if name == "S01":
        _next_position(observation, 1)
        _own_production(observation, coffee=2, sugar=1)
        _weak_opponents(observation)
    elif name == "S02":
        _next_position(observation, 4)
        _own_production(observation, coffee=2, sugar=1)
        _weak_opponents(observation)
    elif name == "S03":
        _next_position(observation, 4)
        for relative in range(1, 4):
            _plantation(observation, relative, PlantationType.COFFEE, 2, 2)
            _building(observation, relative, BuildingKind.COFFEE_ROASTER, 1, 2)
    elif name == "S04":
        _next_position(observation, 4)
        _own_production(observation, coffee=1)
        _plantation(observation, 1, PlantationType.COFFEE, 1, 1)
        _building(observation, 1, BuildingKind.COFFEE_ROASTER, 1, 1)
        _building(observation, 1, BuildingKind.LARGE_MARKET, 1, 1)
        _goods(observation, 1, Good.COFFEE, 4)
    elif name == "S05":
        _next_position(observation, 1)
        _own_production(observation, coffee=1, sugar=1)
        _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1, 1)
        _goods(observation, 0, Good.CORN, 1)
    elif name == "S06":
        _coffee_window(observation, protected=True)
    elif name == "S07":
        _coffee_window(observation, protected=False)
        _goods(observation, 0, Good.COFFEE, 3)
    elif name == "S08":
        _next_position(observation, 1)
        _goods(observation, 0, Good.COFFEE, 1)
        _plantation(observation, 0, PlantationType.COFFEE, 1, 1)
        _building(observation, 0, BuildingKind.COFFEE_ROASTER, 1, 1)
        _building(observation, 1, BuildingKind.SMALL_MARKET, 1, 1)
        _goods(observation, 1, Good.CORN, 1)
        _goods(observation, 1, Good.SUGAR, 1)
        observation["trading_house"][:] = (2, 3, 5, 0)
    elif name == "S09":
        observation = build_scenario_observation("S08", seed)
        observation["player_goods"][1, :] = 0
        observation["players"][1, 5] = 0
    elif name == "S10":
        _supply_pressure(observation, own_first=True, exit_safe=True)
    elif name == "S11":
        _supply_pressure(observation, own_first=False, exit_safe=True)
    elif name == "S12":
        _supply_pressure(observation, own_first=True, exit_safe=False)
    elif name == "S13":
        _supply_pressure(observation, own_first=True, exit_safe=True)
        _goods(observation, 0, Good.COFFEE, 3)
        _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1, 1)
    elif name == "S14":
        _next_position(observation, 4)
        _own_production(observation, coffee=2, sugar=1)
        _weak_opponents(observation)
    elif name == "S15":
        _next_position(observation, 4)
        _own_production(observation, coffee=2, sugar=1)
        for relative in range(1, 4):
            _plantation(observation, relative, PlantationType.COFFEE, 2, 2)
            _building(observation, relative, BuildingKind.COFFEE_ROASTER, 1, 2)
    return observation


def _metrics(observation: Mapping[str, Any]) -> dict[str, Any]:
    breakdown = cross_round_breakdown(observation)
    production = production_advantage_breakdown(observation)
    timing = production_timing_engine(observation)
    return {
        "next_round_position": next_round_position(observation),
        "craftsman_score": score_cross_round_role(observation, Role.CRAFTSMAN),
        "trader_score": score_cross_round_role(observation, Role.TRADER),
        "prospector_score": score_cross_round_role(observation, Role.PROSPECTOR),
        "response_likelihood": induced_response_likelihood(observation),
        "cross_round_setup": cross_round_setup_value(observation),
        "goods_exit_safety": goods_exit_safety(observation),
        "luxury_protection": luxury_protection(observation),
        "production_role_scarcity": production_role_scarcity(observation),
        "production": production,
        "own_supply_adjusted_quantity": production_profiles(observation)[0][
            "supply_adjusted_quantity"
        ],
        "timing": timing,
        "signals": {
            key: float(breakdown[key])
            for key in (
                P01_RELATIVE_ADVANTAGE,
                P02_NEXT_ROUND_INITIATIVE,
                P03_GOVERNOR_RESERVE,
                P04_CROSS_ROUND_SETUP,
                P05_PRODUCTION_HANDOFF_RISK,
                P06_PRODUCTION_WINDOW_CONTROL,
                P07_GOODS_SUPPLY_PRESSURE,
            )
        },
    }


def evaluate_scenario_matrix(seed: int = 91_100) -> dict[str, Any]:
    """Evaluate all S01--S15 acceptance relationships deterministically."""

    observations = {name: build_scenario_observation(name, seed) for name in SCENARIO_NAMES}
    metrics = {name: _metrics(observation) for name, observation in observations.items()}
    descriptions = {
        "S01": "production advantage with next-round Governor",
        "S02": "same advantage from next-round fourth position",
        "S03": "opponent production advantage and next Governor",
        "S04": "opponent Coffee plus Large Market creates handoff risk",
        "S05": "own Coffee window with Governor-to-Trader sequence",
        "S06": "temporary Coffee monopoly with protection",
        "S07": "same monopoly without safe exit protection",
        "S08": "market-reset setup with induced downstream response",
        "S09": "market-reset setup without rational downstream response",
        "S10": "scarce Coffee supply while producing first",
        "S11": "scarce Coffee supply while producing last",
        "S12": "token denial with unsafe goods exit",
        "S13": "token denial with Warehouse/Wharf buffer",
        "S14": "skipping Craftsman when nobody else wants production",
        "S15": "skipping Craftsman when another player can produce",
    }
    checks: dict[str, dict[str, bool]] = {
        "S01": {
            "production_positive": metrics["S01"]["signals"][P01_RELATIVE_ADVANTAGE] > 0,
            "next_governor": metrics["S01"]["next_round_position"] == 1,
            "craftsman_high": metrics["S01"]["craftsman_score"]
            > metrics["S01"]["prospector_score"],
        },
        "S02": {
            "next_round_fourth": metrics["S02"]["next_round_position"] == 4,
            "handoff_risk_increases": metrics["S02"]["signals"][P05_PRODUCTION_HANDOFF_RISK]
            > metrics["S01"]["signals"][P05_PRODUCTION_HANDOFF_RISK],
        },
        "S03": {
            "opponent_next_governor": metrics["S03"]["next_round_position"] == 4,
            "relative_advantage_lower": metrics["S03"]["signals"][P01_RELATIVE_ADVANTAGE]
            < metrics["S01"]["signals"][P01_RELATIVE_ADVANTAGE],
            "craftsman_lower": metrics["S03"]["craftsman_score"]
            < metrics["S01"]["craftsman_score"],
        },
        "S04": {
            "handoff_risk_high": metrics["S04"]["signals"][P05_PRODUCTION_HANDOFF_RISK] > 3.0,
            "opponent_conversion_visible": metrics["S04"]["signals"][P05_PRODUCTION_HANDOFF_RISK]
            > 0,
        },
        "S05": {
            "next_governor": metrics["S05"]["next_round_position"] == 1,
            "sequence_value_positive": metrics["S05"]["signals"][P04_CROSS_ROUND_SETUP] >= 0
            and metrics["S05"]["craftsman_score"] > 0,
            "luxury_protected": metrics["S05"]["luxury_protection"] > 0,
        },
        "S06": {
            "temporary_monopoly": metrics["S06"]["timing"]["TEMPORARY_PRODUCTION_MONOPOLY"] > 0,
            "back_seat": metrics["S06"]["next_round_position"] == 4,
            "craftsman_high": metrics["S06"]["craftsman_score"] > 0,
        },
        "S07": {
            "exit_is_unsafe": metrics["S07"]["goods_exit_safety"]
            < metrics["S06"]["goods_exit_safety"],
            "craftsman_is_reduced": metrics["S07"]["craftsman_score"]
            < metrics["S06"]["craftsman_score"],
        },
        "S08": {
            "current_sale_blocked": metrics["S08"]["cross_round_setup"] > 0,
            "induced_response": metrics["S08"]["response_likelihood"] == "HIGH",
            "trader_high": metrics["S08"]["trader_score"] > metrics["S08"]["prospector_score"],
        },
        "S09": {
            "no_response": metrics["S09"]["response_likelihood"] == "LOW",
            "setup_collapses": metrics["S09"]["cross_round_setup"] == 0,
        },
        "S10": {
            "first_position": metrics["S10"]["production"]["production_order_advantage"] > 0,
            "denial_high": metrics["S10"]["timing"]["GOODS_TOKEN_DENIAL"] > 0,
            "adjusted_production_positive": metrics["S10"]["production"][
                "supply_adjusted_production"
            ]
            > 0,
        },
        "S11": {
            "last_position": metrics["S11"]["production"]["production_order_advantage"]
            < metrics["S10"]["production"]["production_order_advantage"],
            "output_corrected_down": metrics["S11"]["own_supply_adjusted_quantity"]
            < metrics["S10"]["own_supply_adjusted_quantity"],
        },
        "S12": {
            "denial_high": metrics["S12"]["timing"]["GOODS_TOKEN_DENIAL"] > 0,
            "exit_terrible": metrics["S12"]["goods_exit_safety"] < 0.5,
            "craftsman_reduced": metrics["S12"]["craftsman_score"]
            < metrics["S10"]["craftsman_score"],
        },
        "S13": {
            "denial_high": metrics["S13"]["timing"]["GOODS_TOKEN_DENIAL"] > 0,
            "buffer_increases_exit": metrics["S13"]["goods_exit_safety"]
            > metrics["S12"]["goods_exit_safety"],
            "luxury_protected": metrics["S13"]["luxury_protection"] > 0,
        },
        "S14": {
            "scarcity_high": metrics["S14"]["production_role_scarcity"] > 0,
            "missed_cycle_penalty": metrics["S14"]["timing"]["MISSED_PRODUCTION_CYCLE"] > 0,
        },
        "S15": {
            "scarcity_lower": metrics["S15"]["production_role_scarcity"]
            < metrics["S14"]["production_role_scarcity"],
            "opponent_can_produce": metrics["S15"]["production"]["supply_adjusted_value"] > 0,
        },
    }
    results = [
        ScenarioResult(name, descriptions[name], metrics[name], checks[name])
        for name in SCENARIO_NAMES
    ]
    return {
        "protocol": "stage_f1_cross_round_scenario_matrix_v1",
        "seed": seed,
        "scenarios": [result.to_dict() for result in results],
        "status": "PASS" if all(result.passed for result in results) else "FAIL",
    }


__all__ = [
    "SCENARIO_NAMES",
    "ScenarioResult",
    "build_scenario_observation",
    "evaluate_scenario_matrix",
]
