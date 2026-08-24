"""Terminal-only reward functions kept outside the rule engine."""

from collections.abc import Mapping


def winner_only(scores: Mapping[int, int], player_id: int) -> float:
    """Return 1 for a unique winner, otherwise 0."""

    if not scores:
        return 0.0
    best = max(scores.values())
    winners = [seat for seat, score in scores.items() if score == best]
    return 1.0 if winners == [player_id] else 0.0


def terminal_rank(ranking: list[int], player_id: int) -> float:
    """Return a simple rank reward in [-1, 1] for a terminal episode."""

    if player_id not in ranking or len(ranking) <= 1:
        return 0.0
    rank = ranking.index(player_id)
    return 1.0 - (2.0 * rank / (len(ranking) - 1))


def terminal_score_margin(scores: Mapping[int, int], player_id: int) -> float:
    """Return the player's score gap from the best score."""

    if player_id not in scores or not scores:
        return 0.0
    best = max(scores.values())
    return float(scores[player_id] - best)
