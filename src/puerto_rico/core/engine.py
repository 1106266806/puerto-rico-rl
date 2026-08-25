"""Decision-driven headless Puerto Rico Basic Game engine.

The engine owns all rule transitions. Web, bots and RL adapters submit typed
semantic actions and receive structured events; none of those clients mutate
``GameState`` directly.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from puerto_rico.core.actions import (
    Action,
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    SubmitColonistAllocation,
    SubmitStoragePlan,
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.catalog import (
    BUILDING_CATALOG,
    FOUR_PLAYER_ROLES,
    FOUR_PLAYER_SETUP,
    GOODS_CATALOG,
    PLANTATION_COUNTS,
)
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.errors import GameOverError, IllegalActionError
from puerto_rico.core.events import (
    ActionPassed,
    BuildingBuilt,
    CargoShipCleared,
    ColonistsAllocated,
    Event,
    GameEnded,
    GameEndTriggered,
    GoodSold,
    GoodsProduced,
    GoodsShipped,
    PlantationTaken,
    RoleBonusCollected,
    RoleChosen,
    VictoryPointsEarned,
)
from puerto_rico.core.model import (
    MAX_CITY_SPACES,
    MAX_ISLAND_SPACES,
    BuildingInstance,
    CargoShipState,
    GameConfig,
    GameState,
    IslandTile,
    PlayerState,
)
from puerto_rico.core.scoring import final_scores as calculate_final_scores
from puerto_rico.core.scoring import rank_players, ranking_groups


@dataclass(frozen=True, slots=True)
class Transition:
    """Result of one semantic action submission."""

    state: GameState
    actor: int
    action: Action
    events: tuple[Event, ...]
    next_decision: DecisionRequest | None
    terminal: bool
    final_scores: dict[int, int] | None = None


def _new_seed() -> int:
    return random.SystemRandom().randrange(0, 2**63)


def _plantation_deck(
    starting_plantations: tuple[PlantationType, ...], rng: random.Random
) -> list[PlantationType]:
    """Build and shuffle the hidden plantation deck after starting tiles."""

    remaining = dict(PLANTATION_COUNTS)
    for plantation in starting_plantations:
        remaining[plantation] -= 1

    deck: list[PlantationType] = []
    for plantation in (
        PlantationType.COFFEE,
        PlantationType.TOBACCO,
        PlantationType.CORN,
        PlantationType.SUGAR,
        PlantationType.INDIGO,
    ):
        deck.extend([plantation] * remaining[plantation])
    rng.shuffle(deck)
    return deck


def new_game(
    config: GameConfig | None = None,
    seed: int | None = None,
    governor: int | None = None,
) -> GameState:
    """Create a deterministic standard four-player game state."""

    config = config or GameConfig()
    config.validate()
    actual_seed = _new_seed() if seed is None else seed
    rng = random.Random(actual_seed)
    actual_governor = rng.randrange(config.player_count) if governor is None else governor
    if actual_governor not in range(config.player_count):
        raise ValueError("governor must be a seat in the four-player game")

    players = [PlayerState(seat=seat, name=config.player_names[seat]) for seat in range(4)]
    starting = FOUR_PLAYER_SETUP.initial_plantations_by_relative_seat
    for relative_seat, plantation in enumerate(starting):
        absolute_seat = (actual_governor + relative_seat) % config.player_count
        players[absolute_seat].plantations.append(IslandTile(plantation))

    deck = _plantation_deck(starting, rng)
    face_up = [deck.pop() for _ in range(FOUR_PLAYER_SETUP.face_up_plantations)]
    state = GameState(
        config=config,
        seed=actual_seed,
        rng=rng,
        players=players,
        face_up_plantations=face_up,
        plantation_deck=deck,
        quarry_supply=FOUR_PLAYER_SETUP.quarry_supply,
        colonist_supply=FOUR_PLAYER_SETUP.colonist_supply,
        colonist_ship=FOUR_PLAYER_SETUP.colonist_ship,
        vp_supply=FOUR_PLAYER_SETUP.vp_supply,
        building_supply={kind: spec.quantity for kind, spec in BUILDING_CATALOG.items()},
        goods_supply={good: spec.supply for good, spec in GOODS_CATALOG.items()},
        cargo_ships=[
            CargoShipState(ship_id=ship_id, capacity=capacity)
            for ship_id, capacity in enumerate(FOUR_PLAYER_SETUP.cargo_ship_capacities)
        ],
        governor=actual_governor,
        initial_governor=actual_governor,
        requested_governor=governor,
        current_actor=actual_governor,
        phase=Phase.ROLE_SELECTION,
        pending_decision=DecisionRequest(
            actor=actual_governor,
            kind=DecisionKind.CHOOSE_ROLE,
            round_index=1,
            context={"available_roles": FOUR_PLAYER_ROLES},
        ),
    )
    state.validate_basic_invariants()
    return state


def next_decision(state: GameState) -> DecisionRequest | None:
    """Return the current decision request, if the state is non-terminal."""

    return None if state.game_over else state.pending_decision


def _has_occupied(player: PlayerState, kind: BuildingKind) -> bool:
    return any(building.kind is kind and building.occupied for building in player.buildings)


def _role_order(chooser: int, player_count: int = 4) -> list[int]:
    return [(chooser + offset) % player_count for offset in range(player_count)]


def _current_role_context(state: GameState) -> dict[str, Any]:
    return state.phase_context


def _role_phase_order(state: GameState) -> list[int]:
    order = _current_role_context(state).get("order", [])
    return list(order) if isinstance(order, list) else []


def _role_cursor(state: GameState) -> int:
    cursor = _current_role_context(state).get("cursor", 0)
    return int(cursor)


def _emit[EventType: Event](
    state: GameState, event_type: type[EventType], **payload: Any
) -> EventType:
    state.event_sequence += 1
    event = event_type(sequence=state.event_sequence, round_index=state.round_index, **payload)
    state.events.append(event)
    return event


def _emit_pass(state: GameState, actor: int) -> ActionPassed:
    """Record an explicit strategic pass; auto-advance does not emit this."""

    decision = state.pending_decision
    if decision is None:
        raise IllegalActionError("cannot pass without a pending decision")
    return _emit(
        state,
        ActionPassed,
        actor=actor,
        decision_kind=decision.kind,
    )


def _trigger_end_condition(state: GameState, condition: str) -> None:
    if condition in state.triggered_end_conditions:
        return
    state.triggered_end_conditions.add(condition)
    _emit(state, GameEndTriggered, actor=None, condition=condition)


def _draw_plantation(state: GameState) -> PlantationType | None:
    """Draw from the hidden stack, reshuffling discards when required."""

    if not state.plantation_deck and state.plantation_discard:
        state.plantation_deck.extend(state.plantation_discard)
        state.plantation_discard.clear()
        state.rng.shuffle(state.plantation_deck)
    return state.plantation_deck.pop() if state.plantation_deck else None


def _refill_market_slot(state: GameState) -> PlantationType | None:
    return _draw_plantation(state)


def _set_next_decision(
    state: GameState,
    actor: int,
    kind: DecisionKind,
    role: Role | None = None,
    **context: Any,
) -> None:
    state.current_actor = actor
    state.pending_decision = DecisionRequest(
        actor=actor,
        kind=kind,
        round_index=state.round_index,
        role=role,
        context=context,
    )


def _clear_decision(state: GameState) -> None:
    state.current_actor = None
    state.pending_decision = None


def _record_action(state: GameState, action: Action) -> None:
    state.semantic_actions.append(action)


def _available_roles(state: GameState) -> tuple[Role, ...]:
    return tuple(role for role in FOUR_PLAYER_ROLES if role in state.available_roles)


def _allocation_targets(player: PlayerState) -> list[tuple[str, int]]:
    targets: list[tuple[str, int]] = []
    targets.extend((f"plantation:{index}", 1) for index in range(len(player.plantations)))
    targets.extend((f"quarry:{index}", 1) for index in range(len(player.quarries)))
    targets.extend(
        (f"building:{index}", building.colonist_slots)
        for index, building in enumerate(player.buildings)
    )
    # San Juan is not a tile with a finite circle count; it is the overflow
    # area for colonists when every usable circle is occupied.
    targets.append(("san_juan", 10**9))
    return targets


def _default_allocation(player: PlayerState, additional: int) -> tuple[tuple[str, int], ...]:
    """Return a deterministic valid full allocation for UI / smoke callers."""

    total = player.total_colonists + additional
    placements: list[tuple[str, int]] = []
    for target, capacity in _allocation_targets(player):
        if target == "san_juan":
            continue
        amount = min(total, capacity)
        if amount:
            placements.append((target, amount))
            total -= amount
    if total:
        placements.append(("san_juan", total))
    return tuple(placements)


def _compute_mayor_receipts(state: GameState, order: Sequence[int]) -> dict[int, int]:
    """Distribute the Mayor privilege and then the current ship.

    The privilege is a separate colonist taken from the general supply.  It
    must not consume or replace a colonist from the ship; the ship is then
    distributed one colonist at a time, beginning with the Mayor.
    """

    received = {seat: 0 for seat in range(state.config.player_count)}
    if state.colonist_supply:
        state.colonist_supply -= 1
        received[order[0]] += 1
    remaining = state.colonist_ship
    state.colonist_ship = 0
    cursor = 0
    while remaining:
        received[order[cursor % len(order)]] += 1
        cursor += 1
        remaining -= 1
    return received


def _prepare_settler_actor(state: GameState) -> None:
    """Open or automatically skip the current Settler player's choice."""

    order = _role_phase_order(state)
    cursor = _role_cursor(state)
    if cursor >= len(order):
        _finish_role_phase(state)
        return
    actor = order[cursor]
    player = state.players[actor]
    if player.island_spaces_used >= MAX_ISLAND_SPACES:
        _advance_role_actor(state)
        return
    if _has_occupied(player, BuildingKind.HACIENDA) and _draw_available(state):
        _set_next_decision(
            state,
            actor,
            DecisionKind.HACIENDA_OPTION,
            state.current_role,
            island_spaces_remaining=MAX_ISLAND_SPACES - player.island_spaces_used,
        )
        return
    _prepare_settler_choice(state, actor, hacienda_used=False)


