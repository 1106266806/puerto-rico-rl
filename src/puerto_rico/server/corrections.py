"""Audited local-referee edits, separate from ordinary engine actions.

Edits operate on a copy at a role-selection boundary. They cannot alter the
random stream, phase bookkeeping or hidden plantation inventory. Ordinary
decisions still go through the unmodified core engine.
"""

from collections import Counter
from copy import deepcopy
from typing import Any

from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_SETUP, GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType
from puerto_rico.core.errors import PuertoRicoError
from puerto_rico.core.model import BuildingInstance, CargoShipState, GameState, IslandTile
from puerto_rico.rl.env import PuertoRicoEnv

CORRECTION_VERSION = 1


def public_correction_board(env: PuertoRicoEnv) -> dict[str, Any]:
    """Return only public, explicitly editable board fields; never RNG or deck."""
    state = env.state
    if state is None:
        raise ValueError("对局尚未建立")
    return {
        "players": [
            {
                "seat": p.seat,
                "doubloons": p.doubloons,
                "vp_chips": p.vp_chips_acquired - p.vp_overflow,
                "vp_overflow": p.vp_overflow,
                "goods": {k.value: v for k, v in p.goods.items()},
                "plantations": [
                    {"kind": t.kind.value, "colonists": t.colonists} for t in p.plantations
                ],
                "quarries": [{"colonists": t.colonists} for t in p.quarries],
                "buildings": [
                    {"kind": b.kind.value, "colonists": b.colonists} for b in p.buildings
                ],
                "san_juan_colonists": p.san_juan_colonists,
            }
            for p in state.players
        ],
        "face_up_plantations": [t.value for t in state.face_up_plantations],
        "quarry_supply": state.quarry_supply,
        "colonist_supply": state.colonist_supply,
        "colonist_ship": state.colonist_ship,
        "vp_supply": state.vp_supply,
        "goods_supply": {k.value: v for k, v in state.goods_supply.items()},
        "building_supply": {k.value: v for k, v in state.building_supply.items()},
        "trading_house": [g.value for g in state.trading_house],
        "cargo_ships": [
            {
                "ship_id": s.ship_id,
                "capacity": s.capacity,
                "good": s.good.value if s.good else None,
                "load": s.load,
            }
            for s in state.cargo_ships
        ],
    }


def _keys(value: Any, expected: set[str], label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise ValueError(f"{label}字段不完整或包含不允许的字段")
    return value


def _count(value: Any, label: str, maximum: int = 10000) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"{label}须为0至{maximum}之间的整数")
    return value


def _list(value: Any, label: str, maximum: int) -> list[Any]:
    if type(value) is not list or len(value) > maximum:
        raise ValueError(f"{label}数量超出允许范围")
    return value


def _inventory(value: Any, kinds: Any, label: str) -> dict[Any, int]:
    _keys(value, {k.value for k in kinds}, label)
    return {k: _count(value[k.value], label) for k in kinds}


def _public_plantations(state: GameState) -> Counter[PlantationType]:
    return Counter(state.face_up_plantations) + Counter(
        t.kind for p in state.players for t in p.plantations
    )


def _read_board(state: GameState, board: dict[str, Any]) -> None:
    players = _list(board["players"], "玩家", 4)
    if len(players) != 4:
        raise ValueError("须包含四个座位")
    player_keys = {
        "seat",
        "doubloons",
        "vp_chips",
        "vp_overflow",
        "goods",
        "plantations",
        "quarries",
        "buildings",
        "san_juan_colonists",
    }
    for seat, values in enumerate(players):
        _keys(values, player_keys, "玩家")
        if type(values["seat"]) is not int or values["seat"] != seat:
            raise ValueError("不得改变座位顺序")
        player = state.players[seat]
        player.doubloons = _count(values["doubloons"], "金钱")
        physical = _count(values["vp_chips"], "VP筹码", FOUR_PLAYER_SETUP.vp_supply)
        player.vp_overflow = _count(values["vp_overflow"], "溢出VP")
        player.secret_vp = physical + player.vp_overflow
        # The engine's acquired counter includes overflow as well as physical chips.
        player.vp_chips_acquired = player.secret_vp
        player.goods = _inventory(values["goods"], Good, "玩家商品")
        player.san_juan_colonists = _count(values["san_juan_colonists"], "圣胡安人数", 79)
        player.plantations = []
        for tile in _list(values["plantations"], "农田", 12):
            _keys(tile, {"kind", "colonists"}, "农田")
            kind = PlantationType(tile["kind"])
            if kind is PlantationType.QUARRY:
                raise ValueError("采石场须放入采石场区域")
            player.plantations.append(IslandTile(kind, _count(tile["colonists"], "农田人数", 1)))
        player.quarries = []
        for tile in _list(values["quarries"], "采石场", 8):
            _keys(tile, {"colonists"}, "采石场")
            player.quarries.append(
                IslandTile(PlantationType.QUARRY, _count(tile["colonists"], "采石场人数", 1))
            )
        player.buildings = []
        for building in _list(values["buildings"], "建筑", 12):
            _keys(building, {"kind", "colonists"}, "建筑")
            building_kind = BuildingKind(building["kind"])
            player.buildings.append(
                BuildingInstance(
                    building_kind,
                    _count(
                        building["colonists"],
                        "建筑人数",
                        BUILDING_CATALOG[building_kind].colonist_slots,
                    ),
                )
            )
    for field in ("quarry_supply", "colonist_supply", "colonist_ship", "vp_supply"):
        setattr(state, field, _count(board[field], field))
    state.goods_supply = _inventory(board["goods_supply"], Good, "公共商品")
    state.building_supply = _inventory(board["building_supply"], BuildingKind, "建筑供应")
    state.face_up_plantations = [
        PlantationType(t) for t in _list(board["face_up_plantations"], "公开农田", 5)
    ]
    if PlantationType.QUARRY in state.face_up_plantations:
        raise ValueError("公开农田不能包含采石场")
    state.trading_house = [Good(g) for g in _list(board["trading_house"], "交易所", 4)]
    ships = _list(board["cargo_ships"], "货船", 3)
    if len(ships) != 3:
        raise ValueError("须保留三艘货船")
    state.cargo_ships = []
    for index, ship in enumerate(ships):
        _keys(ship, {"ship_id", "capacity", "good", "load"}, "货船")
        capacity = FOUR_PLAYER_SETUP.cargo_ship_capacities[index]
        if type(ship["ship_id"]) is not int or ship["ship_id"] != index:
            raise ValueError("货船编号不可改变")
        if type(ship["capacity"]) is not int or ship["capacity"] != capacity:
            raise ValueError("货船容量不可改变")
        load = _count(ship["load"], "货船装载", capacity)
        good = Good(ship["good"]) if ship["good"] is not None else None
        if (good is None) != (load == 0):
            raise ValueError("空船必须无商品，有商品的船必须有装载")
        state.cargo_ships.append(CargoShipState(index, capacity, good, load))
    state.vp_overflow = sum(p.vp_overflow for p in state.players)


