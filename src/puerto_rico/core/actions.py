"""Typed semantic actions accepted by the core engine."""

from dataclasses import dataclass

from puerto_rico.core.enums import ActionType, BuildingKind, Good, PlantationType, Role


@dataclass(frozen=True, slots=True)
class ChooseRole:
    role: Role
    action_type: ActionType = ActionType.CHOOSE_ROLE


@dataclass(frozen=True, slots=True)
class ChoosePlantation:
    """Take one visible plantation or, when legal, a quarry."""

    plantation: PlantationType | None = None
    take_quarry: bool = False
    market_index: int | None = None
    action_type: ActionType = ActionType.CHOOSE_PLANTATION


@dataclass(frozen=True, slots=True)
class UseHacienda:
    action_type: ActionType = ActionType.USE_HACIENDA


@dataclass(frozen=True, slots=True)
class UseHospice:
    action_type: ActionType = ActionType.USE_HOSPICE


@dataclass(frozen=True, slots=True)
class UseUniversity:
    action_type: ActionType = ActionType.USE_UNIVERSITY


@dataclass(frozen=True, slots=True)
class SubmitColonistAllocation:
    """Submit a complete, engine-validated colonist allocation."""

    placements: tuple[tuple[str, int], ...]
    action_type: ActionType = ActionType.SUBMIT_COLONIST_ALLOCATION


@dataclass(frozen=True, slots=True)
class BuildBuilding:
    building: BuildingKind
    action_type: ActionType = ActionType.BUILD_BUILDING


@dataclass(frozen=True, slots=True)
class PassOptionalAction:
    action_type: ActionType = ActionType.PASS_OPTIONAL_ACTION


@dataclass(frozen=True, slots=True)
class ProduceGoods:
    """Use the Craftsman production action for the current player."""

    action_type: ActionType = ActionType.PRODUCE_GOODS


@dataclass(frozen=True, slots=True)
class ChooseCraftsmanBonusGood:
    good: Good
    action_type: ActionType = ActionType.CHOOSE_CRAFTSMAN_BONUS_GOOD


@dataclass(frozen=True, slots=True)
class SellGood:
    good: Good
    action_type: ActionType = ActionType.SELL_GOOD


@dataclass(frozen=True, slots=True)
class ShipGoods:
    good: Good
    ship_id: int
    action_type: ActionType = ActionType.SHIP_GOODS


@dataclass(frozen=True, slots=True)
class UseWharf:
    good: Good
    action_type: ActionType = ActionType.USE_WHARF


@dataclass(frozen=True, slots=True)
class SubmitStoragePlan:
    """Submit the goods a player keeps after the Captain phase."""

    goods_by_type: tuple[tuple[Good, int], ...]
    action_type: ActionType = ActionType.SUBMIT_STORAGE_PLAN


type Action = (
    ChooseRole
    | ChoosePlantation
    | UseHacienda
    | UseHospice
    | UseUniversity
    | SubmitColonistAllocation
    | BuildBuilding
    | PassOptionalAction
    | ProduceGoods
    | ChooseCraftsmanBonusGood
    | SellGood
    | ShipGoods
    | UseWharf
    | SubmitStoragePlan
)