def _prepare_settler_choice(state: GameState, actor: int, *, hacienda_used: bool) -> None:
    """Open the normal Settler choice or auto-advance if no tile is available."""

    actions = _settler_actions(state, actor, allow_quarry=not hacienda_used)
    if actions:
        _set_next_decision(
            state,
            actor,
            DecisionKind.CHOOSE_PLANTATION_OR_QUARRY,
            state.current_role,
            hacienda_used=hacienda_used,
        )
    else:
        _advance_role_actor(state)


def _draw_available(state: GameState) -> bool:
    return bool(state.plantation_deck or state.plantation_discard)


def _settler_actions(
    state: GameState, actor: int, *, allow_quarry: bool = True
) -> tuple[Action, ...]:
    player = state.players[actor]
    if player.island_spaces_used >= MAX_ISLAND_SPACES:
        return ()
    actions: list[Action] = [
        ChoosePlantation(plantation=plantation, market_index=index)
        for index, plantation in enumerate(state.face_up_plantations)
    ]
    construction_hut = _has_occupied(player, BuildingKind.CONSTRUCTION_HUT)
    chooser = int(state.phase_context.get("chooser", -1))
    if allow_quarry and state.quarry_supply and (actor == chooser or construction_hut):
        actions.append(ChoosePlantation(take_quarry=True))
    if actions:
        # Settler's tile-taking action is optional.  An empty action list is
        # deliberately reserved for auto-advance when no tile can be taken.
        actions.append(PassOptionalAction())
    return tuple(actions)


def _prepare_mayor_actor(state: GameState) -> None:
    order = _role_phase_order(state)
    cursor = _role_cursor(state)
    if cursor >= len(order):
        _finish_mayor(state)
        return
    actor = order[cursor]
    received = state.phase_context["mayor_received"]
    _set_next_decision(
        state,
        actor,
        DecisionKind.COLONIST_ALLOCATION,
        state.current_role,
        received=int(received[actor]),
        targets=_allocation_targets(state.players[actor]),
    )


def _prepare_builder_actor(state: GameState) -> None:
    order = _role_phase_order(state)
    cursor = _role_cursor(state)
    if cursor >= len(order):
        _finish_role_phase(state)
        return
    actor = order[cursor]
    actions = _builder_actions(state, actor)
    if any(isinstance(action, BuildBuilding) for action in actions):
        _set_next_decision(
            state,
            actor,
            DecisionKind.CHOOSE_BUILDING_OR_PASS,
            state.current_role,
            building_options=tuple(
                action.building.value for action in actions if isinstance(action, BuildBuilding)
            ),
        )
    else:
        _advance_role_actor(state)


