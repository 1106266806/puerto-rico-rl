"""Stable domain enumerations used by the engine and adapters."""

from enum import StrEnum


class Role(StrEnum):
    SETTLER = "settler"
    MAYOR = "mayor"
    BUILDER = "builder"
    CRAFTSMAN = "craftsman"
    TRADER = "trader"
    CAPTAIN = "captain"
    PROSPECTOR = "prospector"


class Good(StrEnum):
    CORN = "corn"
    INDIGO = "indigo"
    SUGAR = "sugar"
    TOBACCO = "tobacco"
    COFFEE = "coffee"


class PlantationType(StrEnum):
    CORN = "corn"
    INDIGO = "indigo"
    SUGAR = "sugar"
    TOBACCO = "tobacco"
    COFFEE = "coffee"
    QUARRY = "quarry"


class BuildingCategory(StrEnum):
    PRODUCTION = "production"
    SMALL_VIOLET = "small_violet"
    LARGE_VIOLET = "large_violet"


class BuildingKind(StrEnum):
    SMALL_INDIGO_PLANT = "small_indigo_plant"
    LARGE_INDIGO_PLANT = "large_indigo_plant"
    SMALL_SUGAR_MILL = "small_sugar_mill"
    LARGE_SUGAR_MILL = "large_sugar_mill"
    TOBACCO_STORAGE = "tobacco_storage"
    COFFEE_ROASTER = "coffee_roaster"

    SMALL_MARKET = "small_market"
    HACIENDA = "hacienda"
    CONSTRUCTION_HUT = "construction_hut"
    SMALL_WAREHOUSE = "small_warehouse"
    HOSPICE = "hospice"
    OFFICE = "office"
    LARGE_MARKET = "large_market"
    LARGE_WAREHOUSE = "large_warehouse"
    FACTORY = "factory"
    UNIVERSITY = "university"
    HARBOR = "harbor"
    WHARF = "wharf"

    GUILD_HALL = "guild_hall"
    RESIDENCE = "residence"
    FORTRESS = "fortress"
    CUSTOMS_HOUSE = "customs_house"
    CITY_HALL = "city_hall"

    # Friendly aliases used by some rule notes and older implementations.
    INDIGO_PLANT = "large_indigo_plant"
    SUGAR_MILL = "large_sugar_mill"


class Phase(StrEnum):
    SETUP = "setup"
    ROLE_SELECTION = "role_selection"
    SETTLER = "settler"
    MAYOR = "mayor"
    BUILDER = "builder"
    CRAFTSMAN = "craftsman"
    TRADER = "trader"
    CAPTAIN = "captain"
    ROUND_END = "round_end"
    GAME_END = "game_end"


class DecisionKind(StrEnum):
    CHOOSE_ROLE = "choose_role"
    HACIENDA_OPTION = "hacienda_option"
    CHOOSE_PLANTATION_OR_QUARRY = "choose_plantation_or_quarry"
    HOSPICE_OPTION = "hospice_option"
    COLONIST_ALLOCATION = "colonist_allocation"
    CHOOSE_BUILDING_OR_PASS = "choose_building_or_pass"
    UNIVERSITY_OPTION = "university_option"
    CHOOSE_CRAFTSMAN_PRODUCTION = "choose_craftsman_production"
    CHOOSE_CRAFTSMAN_BONUS_GOOD = "choose_craftsman_bonus_good"
    CHOOSE_GOOD_OR_PASS = "choose_good_or_pass"
    CHOOSE_SHIPMENT = "choose_shipment"
    WHARF_OPTION = "wharf_option"
    WHARF_SHIPMENT = "wharf_shipment"
    STORAGE_PLAN = "storage_plan"


class ActionType(StrEnum):
    CHOOSE_ROLE = "choose_role"
    CHOOSE_PLANTATION = "choose_plantation"
    USE_HACIENDA = "use_hacienda"
    USE_HOSPICE = "use_hospice"
    USE_UNIVERSITY = "use_university"
    SUBMIT_COLONIST_ALLOCATION = "submit_colonist_allocation"
    BUILD_BUILDING = "build_building"
    PASS_OPTIONAL_ACTION = "pass_optional_action"
    PRODUCE_GOODS = "produce_goods"
    CHOOSE_CRAFTSMAN_BONUS_GOOD = "choose_craftsman_bonus_good"
    SELL_GOOD = "sell_good"
    SHIP_GOODS = "ship_goods"
    USE_WHARF = "use_wharf"
    SUBMIT_STORAGE_PLAN = "submit_storage_plan"


class EventType(StrEnum):
    ROLE_CHOSEN = "role_chosen"
    ROLE_BONUS_COLLECTED = "role_bonus_collected"
    PLANTATION_TAKEN = "plantation_taken"
    BUILDING_BUILT = "building_built"
    COLONISTS_ALLOCATED = "colonists_allocated"
    GOODS_PRODUCED = "goods_produced"
    GOOD_SOLD = "good_sold"
    GOODS_SHIPPED = "goods_shipped"
    VICTORY_POINTS_EARNED = "victory_points_earned"
    CARGO_SHIP_CLEARED = "cargo_ship_cleared"
    GAME_END_TRIGGERED = "game_end_triggered"
    GAME_ENDED = "game_ended"
    ACTION_PASSED = "action_passed"


class InformationMode(StrEnum):
    RULES_VISIBLE = "rules_visible_observation"
    PERFECT_PUBLIC_RECALL = "perfect_public_recall_observation"
    OMNISCIENT_DEBUG = "omniscient_debug_state"
