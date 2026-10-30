"""Mutable state containers for the headless engine.

The model intentionally contains no web or RL concerns. Rule operations are
implemented in engine / rules modules and record their public consequences as
typed events.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Final

from puerto_rico.core.actions import Action
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES, FOUR_PLAYER_SETUP
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import (
    BuildingKind,
    Good,
    Phase,
    PlantationType,
    Role,
)
from puerto_rico.core.errors import ConfigurationError
from puerto_rico.core.events import Event

MAX_ISLAND_SPACES: Final = 12
MAX_CITY_SPACES: Final = 12


@dataclass(frozen=True, slots=True)
class GameConfig:
    """Configuration for a standard game.

    The first implementation deliberately accepts only the standard four
    player Basic Game. Keeping the configuration object explicit leaves a
    stable extension point for future player-count variants.
    """

    player_count: int = FOUR_PLAYER_SETUP.player_count
    player_names: tuple[str, ...] = ("Player 1", "Player 2", "Player 3", "Player 4")
    ruleset_version: str = "basic-4p-v2"
    engine_version: str = "0.1.0"
    action_schema_version: int = 3
    observation_schema_version: int = 2

    def validate(self) -> None:
        """Validate the supported configuration boundary."""

        if self.ruleset_version != "basic-4p-v2":
            raise ConfigurationError("This engine requires basic-4p-v2; use frozen source for v1")
        if self.player_count != FOUR_PLAYER_SETUP.player_count:
            raise ConfigurationError("Only the standard four-player Basic Game is supported")
        if len(self.player_names) != self.player_count:
            raise ConfigurationError("player_names must contain exactly four names")


@dataclass(slots=True)
class IslandTile:
    """A plantation or quarry tile owned by a player."""

    kind: PlantationType
    colonists: int = 0

    @property
    def is_quarry(self) -> bool:
        return self.kind is PlantationType.QUARRY


@dataclass(slots=True)
class BuildingInstance:
    """A physical building tile placed in a player's city."""

    kind: BuildingKind
    colonists: int = 0

    @property
    def city_spaces(self) -> int:
        return BUILDING_CATALOG[self.kind].city_spaces

    @property
    def colonist_slots(self) -> int:
        return BUILDING_CATALOG[self.kind].colonist_slots

    @property
    def occupied(self) -> bool:
        return self.colonists > 0


def _empty_goods() -> dict[Good, int]:
    return {good: 0 for good in Good}


@dataclass(slots=True)
class PlayerState:
    """All state belonging to one player, including secret VP."""

    seat: int
    name: str
    doubloons: int = FOUR_PLAYER_SETUP.initial_money
    secret_vp: int = 0
    vp_chips_acquired: int = 0
    vp_overflow: int = 0
    goods: dict[Good, int] = field(default_factory=_empty_goods)
    plantations: list[IslandTile] = field(default_factory=list)
    quarries: list[IslandTile] = field(default_factory=list)
    buildings: list[BuildingInstance] = field(default_factory=list)
    san_juan_colonists: int = 0
    selected_role: Role | None = None
    used_wharf_this_captain_phase: bool = False

    @property
    def victory_points(self) -> int:
        """Alias used by scoring and view adapters."""

        return self.secret_vp

    @property
    def island_spaces_used(self) -> int:
        return len(self.plantations) + len(self.quarries)

    @property
    def city_spaces_used(self) -> int:
        return sum(building.city_spaces for building in self.buildings)

    @property
    def empty_city_spaces(self) -> int:
        return MAX_CITY_SPACES - self.city_spaces_used

    @property
    def building_kinds(self) -> tuple[BuildingKind, ...]:
        return tuple(building.kind for building in self.buildings)

    @property
    def total_goods(self) -> int:
        return sum(self.goods.values())

    @property
    def total_colonists(self) -> int:
        return (
            self.san_juan_colonists
            + sum(tile.colonists for tile in self.plantations)
            + sum(tile.colonists for tile in self.quarries)
            + sum(building.colonists for building in self.buildings)
        )

    @property
    def empty_building_slots(self) -> int:
        return sum(building.colonist_slots - building.colonists for building in self.buildings)

    @property
    def plantation_types(self) -> tuple[PlantationType, ...]:
        """Convenience view that omits per-tile colonist placement."""

        return tuple(tile.kind for tile in self.plantations)