def _prepare_university(state: GameState, actor: int) -> None:
    if state.colonist_supply or state.colonist_ship:
        _set_next_decision(
            state,
            actor,
            DecisionKind.UNIVERSITY_OPTION,
            state.current_role,
            building_index=state.phase_context["university_building_index"],
        )
    else:
        _advance_role_actor(state)


def _production_capacity(player: PlayerState, good: Good) -> int:
    return sum(
        building.colonists
        for building in player.buildings
        if building.occupied and BUILDING_CATALOG[building.kind].production_good is good
    )


def _occupied_plantations(player: PlayerState, plantation: PlantationType) -> int:
    return sum(tile.colonists for tile in player.plantations if tile.kind is plantation)


def _produce_player(state: GameState, actor: int) -> dict[Good, int]:
    player = state.players[actor]
    produced: dict[Good, int] = {}
    corn = min(_occupied_plantations(player, PlantationType.CORN), state.goods_supply[Good.CORN])
    if corn:
        produced[Good.CORN] = corn
    plantation_for_good = {
        Good.INDIGO: PlantationType.INDIGO,
        Good.SUGAR: PlantationType.SUGAR,
        Good.TOBACCO: PlantationType.TOBACCO,
        Good.COFFEE: PlantationType.COFFEE,
    }
    for good, plantation in plantation_for_good.items():
        possible = min(
            _occupied_plantations(player, plantation), _production_capacity(player, good)
        )
        quantity = min(possible, state.goods_supply[good])
        if quantity:
            produced[good] = quantity
    for good, quantity in produced.items():
        state.goods_supply[good] -= quantity
        player.goods[good] += quantity
    if produced:
        _emit(
            state,
            GoodsProduced,
            actor=actor,
            player=actor,
            goods=tuple((good, produced[good]) for good in Good if good in produced),
        )
    if _has_occupied(player, BuildingKind.FACTORY):
        factory_bonus = {1: 0, 2: 1, 3: 2, 4: 3, 5: 5}.get(len(produced), 0)
        player.doubloons += factory_bonus
    return produced


def _craftsman_production_options(state: GameState, actor: int) -> tuple[Good, ...]:
    """Return goods this player could actually produce right now."""

    player = state.players[actor]
    options: list[Good] = []
    corn = min(_occupied_plantations(player, PlantationType.CORN), state.goods_supply[Good.CORN])
    if corn:
        options.append(Good.CORN)
    plantation_for_good = {
        Good.INDIGO: PlantationType.INDIGO,
        Good.SUGAR: PlantationType.SUGAR,
        Good.TOBACCO: PlantationType.TOBACCO,
        Good.COFFEE: PlantationType.COFFEE,
    }
    for good, plantation in plantation_for_good.items():
        possible = min(
            _occupied_plantations(player, plantation), _production_capacity(player, good)
        )
        if min(possible, state.goods_supply[good]):
            options.append(good)
    return tuple(options)


def _prepare_craftsman_bonus(state: GameState) -> None:
    """Open the chooser's optional extra-good privilege after production."""

    chooser = int(state.phase_context["chooser"])
    produced = state.phase_context.setdefault("produced", {})
    chooser_goods = produced.get(chooser, {})
    bonus_options = tuple(
        good for good in Good if chooser_goods.get(good, 0) > 0 and state.goods_supply[good] > 0
    )
    if bonus_options:
        _set_next_decision(
            state,
            chooser,
            DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD,
            state.current_role,
            options=bonus_options,
        )
    else:
        _finish_role_phase(state)


def _prepare_craftsman_actor(state: GameState) -> None:
    """Ask each player whether to produce, auto-skipping only impossible turns."""

    order = _role_phase_order(state)
    cursor = _role_cursor(state)
    produced = state.phase_context.setdefault("produced", {})
    if cursor >= len(order):
        _prepare_craftsman_bonus(state)
        return
    actor = order[cursor]
    options = _craftsman_production_options(state, actor)
    if options:
        _set_next_decision(
            state,
            actor,
            DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION,
            state.current_role,
            options=options,
        )
    else:
        produced[actor] = {}
        _advance_craftsman_actor(state)


def _advance_craftsman_actor(state: GameState) -> None:
    state.phase_context["cursor"] = _role_cursor(state) + 1
    _prepare_craftsman_actor(state)


def _prepare_trader_actor(state: GameState) -> None:
    if len(state.trading_house) >= 4:
        _finish_trader(state)
        return
    order = _role_phase_order(state)
    cursor = _role_cursor(state)
    if cursor >= len(order):
        _finish_trader(state)
        return
    actor = order[cursor]
    actions = _trader_actions(state, actor)
    if any(isinstance(action, SellGood) for action in actions):
        _set_next_decision(
            state,
            actor,
            DecisionKind.CHOOSE_GOOD_OR_PASS,
            state.current_role,
            options=tuple(action.good.value for action in actions if isinstance(action, SellGood)),
        )
    else:
        _advance_role_actor(state)


def _physical_ship_options(state: GameState, actor: int) -> tuple[ShipGoods, ...]:
    player = state.players[actor]
    actions: list[ShipGoods] = []
    for good in Good:
        if player.goods[good] <= 0:
            continue
        existing = [ship for ship in state.cargo_ships if ship.good is good]
        if existing:
            ships = [ship for ship in existing if ship.remaining_capacity]
            if not ships:
                continue
        else:
            empty = [ship for ship in state.cargo_ships if ship.good is None and ship.load == 0]
            if not empty:
                continue
            ships = empty
        loadable = [
            (ship, min(player.goods[good], ship.remaining_capacity)) for ship in ships
        ]
        max_load = max(amount for _, amount in loadable)
        ships = [ship for ship, amount in loadable if amount == max_load]
        actions.extend(ShipGoods(good=good, ship_id=ship.ship_id) for ship in ships)
    return tuple(actions)


def _captain_actions(state: GameState, actor: int) -> tuple[Action, ...]:
    player = state.players[actor]
    actions: list[Action] = list(_physical_ship_options(state, actor))
    if _has_occupied(player, BuildingKind.WHARF) and not player.used_wharf_this_captain_phase:
        actions.extend(UseWharf(good) for good in Good if player.goods[good] > 0)
    return tuple(actions)


