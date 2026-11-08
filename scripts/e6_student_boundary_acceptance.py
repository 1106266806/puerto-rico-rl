"""Preregistered synthetic G0 building/production boundaries; no sampled games."""

# ruff: noqa: E402 -- standalone engineering probe bootstrap.
from __future__ import annotations

import copy
import json
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline
from experiment_ops.native import controller_lock, register

from puerto_rico.core.actions import BuildBuilding, ChoosePlantation, ChooseRole, ProduceGoods
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import Good, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.rl import expert_pool_p2_state as full
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_pool_credit_train import Resources
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_student_rev02_ops as ops
from scripts import e6_student_state as delta
from scripts.e6_student_digest import typed_digest
from scripts.e6_student_query import seed
from scripts.e6_student_query_v2 import SemanticQuery
from scripts.p2_transactions import fingerprint

CASES = (
    "hacienda_regular",
    "hacienda_last_space",
    "hospice_supply",
    "hospice_ship",
    "university_supply",
    "university_ship",
    "craftsman_production",
    "craftsman_bonus",
)


def conservation(state) -> None:
    state.validate_basic_invariants()
    if state.colonist_supply + state.total_colonists_in_play != 79:
        raise ValueError("fixture colonist conservation")
    for kind, spec in BUILDING_CATALOG.items():
        count = state.building_supply[kind] + sum(
            b.kind == kind for p in state.players for b in p.buildings
        )
        if count != spec.quantity:
            raise ValueError("fixture building conservation")
    for good, spec in GOODS_CATALOG.items():
        count = (
            state.goods_supply[good]
            + sum(p.goods[good] for p in state.players)
            + state.trading_house.count(good)
            + sum(ship.load for ship in state.cargo_ships if ship.good == good)
        )
        if count != spec.supply:
            raise ValueError("fixture goods conservation")


def fixture(name: str):
    if name not in CASES:
        raise ValueError("unregistered synthetic G0 boundary")
    env = PuertoRicoEnv()
    env.state = new_game(seed=seed("Q", "boundary-fixture", name), governor=0)
    state, player = env.state, env.state.players[0]

    def building(kind):
        player.buildings.append(BuildingInstance(kind, colonists=1))
        state.building_supply[kind] -= 1
        state.colonist_supply -= 1

    if name.startswith("hacienda"):
        building(B.HACIENDA)
        building(B.HOSPICE)
        if name.endswith("last_space"):
            while player.island_spaces_used < 11:
                player.plantations.append(IslandTile(state.plantation_deck.pop()))
        apply_action(state, ChooseRole(Role.SETTLER))
        expected = D.HACIENDA_OPTION
    elif name.startswith("hospice"):
        building(B.HOSPICE)
        if name.endswith("ship"):
            state.players[1].san_juan_colonists += state.colonist_supply
            state.colonist_supply = 0
        apply_action(state, ChooseRole(Role.SETTLER))
        apply_action(state, ChoosePlantation(market_index=0))
        expected = D.HOSPICE_OPTION
    elif name.startswith("university"):
        building(B.UNIVERSITY)
        player.doubloons = 20
        if name.endswith("ship"):
            state.players[1].san_juan_colonists += state.colonist_supply
            state.colonist_supply = 0
        apply_action(state, ChooseRole(Role.BUILDER))
        apply_action(state, BuildBuilding(B.SMALL_MARKET))
        expected = D.UNIVERSITY_OPTION
    else:
        building(B.SMALL_INDIGO_PLANT)
        player.plantations[0].colonists = 1
        state.colonist_supply -= 1
        state.plantation_deck.remove(PlantationType.CORN)
        player.plantations.append(IslandTile(PlantationType.CORN, colonists=1))
        state.colonist_supply -= 1
        for good, remaining in ((Good.CORN, 1), (Good.INDIGO, 2)):
            state.players[1].goods[good] += state.goods_supply[good] - remaining
            state.goods_supply[good] = remaining
        apply_action(state, ChooseRole(Role.CRAFTSMAN))
        expected = D.CHOOSE_CRAFTSMAN_PRODUCTION
        if name.endswith("bonus"):
            apply_action(state, ProduceGoods())
            while state.pending_decision.actor != 0:
                apply_action(state, legal_actions(state, state.pending_decision.actor)[0])
            expected = D.CHOOSE_CRAFTSMAN_BONUS_GOOD
    if state.pending_decision.kind != expected or env.agent_selection != 0:
        raise ValueError("synthetic fixture did not reach its registered decision")
    conservation(state)
    return env


def audited_peek(query, env, lease, name):
    try:
        return query.peek(env, lease.check)
    except BaseException as error:
        digest = ops.save(
            name + "_failure.pkl.gz",
            dict(
                error=repr(error), environment=pickle.dumps(env, protocol=5), query=query.snapshot()
            ),
        )
        ops.put(
            name + "_failure.json",
            dict(error=repr(error), sha256=digest, formal_updates=0, ppo_updates=0, synthetic=True),
        )
        raise


