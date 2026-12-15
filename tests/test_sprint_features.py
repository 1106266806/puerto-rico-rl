"""Offline contracts for the sprint encoder, independent of Torch and game rollouts."""

import random

import numpy as np
import pytest
from scripts.sprint_features import augment, strip

from puerto_rico.core.actions import (
    Action,
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import Good, PlantationType, Role
from puerto_rico.core.model import (
    BuildingInstance,
    CargoShipState,
    GameConfig,
    GameState,
    IslandTile,
    PlayerState,
)
from puerto_rico.rl.action_codec import (
    ActionCodec,
    MayorAllocationMicroState,
    MicroState,
    StorageMicroState,
)

SEAT = 2  # Intentionally neither the first seat nor the governor.
PASS = PassOptionalAction()
CASES: dict[D, tuple[Action, ...]] = {
    D.CHOOSE_ROLE: tuple(ChooseRole(r) for r in Role),
    D.HACIENDA_OPTION: (UseHacienda(), PASS),
    D.HOSPICE_OPTION: (UseHospice(), PASS),
    D.UNIVERSITY_OPTION: (UseUniversity(), PASS),
    D.CHOOSE_PLANTATION_OR_QUARRY: (
        *(ChoosePlantation(market_index=i) for i in range(5)),
        ChoosePlantation(take_quarry=True),
        PASS,
    ),
    D.CHOOSE_BUILDING_OR_PASS: (
        BuildBuilding(B.SMALL_SUGAR_MILL),
        BuildBuilding(B.FACTORY),
        BuildBuilding(B.CITY_HALL),
        PASS,
    ),
    D.CHOOSE_CRAFTSMAN_PRODUCTION: (ProduceGoods(), PASS),
    D.CHOOSE_CRAFTSMAN_BONUS_GOOD: (
        ChooseCraftsmanBonusGood(Good.CORN),
        ChooseCraftsmanBonusGood(Good.INDIGO),
        PASS,
    ),
    D.CHOOSE_GOOD_OR_PASS: (SellGood(Good.INDIGO), SellGood(Good.TOBACCO), PASS),
    D.CHOOSE_SHIPMENT: (ShipGoods(Good.INDIGO, 1), ShipGoods(Good.TOBACCO, 2), UseWharf(Good.CORN)),
    D.WHARF_SHIPMENT: (UseWharf(Good.CORN), UseWharf(Good.TOBACCO)),
    D.COLONIST_ALLOCATION: (),
    D.STORAGE_PLAN: (),
}


@pytest.fixture
def board() -> GameState:
    """Only static board data. No engine initialization or transitions."""
    players = [PlayerState(i, f"seat {i}") for i in range(4)]
    me = players[SEAT]
    me.doubloons = 10
    me.plantations = [
        IslandTile(PlantationType.INDIGO, 1),
        IslandTile(PlantationType.CORN, 1),
        IslandTile(PlantationType.SUGAR, 0),
    ]
    me.quarries = [IslandTile(PlantationType.QUARRY, 1)]
    me.buildings = [
        BuildingInstance(B.LARGE_INDIGO_PLANT, 1),
        BuildingInstance(B.OFFICE, 1),
        BuildingInstance(B.SMALL_MARKET, 1),
        BuildingInstance(B.HARBOR),
    ]
    me.goods.update({Good.CORN: 2, Good.INDIGO: 2, Good.TOBACCO: 3})
    players[0].goods[Good.SUGAR] = 3
    return GameState(
        config=GameConfig(),
        seed=123,
        rng=random.Random(123),
        players=players,
        current_actor=SEAT,
        governor=3,
        round_index=6,
        role_bonuses={role: 1 for role in Role},
        face_up_plantations=[
            PlantationType.INDIGO,
            PlantationType.COFFEE,
            PlantationType.CORN,
            PlantationType.SUGAR,
            PlantationType.INDIGO,
        ],
        plantation_deck=[PlantationType.SUGAR, PlantationType.TOBACCO],
        cargo_ships=[
            CargoShipState(0, 5, Good.CORN, 5),
            CargoShipState(1, 6, Good.INDIGO, 5),
            CargoShipState(2, 7),
        ],
        goods_supply={g: 5 for g in Good},
        trading_house=[Good.INDIGO],
        colonist_supply=25,
        colonist_ship=5,
    )


def _mayor(prefix: tuple[int, ...]) -> MayorAllocationMicroState:
    targets = (
        ("plantation:0", 1),
        ("plantation:1", 1),
        ("plantation:2", 1),
        ("quarry:0", 1),
        ("building:0", 3),
        ("building:1", 1),
        ("building:2", 1),
        ("building:3", 1),
        ("san_juan", 10**9),
    )
    values = list(prefix) + [0] * (len(targets) - len(prefix))
    return MayorAllocationMicroState(targets, 7, values, len(prefix))


def _case(board: GameState, kind: D, micro: MicroState | None = None) -> tuple:
    """Construct sentinel-filled original columns so an overbroad strip is detectable."""
    board.pending_decision = DecisionRequest(SEAT, kind, board.round_index)
    if kind == D.COLONIST_ALLOCATION and micro is None:
        micro = _mayor((1, 1, 0, 1))
    elif kind == D.STORAGE_PLAN:
        micro = StorageMicroState(
            tuple(Good),
            (2, 2, 0, 3, 0),
            ((1, 0, 0, 0, 0), (0, 1, 0, 0, 0), (0, 0, 0, 1, 0)),
            [0] * 5,
        )
    if micro is None:
        ids = sorted(ActionCodec.encode(a) for a in CASES[kind])
        mask = tuple(i in ids for i in range(ActionCodec.action_space_size))
    else:
        mask = ActionCodec.micro_action_mask(micro)
        ids = [i for i, ok in enumerate(mask) if ok]
    assert 1 < len(ids) <= 24
    x = np.zeros((14, 128), dtype=np.float32)
    keys = np.full(24, 256, dtype=np.int64)
    extra = np.zeros((24, 32), dtype=np.float32)
    x[0, :52] = 1
    x[1:5, :98] = 2
    x[5:10, :25] = 3
    x[10:13, :4] = 4
    x[-1, :90] = 5
    for j, idx in enumerate(ids):
        if micro is not None:
            action = ActionCodec.decode_micro(idx, micro)
            assert hasattr(action, "amount")
            amount = action.amount
            keys[j] = (128 if isinstance(micro, MayorAllocationMicroState) else 224) + amount
            extra[j, :3] = [amount / 5, amount == 0, amount > 0]
            continue
        act = ActionCodec.decode(idx)
        keys[j] = idx
        if isinstance(act, ChooseRole):
            extra[j, 0] = 1
        elif isinstance(act, BuildBuilding):
            extra[j, :6] = 2
            if BUILDING_CATALOG[act.building].is_production:
                extra[j, 6:] = 3
        elif isinstance(act, ChoosePlantation) and not act.take_quarry:
            assert act.market_index is not None
            tile = board.face_up_plantations[act.market_index]
            keys[j] = 17 + list(PlantationType).index(tile)
            extra[j, 6:] = 4
        elif isinstance(act, (ShipGoods, UseWharf, SellGood, ChooseCraftsmanBonusGood)):
            extra[j, :2] = 5
            extra[j, 6:] = 6
    sample = (x, keys, extra)
    original = tuple(t.copy() for t in sample)
    enhanced = augment(board, micro, mask, ids, sample)
    assert np.all(enhanced[2][len(ids) :] == 0)
    return original, enhanced


def _bytes(sample: tuple) -> tuple[bytes, ...]:
    return tuple(t.tobytes() for t in sample)


@pytest.mark.parametrize("kind", CASES)
def test_public_inputs_do_not_use_rival_points_or_future_draws(board: GameState, kind: D) -> None:
    original, enhanced = _case(board, kind)
    for i, p in enumerate(board.players):
        if i != SEAT:
            p.secret_vp += 30 + i
            p.vp_chips_acquired += 30 + i
    board.plantation_deck.reverse()
    board.seed = 999
    board.rng.seed(999)
    _, changed = _case(board, kind)
    assert _bytes(enhanced) == _bytes(changed)
    assert _bytes(original) != _bytes(enhanced)
    assert np.array_equal(original[1], enhanced[1])
    for before, after in zip(original, enhanced, strict=True):
        assert np.isfinite(after).all()
        assert np.array_equal(before[before != 0], after[before != 0])


def test_mixed_batch_strips_to_the_original_inputs_byte_for_byte(board: GameState) -> None:
    before, after = zip(*(_case(board, kind) for kind in CASES), strict=True)
    originals = tuple(np.stack(col) for col in zip(*before, strict=True))
    batch = tuple(np.stack(col) for col in zip(*after, strict=True))
    kinds = np.array([list(D).index(kind) for kind in CASES])
    strip(*batch, kinds)
    assert _bytes(batch) == _bytes(originals)
    strip(*batch, kinds)
    assert _bytes(batch) == _bytes(originals)
    with pytest.raises(ValueError, match="batched"):
        strip(*batch, kinds[:-1])


@pytest.mark.parametrize(
    ("prefix", "match"),
    [
        ((), 3),  # Before assigning the first field, three indigo mill circles are free.
        ((1, 1, 0), 0),
        ((1, 1, 0, 1), 1),
        ((0, 1, 1, 1), 0),
        ((1, 1, 0, 1, 2), 0),
    ],
)
def test_mayor_prefix_uses_matching_plantations(
    board: GameState, prefix: tuple, match: int
) -> None:
    micro = _mayor(prefix)
    _, (x, keys, extra) = _case(board, D.COLONIST_ALLOCATION, micro)
    assert x[-1, 106] == match / 4
    for row, key in enumerate(keys):
        if key != 256:
            assert extra[row, 6] == pytest.approx(min(match, key - 128) / 3)


def test_production_depends_on_workers_and_supply_but_potential_does_not(board: GameState) -> None:
    me = board.players[SEAT]
    _, (x, _, extra) = _case(board, D.CHOOSE_ROLE)
    assert x[1, 108] == x[1, 109] == x[1, 114] == 0.25
    craftsman = ActionCodec.encode(ChooseRole(Role.CRAFTSMAN))
    assert extra[craftsman, 2] == pytest.approx(2 / 6)
    me.buildings[0].colonists = 0
    _, (empty, _, _) = _case(board, D.CHOOSE_ROLE)
    assert empty[1, 109] == 0 and empty[1, 114] == 0.25
    me.buildings[0].colonists = 1
    board.goods_supply[Good.INDIGO] = 0
    _, (short, _, extra) = _case(board, D.CHOOSE_ROLE)
    assert short[1, 109] == 0 and short[1, 114] == 0.25
    assert extra[craftsman, 2] == pytest.approx(1 / 6)


def test_full_ship_and_office_change_the_correct_canonical_seat(board: GameState) -> None:
    _, (x, _, _) = _case(board, D.CHOOSE_ROLE)
    # Corn is blocked by the full corn ship even though the third ship is empty.
    assert x[5, 25] == x[1, 118] == 0
    assert x[1, 119] == pytest.approx(1 / 7)
    assert x[3, 120] == pytest.approx(3 / 7)  # seat 0, clockwise offset 2
    assert x[1, 124] == 3 / 8  # one for indigo, one market, one to distinguish no sale
    board.players[SEAT].buildings[1].colonists = 0
    _, (closed, _, _) = _case(board, D.CHOOSE_ROLE)
    assert closed[1, 124] == 0


def test_duplicate_fields_share_features_and_builder_pass_stays_available(board: GameState) -> None:
    _, (_, keys, extra) = _case(board, D.CHOOSE_PLANTATION_OR_QUARRY)
    same = extra[keys == 17 + list(PlantationType).index(PlantationType.INDIGO)]
    assert len(same) == 2
    np.testing.assert_array_equal(same[0], same[1])
    _, (_, keys, extra) = _case(board, D.CHOOSE_BUILDING_OR_PASS)
    passes = extra[keys == ActionCodec.encode(PASS)]
    assert len(passes) == 1 and not passes.any()
    large = extra[keys == ActionCodec.encode(BuildBuilding(B.CITY_HALL))]
    assert large[0, 8] == 1 and large[0, 10] == 1


def test_public_role_bonus_and_colonist_privilege(board: GameState) -> None:
    _, (_, keys, extra) = _case(board, D.CHOOSE_ROLE)
    mayor = keys == ActionCodec.encode(ChooseRole(Role.MAYOR))
    prospector = keys == ActionCodec.encode(ChooseRole(Role.PROSPECTOR))
    assert extra[prospector, 1].item() == 1  # Ten cash, one role bonus and one privilege.
    assert extra[mayor, 22].item() == pytest.approx(3 / 6)
    board.colonist_supply = 0
    _, (x, _, short) = _case(board, D.CHOOSE_ROLE)
    assert short[mayor, 22].item() == pytest.approx(2 / 6)
    assert x[0, 55] == 1


def test_invalid_mask_is_rejected_before_feature_writes(board: GameState) -> None:
    board.pending_decision = DecisionRequest(SEAT, D.CHOOSE_ROLE, board.round_index)
    with pytest.raises(ValueError, match="nonterminal legal choice"):
        augment(board, None, (False,) * ActionCodec.action_space_size, [0], (None, None, None))