def _advance_captain(state: GameState, start_actor: int) -> None:
    for offset in range(state.config.player_count):
        actor = (start_actor + offset) % state.config.player_count
        if _captain_actions(state, actor):
            _set_next_decision(state, actor, DecisionKind.CHOOSE_SHIPMENT, state.current_role)
            return
    _finish_captain_loading(state)


def _warehouse_bulk_limit(player: PlayerState) -> int:
    return int(_has_occupied(player, BuildingKind.SMALL_WAREHOUSE)) + 2 * int(
        _has_occupied(player, BuildingKind.LARGE_WAREHOUSE)
    )


def _storage_plan_valid(
    current: Mapping[Good, int], kept: Mapping[Good, int], bulk_limit: int
) -> bool:
    if any(kept.get(good, 0) < 0 or kept.get(good, 0) > current[good] for good in Good):
        return False
    nonzero = [good for good in Good if current[good] > 0]
    for count in range(min(bulk_limit, len(nonzero)) + 1):
        for bulk in combinations(nonzero, count):
            bulk_set = set(bulk)
            if any(kept.get(good, 0) != current[good] for good in bulk_set):
                continue
            if sum(kept.get(good, 0) for good in Good if good not in bulk_set) <= 1:
                return True
    return False


def _storage_candidates(player: PlayerState) -> tuple[SubmitStoragePlan, ...]:
    current = player.goods
    bulk_limit = _warehouse_bulk_limit(player)
    nonzero = [good for good in Good if current[good] > 0]
    plans: set[tuple[tuple[Good, int], ...]] = set()
    for count in range(min(bulk_limit, len(nonzero)) + 1):
        for bulk in combinations(nonzero, count):
            bulk_set = set(bulk)
            base = {good: current[good] if good in bulk_set else 0 for good in Good}
            plans.add(tuple((good, base[good]) for good in Good if base[good]))
            for extra in Good:
                if extra in bulk_set or current[extra] <= 0:
                    continue
                extra_plan = dict(base)
                extra_plan[extra] = 1
                plans.add(tuple((good, extra_plan[good]) for good in Good if extra_plan[good]))
    candidates = [
        SubmitStoragePlan(goods_by_type=plan)
        for plan in sorted(plans, key=lambda item: repr(item))
        if _storage_plan_valid(current, dict(plan), bulk_limit)
    ]
    return tuple(candidates) or (SubmitStoragePlan(goods_by_type=()),)


def _can_keep_all(player: PlayerState) -> bool:
    return _storage_plan_valid(player.goods, player.goods, _warehouse_bulk_limit(player))


def _prepare_storage(state: GameState) -> None:
    order = state.phase_context["storage_order"]
    cursor = int(state.phase_context["storage_cursor"])
    while cursor < len(order) and _can_keep_all(state.players[order[cursor]]):
        cursor += 1
        state.phase_context["storage_cursor"] = cursor
    if cursor >= len(order):
        _clear_full_ships(state)
        _finish_role_phase(state)
        return
    actor = order[cursor]
    _set_next_decision(
        state,
        actor,
        DecisionKind.STORAGE_PLAN,
        state.current_role,
        goods={good.value: state.players[actor].goods[good] for good in Good},
        bulk_limit=_warehouse_bulk_limit(state.players[actor]),
    )


def _clear_full_ships(state: GameState) -> None:
    for ship in state.cargo_ships:
        if ship.good is None or ship.load < ship.capacity:
            continue
        good = ship.good
        quantity = ship.load
        state.goods_supply[good] += quantity
        _emit(
            state,
            CargoShipCleared,
            actor=None,
            ship_id=ship.ship_id,
            good=good,
            quantity=quantity,
        )
        ship.good = None
        ship.load = 0


def _finish_captain_loading(state: GameState) -> None:
    order = _role_phase_order(state)
    state.phase_context["storage_order"] = order
    state.phase_context["storage_cursor"] = 0
    _prepare_storage(state)


def _finish_mayor(state: GameState) -> None:
    empty_slots = sum(player.empty_building_slots for player in state.players)
    required = max(state.config.player_count, empty_slots)
    if state.colonist_supply < required:
        state.colonist_ship = state.colonist_supply
        state.colonist_supply = 0
        _trigger_end_condition(state, "colonist_ship_refill_shortage")
    else:
        state.colonist_supply -= required
        state.colonist_ship = required
    _finish_role_phase(state)


def _finish_trader(state: GameState) -> None:
    if len(state.trading_house) == 4:
        for good in state.trading_house:
            state.goods_supply[good] += 1
        state.trading_house.clear()
    _finish_role_phase(state)


def _finish_settler_market(state: GameState) -> None:
    """Discard the remaining face-up plantations and refill the market.

    Refill uses the same draw helper as normal market replacement, so a
    depleted draw pile reshuffles the discard stack before drawing again.
    """

    state.plantation_discard.extend(state.face_up_plantations)
    state.face_up_plantations.clear()
    target_size = state.config.player_count + 1
    while len(state.face_up_plantations) < target_size:
        plantation = _refill_market_slot(state)
        if plantation is None:
            break
        state.face_up_plantations.append(plantation)


def _finish_role_phase(state: GameState) -> None:
    """Return to role selection or end the game after the fourth role."""

    if state.current_role is Role.SETTLER:
        _finish_settler_market(state)
    state.current_role = None
    state.phase_context = {}
    if len(state.selected_roles) < state.config.player_count:
        state.phase = Phase.ROLE_SELECTION
        state.role_selection_position = len(state.selected_roles)
        actor = (state.governor + state.role_selection_position) % state.config.player_count
        _set_next_decision(
            state,
            actor,
            DecisionKind.CHOOSE_ROLE,
            available_roles=_available_roles(state),
        )
        return

    for role in state.available_roles:
        state.role_bonuses[role] += 1
    state.available_roles = set(state.role_cards)
    state.selected_roles.clear()
    state.role_selection_position = 0
    for player in state.players:
        player.selected_role = None
        player.used_wharf_this_captain_phase = False
    if state.triggered_end_conditions:
        _end_game(state)
        return
    state.governor = (state.governor + 1) % state.config.player_count
    state.round_index += 1
    state.phase = Phase.ROLE_SELECTION
    _set_next_decision(
        state,
        state.governor,
        DecisionKind.CHOOSE_ROLE,
        context={"available_roles": _available_roles(state)},
    )


