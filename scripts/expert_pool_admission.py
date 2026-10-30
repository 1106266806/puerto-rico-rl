"""Post-run technical fixtures; never changes frozen policy or experiment results."""

from __future__ import annotations

import hashlib
import pickle
from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseRole,
    ProduceGoods,
    ShipGoods,
    UseWharf,
)
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.expert_pool_p0p1 import conserved

PRIMARY = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01")
TRAIN = ("s0M", "s1M", "s2M", "E6", "E1973", "E1996", "E1910")
RESERVED = ("E59", "E469", "E1611", "E1239")


def add_building(env: PuertoRicoEnv, seat: int, kind: BuildingKind) -> None:
    assert env.state is not None
    env.state.players[seat].buildings.append(BuildingInstance(kind, colonists=1))
    env.state.building_supply[kind] -= 1
    env.state.colonist_supply -= 1


def give_goods(env: PuertoRicoEnv, seat: int, good: Good, amount: int) -> None:
    assert env.state is not None
    env.state.players[seat].goods[good] += amount
    env.state.goods_supply[good] -= amount


def step(env: PuertoRicoEnv, action: Any) -> None:
    env.step(ActionCodec.encode(action))
    assert env.state is not None
    conserved(env.state)


def fixture(name: str, seat: int) -> PuertoRicoEnv:
    """Build resource-balanced golden boards, then use legal engine transitions."""
    env = PuertoRicoEnv()
    chooser = (seat + 1) % 4 if name in ("wharf", "storage") else seat
    env.state = new_game(seed=9103500 + seat, governor=chooser)
    if name == "hacienda":
        add_building(env, seat, BuildingKind.HACIENDA)
        step(env, ChooseRole(Role.SETTLER))
    elif name == "university":
        add_building(env, seat, BuildingKind.UNIVERSITY)
        env.state.players[seat].doubloons = 20
        step(env, ChooseRole(Role.BUILDER))
        step(env, BuildBuilding(BuildingKind.SMALL_MARKET))
    elif name == "bonus":
        env.state.plantation_deck.remove(PlantationType.CORN)
        env.state.players[seat].plantations.append(IslandTile(PlantationType.CORN, 1))
        env.state.colonist_supply -= 1
        step(env, ChooseRole(Role.CRAFTSMAN))
        step(env, ProduceGoods())
    elif name == "mayor":
        step(env, ChooseRole(Role.MAYOR))
    elif name in ("wharf", "storage"):
        if name == "wharf":
            add_building(env, seat, BuildingKind.WHARF)
        give_goods(env, seat, Good.CORN, 2)
        if name == "storage":
            give_goods(env, seat, Good.SUGAR, 1)
        give_goods(env, chooser, Good.CORN, 7)
        give_goods(env, (chooser + 1) % 4, Good.SUGAR, 6)
        give_goods(env, (chooser + 2) % 4, Good.INDIGO, 5)
        step(env, ChooseRole(Role.CAPTAIN))
        step(env, ShipGoods(Good.CORN, 2))
        step(env, ShipGoods(Good.SUGAR, 1))
        step(env, ShipGoods(Good.INDIGO, 0))
    elif name != "role":
        raise ValueError(name)
    assert env.agent_selection == seat
    conserved(env.state)
    return env


def exercise(policy_id: str, name: str, seat: int) -> dict[str, Any]:
    env = fixture(name, seat)
    assert env.state is not None and env.state.pending_decision is not None
    expert = FrozenExpert(PRIMARY, policy_id, seed=410000 + seat, seat=seat)
    expert.notify(env.state)
    kind = env.state.pending_decision.kind.value
    mask = env.action_mask()
    action = expert.act_env(env)
    assert mask[action]
    if name == "wharf":
        assert isinstance(ActionCodec.decode(action), UseWharf)
    env.step(action)
    conserved(env.state)
    return {
        "policy_id": policy_id,
        "fixture": name,
        "seat": seat,
        "kind": kind,
        "action": action,
        "legal": True,
        "post_state_hash": state_hash(env.state),
    }


def cold_restore(policy_id: str, name: str, seat: int) -> dict[str, Any]:
    env = fixture(name, seat)
    expert = FrozenExpert(PRIMARY, policy_id, seed=410100 + seat, seat=seat)
    first = expert.act_env(env)
    env.step(first)
    assert env._micro is not None and env._micro.index == 1
    snapshot = expert.snapshot()
    serialized = pickle.dumps(env, protocol=5)
    restored_env = pickle.loads(serialized)
    restored = FrozenExpert(BACKUP, policy_id, seed=419999, seat=seat)
    restored.restore(snapshot)
    actions = []
    for _ in range(env._micro.max_steps):
        left = expert.act_env(env)
        right = restored.act_env(restored_env)
        assert left == right
        actions.append(left)
        _, _, _, _, info = env.step(left)
        restored_env.step(right)
        assert state_hash(env.state) == state_hash(restored_env.state)
        if not info["micro_step"]:
            break
    else:
        raise AssertionError("micro plan failed to finish within its bound")
    conserved(env.state)
    assert expert.snapshot() == restored.snapshot()
    return {
        "policy_id": policy_id,
        "fixture": name,
        "seat": seat,
        "checkpoint_sha256": hashlib.sha256(serialized).hexdigest(),
        "actions": actions,
        "cold_policy_loaded_from_backup": True,
        "final_state_hash": state_hash(env.state),
    }


def hidden_invariance(policy_id: str, seat: int) -> dict[str, Any]:
    env = fixture("role", seat)
    assert env.state is not None
    expert = FrozenExpert(PRIMARY, policy_id, seed=410200 + seat, seat=seat)
    expert.notify(env.state)
    snapshot = expert.snapshot()
    action = expert.act_env(env)
    expert.restore(snapshot)
    # Debug perturbation tests direct-field isolation, not reachability of this altered board.
    env.state.plantation_deck.reverse()
    env.state.players[(seat + 1) % 4].secret_vp += 17
    assert expert.act_env(env) == action
    return {"policy_id": policy_id, "seat": seat, "action": action, "hidden_fields_invariant": True}
