"""Referee transactions must conserve pieces without touching hidden state."""

from copy import deepcopy

import pytest

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import BuildingKind, DecisionKind
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.corrections import apply_correction, public_correction_board


@pytest.fixture
def env() -> PuertoRicoEnv:
    result = PuertoRicoEnv()
    result.reset(seed=171)
    return result


def test_board_is_public_and_edit_does_not_mutate_parent(env: PuertoRicoEnv) -> None:
    before = state_hash(env.state)
    board = public_correction_board(env)
    assert not {"seed", "rng", "plantation_deck", "plantation_discard"} & board.keys()
    board["players"][0]["doubloons"] = 9
    result = apply_correction(env, board)
    assert result.state.players[0].doubloons == 9
    assert state_hash(env.state) == before
    assert result.state.rng.getstate() == env.state.rng.getstate()
    assert result.state.plantation_deck == env.state.plantation_deck
    assert result.action_mask() == env.action_mask()


def test_valid_resource_and_piece_transfers(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    player = board["players"][0]
    player["goods"]["corn"] += 2
    board["goods_supply"]["corn"] -= 2
    player["vp_chips"] += 3
    board["vp_supply"] -= 3
    player["quarries"].append({"colonists": 1})
    board["quarry_supply"] -= 1
    board["colonist_supply"] -= 1
    kind = BuildingKind.SMALL_MARKET
    player["buildings"].append({"kind": kind.value, "colonists": 1})
    board["building_supply"][kind.value] -= 1
    board["colonist_supply"] -= 1
    tile = board["face_up_plantations"].pop()
    player["plantations"].append({"kind": tile, "colonists": 0})
    result = apply_correction(env, board)
    assert result.state.players[0].secret_vp == 3
    assert result.state.players[0].vp_chips_acquired == 3
    assert result.state.players[0].buildings[0].kind == kind
    assert result.state.total_colonists_in_play + result.state.colonist_supply == 79


@pytest.mark.parametrize("field", ["seed", "rng", "plantation_deck", "phase_context"])
def test_hidden_and_phase_edit_rejected(env: PuertoRicoEnv, field: str) -> None:
    with pytest.raises(ValueError, match="不允许"):
        apply_correction(env, {field: 0})


@pytest.mark.parametrize("resource", ["colonist_supply", "quarry_supply", "vp_supply"])
def test_unbalanced_supply_rejected(env: PuertoRicoEnv, resource: str) -> None:
    board = public_correction_board(env)
    board[resource] -= 1
    with pytest.raises(ValueError):
        apply_correction(env, board)


@pytest.mark.parametrize("bad", [True, -1, 1.5, "3", 10001])
def test_counts_are_strict_nonnegative_integers(env: PuertoRicoEnv, bad: object) -> None:
    board = public_correction_board(env)
    board["players"][0]["doubloons"] = bad
    with pytest.raises(ValueError):
        apply_correction(env, board)


def test_hidden_plantation_cannot_be_created_or_substituted(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    current = board["players"][0]["plantations"][0]["kind"]
    board["players"][0]["plantations"][0]["kind"] = "coffee" if current != "coffee" else "corn"
    with pytest.raises(ValueError, match="已经公开"):
        apply_correction(env, board)


def test_duplicate_building_rejected_even_with_balanced_supply(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    board["players"][0]["buildings"] = [
        {"kind": "small_market", "colonists": 0},
        {"kind": "small_market", "colonists": 0},
    ]
    board["building_supply"]["small_market"] = 0
    with pytest.raises(ValueError, match="重复建筑"):
        apply_correction(env, board)


def test_shipping_supply_and_unique_good(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    board["cargo_ships"][0].update(good="corn", load=2)
    board["goods_supply"]["corn"] -= 2
    assert apply_correction(env, board).state.cargo_ships[0].load == 2
    board["cargo_ships"][1].update(good="corn", load=1)
    board["goods_supply"]["corn"] -= 1
    with pytest.raises(ValueError, match="同一种商品"):
        apply_correction(env, board)


def test_unbalanced_goods_and_capacity_rejected(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    board["cargo_ships"][0].update(good="corn", load=2)
    with pytest.raises(ValueError, match="不守恒"):
        apply_correction(env, board)
    board["cargo_ships"][0].update(good="corn", load=6)
    with pytest.raises(ValueError):
        apply_correction(env, board)


def test_phase_edits_require_safe_boundary_but_rewind_is_allowed(env: PuertoRicoEnv) -> None:
    env.step(0)  # Settler, a complete role-selection action.
    assert env.state.pending_decision.kind != DecisionKind.CHOOSE_ROLE
    board = public_correction_board(env)
    board["players"][0]["doubloons"] += 1
    with pytest.raises(ValueError, match="角色选择"):
        apply_correction(env, board)
    copy = apply_correction(env, {})
    assert state_hash(copy.state) == state_hash(env.state)
    assert copy is not env


def test_end_trigger_cannot_be_synthesized(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    board["players"][0]["vp_chips"] = 100
    board["vp_supply"] = 0
    with pytest.raises(ValueError, match="终局条件"):
        apply_correction(env, board)


def test_repeated_identical_edit_is_deterministic(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    board["players"][1]["doubloons"] = 4
    a = apply_correction(env, board)
    b = apply_correction(env, deepcopy(board))
    assert state_hash(a.state) == state_hash(b.state)
    assert a.state.rng.getstate() == b.state.rng.getstate()


def test_total_city_capacity_rejected(env: PuertoRicoEnv) -> None:
    board = public_correction_board(env)
    chosen = list(BUILDING_CATALOG)[-8:]
    for kind in chosen:
        board["players"][0]["buildings"].append({"kind": kind.value, "colonists": 0})
        board["building_supply"][kind.value] -= 1
    assert sum(BUILDING_CATALOG[k].city_spaces for k in chosen) > 12
    with pytest.raises(ValueError):
        apply_correction(env, board)