def _validate_inventory(before: GameState, after: GameState) -> None:
    try:
        after.validate_basic_invariants()
    except PuertoRicoError as exc:
        raise ValueError(str(exc)) from exc
    for player in after.players:
        if len(set(player.building_kinds)) != len(player.buildings):
            raise ValueError("同一玩家不能拥有重复建筑")
    if after.quarry_supply + sum(len(p.quarries) for p in after.players) != 8:
        raise ValueError("采石场总量必须守恒")
    if after.colonist_supply + after.total_colonists_in_play != 79:
        raise ValueError("殖民者总量必须守恒（含公共池和殖民船）")
    if after.vp_supply + sum(p.secret_vp - p.vp_overflow for p in after.players) != 100:
        raise ValueError("实体VP筹码与公共池合计须为100")
    if after.vp_overflow and after.vp_supply:
        raise ValueError("公共VP未耗尽时不能记录溢出VP")
    for kind, spec in BUILDING_CATALOG.items():
        owned = sum(p.building_kinds.count(kind) for p in after.players)
        if after.building_supply[kind] + owned != spec.quantity:
            raise ValueError(f"建筑{kind.value}总量不守恒")
    for good, good_spec in GOODS_CATALOG.items():
        total = after.goods_supply[good] + sum(p.goods[good] for p in after.players)
        total += after.trading_house.count(good)
        total += sum(s.load for s in after.cargo_ships if s.good is good)
        if total != good_spec.supply:
            raise ValueError(f"商品{good.value}总量不守恒")
    ship_goods = [s.good for s in after.cargo_ships if s.good is not None]
    if len(set(ship_goods)) != len(ship_goods):
        raise ValueError("不同实体货船不能装同一种商品")
    if _public_plantations(before) != _public_plantations(after):
        raise ValueError("只能重新分配已经公开的农田，不得增删或取用隐藏牌堆")
    # End triggers belong to their real phase. Rewind to the causative action
    # instead of synthesizing a trigger or silently erasing one here.
    if (before.vp_supply == 0) != (after.vp_supply == 0):
        raise ValueError("修改将改变VP耗尽终局条件，请回退到相关装船行动")
    if [p.city_spaces_used == 12 for p in before.players] != [
        p.city_spaces_used == 12 for p in after.players
    ]:
        raise ValueError("修改将改变城市填满终局条件，请回退到相关建筑行动")
    if before.triggered_end_conditions and (
        before.colonist_supply != after.colonist_supply
        or before.colonist_ship != after.colonist_ship
        or [p.empty_building_slots for p in before.players]
        != [p.empty_building_slots for p in after.players]
    ):
        raise ValueError("已触发终局的局面不能改写补船条件，请回退到触发前")


def apply_correction(env: PuertoRicoEnv, patch: dict[str, Any]) -> PuertoRicoEnv:
    """Validate an explicit edit transaction and return an independent environment.

    Copying is intentional for rare referee transactions, never an engine step.
    Empty edits allow a pure rewind; nonempty edits require a role boundary so
    no previously computed Mayor/Craftsman/Captain phase context becomes stale.
    """
    before = env.state
    if before is None:
        raise ValueError("对局尚未建立")
    if type(patch) is not dict:
        raise ValueError("修正必须为字段对象")
    board = public_correction_board(env)
    if set(patch) - set(board):
        raise ValueError("修正包含不允许的字段（种子、牌堆及阶段均不可编辑）")
    merged = {**board, **deepcopy(patch)}
    if merged == board:
        return deepcopy(env)
    if env.done or before.game_over:
        raise ValueError("终局不能直接修改，请回退到终局之前")
    decision = before.pending_decision
    if decision is None or decision.kind is not DecisionKind.CHOOSE_ROLE:
        raise ValueError("局面修改须选择角色选择检查点；其他决策点只支持回退重录")
    if env._micro is not None:
        raise ValueError("组合行动中不能修改局面，请回退到完整决策边界")
    candidate = deepcopy(env)
    assert candidate.state is not None
    _read_board(candidate.state, merged)
    _validate_inventory(before, candidate.state)
    candidate._micro = None
    candidate._last_action = None
    if not any(candidate.action_mask()):
        raise ValueError("修正后的局面没有合法行动")
    return candidate
