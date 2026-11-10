"""Verify native Evolver's transport priorities with two-digit board cargo."""

import os
from pathlib import Path
from typing import Any

import pytest

from puerto_rico.core.actions import ShipGoods, UseWharf
from puerto_rico.core.enums import BuildingKind, Good
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.server.battle_evolver_assets import load_evolver_policy

ASSETS = Path(__file__).resolve().parents[2] / "runs" / "battle_evolver" / "assets"


@pytest.fixture(scope="module")
def policy() -> Any:
    package = os.environ.get("BATTLE_EVOLVER_LPAC_PACKAGE")
    path = Path(package) / "assets" if package else ASSETS
    if not path.is_dir():
        pytest.skip("Frozen Evolver package is not prepared locally")
    return load_evolver_policy(path, 0, 0)


def player(counts: list[int], warehouses: tuple[BuildingKind, ...] = ()) -> dict[str, Any]:
    return {
        "seat": 0,
        "goods": dict(zip(Good, counts, strict=True)),
        "buildings": [{"kind": kind, "colonists": 1} for kind in warehouses],
    }


@pytest.mark.parametrize(
    ("counts", "warehouses", "kept"),
    [
        ([10, 10, 7, 3, 0], (BuildingKind.SMALL_WAREHOUSE,), [0, 10, 0, 1, 0]),
        ([0, 11, 1, 0, 0], (BuildingKind.SMALL_WAREHOUSE,), [0, 11, 1, 0, 0]),
        ([10, 0, 0, 1, 0], (), [0, 0, 0, 1, 0]),
        (
            [10, 10, 9, 3, 1],
            (BuildingKind.SMALL_WAREHOUSE, BuildingKind.LARGE_WAREHOUSE),
            [10, 10, 9, 0, 1],
        ),
        ([8, 8, 7, 3, 0], (BuildingKind.SMALL_WAREHOUSE,), [0, 8, 0, 1, 0]),
    ],
)
def test_storage_preserves_vba_bulk_and_single_barrel_priorities(
    policy: Any, counts: list[int], warehouses: tuple[BuildingKind, ...], kept: list[int]
) -> None:
    actions = policy.storage(player(counts, warehouses))
    assert actions == [
        ActionCodec.storage_set_base + i * ActionCodec.storage_value_range + amount
        for i, amount in enumerate(kept)
    ] + [ActionCodec.storage_confirm_id]


def test_wharf_uses_largest_legal_cargo_and_first_good_on_ties(policy: Any) -> None:
    options = [UseWharf(Good.SUGAR), UseWharf(Good.CORN)]
    assert policy.shipping({}, player([10, 11, 10, 0, 0]), options) == UseWharf(Good.CORN)
    assert policy.shipping({}, player([10, 0, 11, 0, 0]), options) == UseWharf(Good.SUGAR)


def test_physical_shipping_retains_original_preference_despite_larger_wharf(policy: Any) -> None:
    ships = [{"capacity": capacity, "good": None, "load": 0} for capacity in (5, 6, 7)]
    options = [UseWharf(Good.CORN), ShipGoods(Good.INDIGO, 0), ShipGoods(Good.CORN, 2)]
    board = player([10, 2, 0, 0, 0])
    assert policy.shipping({"cargo_ships": ships}, board, options) == ShipGoods(Good.CORN, 2)
    assert board["goods"][Good.CORN] == 10