def main(attempt=0) -> None:
    if type(attempt) is not int or attempt not in range(10):
        raise ValueError("synthetic boundary attempt limit")
    register(ops.CONTROL / "boundary_acceptance")
    ops.freeze_check()
    # These independent teacher probes remain useful when the separately
    # frozen private overfit gate fails. They never admit G1 or learning.
    for name in (
        "qualification/student_complete.json",
        "qualification/coverage.json",
        "qualification/probes.json",
        "qualification/entry_safety.json",
    ):
        if ops.get(name)["status"] != "PASS":
            raise ValueError("base teacher G0 prerequisite is incomplete")
    prefix = f"qualification/boundaries/attempt{attempt:02}"
    ops.put(
        prefix + "/plan.json",
        dict(
            cases=list(CASES),
            synthetic=True,
            new_sampled_games=0,
            maximum_queries=16,
            accepted_native_state_equivalence=True,
            alternate_rejection_contract=True,
            source_freeze=ops.authority_sha("freeze"),
            scientific_budgets_unchanged=True,
        ),
    )
    lease, resource = Deadline(ops.cutoff("07:30") - 120, 300), Resources("cpu")
    evidence = []
    with controller_lock(ops.CONTROL / "boundary_acceptance"):
        for name in CASES:
            lease.check()
            resource.check()
            env = fixture(name)
            native_env = pickle.loads(pickle.dumps(env, protocol=5))
            initial_seed = seed("Q", "boundary-teacher", name)
            native = FrozenExpert(ops.EXPERT_BACKUP, "E6", initial_seed, 0)
            State.compact(native)
            query = SemanticQuery(ops.EXPERT_BACKUP, 0, initial_seed)
            native.notify(native_env.state)
            query.notify(env.state)
            base = query.snapshot()
            base_env = pickle.dumps(env, protocol=5)
            suggestion = audited_peek(query, env, lease, prefix + "/" + name)
            if query.peek(env) != suggestion:
                raise ValueError("synthetic repeated peek differs")
            steps = []
            while True:
                action = native.act_env(native_env)
                steps.append(action)
                *_, info = native_env.step(action)
                if not info["micro_step"]:
                    break
            if steps != [r["action"] for r in suggestion["micro"]]:
                raise ValueError("synthetic native/query plan differs")
            for row in suggestion["micro"]:
                env.step(row["action"])
            query.resolve(env, suggestion["uid"])
            if state_hash(env.state) != state_hash(native_env.state) or typed_digest(
                full.capture(native)
            ) != typed_digest(delta.expand(delta.capture(query.observer))):
                raise ValueError("synthetic complete native state differs")
            conservation(env.state)
            alternatives = [
                a
                for a in legal_actions(pickle.loads(base_env).state, 0)
                if action_to_dict(a) != suggestion["action"]
            ]
            rejected = False
            if alternatives:
                alternate = pickle.loads(base_env)
                query.restore(copy.deepcopy(base))
                suggestion = audited_peek(
                    query, alternate, lease, prefix + "/" + name + "_alternate"
                )
                # These optional boundaries have single semantic codec actions.
                alternate.step(alternate.codec.encode(alternatives[0]))
                if query.resolve(alternate, suggestion["uid"])["accepted"]:
                    raise ValueError("synthetic alternative was mistaken for adoption")
                conservation(alternate.state)
                rejected = True
            evidence.append(
                dict(
                    case=name,
                    native_equal=True,
                    alternative_rejected=rejected,
                    accepted_action=action_to_dict(native_env._last_action),
                )
            )
        # Detect label ambiguity at exactly the student's semantic-start input.
        inputs, ambiguous = {}, []
        for row in ops.get("qualification/student_complete.json")["paths"]:
            value = ops.load(row["payload"], row["sha256"])
            for label in value["candidates"]:
                first = label["steps"][0]
                key = fingerprint((first["entities"], first["padding"], first["mask"]))
                action = json.dumps(label["action"], sort_keys=True)
                if key in inputs and inputs[key][0] != action:
                    ambiguous.append(
                        dict(input_sha256=key, first_uid=inputs[key][1], different_uid=label["uid"])
                    )
                else:
                    inputs[key] = (action, label["uid"])
        ops.put(
            "qualification/boundary_acceptance.json",
            dict(
                status="PASS",
                evidence=evidence,
                new_sampled_games=0,
                formal_updates=0,
                ppo_updates=0,
                ambiguous_student_inputs=ambiguous,
                teacher_input="Filtered public view, own VP, public events and native boundary DNA",
                student_input="expert-pool-p2-observation-v1: 192x32 entities, no event history",
                no_memory_or_features_added=True,
                source_freeze=ops.authority_sha("freeze"),
                plan=prefix + "/plan.json",
            ),
        )


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) == 2 else 0)
