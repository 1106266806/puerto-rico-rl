"""Executable differential checks against original Competition code and TAG v4."""

from __future__ import annotations

import ast
import importlib.util
import itertools
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import numpy as np

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good
from puerto_rico.core.model import BuildingInstance
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_native_actions import BULK, FINISH, PLACE, SINGLE, NativeModel


def final_plan(model: NativeModel) -> Any:
    """Inspect only the translation; real core execution is tested by full replays."""
    clone = model.clone()
    with patch(
        "scripts.external_native_actions.apply_action", return_value=SimpleNamespace(terminal=False)
    ):
        clone.step_once(FINISH)
    return clone.completed


def building_name(kind: Any, dialect: str) -> str:
    return {
        "LARGE_INDIGO_PLANT": "INDIGO_PLANT",
        "LARGE_SUGAR_MILL": "SUGAR_MILL",
        "HARBOR": "HARBOUR" if dialect == "tag" else "HARBOR",
        "GUILD_HALL": "GUILD_HALL" if dialect == "tag" else "GUILDHALL",
    }.get(str(kind.name), str(kind.name))


class CompetitionOracle:
    def __init__(self, source: Path) -> None:
        self.constants: Any = None
        self.components: Any = None
        self.engine: Any = None
        for name in ("constants", "components", "player", "engine"):
            qualified = "puerto_rico." + ("native_engine" if name == "engine" else name)
            spec = importlib.util.spec_from_file_location(
                qualified, source / "puerto_rico" / (name + ".py")
            )
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            sys.modules[qualified] = module
            spec.loader.exec_module(module)
            setattr(self, name, module)
        self.constants = sys.modules["puerto_rico.constants"]
        tree = ast.parse((source / "puerto_rico/env.py").read_text(encoding="utf-8"))
        method = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "valid_action_mask"
        )
        namespace = dict(
            vars(self.constants),
            np=np,
            _GOODS=tuple(self.constants.Good),
            _NOT_BUILDINGS=(
                self.constants.BuildingType.EMPTY,
                self.constants.BuildingType.OCCUPIED_SPACE,
            ),
        )
        exec(
            compile(
                ast.Module(body=[method], type_ignores=[]), "upstream_valid_action_mask", "exec"
            ),
            namespace,
        )
        self.mask = namespace["valid_action_mask"]

    def check(self, model: Any) -> int:
        legal = model.legal_actions()
        if model.partial is None:
            return 0
        c, comp = self.constants, self.components
        game = self.engine.PuertoRicoGame(4, rng=random.Random(1))
        game.current_player_idx = 0
        player = game.players[0]
        ours = model.env.state.players[model.current_player()]
        partial, micro = model.partial, model.env._micro
        player.island_board = [
            comp.IslandTile(c.TileType[t.kind.name + "_PLANTATION"]) for t in ours.plantations
        ] + [comp.IslandTile(c.TileType.QUARRY) for t in ours.quarries]
        player.city_board = [
            comp.CityBuilding(c.BuildingType[building_name(b.kind, "competition")], b.colonists)
            for b in ours.buildings
        ]
        mapping = {}
        if partial["kind"] == "mayor":
            game.current_phase = c.Phase.MAYOR
            player.unplaced_colonists = micro.expected_total - sum(partial["values"])
            for i, (target, _) in enumerate(micro.targets[:-1]):
                kind, index = target.split(":")
                index = int(index)
                if kind == "building":
                    player.city_board[index].colonists = partial["values"][i]
                    mapping[PLACE + i] = 140 + player.city_board[index].building_type
                else:
                    slot = index + (len(ours.plantations) if kind == "quarry" else 0)
                    player.island_board[slot].is_occupied = bool(partial["values"][i])
                    mapping[PLACE + i] = 120 + player.island_board[slot].tile_type
        else:
            game.current_phase = c.Phase.CAPTAIN_STORE
            player.goods = {c.Good[g.name]: n for g, n in ours.goods.items()}
            game._storage_assignments[0] = {
                "windrose": None
                if partial["single"] is None
                else c.Good[list(Good)[partial["single"]].name],
                "warehouses": [c.Good[list(Good)[i].name] for i in partial["bulk"]],
            }
            mapping = {
                **{BULK + i: 106 + c.Good[g.name] for i, g in enumerate(Good)},
                **{SINGLE + i: 64 + c.Good[g.name] for i, g in enumerate(Good)},
                FINISH: 15,
            }
        if legal == [FINISH]:
            action = final_plan(model)
            game._advance_phase_turn = lambda: None
            if partial["kind"] == "storage":
                game.action_captain_store_pass(0)
                assert {g.name: n for g, n in player.goods.items() if n} == {
                    g.name: n for g, n in action.goods_by_type
                }
            else:
                for i, tile in enumerate(player.island_board):
                    if player.unplaced_colonists and not tile.is_occupied:
                        game.action_mayor_place_colonist(0, False, i)
                for i, b in enumerate(player.city_board):
                    while (
                        player.unplaced_colonists
                        and b.colonists < c.BUILDING_DATA[b.building_type][2]
                    ):
                        game.action_mayor_place_colonist(0, True, i)
                actual = (
                    [int(t.is_occupied) for t in player.island_board]
                    + [b.colonists for b in player.city_board]
                    + [player.unplaced_colonists]
                )
                assert actual == [n for _, n in action.placements]
            return 1
        expected = set(np.flatnonzero(self.mask(SimpleNamespace(game=game))))
        assert {mapping[a] for a in legal} == expected, (partial, legal, expected)
        return 1


