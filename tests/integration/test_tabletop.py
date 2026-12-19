"""Public tabletop counters, stable labels and recovery on the real four-seat engine."""

from collections import Counter
from pathlib import Path

from test_battle_session import FakeRegistry, advance_one, config

from puerto_rico.server.battle_session import BattleSessionStore


def test_tabletop_recovery(tmp_path: Path) -> None:
    request = config()
    request["seat_names"] = ["玩家一", "玩家二", "玩家三", "玩家四"]
    store = BattleSessionStore(tmp_path, FakeRegistry(), test_mode=True)
    game = store.create(request, seed=171)
    initial = game.view()
    first = initial["view"]["initial_governor"]
    assert first == initial["view"]["governor"] != 0
    assert [initial["seat_names"][(first + i) % 4] for i in range(4)] == [
        "玩家 1",
        "玩家 2",
        "玩家 3",
        "玩家 4",
    ]
    assert initial["seat_sources"][0] == "HUMAN"
    assert initial["view"]["draw_count"] == 41
    seen = Counter(initial["view"]["visible_plantations"])
    for i in range(80):
        before = game.view()["view"]
        advance_one(game, f"table-{i}")
        current = game.view()
        view = current["view"]
        if before["current_role"] == "settler" and view["current_role"] != "settler":
            seen.update(view["visible_plantations"])
        assert view["market_reveals"] == dict(seen)
        assert view["initial_governor"] == first
        assert current["seat_names"] == initial["seat_names"]
        assert "plantation_deck" not in view and "plantation_discard" not in view
        assert "seed" not in view and "seed" not in current
        if view["round"] > 1 and seen.total() > 5:
            break
    assert seen.total() > 5 and view["governor"] != first
    cold = BattleSessionStore(tmp_path, FakeRegistry(), test_mode=True).get(game.identifier)
    assert cold.view()["view"] == view
    assert cold.fingerprint() == game.fingerprint()


def test_custom_names_survive(tmp_path: Path) -> None:
    store = BattleSessionStore(tmp_path, FakeRegistry(), test_mode=True)
    request = config("H3_A1", [1, 2, 3])
    game = store.create(request, seed=171)
    assert game.view()["seat_names"] == request["seat_names"]
    assert store.create(request, seed=171).identifier == game.identifier
