"""Structured public events emitted by the engine."""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from puerto_rico.core.enums import BuildingKind, DecisionKind, EventType, Good, PlantationType, Role


@dataclass(frozen=True, slots=True)
class GameEvent:
    """Common event envelope."""

    sequence: int
    round_index: int
    actor: int | None
    event_type: ClassVar[EventType]


@dataclass(frozen=True, slots=True)
class RoleChosen(GameEvent):
    role: Role
    bonus_collected: int
    event_type: ClassVar[EventType] = EventType.ROLE_CHOSEN


@dataclass(frozen=True, slots=True)
class RoleBonusCollected(GameEvent):
    role: Role
    amount: int
    event_type: ClassVar[EventType] = EventType.ROLE_BONUS_COLLECTED


@dataclass(frozen=True, slots=True)
class PlantationTaken(GameEvent):
    player: int
    plantation: PlantationType
    from_market: bool
    event_type: ClassVar[EventType] = EventType.PLANTATION_TAKEN


@dataclass(frozen=True, slots=True)
class BuildingBuilt(GameEvent):
    player: int
    building: BuildingKind
    cost_paid: int
    event_type: ClassVar[EventType] = EventType.BUILDING_BUILT


@dataclass(frozen=True, slots=True)
class ColonistsAllocated(GameEvent):
    player: int
    placements: tuple[tuple[str, int], ...]
    event_type: ClassVar[EventType] = EventType.COLONISTS_ALLOCATED


@dataclass(frozen=True, slots=True)
class GoodsProduced(GameEvent):
    player: int
    goods: tuple[tuple[Good, int], ...]
    event_type: ClassVar[EventType] = EventType.GOODS_PRODUCED


@dataclass(frozen=True, slots=True)
class GoodSold(GameEvent):
    player: int
    good: Good
    doubloons: int
    event_type: ClassVar[EventType] = EventType.GOOD_SOLD


@dataclass(frozen=True, slots=True)
class GoodsShipped(GameEvent):
    player: int
    good: Good
    quantity: int
    ship_id: int | None
    victory_points: int
    event_type: ClassVar[EventType] = EventType.GOODS_SHIPPED


@dataclass(frozen=True, slots=True)
class VictoryPointsEarned(GameEvent):
    player: int
    amount: int
    source: str
    event_type: ClassVar[EventType] = EventType.VICTORY_POINTS_EARNED


@dataclass(frozen=True, slots=True)
class CargoShipCleared(GameEvent):
    ship_id: int
    good: Good
    quantity: int
    event_type: ClassVar[EventType] = EventType.CARGO_SHIP_CLEARED


@dataclass(frozen=True, slots=True)
class GameEndTriggered(GameEvent):
    condition: str
    event_type: ClassVar[EventType] = EventType.GAME_END_TRIGGERED


@dataclass(frozen=True, slots=True)
class GameEnded(GameEvent):
    final_scores: tuple[tuple[int, int], ...]
    ranking: tuple[int, ...]
    ranking_groups: tuple[tuple[int, ...], ...]
    event_type: ClassVar[EventType] = EventType.GAME_ENDED


@dataclass(frozen=True, slots=True)
class ActionPassed(GameEvent):
    decision_kind: DecisionKind
    event_type: ClassVar[EventType] = EventType.ACTION_PASSED


type Event = (
    RoleChosen
    | RoleBonusCollected
    | PlantationTaken
    | BuildingBuilt
    | ColonistsAllocated
    | GoodsProduced
    | GoodSold
    | GoodsShipped
    | VictoryPointsEarned
    | CargoShipCleared
    | GameEndTriggered
    | GameEnded
    | ActionPassed
)


def event_to_dict(event: Event) -> dict[str, Any]:
    """Serialize a structured event without losing its event type."""

    payload = asdict(event)
    payload["event_type"] = event.event_type.value
    return payload