class TagOracle:
    def __init__(self, config: dict[str, Any]) -> None:
        sys.path.insert(0, config["jpype_path"])
        import jpype  # type: ignore[import-not-found]

        if not jpype.isJVMStarted():
            jpype.startJVM(config["jvm"], classpath=[config["jar"]], convertStrings=True)
        self.J = jpype.JClass

    def check(self, model: Any) -> int:
        legal = model.legal_actions()
        if model.partial is None:
            return 0
        J = self.J
        s = J("games.puertorico.PuertoRicoGameState")(
            J("games.puertorico.PuertoRicoParameters")(), 4
        )
        J("games.puertorico.PuertoRicoForwardModel")().setup(s)
        board = s.getPlayerBoard(0)
        board.getPlantations().clear()
        board.getBuildings().clear()
        crop = J("games.puertorico.PuertoRicoConstants$Crop")
        building = J("games.puertorico.PuertoRicoConstants$BuildingType")
        ours = model.env.state.players[model.current_player()]
        for tile in ours.plantations + ours.quarries:
            board.getPlantations().add(
                J("games.puertorico.components.Plantation")(crop.valueOf(tile.kind.name))
            )
        for b in ours.buildings:
            item = J("games.puertorico.components.Building").instantiate(
                building.valueOf(building_name(b.kind, "tag"))
            )
            item.setOccupation(b.colonists)
            board.getBuildings().add(item)
        partial, micro = model.partial, model.env._micro
        mapping = {}
        if partial["kind"] == "mayor":
            role = J("games.puertorico.roles.Mayor")(s)
            board.addColonists(
                micro.expected_total - sum(partial["values"]) - board.getUnassignedColonists()
            )
            for i, (target, _) in enumerate(micro.targets[:-1]):
                kind, index = target.split(":")
                index = int(index)
                if kind == "building":
                    item = board.getBuildings().get(index)
                    item.setOccupation(partial["values"][i])
                    mapping[PLACE + i] = J("games.puertorico.actions.OccupyBuilding")(
                        item.buildingType
                    )
                else:
                    item = board.getPlantations().get(
                        index + (len(ours.plantations) if kind == "quarry" else 0)
                    )
                    if partial["values"][i]:
                        item.setOccupied()
                    mapping[PLACE + i] = J("games.puertorico.actions.OccupyPlantation")(item.crop)
        else:
            role = J("games.puertorico.roles.DiscardPhase")(s)
            for i, g in enumerate(Good):
                cg = crop.valueOf(g.name)
                board.harvest(cg, ours.goods[g] - board.getStoresOf(cg))
                if i in partial["bulk"]:
                    board.store(cg)
                mapping[BULK + i] = J("games.puertorico.actions.WarehouseStorage")(cg)
                mapping[SINGLE + i] = J("games.puertorico.actions.DiscardGoodsExcept")(cg)
            if legal == [FINISH]:
                if partial["single"] is not None:
                    mapping[SINGLE + partial["single"]].execute(s)
                action = final_plan(model)
                assert {g.name: int(board.getStoresOf(crop.valueOf(g.name))) for g in Good} == {
                    g.name: dict(action.goods_by_type).get(g, 0) for g in Good
                }
                return 1
        native = list(role._computeAvailableActions(s))
        if legal == [FINISH]:
            action = final_plan(model)
            actual = (
                [int(t.isOccupied()) for t in board.getPlantations()]
                + [int(b.getOccupation()) for b in board.getBuildings()]
                + [int(board.getUnassignedColonists())]
            )
            assert actual == [n for _, n in action.placements]
            return 1
        # Native automatic equivalent choices may collapse to DoNothing.
        if (
            len(legal) == 1
            and len(native) == 1
            and native[0].getClass().getSimpleName() == "DoNothing"
        ):
            return 1
        assert {str(mapping[a]) for a in legal} == {str(a) for a in native}, (
            partial,
            legal,
            [str(a) for a in native],
        )
        heuristic = J("games.puertorico.PuertoRicoActionHeuristic001")()
        for a in legal:
            expected = heuristic.evaluateAction(mapping[a], s)
            assert model.action_value(a) == expected, (
                a,
                str(mapping[a]),
                model.action_value(a),
                expected,
            )
        return 1


