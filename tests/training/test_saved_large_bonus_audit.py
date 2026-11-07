"""Regression for population-preserving decomposition of saved large-building scores."""

from dataclasses import asdict

import pytest
from scripts.saved_large_bonus_audit import isolated_bonus

from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.model import BuildingInstance, PlayerState
from puerto_rico.core.scoring import large_building_bonus


def test_fortress_preserves_colonists_in_other_large_buildings():
    player = PlayerState(
        0,
        "saved",
        san_juan_colonists=1,
        buildings=[BuildingInstance(B.FORTRESS, 1), BuildingInstance(B.CITY_HALL, 1)],
    )
    before = asdict(player)
    assert player.total_colonists == 3
    assert isolated_bonus(player, B.FORTRESS, preserve=False) == 0
    assert isolated_bonus(player, B.FORTRESS) == 1
    assert isolated_bonus(player, B.CITY_HALL) == 2
    assert large_building_bonus(player) == 3
    assert asdict(player) == before


def test_unoccupied_fortress_does_not_gain_a_bonus():
    player = PlayerState(
        0,
        "saved",
        san_juan_colonists=12,
        buildings=[BuildingInstance(B.FORTRESS, 0), BuildingInstance(B.GUILD_HALL, 1)],
    )
    assert isolated_bonus(player, B.FORTRESS) == 0


def test_decomposition_preserves_owned_buildings_and_vp():
    player = PlayerState(
        0,
        "saved",
        san_juan_colonists=4,
        vp_chips_acquired=21,
        buildings=[
            BuildingInstance(B.FORTRESS, 1),
            BuildingInstance(B.CUSTOMS_HOUSE, 1),
            BuildingInstance(B.GUILD_HALL, 1),
            BuildingInstance(B.CITY_HALL, 1),
            BuildingInstance(B.TOBACCO_STORAGE, 2),
        ],
    )
    values = [
        isolated_bonus(player, kind)
        for kind in (B.FORTRESS, B.CUSTOMS_HOUSE, B.GUILD_HALL, B.CITY_HALL)
    ]
    assert values == [3, 5, 2, 4]
    assert sum(values) == large_building_bonus(player)


def test_small_building_is_not_a_large_bonus_target():
    with pytest.raises(ValueError, match="not a basic large"):
        isolated_bonus(PlayerState(0, "saved"), B.SMALL_MARKET)


def test_saved_terminal_refuses_missing_population_and_preserves_original_diagnostic():
    from copy import deepcopy

    from scripts.saved_large_bonus_audit import LARGE, audit_game, from_saved

    saved = dict(
        seat=0,
        metrics=dict(
            public_vp=10,
            vp=10,
            money=3,
            san_juan=1,
            colonists=3,
            island_spaces=0,
            city_spaces=4,
            goods=0,
            large_bonus=3,
            score=21,
        ),
        goods={},
        plantations=[],
        quarries=[],
        buildings=[dict(kind="fortress", colonists=1), dict(kind="city_hall", colonists=1)],
    )
    values = {kind.value: dict(terminal_bonus=0) for kind in LARGE}
    values["city_hall"]["terminal_bonus"] = 2
    game = dict(
        spec=dict(seat=0),
        scores={"0": 21},
        trajectory=dict(boundaries=dict(terminal=dict(players=[saved]))),
        strategy_diagnostic=dict(large=values),
    )
    original = deepcopy(game)
    assert audit_game(game) == [dict(kind="fortress", old=0, corrected=1)]
    assert game == original
    saved["metrics"]["colonists"] = 4
    with pytest.raises(ValueError, match="do not reproduce"):
        from_saved(saved)
