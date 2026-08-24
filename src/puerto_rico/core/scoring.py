"""Pure end-of-game scoring functions."""

from collections.abc import Iterable

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import BuildingKind
from puerto_rico.core.model import PlayerState


def large_building_bonus(player: PlayerState) -> int:
    """Calculate extra points from occupied large violet buildings."""

    occupied_large = {building.kind for building in player.buildings if building.occupied}
    bonus = 0
    if BuildingKind.GUILD_HALL in occupied_large:
        small_production = {
            BuildingKind.SMALL_INDIGO_PLANT,
            BuildingKind.SMALL_SUGAR_MILL,
        }
        large_production = {
            BuildingKind.LARGE_INDIGO_PLANT,
            BuildingKind.LARGE_SUGAR_MILL,
            BuildingKind.TOBACCO_STORAGE,
            BuildingKind.COFFEE_ROASTER,
        }
        bonus += sum(
            1 if building.kind in small_production else 2
            for building in player.buildings
            if building.kind in small_production or building.kind in large_production
        )
    if BuildingKind.RESIDENCE in occupied_large:
        filled = player.island_spaces_used
        bonus += 4 if filled <= 9 else 5 if filled == 10 else 6 if filled == 11 else 7
    if BuildingKind.FORTRESS in occupied_large:
        bonus += player.total_colonists // 3
    if BuildingKind.CUSTOMS_HOUSE in occupied_large:
        bonus += player.vp_chips_acquired // 4
    if BuildingKind.CITY_HALL in occupied_large:
        bonus += sum(
            1
            for building in player.buildings
            if BUILDING_CATALOG[building.kind].category.value.endswith("violet")
        )
    return bonus


def score_player(player: PlayerState) -> int:
    """Return chips / overflow already earned plus building points."""

    building_points = sum(BUILDING_CATALOG[building.kind].vp for building in player.buildings)
    return player.secret_vp + building_points + large_building_bonus(player)


def final_scores(players: Iterable[PlayerState]) -> dict[int, int]:
    """Score all players by absolute seat id."""

    return {player.seat: score_player(player) for player in players}


def rank_players(players: Iterable[PlayerState], scores: dict[int, int]) -> list[int]:
    """Rank by score, then doubloons plus goods, preserving seat order for ties."""

    players_by_seat = {player.seat: player for player in players}
    return sorted(
        scores,
        key=lambda seat: (
            -scores[seat],
            -(players_by_seat[seat].doubloons + players_by_seat[seat].total_goods),
            seat,
        ),
    )