def _end_game(state: GameState) -> None:
    if state.game_over:
        return
    final_scores = calculate_final_scores(state.players)
    state.final_scores = final_scores
    state.ranking = rank_players(state.players, final_scores)
    state.ranking_groups = ranking_groups(state.players, final_scores)
    state.game_over = True
    state.phase = Phase.GAME_END
    _clear_decision(state)
    _emit(
        state,
        GameEnded,
        actor=None,
        final_scores=tuple(sorted(final_scores.items())),
        ranking=tuple(state.ranking),
        ranking_groups=tuple(tuple(group) for group in state.ranking_groups),
    )


def _award_vp(state: GameState, actor: int, amount: int, source: str) -> None:
    if amount <= 0:
        return
    state.players[actor].secret_vp += amount
    state.players[actor].vp_chips_acquired += amount
    overflow = max(0, amount - state.vp_supply)
    state.vp_overflow += overflow
    state.players[actor].vp_overflow += overflow
    state.vp_supply = max(0, state.vp_supply - amount)
    _emit(state, VictoryPointsEarned, actor=actor, player=actor, amount=amount, source=source)
    if state.vp_supply == 0:
        _trigger_end_condition(state, "vp_supply_exhausted")


def _quarry_discount(state: GameState, actor: int, building: BuildingKind) -> int:
    spec = BUILDING_CATALOG[building]
    occupied_quarries = sum(tile.colonists > 0 for tile in state.players[actor].quarries)
    return min(spec.quarry_discount_limit, occupied_quarries)


def building_cost(state: GameState, actor: int, building: BuildingKind) -> int:
    """Return the current Builder price after privilege and quarry discounts."""

    spec = BUILDING_CATALOG[building]
    builder_privilege = int(state.phase_context.get("chooser") == actor)
    return max(0, spec.cost - _quarry_discount(state, actor, building) - builder_privilege)


def _builder_actions(state: GameState, actor: int) -> tuple[Action, ...]:
    player = state.players[actor]
    actions: list[Action] = [PassOptionalAction()]
    for kind, spec in BUILDING_CATALOG.items():
        if state.building_supply.get(kind, 0) <= 0:
            continue
        if kind in player.building_kinds:
            continue
        if spec.city_spaces > player.empty_city_spaces:
            continue
        if building_cost(state, actor, kind) > player.doubloons:
            continue
        actions.append(BuildBuilding(kind))
    return tuple(actions)


def _trader_actions(state: GameState, actor: int) -> tuple[Action, ...]:
    player = state.players[actor]
    actions: list[Action] = []
    office = _has_occupied(player, BuildingKind.OFFICE)
    for good in Good:
        if player.goods[good] and (good not in state.trading_house or office):
            actions.append(SellGood(good))
    actions.append(PassOptionalAction())
    return tuple(actions)


def _choose_role(state: GameState, action: ChooseRole) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_ROLE:
        raise IllegalActionError("a role can only be chosen during role selection")
    if action.role not in state.available_roles:
        raise IllegalActionError(f"role {action.role.value} is not available")
    actor = decision.actor
    bonus = state.role_bonuses[action.role]
    state.role_bonuses[action.role] = 0
    state.available_roles.remove(action.role)
    state.selected_roles.append(action.role)
    state.current_role = action.role
    state.players[actor].selected_role = action.role
    state.players[actor].doubloons += bonus
    emitted: list[Event] = [
        _emit(
            state,
            RoleChosen,
            actor=actor,
            role=action.role,
            bonus_collected=bonus,
        )
    ]
    if bonus:
        emitted.append(
            _emit(
                state,
                RoleBonusCollected,
                actor=actor,
                role=action.role,
                amount=bonus,
            )
        )
    if action.role is Role.PROSPECTOR:
        state.players[actor].doubloons += 1
        _finish_role_phase(state)
    else:
        _start_role_phase(state, action.role, actor)
    return emitted


def _start_role_phase(state: GameState, role: Role, chooser: int) -> None:
    state.phase = Phase(role.value)
    state.phase_context = {
        "role": role.value,
        "chooser": chooser,
        "order": _role_order(chooser, state.config.player_count),
        "cursor": 0,
    }
    if role is Role.SETTLER:
        _prepare_settler_actor(state)
    elif role is Role.MAYOR:
        order = _role_phase_order(state)
        state.phase_context["mayor_received"] = _compute_mayor_receipts(state, order)
        _prepare_mayor_actor(state)
    elif role is Role.BUILDER:
        _prepare_builder_actor(state)
    elif role is Role.CRAFTSMAN:
        state.phase_context["produced"] = {}
        _prepare_craftsman_actor(state)
    elif role is Role.TRADER:
        _prepare_trader_actor(state)
    elif role is Role.CAPTAIN:
        for player in state.players:
            player.used_wharf_this_captain_phase = False
        state.phase_context["captain_privilege_used"] = False
        _advance_captain(state, chooser)


def _advance_role_actor(state: GameState) -> None:
    state.phase_context["cursor"] = _role_cursor(state) + 1
    role = state.current_role
    if role is None:
        _finish_role_phase(state)
        return
    if role is Role.SETTLER:
        _prepare_settler_actor(state)
    elif role is Role.MAYOR:
        _prepare_mayor_actor(state)
    elif role is Role.BUILDER:
        _prepare_builder_actor(state)
    elif role is Role.CRAFTSMAN:
        _prepare_craftsman_actor(state)
    elif role is Role.TRADER:
        _prepare_trader_actor(state)
    else:
        _finish_role_phase(state)