@dataclass(slots=True)
class CargoShipState:
    """One physical cargo ship."""

    ship_id: int
    capacity: int
    good: Good | None = None
    load: int = 0

    @property
    def remaining_capacity(self) -> int:
        return self.capacity - self.load


@dataclass(slots=True)
class GameState:
    """Complete authoritative state, including fields hidden from players."""

    config: GameConfig
    seed: int
    rng: random.Random = field(repr=False, compare=False)
    players: list[PlayerState]
    role_cards: tuple[Role, ...] = FOUR_PLAYER_ROLES
    available_roles: set[Role] = field(default_factory=lambda: set(FOUR_PLAYER_ROLES))
    role_bonuses: dict[Role, int] = field(
        default_factory=lambda: {role: 0 for role in FOUR_PLAYER_ROLES}
    )
    face_up_plantations: list[PlantationType] = field(default_factory=list)
    plantation_deck: list[PlantationType] = field(default_factory=list)
    plantation_discard: list[PlantationType] = field(default_factory=list)
    quarry_supply: int = FOUR_PLAYER_SETUP.quarry_supply
    colonist_supply: int = FOUR_PLAYER_SETUP.colonist_supply
    colonist_ship: int = FOUR_PLAYER_SETUP.colonist_ship
    vp_supply: int = FOUR_PLAYER_SETUP.vp_supply
    vp_overflow: int = 0
    building_supply: dict[BuildingKind, int] = field(default_factory=dict)
    goods_supply: dict[Good, int] = field(default_factory=dict)
    trading_house: list[Good] = field(default_factory=list)
    cargo_ships: list[CargoShipState] = field(default_factory=list)
    round_index: int = 1
    governor: int = 0
    initial_governor: int = 0
    requested_governor: int | None = None
    role_selection_position: int = 0
    current_role: Role | None = None
    current_actor: int | None = None
    phase: Phase = Phase.SETUP
    selected_roles: list[Role] = field(default_factory=list)
    pending_decision: DecisionRequest | None = None
    phase_context: dict[str, Any] = field(default_factory=dict)
    semantic_actions: list[Action] = field(default_factory=list)
    triggered_end_conditions: set[str] = field(default_factory=set)
    game_over: bool = False
    final_scores: dict[int, int] = field(default_factory=dict)
    ranking: list[int] = field(default_factory=list)
    ranking_groups: list[list[int]] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    event_sequence: int = 0

    @property
    def current_player(self) -> PlayerState | None:
        if self.current_actor is None:
            return None
        return self.players[self.current_actor]

    @property
    def city_spaces_used(self) -> tuple[int, ...]:
        return tuple(player.city_spaces_used for player in self.players)

    @property
    def island_spaces_used(self) -> tuple[int, ...]:
        return tuple(player.island_spaces_used for player in self.players)

    @property
    def total_colonists_in_play(self) -> int:
        return self.colonist_ship + sum(player.total_colonists for player in self.players)

    def validate_basic_invariants(self) -> None:
        """Check the invariants already meaningful in the setup skeleton."""

        self.config.validate()
        if len(self.players) != self.config.player_count:
            raise ConfigurationError("state must contain exactly four players")
        if self.quarry_supply < 0 or self.colonist_supply < 0 or self.vp_supply < 0:
            raise ConfigurationError("public supplies cannot be negative")
        if any(value < 0 for value in self.goods_supply.values()):
            raise ConfigurationError("goods supply cannot be negative")
        if any(player.island_spaces_used > MAX_ISLAND_SPACES for player in self.players):
            raise ConfigurationError("a player cannot occupy more than 12 island spaces")
        if any(player.city_spaces_used > MAX_CITY_SPACES for player in self.players):
            raise ConfigurationError("a player cannot occupy more than 12 city spaces")
        for player in self.players:
            if any(quantity < 0 for quantity in player.goods.values()):
                raise ConfigurationError("player goods cannot be negative")
            if any(building.colonists > building.colonist_slots for building in player.buildings):
                raise ConfigurationError("building colonists cannot exceed building slots")
