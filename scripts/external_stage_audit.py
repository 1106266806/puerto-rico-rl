"""Read-only upstream differential audit for non-composite action heuristics."""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.core import actions as a
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import action_from_dict
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_native_conformance import CompetitionOracle, TagOracle, building_name
from scripts.external_search_bridge import determinize, load_competition_agent
from scripts.external_stage_model import StageModel
from scripts.external_stage_policy import timed_agent


def tag_state(oracle: TagOracle, env: PuertoRicoEnv) -> Any:
    J = oracle.J
    s = J("games.puertorico.PuertoRicoGameState")(J("games.puertorico.PuertoRicoParameters")(), 4)
    J("games.puertorico.PuertoRicoForwardModel")().setup(s)
    assert env.state is not None
    p = env.state.players[env.agent_selection]
    board = s.getPlayerBoard(0)
    board.getPlantations().clear()
    board.getBuildings().clear()
    crop = J("games.puertorico.PuertoRicoConstants$Crop")
    bt = J("games.puertorico.PuertoRicoConstants$BuildingType")
    for tile in p.plantations + p.quarries:
        t = J("games.puertorico.components.Plantation")(crop.valueOf(tile.kind.name))
        if tile.colonists:
            t.setOccupied()
        board.getPlantations().add(t)
    for building in p.buildings:
        b = J("games.puertorico.components.Building").instantiate(
            bt.valueOf(building_name(building.kind, "tag"))
        )
        b.setOccupation(building.colonists)
        board.getBuildings().add(b)
    s.changeDoubloons(0, p.doubloons - s.getDoubloons(0))
    for g in Good:
        cg = crop.valueOf(g.name)
        board.harvest(cg, p.goods[g] - board.getStoresOf(cg))
    market_field = s.getClass().getDeclaredField("soldInMarket")
    market_field.setAccessible(True)
    market = market_field.get(s)
    for g in env.state.trading_house:
        market.add(crop.valueOf(g.name))
    field = s.getClass().getDeclaredField("moneyOnRoles")
    field.setAccessible(True)
    money = field.get(s)
    for role, coins in env.state.role_bonuses.items():
        money.put(
            J("games.puertorico.PuertoRicoConstants$Role").valueOf(role.name),
            J("java.lang.Integer")(coins),
        )
    field = J("core.AbstractGameState").class_.getDeclaredField("roundCounter")
    field.setAccessible(True)
    field.setInt(s, env.state.round_index - 1)
    return s