def _apply_settler(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
        raise IllegalActionError("plantation choice is not currently requested")
    actor = decision.actor
    emitted: list[Event]
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _advance_role_actor(state)
        return emitted
    if not isinstance(action, ChoosePlantation):
        raise IllegalActionError("expected ChoosePlantation or PassOptionalAction")
    player = state.players[actor]
    if player.island_spaces_used >= MAX_ISLAND_SPACES:
        raise IllegalActionError("player island is full")
    hacienda_used = bool(decision.context.get("hacienda_used", False))
    if action.take_quarry:
        if hacienda_used:
            raise IllegalActionError("a Hacienda tile cannot be replaced by a quarry")
        chooser = int(state.phase_context["chooser"])
        if not (actor == chooser or _has_occupied(player, BuildingKind.CONSTRUCTION_HUT)):
            raise IllegalActionError("quarry is not legal for this settler")
        if state.quarry_supply <= 0:
            raise IllegalActionError("quarry supply is empty")
        state.quarry_supply -= 1
        tile = IslandTile(PlantationType.QUARRY)
        player.quarries.append(tile)
        from_market = False
        plantation = PlantationType.QUARRY
    else:
        index = action.market_index
        if index is None or index not in range(len(state.face_up_plantations)):
            raise IllegalActionError("choose a plantation from the visible market")
        expected = state.face_up_plantations[index]
        if action.plantation is not None and action.plantation is not expected:
            raise IllegalActionError("plantation action does not match market slot")
        plantation = expected
        state.face_up_plantations.pop(index)
        player.plantations.append(IslandTile(plantation))
        from_market = True
    emitted = [
        _emit(
            state,
            PlantationTaken,
            actor=actor,
            player=actor,
            plantation=plantation,
            from_market=from_market,
        )
    ]
    if _has_occupied(player, BuildingKind.HOSPICE) and (
        state.colonist_supply or state.colonist_ship
    ):
        tile_group = "quarry" if plantation is PlantationType.QUARRY else "plantation"
        tile_index = (
            len(player.quarries) - 1
            if tile_group == "quarry"
            else len(player.plantations) - 1
        )
        state.phase_context["hospice_target"] = f"{tile_group}:{tile_index}"
        _set_next_decision(
            state,
            actor,
            DecisionKind.HOSPICE_OPTION,
            state.current_role,
            target=state.phase_context["hospice_target"],
        )
    else:
        _advance_role_actor(state)
    return emitted


def _apply_hacienda(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.HACIENDA_OPTION:
        raise IllegalActionError("Hacienda is not currently optional")
    actor = decision.actor
    emitted: list[Event]
    if isinstance(action, UseHacienda):
        tile = _draw_plantation(state)
        if tile is None:
            raise IllegalActionError("there is no hidden plantation to draw")
        state.players[actor].plantations.append(IslandTile(tile))
        emitted = [
            _emit(
                state,
                PlantationTaken,
                actor=actor,
                player=actor,
                plantation=tile,
                from_market=False,
            )
        ]
        if state.players[actor].island_spaces_used >= MAX_ISLAND_SPACES:
            _advance_role_actor(state)
        else:
            _prepare_settler_choice(state, actor, hacienda_used=True)
        return emitted
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _prepare_settler_choice(state, actor, hacienda_used=False)
        return emitted
    raise IllegalActionError("expected UseHacienda or PassOptionalAction")


def _apply_hospice(state: GameState, action: Action) -> Sequence[Event]:
    """Resolve the Hospice owner's optional colonist placement."""

    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.HOSPICE_OPTION:
        raise IllegalActionError("Hospice is not currently optional")
    actor = decision.actor
    if isinstance(action, PassOptionalAction):
        emitted: list[Event] = [_emit_pass(state, actor)]
        _advance_role_actor(state)
        return emitted
    if not isinstance(action, UseHospice):
        raise IllegalActionError("expected UseHospice or PassOptionalAction")
    target = str(state.phase_context.pop("hospice_target", ""))
    group, separator, raw_index = target.partition(":")
    if not separator or group not in {"plantation", "quarry"}:
        raise IllegalActionError("Hospice target is missing")
    try:
        index = int(raw_index)
    except ValueError as exc:
        raise IllegalActionError("Hospice target is invalid") from exc
    player = state.players[actor]
    tiles = player.quarries if group == "quarry" else player.plantations
    if index not in range(len(tiles)) or tiles[index].colonists:
        raise IllegalActionError("Hospice target is unavailable")
    if state.colonist_supply:
        state.colonist_supply -= 1
    elif state.colonist_ship:
        state.colonist_ship -= 1
    else:
        raise IllegalActionError("there is no colonist available for Hospice")
    tiles[index].colonists = 1
    _advance_role_actor(state)
    return []


def _apply_mayor(state: GameState, action: SubmitColonistAllocation) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.COLONIST_ALLOCATION:
        raise IllegalActionError("colonist allocation is not currently requested")
    actor = decision.actor
    player = state.players[actor]
    received = int(state.phase_context["mayor_received"][actor])
    expected_total = player.total_colonists + received
    counts: dict[str, int] = {}
    for target, amount in action.placements:
        if target in counts:
            raise IllegalActionError(f"duplicate allocation target {target}")
        if not isinstance(amount, int) or amount < 0:
            raise IllegalActionError("colonist allocation amounts must be non-negative integers")
        counts[target] = amount
    valid_targets = dict(_allocation_targets(player))
    if any(target not in valid_targets for target in counts):
        raise IllegalActionError("allocation contains an unknown target")
    if any(counts.get(target, 0) > capacity for target, capacity in valid_targets.items()):
        raise IllegalActionError("allocation exceeds a tile or building capacity")
    if sum(counts.values()) != expected_total:
        raise IllegalActionError("allocation must place every colonist owned by the player")

    for index, tile in enumerate(player.plantations):
        tile.colonists = counts.get(f"plantation:{index}", 0)
    for index, tile in enumerate(player.quarries):
        tile.colonists = counts.get(f"quarry:{index}", 0)
    for index, building in enumerate(player.buildings):
        building.colonists = counts.get(f"building:{index}", 0)
    player.san_juan_colonists = counts.get("san_juan", 0)
    if player.san_juan_colonists and player.empty_building_slots + sum(
        capacity - counts.get(target, 0)
        for target, capacity in valid_targets.items()
        if target.startswith(("plantation:", "quarry:"))
    ):
        # Every non-San-Juan circle must be filled before a worker may remain
        # in San Juan. The building portion is already included above.
        raise IllegalActionError("colonists cannot remain in San Juan while an empty circle exists")
    emitted = [
        _emit(
            state,
            ColonistsAllocated,
            actor=actor,
            player=actor,
            placements=tuple(action.placements),
        )
    ]
    _advance_role_actor(state)
    return emitted


def _apply_builder(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_BUILDING_OR_PASS:
        raise IllegalActionError("builder action is not currently requested")
    actor = decision.actor
    emitted: list[Event]
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _advance_role_actor(state)
        return emitted
    if not isinstance(action, BuildBuilding):
        raise IllegalActionError("expected BuildBuilding or PassOptionalAction")
    options = _builder_actions(state, actor)
    if action not in options:
        raise IllegalActionError("building is not legal for this player")
    player = state.players[actor]
    cost = building_cost(state, actor, action.building)
    player.doubloons -= cost
    state.building_supply[action.building] -= 1
    player.buildings.append(BuildingInstance(action.building))
    emitted = [
        _emit(
            state,
            BuildingBuilt,
            actor=actor,
            player=actor,
            building=action.building,
            cost_paid=cost,
        )
    ]
    if player.city_spaces_used == MAX_CITY_SPACES:
        _trigger_end_condition(state, "twelfth_city_space")
    if _has_occupied(player, BuildingKind.UNIVERSITY):
        state.phase_context["university_building_index"] = len(player.buildings) - 1
        _prepare_university(state, actor)
    else:
        _advance_role_actor(state)
    return emitted


def _apply_university(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.UNIVERSITY_OPTION:
        raise IllegalActionError("University option is not currently requested")
    actor = decision.actor
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _advance_role_actor(state)
        return emitted
    if not isinstance(action, UseUniversity):
        raise IllegalActionError("expected UseUniversity or PassOptionalAction")
    index = int(state.phase_context["university_building_index"])
    player = state.players[actor]
    if state.colonist_supply:
        state.colonist_supply -= 1
    elif state.colonist_ship:
        state.colonist_ship -= 1
    else:
        raise IllegalActionError("there is no colonist available for University")
    player.buildings[index].colonists += 1
    _advance_role_actor(state)
    return []


def _apply_craftsman_production(state: GameState, action: Action) -> Sequence[Event]:
    """Resolve one player's optional Craftsman production choice."""

    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
        raise IllegalActionError("Craftsman production is not currently requested")
    actor = decision.actor
    if isinstance(action, PassOptionalAction):
        state.phase_context.setdefault("produced", {})[actor] = {}
        emitted = [_emit_pass(state, actor)]
        _advance_craftsman_actor(state)
        return emitted
    if not isinstance(action, ProduceGoods):
        raise IllegalActionError("expected ProduceGoods or PassOptionalAction")
    if not _craftsman_production_options(state, actor):
        raise IllegalActionError("this player cannot produce a good")
    event_start = len(state.events)
    produced = _produce_player(state, actor)
    state.phase_context.setdefault("produced", {})[actor] = produced
    _advance_craftsman_actor(state)
    return list(state.events[event_start:])


def _apply_craftsman(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        raise IllegalActionError("craftsman bonus is not currently requested")
    actor = decision.actor
    options = _run_legal_actions(state, actor)
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _finish_role_phase(state)
        return emitted
    if not isinstance(action, ChooseCraftsmanBonusGood) or action not in options:
        raise IllegalActionError("choose a produced good for the Craftsman bonus")
    if state.goods_supply[action.good] <= 0:
        raise IllegalActionError("that good is exhausted")
    state.goods_supply[action.good] -= 1
    state.players[actor].goods[action.good] += 1
    _emit(
        state,
        GoodsProduced,
        actor=actor,
        player=actor,
        goods=((action.good, 1),),
    )
    _finish_role_phase(state)
    return []


def _apply_trader(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_GOOD_OR_PASS:
        raise IllegalActionError("trader action is not currently requested")
    actor = decision.actor
    emitted: list[Event]
    if isinstance(action, PassOptionalAction):
        emitted = [_emit_pass(state, actor)]
        _advance_role_actor(state)
        return emitted
    if not isinstance(action, SellGood) or action not in _trader_actions(state, actor):
        raise IllegalActionError("good cannot be sold to the trading house")
    player = state.players[actor]
    player.goods[action.good] -= 1
    state.trading_house.append(action.good)
    amount = GOODS_CATALOG[action.good].trading_price
    if _has_occupied(player, BuildingKind.SMALL_MARKET):
        amount += 1
    if _has_occupied(player, BuildingKind.LARGE_MARKET):
        amount += 2
    if actor == int(state.phase_context["chooser"]):
        amount += 1
    player.doubloons += amount
    emitted = [
        _emit(
            state,
            GoodSold,
            actor=actor,
            player=actor,
            good=action.good,
            doubloons=amount,
        )
    ]
    _advance_role_actor(state)
    return emitted


def _apply_ship(state: GameState, action: Action) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_SHIPMENT:
        raise IllegalActionError("shipment is not currently requested")
    actor = decision.actor
    if isinstance(action, UseWharf):
        return _apply_wharf(state, action)
    if not isinstance(action, ShipGoods) or action not in _physical_ship_options(state, actor):
        raise IllegalActionError("shipment must use the legal cargo ship for that good")
    player = state.players[actor]
    ship = state.cargo_ships[action.ship_id]
    quantity = min(player.goods[action.good], ship.remaining_capacity)
    if quantity <= 0:
        raise IllegalActionError("there is no loadable quantity")
    if ship.good is None:
        ship.good = action.good
    ship.load += quantity
    player.goods[action.good] -= quantity
    points = quantity
    if (
        actor == int(state.phase_context["chooser"])
        and not state.phase_context["captain_privilege_used"]
    ):
        points += 1
        state.phase_context["captain_privilege_used"] = True
    if _has_occupied(player, BuildingKind.HARBOR):
        points += 1
    emitted = [
        _emit(
            state,
            GoodsShipped,
            actor=actor,
            player=actor,
            good=action.good,
            quantity=quantity,
            ship_id=action.ship_id,
            victory_points=points,
        )
    ]
    _award_vp(state, actor, points, "captain")
    _advance_captain(state, (actor + 1) % state.config.player_count)
    return emitted


def _apply_wharf(state: GameState, action: UseWharf) -> Sequence[Event]:
    actor = state.pending_decision.actor if state.pending_decision else -1
    player = state.players[actor]
    if not _has_occupied(player, BuildingKind.WHARF) or player.used_wharf_this_captain_phase:
        raise IllegalActionError("Wharf is unavailable")
    quantity = player.goods[action.good]
    if quantity <= 0:
        raise IllegalActionError("Wharf good is not available")
    player.goods[action.good] = 0
    state.goods_supply[action.good] += quantity
    player.used_wharf_this_captain_phase = True
    points = quantity
    if (
        actor == int(state.phase_context["chooser"])
        and not state.phase_context["captain_privilege_used"]
    ):
        points += 1
        state.phase_context["captain_privilege_used"] = True
    if _has_occupied(player, BuildingKind.HARBOR):
        points += 1
    emitted = [
        _emit(
            state,
            GoodsShipped,
            actor=actor,
            player=actor,
            good=action.good,
            quantity=quantity,
            ship_id=None,
            victory_points=points,
        )
    ]
    _award_vp(state, actor, points, "wharf")
    _advance_captain(state, (actor + 1) % state.config.player_count)
    return emitted


def _apply_storage(state: GameState, action: SubmitStoragePlan) -> Sequence[Event]:
    decision = state.pending_decision
    if decision is None or decision.kind is not DecisionKind.STORAGE_PLAN:
        raise IllegalActionError("storage plan is not currently requested")
    actor = decision.actor
    player = state.players[actor]
    kept = {good: 0 for good in Good}
    seen: set[Good] = set()
    for good, amount in action.goods_by_type:
        if good in seen:
            raise IllegalActionError("duplicate good in storage plan")
        seen.add(good)
        kept[good] = amount
    if not _storage_plan_valid(player.goods, kept, _warehouse_bulk_limit(player)):
        raise IllegalActionError("storage plan exceeds the player's warehouse rules")
    for good in Good:
        discarded = player.goods[good] - kept[good]
        state.goods_supply[good] += discarded
        player.goods[good] = kept[good]
    state.phase_context["storage_cursor"] = int(state.phase_context["storage_cursor"]) + 1
    _prepare_storage(state)
    return []


def _run_legal_actions(state: GameState, player_id: int) -> tuple[Action, ...]:
    """Internal helper used by composite decisions."""

    decision = state.pending_decision
    if decision is None or decision.actor != player_id:
        return ()
    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        chooser_goods = state.phase_context.get("produced", {}).get(player_id, {})
        return tuple(
            ChooseCraftsmanBonusGood(good)
            for good in Good
            if chooser_goods.get(good, 0) > 0 and state.goods_supply[good] > 0
        ) + (PassOptionalAction(),)
    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
        return (ProduceGoods(), PassOptionalAction())
    if decision.kind is DecisionKind.STORAGE_PLAN:
        return _storage_candidates(state.players[player_id])
    return ()


def legal_actions(state: GameState, player_id: int) -> tuple[Action, ...]:
    """Return engine-generated semantic actions for the current actor."""

    decision = next_decision(state)
    if decision is None or decision.actor != player_id:
        return ()
    if decision.kind is DecisionKind.CHOOSE_ROLE:
        return tuple(ChooseRole(role) for role in _available_roles(state))
    if decision.kind is DecisionKind.HACIENDA_OPTION:
        return (UseHacienda(), PassOptionalAction())
    if decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
        return _settler_actions(
            state,
            player_id,
            allow_quarry=not bool(decision.context.get("hacienda_used", False)),
        )
    if decision.kind is DecisionKind.COLONIST_ALLOCATION:
        received = int(state.phase_context["mayor_received"][player_id])
        return (SubmitColonistAllocation(_default_allocation(state.players[player_id], received)),)
    if decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS:
        return _builder_actions(state, player_id)
    if decision.kind is DecisionKind.UNIVERSITY_OPTION:
        return (UseUniversity(), PassOptionalAction())
    if decision.kind is DecisionKind.HOSPICE_OPTION:
        return (UseHospice(), PassOptionalAction())
    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
        return _run_legal_actions(state, player_id)
    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        return _run_legal_actions(state, player_id)
    if decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS:
        return _trader_actions(state, player_id)
    if decision.kind is DecisionKind.CHOOSE_SHIPMENT:
        return _captain_actions(state, player_id)
    if decision.kind is DecisionKind.STORAGE_PLAN:
        return _storage_candidates(state.players[player_id])
    return ()


def apply_action(state: GameState, action: Action) -> Transition:
    """Validate and apply one semantic action."""

    if state.game_over:
        raise GameOverError("terminal state rejects normal actions")
    decision = next_decision(state)
    if decision is None:
        raise IllegalActionError("state has no actionable decision")
    if decision.actor not in range(len(state.players)):
        raise IllegalActionError("decision actor is invalid")
    actor = decision.actor
    event_start = len(state.events)
    if isinstance(action, ChooseRole):
        emitted = _choose_role(state, action)
    elif decision.kind is DecisionKind.HACIENDA_OPTION and isinstance(
        action, (UseHacienda, PassOptionalAction)
    ):
        emitted = _apply_hacienda(state, action)
    elif decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY and isinstance(
        action, (ChoosePlantation, PassOptionalAction)
    ):
        emitted = _apply_settler(state, action)
    elif decision.kind is DecisionKind.COLONIST_ALLOCATION and isinstance(
        action, SubmitColonistAllocation
    ):
        emitted = _apply_mayor(state, action)
    elif decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS and isinstance(
        action, (BuildBuilding, PassOptionalAction)
    ):
        emitted = _apply_builder(state, action)
    elif decision.kind is DecisionKind.UNIVERSITY_OPTION and isinstance(
        action, (UseUniversity, PassOptionalAction)
    ):
        emitted = _apply_university(state, action)
    elif decision.kind is DecisionKind.HOSPICE_OPTION and isinstance(
        action, (UseHospice, PassOptionalAction)
    ):
        emitted = _apply_hospice(state, action)
    elif decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION and isinstance(
        action, (ProduceGoods, PassOptionalAction)
    ):
        emitted = _apply_craftsman_production(state, action)
    elif decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD and isinstance(
        action, (ChooseCraftsmanBonusGood, PassOptionalAction)
    ):
        emitted = _apply_craftsman(state, action)
    elif decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS and isinstance(
        action, (SellGood, PassOptionalAction)
    ):
        emitted = _apply_trader(state, action)
    elif decision.kind is DecisionKind.CHOOSE_SHIPMENT and isinstance(
        action, (ShipGoods, UseWharf)
    ):
        emitted = _apply_ship(state, action)
    elif decision.kind is DecisionKind.STORAGE_PLAN and isinstance(action, SubmitStoragePlan):
        emitted = _apply_storage(state, action)
    else:
        raise IllegalActionError(
            f"action {type(action).__name__} is not legal for decision {decision.kind.value}"
        )
    _record_action(state, action)
    emitted = list(state.events[event_start:])
    state.validate_basic_invariants()
    return Transition(
        state=state,
        actor=actor,
        action=action,
        events=tuple(emitted),
        next_decision=next_decision(state),
        terminal=state.game_over,
        final_scores=dict(state.final_scores) if state.game_over else None,
    )
