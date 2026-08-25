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


def ranking_groups(players: Iterable[PlayerState], scores: dict[int, int]) -> list[list[int]]:
    """Return competition-rank groups without inventing a final tie-break.

    Seat order is used only inside an already-equal group so serialized output
    is deterministic. It never separates players whose score and resources are
    both equal.
    """

    players_by_seat = {player.seat: player for player in players}
    ordered = sorted(
        scores,
        key=lambda seat: (
            -scores[seat],
            -(players_by_seat[seat].doubloons + players_by_seat[seat].total_goods),
            seat,  # deterministic presentation order inside an equal group only
        ),
    )
    groups: list[list[int]] = []
    for seat in ordered:
        key = (
            scores[seat],
            players_by_seat[seat].doubloons + players_by_seat[seat].total_goods,
        )
        if not groups:
            groups.append([seat])
            continue
        previous = groups[-1][0]
        previous_key = (
            scores[previous],
            players_by_seat[previous].doubloons + players_by_seat[previous].total_goods,
        )
        if key == previous_key:
            groups[-1].append(seat)
        else:
            groups.append([seat])
    return groups


def rank_by_player(players: Iterable[PlayerState], scores: dict[int, int]) -> dict[int, int]:
    """Return one-based competition ranks, assigning equal ranks to ties.

    The next rank advances by the size of the preceding group, so a two-way
    first-place tie is represented as ``1, 1, 3`` rather than silently
    converting the result into dense ranks.
    """

    ranks: dict[int, int] = {}
    position = 1
    for group in ranking_groups(players, scores):
        ranks.update({seat: position for seat in group})
        position += len(group)
    return ranks


def rank_players(players: Iterable[PlayerState], scores: dict[int, int]) -> list[int]:
    """Return a deterministic flattened view of :func:`ranking_groups`.

    Callers that need the actual game result must use ``ranking_groups`` or
    ``rank_by_player`` because a flat list cannot encode a joint rank by itself.
    """

    return [seat for group in ranking_groups(players, scores) for seat in group]
