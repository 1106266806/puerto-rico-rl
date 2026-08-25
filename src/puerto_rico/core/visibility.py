"""Information-boundary serializers for players, RL and debug spectators."""

from typing import Any

from puerto_rico.core.enums import InformationMode
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.model import GameState, PlayerState


def _player_view(player: PlayerState, viewer_id: int, mode: InformationMode) -> dict[str, Any]:
    is_debug = mode is InformationMode.OMNISCIENT_DEBUG
    owns_player = player.seat == viewer_id
    return {
        "seat": player.seat,
        "name": player.name,
        "doubloons": player.doubloons,
        "secret_vp": player.secret_vp if owns_player or is_debug else None,
        "secret_vp_hidden": not (owns_player or is_debug),
        "goods": {good.value: amount for good, amount in player.goods.items()},
        "plantations": [
            {"kind": tile.kind.value, "colonists": tile.colonists} for tile in player.plantations
        ],
        "quarries": [{"colonists": tile.colonists} for tile in player.quarries],
        "buildings": [
            {"kind": building.kind.value, "colonists": building.colonists}
            for building in player.buildings
        ],
        "san_juan_colonists": player.san_juan_colonists,
        "selected_role": player.selected_role.value if player.selected_role else None,
    }


def serialize_view(
    state: GameState,
    viewer_id: int,
    mode: InformationMode = InformationMode.RULES_VISIBLE,
) -> dict[str, Any]:
    """Return a JSON-safe view with secret fields filtered by default."""

    if viewer_id not in range(len(state.players)):
        raise ValueError("viewer_id must identify one of the four players")

    view: dict[str, Any] = {
        "observation_schema_version": state.config.observation_schema_version,
        "information_mode": mode.value,
        "round": state.round_index,
        "governor": state.governor,
        "phase": state.phase.value,
        "current_role": state.current_role.value if state.current_role else None,
        "current_actor": state.current_actor,
        "role_availability": {
            role.value: role in state.available_roles for role in state.role_cards
        },
        "role_doubloon_bonuses": {
            role.value: state.role_bonuses[role] for role in state.role_cards
        },
        "visible_plantations": [plantation.value for plantation in state.face_up_plantations],
        "quarry_supply": state.quarry_supply,
        "colonist_supply": state.colonist_supply,
        "colonist_ship": state.colonist_ship,
        "vp_supply": state.vp_supply,
        "goods_supply": {good.value: amount for good, amount in state.goods_supply.items()},
        "trading_house": [good.value for good in state.trading_house],
        "cargo_ships": [
            {
                "ship_id": ship.ship_id,
                "capacity": ship.capacity,
                "good": ship.good.value if ship.good else None,
                "load": ship.load,
            }
            for ship in state.cargo_ships
        ],
        "players": [_player_view(player, viewer_id, mode) for player in state.players],
        "events": [event_to_dict(event) for event in state.events],
        "game_over": state.game_over,
        "debug": mode is InformationMode.OMNISCIENT_DEBUG,
    }

    if state.game_over:
        view["final_scores"] = dict(state.final_scores)
        view["ranking"] = list(state.ranking)
        view["ranking_groups"] = [list(group) for group in state.ranking_groups]

    if mode is InformationMode.OMNISCIENT_DEBUG:
        view["debug_label"] = "DEBUG / OMNISCIENT"
        view["plantation_deck"] = [plantation.value for plantation in state.plantation_deck]
        view["plantation_discard"] = [plantation.value for plantation in state.plantation_discard]
    return view


def rules_visible_observation(state: GameState, player_id: int) -> dict[str, Any]:
    """Convenience wrapper for the default non-cheating observation."""

    return serialize_view(state, player_id, InformationMode.RULES_VISIBLE)


def omniscient_debug_state(state: GameState, viewer_id: int = 0) -> dict[str, Any]:
    """Explicitly request the test / spectator-only full state."""

    return serialize_view(state, viewer_id, InformationMode.OMNISCIENT_DEBUG)
