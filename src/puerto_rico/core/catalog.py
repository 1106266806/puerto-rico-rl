"""Static Basic Game facts.

The catalog is the single source for building, role, commodity and setup data.
Rules code and clients should refer to these structures instead of duplicating
costs, labels or quantities.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from puerto_rico.core.enums import (
    BuildingCategory,
    BuildingKind,
    Good,
    PlantationType,
    Role,
)


@dataclass(frozen=True, slots=True)
class BuildingSpec:
    """Immutable rule data for one building type."""

    kind: BuildingKind
    name: str
    category: BuildingCategory
    cost: int
    vp: int
    quantity: int
    colonist_slots: int
    city_spaces: int = 1
    production_good: Good | None = None
    production_capacity: int = 0
    # Printed board column; quarry discount limits must use this explicit
    # rule fact rather than being inferred from cost or printed VP.
    building_column: int = 1

    @property
    def is_production(self) -> bool:
        return self.category is BuildingCategory.PRODUCTION

    @property
    def is_large(self) -> bool:
        return self.city_spaces == 2

    @property
    def quarry_discount_limit(self) -> int:
        """Maximum quarry discount printed for this board column."""

        return self.building_column


@dataclass(frozen=True, slots=True)
class RoleSpec:
    """Static role label and privilege description."""

    role: Role
    name: str
    action_summary: str
    privilege_summary: str


@dataclass(frozen=True, slots=True)
class GoodSpec:
    """Static commodity price and public supply count."""

    good: Good
    name: str
    trading_price: int
    supply: int


@dataclass(frozen=True, slots=True)
class FourPlayerSetup:
    """Basic Game setup constants for exactly four players."""

    player_count: int = 4
    initial_money: int = 3
    face_up_plantations: int = 5
    quarry_supply: int = 8
    colonist_supply: int = 75
    colonist_ship: int = 4
    vp_supply: int = 100
    cargo_ship_capacities: tuple[int, int, int] = (5, 6, 7)
    initial_plantations_by_relative_seat: tuple[PlantationType, ...] = (
        PlantationType.INDIGO,
        PlantationType.INDIGO,
        PlantationType.CORN,
        PlantationType.CORN,
    )


BUILDING_CATALOG: Final[Mapping[BuildingKind, BuildingSpec]] = MappingProxyType(
    {
        # 20 production buildings in the Basic Game supply.
        BuildingKind.SMALL_INDIGO_PLANT: BuildingSpec(
            BuildingKind.SMALL_INDIGO_PLANT,
            "Small Indigo Plant",
            BuildingCategory.PRODUCTION,
            cost=1,
            vp=1,
            quantity=4,
            colonist_slots=1,
            production_good=Good.INDIGO,
            production_capacity=1,
            building_column=1,
        ),
        BuildingKind.LARGE_INDIGO_PLANT: BuildingSpec(
            BuildingKind.LARGE_INDIGO_PLANT,
            "Large Indigo Plant",
            BuildingCategory.PRODUCTION,
            cost=3,
            vp=2,
            quantity=3,
            colonist_slots=3,
            production_good=Good.INDIGO,
            production_capacity=3,
            building_column=2,
        ),
        BuildingKind.SMALL_SUGAR_MILL: BuildingSpec(
            BuildingKind.SMALL_SUGAR_MILL,
            "Small Sugar Mill",
            BuildingCategory.PRODUCTION,
            cost=2,
            vp=1,
            quantity=4,
            colonist_slots=1,
            production_good=Good.SUGAR,
            production_capacity=1,
            building_column=1,
        ),
        BuildingKind.LARGE_SUGAR_MILL: BuildingSpec(
            BuildingKind.LARGE_SUGAR_MILL,
            "Large Sugar Mill",
            BuildingCategory.PRODUCTION,
            cost=4,
            vp=2,
            quantity=3,
            colonist_slots=3,
            production_good=Good.SUGAR,
            production_capacity=3,
            building_column=2,
        ),
        BuildingKind.TOBACCO_STORAGE: BuildingSpec(
            BuildingKind.TOBACCO_STORAGE,
            "Tobacco Storage",
            BuildingCategory.PRODUCTION,
            cost=5,
            vp=3,
            quantity=3,
            colonist_slots=3,
            production_good=Good.TOBACCO,
            production_capacity=3,
            building_column=3,
        ),
        BuildingKind.COFFEE_ROASTER: BuildingSpec(
            BuildingKind.COFFEE_ROASTER,
            "Coffee Roaster",
            BuildingCategory.PRODUCTION,
            cost=6,
            vp=3,
            quantity=3,
            colonist_slots=2,
            production_good=Good.COFFEE,
            production_capacity=2,
            building_column=3,
        ),
        # 12 small violet types, two copies of each.
        BuildingKind.SMALL_MARKET: BuildingSpec(
            BuildingKind.SMALL_MARKET,
            "Small Market",
            BuildingCategory.SMALL_VIOLET,
            cost=1,
            vp=1,
            quantity=2,
            colonist_slots=1,
            building_column=1,
        ),
        BuildingKind.HACIENDA: BuildingSpec(
            BuildingKind.HACIENDA,
            "Hacienda",
            BuildingCategory.SMALL_VIOLET,
            cost=2,
            vp=1,
            quantity=2,
            colonist_slots=1,
            building_column=1,
        ),
        BuildingKind.CONSTRUCTION_HUT: BuildingSpec(
            BuildingKind.CONSTRUCTION_HUT,
            "Construction Hut",
            BuildingCategory.SMALL_VIOLET,
            cost=2,
            vp=1,
            quantity=2,
            colonist_slots=1,
            building_column=1,
        ),
        BuildingKind.SMALL_WAREHOUSE: BuildingSpec(
            BuildingKind.SMALL_WAREHOUSE,
            "Small Warehouse",
            BuildingCategory.SMALL_VIOLET,
            cost=3,
            vp=1,
            quantity=2,
            colonist_slots=1,
            building_column=2,
        ),
        BuildingKind.HOSPICE: BuildingSpec(
            BuildingKind.HOSPICE,
            "Hospice",
            BuildingCategory.SMALL_VIOLET,
            cost=4,
            vp=2,
            quantity=2,
            colonist_slots=1,
            building_column=2,
        ),
        BuildingKind.OFFICE: BuildingSpec(
            BuildingKind.OFFICE,
            "Office",
            BuildingCategory.SMALL_VIOLET,
            cost=5,
            vp=2,
            quantity=2,
            colonist_slots=1,
            building_column=2,
        ),
        BuildingKind.LARGE_MARKET: BuildingSpec(
            BuildingKind.LARGE_MARKET,
            "Large Market",
            BuildingCategory.SMALL_VIOLET,
            cost=5,
            vp=2,
            quantity=2,
            colonist_slots=1,
            building_column=3,
        ),
        BuildingKind.LARGE_WAREHOUSE: BuildingSpec(
            BuildingKind.LARGE_WAREHOUSE,
            "Large Warehouse",
            BuildingCategory.SMALL_VIOLET,
            cost=6,
            vp=2,
            quantity=2,
            colonist_slots=1,
            building_column=3,
        ),
        BuildingKind.FACTORY: BuildingSpec(
            BuildingKind.FACTORY,
            "Factory",
            BuildingCategory.SMALL_VIOLET,
            cost=7,
            vp=3,
            quantity=2,
            colonist_slots=1,
            building_column=3,
        ),
        BuildingKind.UNIVERSITY: BuildingSpec(
            BuildingKind.UNIVERSITY,
            "University",
            BuildingCategory.SMALL_VIOLET,
            cost=8,
            vp=3,
            quantity=2,
            colonist_slots=1,
            building_column=4,
        ),
        BuildingKind.HARBOR: BuildingSpec(
            BuildingKind.HARBOR,
            "Harbor",
            BuildingCategory.SMALL_VIOLET,
            cost=8,
            vp=3,
            quantity=2,
            colonist_slots=1,
            building_column=4,
        ),
        BuildingKind.WHARF: BuildingSpec(
            BuildingKind.WHARF,
            "Wharf",
            BuildingCategory.SMALL_VIOLET,
            cost=9,
            vp=3,
            quantity=2,
            colonist_slots=1,
            building_column=4,
        ),
        # Five unique large violet buildings, two city spaces each.
        BuildingKind.GUILD_HALL: BuildingSpec(
            BuildingKind.GUILD_HALL,
            "Guild Hall",
            BuildingCategory.LARGE_VIOLET,
            cost=10,
            vp=4,
            quantity=1,
            colonist_slots=1,
            city_spaces=2,
            building_column=4,
        ),
        BuildingKind.RESIDENCE: BuildingSpec(
            BuildingKind.RESIDENCE,
            "Residence",
            BuildingCategory.LARGE_VIOLET,
            cost=10,
            vp=4,
            quantity=1,
            colonist_slots=1,
            city_spaces=2,
            building_column=4,
        ),
        BuildingKind.FORTRESS: BuildingSpec(
            BuildingKind.FORTRESS,
            "Fortress",
            BuildingCategory.LARGE_VIOLET,
            cost=10,
            vp=4,
            quantity=1,
            colonist_slots=1,
            city_spaces=2,
            building_column=4,
        ),
        BuildingKind.CUSTOMS_HOUSE: BuildingSpec(
            BuildingKind.CUSTOMS_HOUSE,
            "Customs House",
            BuildingCategory.LARGE_VIOLET,
            cost=10,
            vp=4,
            quantity=1,
            colonist_slots=1,
            city_spaces=2,
            building_column=4,
        ),
        BuildingKind.CITY_HALL: BuildingSpec(
            BuildingKind.CITY_HALL,
            "City Hall",
            BuildingCategory.LARGE_VIOLET,
            cost=10,
            vp=4,
            quantity=1,
            colonist_slots=1,
            city_spaces=2,
            building_column=4,
        ),
    }
)


ROLE_CATALOG: Final[Mapping[Role, RoleSpec]] = MappingProxyType(
    {
        Role.SETTLER: RoleSpec(
            Role.SETTLER, "Settler", "Place a plantation", "Take a quarry instead"
        ),
        Role.MAYOR: RoleSpec(
            Role.MAYOR, "Mayor", "Place colonists", "Take one additional colonist"
        ),
        Role.BUILDER: RoleSpec(
            Role.BUILDER, "Builder", "Build a building", "Pay one less doubloon"
        ),
        Role.CRAFTSMAN: RoleSpec(
            Role.CRAFTSMAN, "Craftsman", "Produce goods", "Take one extra good"
        ),
        Role.TRADER: RoleSpec(Role.TRADER, "Trader", "Sell one good", "Earn one extra doubloon"),
        Role.CAPTAIN: RoleSpec(Role.CAPTAIN, "Captain", "Ship goods", "Earn one extra VP"),
        Role.PROSPECTOR: RoleSpec(
            Role.PROSPECTOR, "Prospector", "No normal action", "Take one doubloon"
        ),
    }
)


GOODS_CATALOG: Final[Mapping[Good, GoodSpec]] = MappingProxyType(
    {
        Good.CORN: GoodSpec(Good.CORN, "Corn", trading_price=0, supply=10),
        Good.INDIGO: GoodSpec(Good.INDIGO, "Indigo", trading_price=1, supply=11),
        Good.SUGAR: GoodSpec(Good.SUGAR, "Sugar", trading_price=2, supply=11),
        Good.TOBACCO: GoodSpec(Good.TOBACCO, "Tobacco", trading_price=3, supply=9),
        Good.COFFEE: GoodSpec(Good.COFFEE, "Coffee", trading_price=4, supply=9),
    }
)


PLANTATION_COUNTS: Final[Mapping[PlantationType, int]] = MappingProxyType(
    {
        PlantationType.QUARRY: 8,
        PlantationType.COFFEE: 8,
        PlantationType.TOBACCO: 9,
        PlantationType.CORN: 10,
        PlantationType.SUGAR: 11,
        PlantationType.INDIGO: 12,
    }
)


FOUR_PLAYER_SETUP: Final[FourPlayerSetup] = FourPlayerSetup()
FOUR_PLAYER_ROLES: Final[tuple[Role, ...]] = tuple(Role)


def building_supply_total() -> int:
    """Return the number of physical building tiles in the Basic Game supply."""

    return sum(spec.quantity for spec in BUILDING_CATALOG.values())


def building_kind_count(category: BuildingCategory) -> int:
    """Return the number of distinct building types in a category."""

    return sum(spec.category is category for spec in BUILDING_CATALOG.values())


def building_tile_count(category: BuildingCategory) -> int:
    """Return the number of physical tiles in a category."""

    return sum(spec.quantity for spec in BUILDING_CATALOG.values() if spec.category is category)


def plantation_tile_count() -> int:
    """Return the number of plantation and quarry tiles in the full component set."""

    return sum(PLANTATION_COUNTS.values())
