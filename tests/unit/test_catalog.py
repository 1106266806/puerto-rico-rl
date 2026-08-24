from puerto_rico.core.catalog import (
    BUILDING_CATALOG,
    FOUR_PLAYER_ROLES,
    GOODS_CATALOG,
    PLANTATION_COUNTS,
    building_kind_count,
    building_supply_total,
    building_tile_count,
)
from puerto_rico.core.enums import BuildingCategory, Good, Role


def test_basic_game_has_49_building_tiles() -> None:
    assert len(BUILDING_CATALOG) == 23
    assert building_supply_total() == 49
    assert building_tile_count(BuildingCategory.PRODUCTION) == 20
    assert building_tile_count(BuildingCategory.SMALL_VIOLET) == 24
    assert building_tile_count(BuildingCategory.LARGE_VIOLET) == 5
    assert building_kind_count(BuildingCategory.PRODUCTION) == 6
    assert building_kind_count(BuildingCategory.SMALL_VIOLET) == 12
    assert building_kind_count(BuildingCategory.LARGE_VIOLET) == 5


def test_production_catalog_matches_basic_game() -> None:
    small_indigo = next(kind for kind in BUILDING_CATALOG if kind.value == "small_indigo_plant")
    large_indigo = next(kind for kind in BUILDING_CATALOG if kind.value == "large_indigo_plant")
    coffee_roaster = next(kind for kind in BUILDING_CATALOG if kind.value == "coffee_roaster")
    assert BUILDING_CATALOG[small_indigo].cost == 1
    assert BUILDING_CATALOG[large_indigo].production_capacity == 3
    assert BUILDING_CATALOG[coffee_roaster].production_capacity == 2


def test_roles_and_goods_are_complete() -> None:
    assert FOUR_PLAYER_ROLES == tuple(Role)
    assert len(FOUR_PLAYER_ROLES) == 7
    assert set(GOODS_CATALOG) == set(Good)
    assert sum(spec.supply for spec in GOODS_CATALOG.values()) == 50
    assert sum(PLANTATION_COUNTS.values()) == 58
