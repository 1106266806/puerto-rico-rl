from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import InformationMode
from puerto_rico.core.visibility import serialize_view


def test_normal_view_filters_hidden_deck_and_opponent_vp() -> None:
    state = new_game(seed=7, governor=0)
    state.players[0].secret_vp = 12
    state.players[1].secret_vp = 27
    view = serialize_view(state, viewer_id=0)

    assert "plantation_deck" not in view
    assert "seed" not in view
    assert "rng_state" not in view
    assert view["players"][0]["secret_vp"] == 12
    assert view["players"][1]["secret_vp"] is None
    assert view["players"][1]["secret_vp_hidden"] is True
    assert view["debug"] is False


def test_debug_view_is_explicit_and_labeled() -> None:
    state = new_game(seed=7, governor=0)
    view = serialize_view(state, viewer_id=0, mode=InformationMode.OMNISCIENT_DEBUG)
    assert view["debug"] is True
    assert view["debug_label"] == "DEBUG / OMNISCIENT"
    assert "plantation_deck" in view
    assert view["players"][1]["secret_vp"] == 0
