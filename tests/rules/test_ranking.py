from puerto_rico.core.engine import _end_game, new_game
from puerto_rico.core.events import GameEnded
from puerto_rico.core.model import PlayerState
from puerto_rico.core.scoring import rank_by_player, rank_players, ranking_groups
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.rewards import terminal_rank, winner_only


def _players() -> list[PlayerState]:
    return [PlayerState(seat=seat, name=f"P{seat}") for seat in range(4)]


def test_score_tie_is_broken_by_doubloons_plus_goods() -> None:
    players = _players()
    players[0].doubloons = 1
    players[1].doubloons = 2
    scores = {0: 10, 1: 10, 2: 5, 3: 1}

    assert ranking_groups(players, scores) == [[1], [0], [2], [3]]


def test_higher_score_precedes_resources() -> None:
    players = _players()
    players[0].doubloons = 0
    players[1].doubloons = 99
    scores = {0: 11, 1: 10, 2: 5, 3: 1}

    assert ranking_groups(players, scores)[0] == [0]


def test_exact_tie_preserves_joint_rank() -> None:
    players = _players()
    scores = {0: 10, 1: 10, 2: 5, 3: 1}

    assert ranking_groups(players, scores) == [[0, 1], [2], [3]]
    assert rank_by_player(players, scores) == {0: 1, 1: 1, 2: 3, 3: 4}


def test_exact_tie_is_not_broken_by_seat() -> None:
    players = list(reversed(_players()))
    scores = {0: 10, 1: 10, 2: 5, 3: 1}

    groups = ranking_groups(players, scores)
    assert groups[0] == [0, 1]
    assert rank_players(players, scores)[:2] == [0, 1]


def test_game_ended_event_preserves_tie() -> None:
    state = new_game(seed=901, governor=0)
    for player in state.players:
        player.secret_vp = 10 if player.seat < 2 else (2 if player.seat == 2 else 1)
    _end_game(state)

    ended = next(event for event in state.events if isinstance(event, GameEnded))
    assert state.ranking_groups == [[0, 1], [2], [3]]
    assert ended.ranking_groups == ((0, 1), (2,), (3,))


def test_env_ranking_preserves_joint_tie() -> None:
    state = new_game(seed=902, governor=0)
    for player in state.players:
        player.secret_vp = 10 if player.seat < 2 else (2 if player.seat == 2 else 1)
    _end_game(state)
    env = PuertoRicoEnv()
    env.state = state

    assert env.ranking_groups == [[0, 1], [2], [3]]


def test_winner_only_reward_handles_joint_winners() -> None:
    scores = {0: 10, 1: 10, 2: 4, 3: 2}
    groups = [[0, 1], [2], [3]]

    assert winner_only(scores, 0, groups) == 1.0
    assert winner_only(scores, 1, groups) == 1.0
    assert winner_only(scores, 2, groups) == 0.0


def test_terminal_rank_reward_handles_joint_rank() -> None:
    groups = [[0, 1], [2], [3]]

    assert terminal_rank(groups, 0) == terminal_rank(groups, 1)
    assert terminal_rank(groups, 0) == 1.0
    assert terminal_rank(groups, 2) == 0.0
    assert terminal_rank(groups, 3) == -1.0
