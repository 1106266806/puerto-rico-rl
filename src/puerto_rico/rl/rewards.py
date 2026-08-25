"""Terminal-only reward functions kept outside the rule engine."""

from collections.abc import Mapping, Sequence


def _groups_from_ranking(
    ranking: Sequence[int] | Sequence[Sequence[int]],
) -> list[list[int]]:
    """Normalize a flat compatibility order or explicit ranking groups."""

    items: list[object] = list(ranking)
    if not items:
        return []
    if isinstance(items[0], int):
        return [[player] for player in items if isinstance(player, int)]
    groups: list[list[int]] = []
    for group in items:
        if not isinstance(group, Sequence):
            raise TypeError("ranking must contain player ids or player-id groups")
        groups.append([int(player) for player in group])
    return groups


def winner_only(
    scores: Mapping[int, int],
    player_id: int,
    ranking_groups: Sequence[Sequence[int]] | None = None,
) -> float:
    """Return 1 for a winner, including every member of a joint first place."""

    if not scores:
        return 0.0
    if ranking_groups:
        return 1.0 if player_id in ranking_groups[0] else 0.0
    best = max(scores.values())
    return 1.0 if scores.get(player_id) == best else 0.0


def terminal_rank(
    ranking: Sequence[int] | Sequence[Sequence[int]],
    player_id: int,
) -> float:
    """Return a rank reward in [-1, 1] with equal values for joint ranks."""

    groups = _groups_from_ranking(ranking)
    if not groups or not any(player_id in group for group in groups):
        return 0.0
    if len(groups) <= 1:
        return 1.0
    group_index = next(index for index, group in enumerate(groups) if player_id in group)
    return 1.0 - (2.0 * group_index / (len(groups) - 1))


def terminal_score_margin(scores: Mapping[int, int], player_id: int) -> float:
    """Return the player's score gap from the best score."""

    if player_id not in scores or not scores:
        return 0.0
    best = max(scores.values())
    return float(scores[player_id] - best)