def main() -> None:
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    counts = {}
    for dialect, oracle in (
        ("competition", CompetitionOracle(Path(config["competition_reference"]))),
        ("tag", TagOracle(config)),
    ):
        checks = 0
        for seed in range(10):
            env = PuertoRicoEnv()
            env.reset(seed=53000 + seed)
            model = NativeModel(env, dialect)
            rng = random.Random(seed)
            for _ in range(10000):
                if env.done:
                    break
                checks += oracle.check(model)
                model.step_once(rng.choice(model.legal_actions()))
            assert env.done
        counts[dialect] = checks
        storage_checks = 0
        for slots in range(4):
            for amounts in itertools.product(range(3), repeat=3):
                env = PuertoRicoEnv()
                env.reset(seed=1)
                assert env.state is not None
                env.state.current_actor = 0
                player = env.state.players[0]
                player.goods.update(dict(zip(Good, (*amounts, 2, 0), strict=True)))
                if slots & 1:
                    player.buildings.append(BuildingInstance(BuildingKind.SMALL_WAREHOUSE, 1))
                if slots & 2:
                    player.buildings.append(BuildingInstance(BuildingKind.LARGE_WAREHOUSE, 1))
                env.state.pending_decision = DecisionRequest(
                    0, DecisionKind.STORAGE_PLAN, 1, context={"bulk_limit": slots}
                )
                env._micro = None
                stack = [NativeModel(env, dialect)]
                while stack:
                    model = stack.pop()
                    storage_checks += oracle.check(model)
                    for a in model.legal_actions():
                        if a != FINISH:
                            child = model.clone()
                            child.step_once(a)
                            stack.append(child)
        counts[dialect + "_storage_boundaries"] = storage_checks
    print(json.dumps(counts), flush=True)


if __name__ == "__main__":
    main()
