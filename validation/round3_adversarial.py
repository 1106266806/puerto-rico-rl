"""Independent adversarial probes for Acceptance Round 3.

This file intentionally lives outside the product packages.  It does not
patch production state or relax any validation rule; it only constructs
temporary states, submits semantic actions, and records contract failures.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.core.actions import (  # noqa: E402
    ChooseRole,
    SubmitStoragePlan,
)
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES  # noqa: E402
from puerto_rico.core.decisions import DecisionRequest  # noqa: E402
from puerto_rico.core.engine import apply_action, legal_actions, new_game  # noqa: E402
from puerto_rico.core.enums import (  # noqa: E402
    BuildingKind,
    DecisionKind,
    Good,
    InformationMode,
    Phase,
    Role,
)
from puerto_rico.core.errors import GameOverError  # noqa: E402
from puerto_rico.core.model import BuildingInstance, PlayerState  # noqa: E402
from puerto_rico.core.replay import state_hash  # noqa: E402
from puerto_rico.core.scoring import rank_by_player, ranking_groups  # noqa: E402
from puerto_rico.core.visibility import serialize_view  # noqa: E402
from puerto_rico.rl.action_codec import (  # noqa: E402
    MAYOR_CONFIRM_ID,
    MAYOR_SET_BASE,
    MAYOR_VALUE_RANGE,
    STORAGE_CONFIRM_ID,
    STORAGE_SET_BASE,
    ActionCodec,
    MayorAllocationMicroState,
    StorageMicroState,
)
from puerto_rico.rl.observation import POLICY_OBSERVATION_SPEC, policy_observation  # noqa: E402


def _check(name: str, fn: Callable[[], str]) -> dict[str, str]:
    try:
        return {"name": name, "status": "PASS", "detail": fn()}
    except Exception as exc:  # noqa: BLE001 - the audit must retain the failure
        return {"name": name, "status": "FAIL", "detail": f"{type(exc).__name__}: {exc}"}


def _catalog_and_setup() -> str:
    assert len(BUILDING_CATALOG) == 23
    assert sum(spec.quantity for spec in BUILDING_CATALOG.values()) == 49
    assert FOUR_PLAYER_ROLES == (
        Role.SETTLER,
        Role.MAYOR,
        Role.BUILDER,
        Role.CRAFTSMAN,
        Role.TRADER,
        Role.CAPTAIN,
        Role.PROSPECTOR,
    )
    for governor in range(4):
        state = new_game(seed=9000 + governor, governor=governor)
        assert [player.doubloons for player in state.players] == [3, 3, 3, 3]
        assert state.vp_supply == 100
        assert state.colonist_supply == 75
        assert state.colonist_ship == 4
        assert state.quarry_supply == 8
        assert tuple(ship.capacity for ship in state.cargo_ships) == (5, 6, 7)
        assert len(state.face_up_plantations) == 5
    return "49-tile catalog and all four Governor-relative setups"


def _all_legal_actions_execute() -> str:
    checked = 0
    for seed in range(8):
        state = new_game(seed=9100 + seed, governor=None)
        chooser = random.Random(seed + 991)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            assert actions
            for action in actions:
                candidate = copy.deepcopy(state)
                transition = apply_action(candidate, action)
                assert transition.state is candidate
                candidate.validate_basic_invariants()
                checked += 1
            apply_action(state, chooser.choice(actions))
    return f"all {checked} semantic actions from 8 random games executed on cloned states"


def _macro_mask_rejects_every_decodable_false_action() -> str:
    checked_true = 0
    checked_false = 0
    for seed in range(6):
        state = new_game(seed=9200 + seed, governor=0)
        chooser = random.Random(seed + 77)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            expected = {ActionCodec.encode(action) for action in actions}
            mask = ActionCodec.legal_action_mask(state)
            assert {index for index, allowed in enumerate(mask) if allowed} == expected
            for action_id in range(128):
                try:
                    decoded = ActionCodec.decode(action_id, state)
                except ValueError:
                    continue
                if action_id in expected:
                    assert ActionCodec.encode(decoded) == action_id
                    checked_true += 1
                    continue
                candidate = copy.deepcopy(state)
                try:
                    apply_action(candidate, decoded)
                except Exception:  # noqa: BLE001 - rejection is the expected contract
                    checked_false += 1
                else:
                    raise AssertionError(
                        f"false macro id {action_id} accepted as {decoded!r}; seed={seed}"
                    )
            apply_action(state, chooser.choice(actions))
    return f"mask equivalence plus {checked_false} decodable false macro actions rejected"


def _mayor_micro_space() -> str:
    state = new_game(seed=9300, governor=0)
    state.current_role = Role.MAYOR
    state.phase = Phase.MAYOR
    state.phase_context = {"mayor_received": {0: 2}}
    state.players[0].buildings.extend(
        [BuildingInstance(BuildingKind.SMALL_MARKET), BuildingInstance(BuildingKind.HACIENDA)]
    )
    decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.COLONIST_ALLOCATION,
        round_index=1,
        role=Role.MAYOR,
        context={
            "received": 2,
            "targets": (
                ("plantation:0", 1),
                ("building:0", 1),
                ("building:1", 1),
                ("san_juan", 10**9),
            ),
        },
    )
    state.pending_decision = decision
    state.current_actor = 0
    micro = ActionCodec.begin_micro(state, decision)
    assert isinstance(micro, MayorAllocationMicroState)
    assert micro.max_steps == 5
    plans = ((1, 1, 0, 0), (1, 0, 1, 0))
    for plan in plans:
        candidate_state = copy.deepcopy(state)
        candidate_micro = ActionCodec.begin_micro(candidate_state, decision)
        assert isinstance(candidate_micro, MayorAllocationMicroState)
        for index, amount in enumerate(plan):
            action_id = MAYOR_SET_BASE + index * MAYOR_VALUE_RANGE + amount
            assert ActionCodec.micro_action_mask(candidate_micro)[action_id]
            assert ActionCodec.apply_micro_action(candidate_micro, action_id) is None
        assert ActionCodec.micro_action_mask(candidate_micro)[MAYOR_CONFIRM_ID]
        action = ActionCodec.apply_micro_action(candidate_micro, MAYOR_CONFIRM_ID)
        assert action is not None
        apply_action(candidate_state, action)
    assert micro.max_steps <= 26
    return "two distinct legal Mayor plans represented with a finite 5-step micro state"


def _prospector_role() -> str:
    state = new_game(seed=9350, governor=0)
    before = state.players[0].doubloons
    apply_action(state, ChooseRole(Role.PROSPECTOR))
    assert state.players[0].doubloons == before + 1
    assert state.phase is Phase.ROLE_SELECTION
    assert state.current_actor == 1
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_ROLE
    return "Prospector privilege awards exactly one doubloon and advances without another phase"


def _storage_micro_space() -> str:
    state = new_game(seed=9400, governor=0)
    state.current_role = Role.CAPTAIN
    state.phase = Phase.CAPTAIN
    state.phase_context = {"storage_order": [0], "storage_cursor": 0}
    state.players[0].goods[Good.INDIGO] = 2
    state.players[0].goods[Good.SUGAR] = 2
    decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.STORAGE_PLAN,
        round_index=1,
        role=Role.CAPTAIN,
    )
    state.pending_decision = decision
    state.current_actor = 0
    micro = ActionCodec.begin_micro(state, decision)
    assert isinstance(micro, StorageMicroState)
    assert micro.max_steps == 6
    assert len(micro.valid_plans) > 1
    checked = 0
    for plan in micro.valid_plans:
        candidate_state = copy.deepcopy(state)
        candidate_micro = ActionCodec.begin_micro(candidate_state, decision)
        assert isinstance(candidate_micro, StorageMicroState)
        for index, amount in enumerate(plan):
            action_id = STORAGE_SET_BASE + index * 12 + amount
            assert ActionCodec.micro_action_mask(candidate_micro)[action_id]
            assert ActionCodec.apply_micro_action(candidate_micro, action_id) is None
        assert ActionCodec.micro_action_mask(candidate_micro)[STORAGE_CONFIRM_ID]
        action = ActionCodec.apply_micro_action(candidate_micro, STORAGE_CONFIRM_ID)
        assert isinstance(action, SubmitStoragePlan)
        apply_action(candidate_state, action)
        checked += 1
    return f"all {checked} core-valid storage vectors represented in a bounded 6-step micro state"


def _terminal_and_tie_contracts() -> str:
    for seed in range(3):
        state = new_game(seed=9500 + seed, governor=0)
        chooser = random.Random(seed + 123)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            assert actions
            apply_action(state, chooser.choice(actions))
        before = state_hash(state)
        try:
            apply_action(state, ChooseRole(Role.SETTLER))
        except GameOverError:
            pass
        else:
            raise AssertionError("terminal state accepted a normal action")
        assert state_hash(state) == before

    players = [PlayerState(seat=index, name=f"P{index}") for index in range(4)]
    for player in players:
        player.secret_vp = 10
    scores = {index: 10 for index in range(4)}
    assert ranking_groups(players, scores) == [[0, 1, 2, 3]]
    assert rank_by_player(players, scores) == {0: 1, 1: 1, 2: 1, 3: 1}
    return "three terminal rollouts reject post-game actions; exact ties remain joint"


def _information_boundary_and_observation_contract() -> str:
    state = new_game(seed=9600, governor=None)
    state.players[0].secret_vp = 10101
    state.players[1].secret_vp = 20202
    state.players[2].secret_vp = 30303
    state.players[3].secret_vp = 40404
    for viewer in range(4):
        view = serialize_view(state, viewer, InformationMode.RULES_VISIBLE)
        encoded = json.dumps(view, sort_keys=True)
        assert "plantation_deck" not in view
        assert "rng" not in encoded.lower()
        hidden_vp = (10101, 20202, 30303, 40404)
        for absolute_seat, value in enumerate(hidden_vp):
            if absolute_seat != viewer:
                assert str(value) not in encoded
        for player in view["players"]:
            if player["seat"] == viewer:
                assert player["secret_vp"] is not None
            else:
                assert player["secret_vp"] is None
        observation = policy_observation(state, viewer)
        for field, shape in POLICY_OBSERVATION_SPEC.shapes.items():
            assert observation[field].shape == shape
            assert str(observation[field].dtype) == POLICY_OBSERVATION_SPEC.dtypes[field]
        assert observation["players"][0, 2] == state.players[viewer].secret_vp
        assert observation["players"][1:, 2].tolist() == [-1, -1, -1]
        assert not any(
            value in observation["players"].tolist()
            for value in (10101, 20202, 30303, 40404)
            if value != state.players[viewer].secret_vp
        )
    debug = serialize_view(state, 0, InformationMode.OMNISCIENT_DEBUG)
    assert debug["debug_label"] == "DEBUG / OMNISCIENT"
    assert "plantation_deck" in debug
    return "four normal views and fixed NumPy observations hide opponent VP/deck/RNG"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--probe",
        choices=(
            "all",
            "catalog",
            "legal",
            "macro",
            "mayor",
            "prospector",
            "storage",
            "terminal",
            "information",
        ),
        default="all",
    )
    args = parser.parse_args()
    probes_by_name: dict[str, tuple[str, Callable[[], str]]] = {
        "catalog": ("catalog and setup", _catalog_and_setup),
        "legal": ("all semantic legal actions execute", _all_legal_actions_execute),
        "macro": (
            "macro mask rejects false actions",
            _macro_mask_rejects_every_decodable_false_action,
        ),
        "mayor": ("Mayor bounded micro strategy space", _mayor_micro_space),
        "prospector": ("Prospector role", _prospector_role),
        "storage": ("Captain storage bounded micro strategy space", _storage_micro_space),
        "terminal": ("terminal and exact-tie contracts", _terminal_and_tie_contracts),
        "information": (
            "information and policy observation boundary",
            _information_boundary_and_observation_contract,
        ),
    }
    probes = (
        list(probes_by_name.values())
        if args.probe == "all"
        else [probes_by_name[args.probe]]
    )
    results = [_check(name, probe) for name, probe in probes]
    counts = {
        status: sum(item["status"] == status for item in results)
        for status in ("PASS", "FAIL")
    }
    print(json.dumps({"results": results, "counts": counts}, ensure_ascii=False, indent=2))
    return 0 if counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
