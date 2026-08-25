"""Independent acceptance probes for the Puerto Rico project.

This module is deliberately outside the product packages.  It records both
passing evidence and expected contract violations; it is not a replacement
for the product test suite and it does not patch product state permanently.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

sys.path.insert(0, str(SRC))

from puerto_rico.core.actions import (  # noqa: E402
    ChooseRole,
    PassOptionalAction,
    ShipGoods,
    UseWharf,
)
from puerto_rico.core.catalog import (  # noqa: E402
    BUILDING_CATALOG,
    FOUR_PLAYER_ROLES,
    GOODS_CATALOG,
    PLANTATION_COUNTS,
)
from puerto_rico.core.decisions import DecisionRequest  # noqa: E402
from puerto_rico.core.engine import apply_action, legal_actions, new_game  # noqa: E402
from puerto_rico.core.enums import (  # noqa: E402
    BuildingCategory,
    BuildingKind,
    DecisionKind,
    Good,
    InformationMode,
    Phase,
    PlantationType,
    Role,
)
from puerto_rico.core.events import VictoryPointsEarned  # noqa: E402
from puerto_rico.core.model import BuildingInstance  # noqa: E402
from puerto_rico.core.replay import Replay, state_hash  # noqa: E402
from puerto_rico.core.scoring import large_building_bonus  # noqa: E402
from puerto_rico.core.visibility import serialize_view  # noqa: E402
from puerto_rico.rl.action_codec import (  # noqa: E402
    ACTION_SPACE_SIZE,
    ActionCodec,
)
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.observation import observe  # noqa: E402

Result = dict[str, Any]


def _check(name: str, fn: Callable[[], Any], results: list[Result]) -> None:
    try:
        detail = fn()
    except Exception as exc:  # noqa: BLE001 - an audit records failures rather than hiding them
        results.append(
            {
                "name": name,
                "status": "FAIL",
                "detail": f"{type(exc).__name__}: {exc}",
            }
        )
    else:
        results.append({"name": name, "status": "PASS", "detail": detail or "ok"})


def _finding(name: str, fn: Callable[[], Any], results: list[Result]) -> None:
    """Run a probe whose assertion describes the required contract.

    A failed assertion is reported as FINDING instead of making the audit
    process stop, so later independent areas still run.
    """

    try:
        detail = fn()
    except Exception as exc:  # noqa: BLE001 - findings are first-class output
        results.append(
            {
                "name": name,
                "status": "FINDING",
                "detail": f"{type(exc).__name__}: {exc}",
            }
        )
    else:
        results.append({"name": name, "status": "PASS", "detail": detail or "ok"})


def _assert_raises(fn: Callable[[], Any], expected: type[BaseException] = Exception) -> None:
    try:
        fn()
    except expected:
        return
    raise AssertionError(f"expected {expected.__name__}")


def _captain_state() -> Any:
    state = new_game(seed=701, governor=0)
    state.current_role = Role.CAPTAIN
    state.phase = Phase.CAPTAIN
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_SHIPMENT,
        round_index=1,
        role=Role.CAPTAIN,
    )
    return state


def _static_catalog_probe() -> str:
    assert len(BUILDING_CATALOG) == 23
    assert sum(spec.quantity for spec in BUILDING_CATALOG.values()) == 49
    assert sum(
        spec.quantity
        for spec in BUILDING_CATALOG.values()
        if spec.category is BuildingCategory.PRODUCTION
    ) == 20
    assert sum(
        spec.quantity
        for spec in BUILDING_CATALOG.values()
        if spec.category is BuildingCategory.SMALL_VIOLET
    ) == 24
    assert sum(
        spec.quantity
        for spec in BUILDING_CATALOG.values()
        if spec.category is BuildingCategory.LARGE_VIOLET
    ) == 5
    production = {
        kind.value: (
            spec.cost,
            spec.vp,
            spec.quantity,
            spec.colonist_slots,
            spec.production_capacity,
        )
        for kind, spec in BUILDING_CATALOG.items()
        if spec.category is BuildingCategory.PRODUCTION
    }
    expected = {
        "small_indigo_plant": (1, 1, 4, 1, 1),
        "large_indigo_plant": (3, 2, 3, 3, 3),
        "small_sugar_mill": (2, 1, 4, 1, 1),
        "large_sugar_mill": (4, 2, 3, 3, 3),
        "tobacco_storage": (5, 3, 3, 3, 3),
        "coffee_roaster": (6, 3, 3, 2, 2),
    }
    assert production == expected
    assert sum(spec.supply for spec in GOODS_CATALOG.values()) == 50
    return "49 tiles / 20 production / 24 small violet / 5 large violet"


def _setup_probe() -> str:
    for governor in range(4):
        state = new_game(seed=702, governor=governor)
        assert len(state.players) == 4
        assert [player.doubloons for player in state.players] == [3] * 4
        expected = [
            PlantationType.INDIGO,
            PlantationType.INDIGO,
            PlantationType.CORN,
            PlantationType.CORN,
        ]
        for offset, plantation in enumerate(expected):
            seat = (governor + offset) % 4
            assert state.players[seat].plantation_types == (plantation,)
        assert state.vp_supply == 100
        assert state.colonist_supply == 75
        assert state.colonist_ship == 4
        assert state.quarry_supply == 8
        assert tuple(ship.capacity for ship in state.cargo_ships) == (5, 6, 7)
        assert len(state.face_up_plantations) == 5
        assert state.role_cards == FOUR_PLAYER_ROLES
    return "setup verified for all four governor seats"


def _settler_market_cleanup_probe() -> str:
    state = new_game(seed=703, governor=0)
    before_market = tuple(state.face_up_plantations)
    before_deck_size = len(state.plantation_deck)
    apply_action(state, ChooseRole(Role.SETTLER))
    for _ in range(4):
        assert state.pending_decision is not None
        assert PassOptionalAction() in legal_actions(state, state.pending_decision.actor)
        apply_action(state, PassOptionalAction())
    assert len(state.face_up_plantations) == min(5, before_deck_size + len(before_market)), (
        f"market size={len(state.face_up_plantations)}"
    )
    assert set(before_market).issubset(set(state.plantation_discard)), (
        f"discard={state.plantation_discard} before={before_market}"
    )
    assert len(state.plantation_deck) == before_deck_size - len(state.face_up_plantations), (
        f"deck before={before_deck_size} after={len(state.plantation_deck)}"
    )
    return "untaken market tiles discarded and market refilled"


def _mayor_privilege_probe() -> str:
    state = new_game(seed=704, governor=0)
    apply_action(state, ChooseRole(Role.MAYOR))
    received = state.phase_context["mayor_received"]
    assert state.colonist_supply == 74, f"supply={state.colonist_supply}"
    assert state.colonist_ship == 0, f"ship={state.colonist_ship}"
    assert received == {0: 2, 1: 1, 2: 1, 3: 1}, f"received={received}"
    assert sum(received.values()) == 5, f"total received={sum(received.values())}"
    return "Mayor privilege consumes one supply colonist; ship distributes one clockwise"


def _captain_adversarial_probe() -> str:
    passed: list[str] = []
    failed: list[str] = []

    def run_case(name: str, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - retain every case result
            failed.append(f"{name}: {type(exc).__name__}: {exc}")
        else:
            passed.append(name)

    def forced_shipment() -> None:
        state = _captain_state()
        state.players[0].goods[Good.INDIGO] = 1
        assert PassOptionalAction() not in legal_actions(state, 0), "pass was offered"

    def tied_empty_ships() -> None:
        state = _captain_state()
        state.players[0].goods[Good.INDIGO] = 3
        ids = {
            action.ship_id
            for action in legal_actions(state, 0)
            if isinstance(action, ShipGoods)
        }
        assert ids == {0, 1, 2}, f"tied empty ship ids={ids}"

    def largest_load_without_leaving_goods() -> None:
        state = _captain_state()
        state.players[0].goods[Good.INDIGO] = 6
        ids = {
            action.ship_id
            for action in legal_actions(state, 0)
            if isinstance(action, ShipGoods)
        }
        assert ids == {1, 2}, f"six goods ship ids={ids}"

    def reuse_existing_goods_ship() -> None:
        state = _captain_state()
        state.cargo_ships[0].good = Good.INDIGO
        state.cargo_ships[0].load = 2
        state.players[0].goods[Good.INDIGO] = 4
        actions = [action for action in legal_actions(state, 0) if isinstance(action, ShipGoods)]
        assert actions == [ShipGoods(Good.INDIGO, 0)], f"existing ship actions={actions}"

    def no_duplicate_physical_goods_type() -> None:
        state = _captain_state()
        state.cargo_ships[0].good = Good.INDIGO
        state.cargo_ships[0].load = 2
        state.players[0].goods[Good.INDIGO] = 4
        assert all(
            not (isinstance(action, ShipGoods) and action.ship_id != 0)
            for action in legal_actions(state, 0)
        )

    def wharf_when_physical_ships_blocked() -> None:
        state = _captain_state()
        state.players[0].buildings.append(BuildingInstance(BuildingKind.WHARF, colonists=1))
        for ship, good in zip(
            state.cargo_ships, (Good.CORN, Good.SUGAR, Good.TOBACCO), strict=True
        ):
            ship.good = good
            ship.load = ship.capacity
        state.players[0].goods[Good.INDIGO] = 3
        assert UseWharf(Good.INDIGO) in legal_actions(state, 0)

    def harbor_per_shipment_action() -> None:
        state = _captain_state()
        state.players[0].buildings.append(BuildingInstance(BuildingKind.HARBOR, colonists=1))
        state.phase_context["chooser"] = 1
        state.players[0].goods[Good.INDIGO] = 1
        transition = apply_action(state, ShipGoods(Good.INDIGO, 2))
        vp_events = [event for event in transition.events if isinstance(event, VictoryPointsEarned)]
        assert vp_events and vp_events[-1].amount == 2, (
            f"Harbor VP events={[event.amount for event in vp_events]}"
        )

    def wharf_once_per_phase() -> None:
        state = _captain_state()
        state.players[0].buildings.append(BuildingInstance(BuildingKind.WHARF, colonists=1))
        state.players[0].goods[Good.INDIGO] = 1
        apply_action(state, UseWharf(Good.INDIGO))
        assert not any(isinstance(action, UseWharf) for action in legal_actions(state, 0))

    def full_ship_clears_after_storage() -> None:
        state = _captain_state()
        state.players[0].goods[Good.INDIGO] = 7
        apply_action(state, ShipGoods(Good.INDIGO, 2))
        assert state.cargo_ships[2].good is None and state.cargo_ships[2].load == 0, (
            f"full ship state={state.cargo_ships[2]}"
        )

    def partial_ship_persists() -> None:
        state = _captain_state()
        state.cargo_ships[0].good = Good.INDIGO
        state.cargo_ships[0].load = 1
        state.players[0].goods[Good.SUGAR] = 1
        apply_action(state, ShipGoods(Good.SUGAR, 2))
        assert state.cargo_ships[0].good is Good.INDIGO and state.cargo_ships[0].load == 1, (
            f"partial ship state={state.cargo_ships[0]}"
        )

    run_case("forced shipment", forced_shipment)
    run_case("tied empty ships", tied_empty_ships)
    run_case("largest load without leaving goods", largest_load_without_leaving_goods)
    run_case("reuse existing goods ship", reuse_existing_goods_ship)
    run_case("no duplicate physical goods type", no_duplicate_physical_goods_type)
    run_case(
        "Wharf remains available when physical ships cannot load",
        wharf_when_physical_ships_blocked,
    )
    run_case("Harbor per shipment action", harbor_per_shipment_action)
    run_case("Wharf once per phase", wharf_once_per_phase)
    run_case("full ship clears after storage", full_ship_clears_after_storage)
    run_case("partial ship persists", partial_ship_persists)
    assert not failed, f"failed cases={failed}; passed={passed}"
    return f"10 adversarial cases; passed={len(passed)}"


def _score_probe() -> str:
    player = new_game(seed=705, governor=0).players[0]
    player.buildings.append(BuildingInstance(BuildingKind.GUILD_HALL, colonists=1))
    player.buildings.append(BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT))
    assert large_building_bonus(player) == 1
    player.buildings[1].colonists = 0
    assert large_building_bonus(player) == 1

    city = new_game(seed=706, governor=0).players[0]
    city.buildings.append(BuildingInstance(BuildingKind.CITY_HALL, colonists=1))
    city.buildings.append(BuildingInstance(BuildingKind.HACIENDA))
    assert large_building_bonus(city) == 2

    fortress = new_game(seed=707, governor=0).players[0]
    fortress.buildings.append(BuildingInstance(BuildingKind.FORTRESS, colonists=1))
    fortress.san_juan_colonists = 5
    assert large_building_bonus(fortress) == 2
    return "large-building occupied/unoccupied scoring scenarios"


def _hidden_information_probe() -> str:
    state = new_game(seed=708, governor=0)
    state.players[0].secret_vp = 12
    state.players[1].secret_vp = 27
    for viewer in range(4):
        view = serialize_view(state, viewer)
        assert "plantation_deck" not in view
        assert "rng" not in json.dumps(view).lower()
        for player in view["players"]:
            if player["seat"] == viewer:
                assert player["secret_vp"] is not None
            else:
                assert player["secret_vp"] is None
    debug = serialize_view(state, 0, mode=InformationMode.OMNISCIENT_DEBUG)
    assert debug["debug"] is True
    assert debug["debug_label"] == "DEBUG / OMNISCIENT"
    assert "plantation_deck" in debug
    return "four normal viewers filtered; explicit debug view labeled"


def _action_codec_probe() -> str:
    all_ids = set()
    for role in FOUR_PLAYER_ROLES:
        all_ids.add(ActionCodec.encode(ChooseRole(role)))
    assert ActionCodec.action_space_size == ACTION_SPACE_SIZE
    assert ActionCodec.action_space_size > 128
    assert ActionCodec.schema_version == 3
    for action_id in range(128):
        try:
            action = ActionCodec.decode(action_id)
        except ValueError:
            continue
        assert ActionCodec.encode(action) == action_id
        all_ids.add(action_id)
    for action_id in range(128, ActionCodec.action_space_size):
        def decode_composite_id(action_id: int = action_id) -> Any:
            return ActionCodec.decode(action_id)

        _assert_raises(decode_composite_id)
    assert len(all_ids) > 50
    return f"fixed domain size={ActionCodec.action_space_size}; macro ids={len(all_ids)}"


def _mask_equivalence_probe() -> str:
    checked = 0
    for seed in range(12):
        state = new_game(seed=seed, governor=0)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            expected = {ActionCodec.encode(action) for action in actions}
            mask = ActionCodec.legal_action_mask(state)
            actual = {
                action_id
                for action_id, allowed in enumerate(mask)
                if allowed
            }
            assert actual == expected
            for action_id in actual:
                clone = copy.deepcopy(state)
                apply_action(clone, ActionCodec.decode(action_id, clone))
                checked += 1
            false_ids = [
                action_id
                for action_id, allowed in enumerate(mask)
                if not allowed
            ][:8]
            for action_id in false_ids:
                clone = copy.deepcopy(state)
                try:
                    decoded = ActionCodec.decode(action_id, clone)
                except ValueError:
                    continue
                try:
                    apply_action(clone, decoded)
                except Exception:  # noqa: BLE001 - rejection is the expected result
                    continue
                raise AssertionError(
                    f"mask false id {action_id} was accepted as {decoded!r}"
                )
            state = apply_action(state, actions[0]).state
    return f"{checked} legal mask entries decoded and accepted"


def _conservation_probe() -> str:
    checked = 0
    for seed in range(100):
        state = new_game(seed=seed, governor=0)
        chooser = random.Random(seed)
        while not state.game_over:
            assert state.current_actor is not None
            actions = legal_actions(state, state.current_actor)
            assert actions, f"seed={seed} step={checked}: no actions"
            for value in state.goods_supply.values():
                assert value >= 0, f"seed={seed} step={checked}: goods supply={state.goods_supply}"
            assert state.quarry_supply >= 0, (
                f"seed={seed} step={checked}: quarry={state.quarry_supply}"
            )
            assert state.colonist_supply >= 0, (
                f"seed={seed} step={checked}: colonist supply={state.colonist_supply}"
            )
            assert state.vp_supply >= 0, f"seed={seed} step={checked}: vp={state.vp_supply}"
            pending_mayor = 0
            if state.phase is Phase.MAYOR:
                order = state.phase_context["order"]
                cursor = int(state.phase_context["cursor"])
                receipts = state.phase_context["mayor_received"]
                pending_mayor = sum(receipts[seat] for seat in order[cursor:])
            assert state.total_colonists_in_play + state.colonist_supply + pending_mayor == 79, (
                f"seed={seed} step={checked}: in_play={state.total_colonists_in_play} "
                f"supply={state.colonist_supply} pending_mayor={pending_mayor}"
            )
            assert sum(state.building_supply.values()) + sum(
                len(player.buildings) for player in state.players
            ) == 49, f"seed={seed} step={checked}: buildings={state.building_supply}"
            for good, spec in GOODS_CATALOG.items():
                on_players = sum(player.goods[good] for player in state.players)
                on_ships = sum(
                    ship.load for ship in state.cargo_ships if ship.good is good
                )
                in_house = state.trading_house.count(good)
                assert state.goods_supply[good] + on_players + on_ships + in_house == spec.supply, (
                    f"seed={seed} step={checked}: good={good} supply={state.goods_supply[good]} "
                    f"players={on_players} ships={on_ships} house={in_house} expected={spec.supply}"
                )
            for plantation, total in PLANTATION_COUNTS.items():
                if plantation is PlantationType.QUARRY:
                    owned_quarries = sum(len(player.quarries) for player in state.players)
                    assert owned_quarries + state.quarry_supply == total, (
                        f"seed={seed} step={checked}: quarry owned={owned_quarries} "
                        f"supply={state.quarry_supply} expected={total}"
                    )
                    continue
                owned = sum(
                    sum(tile.kind is plantation for tile in player.plantations)
                    for player in state.players
                )
                in_market = state.face_up_plantations.count(plantation)
                in_deck = state.plantation_deck.count(plantation)
                in_discard = state.plantation_discard.count(plantation)
                assert owned + in_market + in_deck + in_discard == total, (
                    f"seed={seed} step={checked}: plantation={plantation} owned={owned} "
                    f"market={in_market} deck={in_deck} discard={in_discard} expected={total}"
                )
            loaded = [ship.good for ship in state.cargo_ships if ship.good is not None]
            assert len(loaded) == len(set(loaded)), (
                f"seed={seed} step={checked}: duplicate ship goods={loaded}"
            )
            for ship in state.cargo_ships:
                assert 0 <= ship.load <= ship.capacity, (
                    f"seed={seed} step={checked}: ship={ship}"
                )
            chooser_action = chooser.choice(actions)
            apply_action(state, chooser_action)
            checked += 1
    return (
        "resource/building/goods/plantation/colonist invariants checked "
        f"after {checked} decisions"
    )


def _cross_process_mapping_probe() -> str:
    code = """