def run(config: dict[str, Any]) -> dict[str, Any]:
    # The observational wrapper must not change an identical one-iteration search.
    env = PuertoRicoEnv()
    env.reset(seed=413)
    model = StageModel(determinize(env, 17))
    mask = np.asarray(env.action_mask())
    upstream = load_competition_agent(Path(config["competition_source"]))(
        num_simulations=1, max_rollout_depth=40, seed=14
    )
    instrumented = timed_agent(Path(config["competition_source"]))(
        num_simulations=1, max_rollout_depth=40, seed=14
    )
    upstream.on_game_start(model)
    instrumented.on_game_start(model)
    instrumented.deadline = 0
    assert upstream.act(np.empty(0), mask) == instrumented.act(np.empty(0), mask)
    assert instrumented.completed_iterations == 1
    assert instrumented.rollout_stats["rollouts"] == 1
    native = CompetitionOracle(Path(config["competition_reference"]))
    game = native.engine.PuertoRicoGame(4, rng=random.Random(5))
    game.active_role_player = 0
    game.players[0].island_board = [
        native.components.IslandTile(native.constants.TileType.CORN_PLANTATION, True)
    ]
    before = game.players[0].goods[native.constants.Good.CORN]
    game._execute_craftsman_production()
    assert game.players[0].goods[native.constants.Good.CORN] == before + 1
    tag = TagOracle(config)
    J = tag.J
    crop = J("games.puertorico.PuertoRicoConstants$Crop")
    bt = J("games.puertorico.PuertoRicoConstants$BuildingType")
    native_h = J("games.puertorico.PuertoRicoActionHeuristic001")()
    counts: Counter[str] = Counter()
    rng = random.Random(631)
    for case in range(24):
        env = PuertoRicoEnv()
        env.reset(seed=case)
        assert env.state is not None
        env.state.current_actor = 0
        env.state.pending_decision = DecisionRequest(0, DecisionKind.CHOOSE_ROLE, 1)
        env.state.round_index = case + 1
        p = env.state.players[0]
        p.doubloons = case
        p.plantations = [
            IslandTile(t, rng.randrange(2))
            for t in list(PlantationType)
            if t != PlantationType.QUARRY
        ]
        p.quarries = [IslandTile(PlantationType.QUARRY, case % 2)]
        p.buildings = [
            BuildingInstance(b, rng.randrange(BUILDING_CATALOG[b].colonist_slots + 1))
            for b in rng.sample(list(BuildingKind), 4)
        ]
        p.goods.update({g: rng.randrange(4) for g in Good})
        env.state.trading_house[:] = rng.sample(list(Good), case % 4)
        env.state.role_bonuses.update({r: rng.randrange(5) for r in Role})
        state = tag_state(tag, env)
        model = StageModel(env, "tag")
        pairs: list[tuple[Any, Any]] = []
        for role in Role:
            pairs.append(
                (
                    a.ChooseRole(role),
                    J("games.puertorico.actions.SelectRole")(
                        J("games.puertorico.PuertoRicoConstants$Role").valueOf(role.name)
                    ),
                )
            )
        for building in BuildingKind:
            pairs.append(
                (
                    a.BuildBuilding(building),
                    J("games.puertorico.actions.Build")(bt.valueOf(building_name(building, "tag"))),
                )
            )
        for i, tile in enumerate(env.state.face_up_plantations):
            pairs.append(
                (
                    a.ChoosePlantation(market_index=i),
                    J("games.puertorico.actions.DrawPlantation")(crop.valueOf(tile.name)),
                )
            )
        pairs.append(
            (a.ChoosePlantation(take_quarry=True), J("games.puertorico.actions.BuildQuarry")())
        )
        pairs.append((a.UseHacienda(), J("games.puertorico.actions.DrawPlantation")()))
        for g in Good:
            pairs.append(
                (
                    a.ChooseCraftsmanBonusGood(g),
                    J("games.puertorico.actions.GainCrop")(crop.valueOf(g.name), 1),
                )
            )
            market_bonus = int(
                any(b.kind == BuildingKind.SMALL_MARKET and b.colonists for b in p.buildings)
            ) + 2 * int(
                any(b.kind == BuildingKind.LARGE_MARKET and b.colonists for b in p.buildings)
            )
            pairs.append(
                (
                    a.SellGood(g),
                    J("games.puertorico.actions.Sell")(
                        crop.valueOf(g.name), GOODS_CATALOG[g].trading_price + market_bonus
                    ),
                )
            )
            pairs.append(
                (
                    a.ShipGoods(g, 0),
                    J("games.puertorico.actions.ShipCargo")(
                        crop.valueOf(g.name), 0, min(p.goods[g], 5)
                    ),
                )
            )
            pairs.append(
                (
                    a.UseWharf(g),
                    J("games.puertorico.actions.ShipCargo")(crop.valueOf(g.name), 10, p.goods[g]),
                )
            )
        for action, reference in pairs:
            expected = native_h.evaluateAction(reference, state)
            actual = model.action_value(env.codec.encode(action))
            assert actual == expected, (
                case,
                action,
                actual,
                expected,
                list(state.getMarket()),
                env.state.trading_house,
                dict(state.getPlayerBoard(0).getStores()),
                p.goods,
            )
            counts[type(action).__name__] += 1
    # Execute actual binary production, rather than infer it from source master.
    env = PuertoRicoEnv()
    env.reset(seed=1)
    assert env.state is not None
    env.state.current_actor = 0
    env.state.players[0].plantations = [IslandTile(PlantationType.CORN, 1)]
    state = tag_state(tag, env)
    before = state.getStoresOf(0, crop.CORN)
    craftsman = J("games.puertorico.roles.Craftsman")(state)
    craftsman.startNewPhase(state)
    assert state.getStoresOf(0, crop.CORN) == before + 1
    assert all(
        str(x.getClass().getSimpleName()) == "GainCrop"
        for x in craftsman._computeAvailableActions(state)
    )
    env.state.players[0].buildings = [BuildingInstance(BuildingKind.UNIVERSITY, 1)]
    state = tag_state(tag, env)
    J("games.puertorico.actions.Build")(bt.SMALL_MARKET, 0).execute(state)
    assert (
        next(
            b for b in state.getPlayerBoard(0).getBuildings() if b.buildingType == bt.SMALL_MARKET
        ).getOccupation()
        == 1
    )
    env.state.players[0].buildings = [BuildingInstance(BuildingKind.HOSPICE, 1)]
    state = tag_state(tag, env)
    state.getAvailablePlantations().add(J("games.puertorico.components.Plantation")(crop.CORN))
    J("games.puertorico.actions.DrawPlantation")(crop.CORN).execute(state)
    assert list(state.getPlayerBoard(0).getPlantations())[-1].isOccupied()
    # Preserve our legal maximum-load rule even where the upstream binary differs.
    state = tag_state(tag, env)
    state.getPlayerBoard(0).harvest(crop.CORN, 7)
    ships = [
        x
        for x in J("games.puertorico.roles.Captain")(state)._computeAvailableActions(state)
        if str(x.getClass().getSimpleName()) == "ShipCargo" and x.cargo == crop.CORN
    ]
    native_ship_amounts = sorted(int(x.amountToShip) for x in ships)
    abandoned: Counter[str] = Counter()
    for path in Path(config["prior_results"]).glob("[0-3]_[01].json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        core = new_game(seed=data["seed"])
        for payload in data["actions"]:
            action = action_from_dict(payload)
            decision = core.pending_decision
            assert decision is not None
            if decision.kind == DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
                key = f"{data['native']}:{data['order'][decision.actor]}:{type(action).__name__}"
                abandoned[key] += 1
            apply_action(core, action)
    return {
        "native_auto_production": {"competition": True, "tag_v4": True},
        "one_iteration_instrumentation_matches_original": True,
        "tag_binary_auto_benefits": {"craftsman_bonus": True, "university": True, "hospice": True},
        "tag_native_corn_seven_load_options": native_ship_amounts,
        "tag_heuristic_matches": dict(counts),
        "prior_production_choices": dict(abandoned),
    }


if __name__ == "__main__":
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))), flush=True)