import json
from puerto_rico.rl.action_codec import ActionCodec

items = []
for action_id in range(ActionCodec.action_space_size):
    try:
        items.append(repr(ActionCodec.decode(action_id)))
    except ValueError:
        items.append(None)
print(json.dumps(items))
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    outputs = []
    for _ in range(2):
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr
        lines = completed.stdout.splitlines()
        outputs.append(lines[-1].strip())
    assert outputs[0] == outputs[1]
    return "action id -> semantic repr identical in two Python processes"


def _cross_process_replay_probe() -> str:
    code = """
import json
import random
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.replay import state_hash

out = []
for seed in range(20):
    for governor in (None, 0):
        state = new_game(seed=seed, governor=governor)
        chooser = random.Random(seed)
        while not state.game_over:
            apply_action(state, chooser.choice(legal_actions(state, state.current_actor)))
        out.append((governor, state.initial_governor, state_hash(state)))
print(json.dumps(out))
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    outputs = []
    for _ in range(2):
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        outputs.append(completed.stdout.strip())
    assert outputs[0] == outputs[1]
    return "20 seeds x random/explicit Governor produced identical cross-process hashes"


def _digest_rng_probe() -> str:
    first = new_game(seed=709, governor=0)
    second = new_game(seed=709, governor=0)
    second.rng.random()
    assert state_hash(first) != state_hash(second), "RNG mutation did not change digest"
    return "digest changes when RNG state changes"


def _replay_tamper_probe() -> str:
    state = new_game(seed=710, governor=0)
    action = legal_actions(state, 0)[0]
    apply_action(state, action)
    replay = Replay.from_state(state, state.semantic_actions)
    payload = replay.to_dict()
    assert payload["state_hash"] == state_hash(state)

    variants: dict[str, dict[str, object]] = {}
    altered_seed = dict(payload)
    altered_seed["seed"] = int(payload["seed"]) + 1
    variants["seed"] = altered_seed

    altered_actions = dict(payload)
    altered_actions["semantic_actions"] = list(payload["semantic_actions"][:-1])
    variants["action deletion"] = altered_actions

    altered_action = dict(payload)
    semantic_actions = [dict(item) for item in payload["semantic_actions"]]
    semantic_actions[0]["role"] = (
        "builder" if semantic_actions[0].get("role") != "builder" else "settler"
    )
    altered_action["semantic_actions"] = semantic_actions
    variants["action replacement"] = altered_action

    altered_schema = dict(payload)
    altered_schema["action_schema_version"] = 999
    variants["schema version"] = altered_schema

    return_codes: dict[str, int] = {}
    for label, variant in variants.items():
        with tempfile.NamedTemporaryFile(
            "w", suffix=".json", encoding="utf-8", delete=False
        ) as handle:
            path = Path(handle.name)
            json.dump(variant, handle)
        try:
            completed = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate_replays.py"), str(path)],
                cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(SRC)},
                capture_output=True,
                text=True,
                check=False,
            )
        finally:
            path.unlink(missing_ok=True)
        return_codes[label] = completed.returncode
    expected_rejections = {
        label: code
        for label, code in return_codes.items()
        if label != "schema version"
    }
    assert all(code != 0 for code in expected_rejections.values()), (
        f"content tamper variants accepted: {return_codes}"
    )
    assert return_codes["schema version"] != 0, (
        f"schema version tamper was silently accepted: {return_codes}"
    )
    return "seed/action/schema-version tamper variants rejected"


def _observation_contract_probe() -> str:
    state = new_game(seed=711, governor=0)
    rl_view = observe(state, 2)
    assert rl_view["observation_schema_version"] == 2
    assert "plantation_deck" not in rl_view
    assert rl_view["players"][0]["seat"] == 2, (
        f"first player seat={rl_view['players'][0]['seat']}"
    )
    assert rl_view["players"][0]["relative_seat"] == 0
    return "canonical relative seat 0 and schema v2 structured view"


def _rl_metadata_probe() -> str:
    env = PuertoRicoEnv()
    _, info = env.reset(seed=712)
    assert info["action_schema_version"] == ActionCodec.schema_version, f"info={info}"
    assert info["observation_schema_version"] == 2, f"info={info}"
    assert info["ruleset_version"] == "basic-4p-v1", f"info={info}"
    return "reset metadata includes both schema versions"


def _server_api_probe() -> str:
    from fastapi.testclient import TestClient

    from puerto_rico.server.app import create_app

    client = TestClient(create_app())
    created = client.post(
        "/api/games",
        json={"seed": 713, "governor": 0, "human_seat": 0, "bot_seats": [1, 2, 3]},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    for suffix in ("", "/decision", "/legal-actions", "/events", "/replay"):
        assert client.get(f"/api/games/{game_id}{suffix}").status_code == 200
    normal = client.get(f"/api/games/{game_id}").json()["view"]
    assert "plantation_deck" not in normal, "normal snapshot contains hidden deck"
    replay = client.get(f"/api/games/{game_id}/replay").json()
    assert "seed" not in replay, f"replay exposes seed={replay.get('seed')}"
    return "API endpoints and normal snapshot verified without replay seed"


def _core_boundary_probe() -> str:
    banned = {
        "fastapi",
        "starlette",
        "pydantic",
        "react",
        "torch",
        "pettingzoo",
        "gymnasium",
        "httpx",
    }
    offenders: list[str] = []
    for path in (ROOT / "src" / "puerto_rico" / "core").glob("*.py"):
        lowered = path.read_text(encoding="utf-8").lower()
        for item in sorted(banned):
            if f"import {item}" in lowered or f"from {item}" in lowered:
                offenders.append(f"{path.name}:{item}")
    assert not offenders, offenders
    return "core imports only project core / standard-library dependencies"


def main() -> int:
    results: list[Result] = []
    _check("catalog inventory and static production data", _static_catalog_probe, results)
    _check("four-player setup and governor-relative plantations", _setup_probe, results)
    _finding("Settler end-of-phase market discard/refill", _settler_market_cleanup_probe, results)
    _finding("Mayor privilege and ship receipt accounting", _mayor_privilege_probe, results)
    _finding("Captain adversarial cases (10)", _captain_adversarial_probe, results)
    _check("large-building scoring scenarios", _score_probe, results)
    _check("rules-visible information boundary", _hidden_information_probe, results)
    _check("fixed action codec domain", _action_codec_probe, results)
    _check("legal mask to engine equivalence", _mask_equivalence_probe, results)
    _check("resource conservation and invariants", _conservation_probe, results)
    _check("cross-process action mapping", _cross_process_mapping_probe, results)
    _check("cross-process replay digest", _cross_process_replay_probe, results)
    _finding("state digest includes RNG state", _digest_rng_probe, results)
    _finding("replay tamper/version detection", _replay_tamper_probe, results)
    _finding("canonical RL observation", _observation_contract_probe, results)
    _finding("RL reset schema metadata", _rl_metadata_probe, results)
    _finding("authoritative API and replay information boundary", _server_api_probe, results)
    _check("core dependency boundary", _core_boundary_probe, results)

    counts: dict[str, int] = {
        status: sum(result["status"] == status for result in results)
        for status in ("PASS", "FINDING", "FAIL")
    }
    summary = {
        "python": sys.version,
        "sha256_of_script": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "results": results,
        "counts": counts,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not counts["FAIL"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
