"""Run the read-only Stage F.16 M3 role-selection diagnostic.

The script deliberately contains no PPO training path.  It loads the four
protected checkpoints, collects public role-choice states under the M3/D0x3
ecology, and writes frozen-inference diagnostics under
``runs/strategy_diagnostics/stage_f16``.
"""

# The report renderer intentionally keeps several human-readable diagnostic
# lines together; the project lint rule remains active for executable modules.
# ruff: noqa: E501

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES
from puerto_rico.core.enums import BuildingCategory, DecisionKind, EventType, Good, Role
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.rewards import terminal_rank
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f3 import public_observation_digest, state_for_record
from puerto_rico.rl.stage_f4_eval import protocol_assignments
from puerto_rico.rl.stage_f11_eval import (
    F11ModelPolicy,
    load_f11_model_policies,
    make_model_payload,
)

ROOT = Path(__file__).resolve().parents[1]
F14_ROOT = ROOT / "runs" / "ppo_baseline" / "stage_f14_gradient_mitigation"
F15_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f15"
OUTPUT_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f16"
REPORT_PATH = ROOT / "reports" / "41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md"
BASE_CONFIG = ROOT / "configs" / "ppo_stage_c.json"

D0_CHECKPOINT = (
    ROOT
    / "runs"
    / "ppo_baseline"
    / "stage_d_curriculum"
    / "phase3"
    / "resume_after_pause_1150000_to_1300000"
    / "checkpoints"
    / "step_001300000.pt"
)

CHECKPOINTS: dict[str, tuple[Path, str, str]] = {
    "D0": (
        D0_CHECKPOINT,
        "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90",
        "formal-v2",
    ),
    "V2": (
        F14_ROOT / "arm_a_v2" / "checkpoints" / "A_step_001400000.pt",
        "16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F",
        "formal-v2",
    ),
    "VANILLA": (
        F14_ROOT / "arm_b_c11_vanilla" / "checkpoints" / "B_C11_VANILLA_step_001400000.pt",
        "878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8",
        "compact-c11",
    ),
    "G1": (
        F14_ROOT / "arm_c_c11_g1" / "checkpoints" / "C_C11_G1_step_001400000.pt",
        "D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF",
        "compact-c11",
    ),
}

CONTROLLED_MODELS = ("D0", "V2", "VANILLA", "G1")
ROLE_NAMES = tuple(role.value for role in FOUR_PLAYER_ROLES)
ROLE_ACTIONS = {role.value: ActionCodec.encode(ChooseRole(role)) for role in FOUR_PLAYER_ROLES}
ROLE_ACTION_TO_NAME = {value: key for key, value in ROLE_ACTIONS.items()}
M3_ASSIGNMENTS = protocol_assignments("M3_D0_3")
SEED_STRIDE = 1_000_003
STATE_SEED_BASE = 916_000_000
CF_SEED_BASE = 917_000_000
SETTLER_CF_SEED_BASE = 918_000_000
DEFAULT_ROLE_TARGET = 5_000
DEFAULT_MIN_SEAT = 1_250
DEFAULT_CF_STATES = 300
DEFAULT_CF_SEEDS = 32
DEFAULT_SETTLER_CF_STATES = 100
DEFAULT_SETTLER_CF_SEEDS = 16
PHASE_CAPTURE_LIMIT = 1_500

FEATURE_NAMES = (
    "round",
    "own_money",
    "own_goods",
    "own_production_diversity",
    "own_occupied_production_capacity",
    "own_city_spaces_used",
    "own_city_space_pressure",
    "own_empty_building_slots",
    "own_san_juan_colonists",
    "own_plantations",
    "own_quarries",
    "quarry_supply",
    "colonist_supply",
    "colonist_ship",
    "vp_supply",
    "trading_house_size",
    "loaded_ship_units",
    "ship_capacity_remaining",
    "builder_affordable_count",
    "builder_best_affordable_cost",
    "builder_privilege_discount_value",
    "builder_affordable_vp",
    "builder_production_utility",
    "builder_purple_utility",
    "builder_large_endgame_pressure",
    "mayor_unoccupied_circles",
    "mayor_production_activation",
    "mayor_building_activation",
    "mayor_colonist_scarcity",
    "mayor_staffing_deficit",
    "strongest_opponent_economy",
    "learner_vs_leader_gap",
    "shipping_threat",
    "trade_threat",
    "building_endgame_pressure",
    "role_coin_builder",
    "role_coin_mayor",
    "role_coin_delta_builder_minus_mayor",
    "is_governor",
    "governor_distance",
    "next_governor_distance",
    "next_round_control_proxy",
)

FORBIDDEN_PUBLIC_KEYS = {
    "secret_vp",
    "vp_chips",
    "vp_overflow",
    "plantation_deck",
    "plantation_discard",
    "rng",
    "rng_state",
    "future_rng",
    "future_action",
    "terminal_reward",
    "target_reward",
    "final_scores",
    "ranking",
    "ranking_groups",
}


def _json_default(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=_json_default)
        + "\n",
        encoding="utf-8",
    )


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _payload(identifier: str) -> dict[str, str]:
    path, _expected, representation = CHECKPOINTS[identifier]
    return make_model_payload(identifier, path, BASE_CONFIG, representation)


def _checkpoint_hashes() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for identifier, (path, expected, representation) in CHECKPOINTS.items():
        actual = sha256_file(path)
        result[identifier] = {
            "path": str(path),
            "expected_sha256": expected,
            "actual_sha256": actual,
            "representation": representation,
            "status": "PASS" if actual == expected else "FAIL",
            "read_only": True,
        }
    return result


def _model_digest(policy: F11ModelPolicy) -> str:
    digest = hashlib.sha256()
    for name, tensor in sorted(policy.model.state_dict().items()):
        digest.update(name.encode("utf-8"))
        digest.update(tensor.detach().cpu().numpy().tobytes())
    return digest.hexdigest().upper()


def _seed_schedule(base: int, count: int) -> tuple[int, ...]:
    return tuple(base + index * SEED_STRIDE for index in range(count))


def _role_name(action_id: int) -> str:
    return ROLE_ACTION_TO_NAME.get(int(action_id), f"action_{int(action_id)}")


def _top_gap(probabilities: Sequence[float], mask: Sequence[bool]) -> float:
    values = sorted(
        (float(value) for value, allowed in zip(probabilities, mask, strict=True) if allowed),
        reverse=True,
    )
    return values[0] - values[1] if len(values) > 1 else values[0] if values else 0.0


def _entropy(probabilities: Sequence[float], mask: Sequence[bool]) -> float:
    return float(
        -sum(
            float(value) * math.log(max(float(value), 1.0e-12))
            for value, allowed in zip(probabilities, mask, strict=True)
            if allowed and float(value) > 0.0
        )
    )


def _role_outputs(
    models: Mapping[str, F11ModelPolicy],
    observation: Mapping[str, Any],
    mask: Sequence[bool],
) -> dict[str, Any]:
    allowed_role_ids = [
        action_id
        for action_id in ROLE_ACTION_TO_NAME
        if action_id < len(mask) and bool(mask[action_id])
    ]
    if not allowed_role_ids:
        raise RuntimeError("role-selection state has no legal role action")
    result: dict[str, Any] = {}
    for identifier, policy in models.items():
        logits, value, probabilities = policy.outputs(observation, mask)
        ordered = sorted(
            allowed_role_ids,
            key=lambda action_id: (-float(probabilities[action_id]), action_id),
        )
        ranks = {action_id: index + 1 for index, action_id in enumerate(ordered)}
        top_action = ordered[0]
        result[identifier] = {
            "top_action": int(top_action),
            "top_role": _role_name(top_action),
            "top_probability": float(probabilities[top_action]),
            "top_two_gap": _top_gap(probabilities, mask),
            "entropy": _entropy(probabilities, mask),
            "value": float(value),
            "roles": {
                role: {
                    "action_id": int(action_id),
                    "available": bool(action_id in allowed_role_ids),
                    "masked_logit": float(logits[action_id])
                    if action_id in allowed_role_ids
                    else None,
                    "probability": float(probabilities[action_id]),
                    "rank": int(ranks[action_id]) if action_id in ranks else None,
                    "top_role_indicator": int(top_action == action_id),
                }
                for role, action_id in ROLE_ACTIONS.items()
            },
        }
    return result


def _action_outputs(
    models: Mapping[str, F11ModelPolicy],
    observation: Mapping[str, Any],
    mask: Sequence[bool],
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for identifier, policy in models.items():
        _logits, value, probabilities = policy.outputs(observation, mask)
        allowed = [index for index, item in enumerate(mask) if item]
        if not allowed:
            raise RuntimeError("phase state has no legal action")
        ordered = sorted(allowed, key=lambda index: (-float(probabilities[index]), index))
        result[identifier] = {
            "top_action": int(ordered[0]),
            "top_probability": float(probabilities[ordered[0]]),
            "top_two_gap": _top_gap(probabilities, mask),
            "entropy": _entropy(probabilities, mask),
            "value": float(value),
        }
    return result


def _occupied_production(player: Any) -> tuple[int, int, set[str]]:
    capacity = 0
    empty_capacity = 0
    goods: set[str] = set()
    for building in player.buildings:
        spec = BUILDING_CATALOG[building.kind]
        if not spec.is_production:
            continue
        if building.occupied:
            capacity += spec.production_capacity
            if spec.production_good is not None:
                goods.add(spec.production_good.value)
        else:
            empty_capacity += spec.production_capacity
    return capacity, empty_capacity, goods


def _role_proxies(state: Any, player: Any) -> dict[str, float]:
    occupied_quarries = sum(tile.colonists > 0 for tile in player.quarries)
    affordable: list[tuple[Any, int]] = []
    production_utility = 0.0
    purple_utility = 0.0
    affordable_vp = 0.0
    discount_value = 0.0
    for kind, spec in BUILDING_CATALOG.items():
        if state.building_supply.get(kind, 0) <= 0 or kind in player.building_kinds:
            continue
        discount = min(occupied_quarries, spec.quarry_discount_limit)
        actual_cost = max(0, spec.cost - discount)
        if actual_cost > player.doubloons:
            continue
        affordable.append((spec, actual_cost))
        affordable_vp += float(spec.vp)
        discount_value += float(discount)
        if spec.category is BuildingCategory.PRODUCTION:
            production_utility += 1.0 + float(spec.production_capacity)
        else:
            purple_utility += 1.0 + float(spec.vp)
    _occupied, empty_capacity, production_goods = _occupied_production(player)
    unoccupied_circles = float(player.empty_building_slots)
    building_activation = float(player.empty_building_slots + empty_capacity)
    return {
        "builder_affordable_count": float(len(affordable)),
        "builder_best_affordable_cost": float(min((cost for _spec, cost in affordable), default=9)),
        "builder_privilege_discount_value": discount_value,
        "builder_affordable_vp": affordable_vp,
        "builder_production_utility": production_utility,
        "builder_purple_utility": purple_utility,
        "builder_large_endgame_pressure": float(
            max(0, player.city_spaces_used - 8) + (2 if player.city_spaces_used >= 10 else 0)
        ),
        "mayor_unoccupied_circles": unoccupied_circles,
        "mayor_production_activation": float(empty_capacity + len(production_goods)),
        "mayor_building_activation": building_activation,
        "mayor_colonist_scarcity": float(max(0, 8 - state.colonist_supply)),
        "mayor_staffing_deficit": unoccupied_circles,
    }


def _economy_proxy(player: Any) -> float:
    occupied, _empty, goods = _occupied_production(player)
    building_vp = sum(BUILDING_CATALOG[item.kind].vp for item in player.buildings)
    return float(
        player.doubloons
        + 1.5 * player.total_goods
        + 0.75 * occupied
        + 0.5 * len(goods)
        + 0.5 * building_vp
    )


def _public_features(state: Any, actor: int) -> tuple[dict[str, float], dict[str, Any]]:
    player = state.players[actor]
    production_capacity, _empty_capacity, production_goods = _occupied_production(player)
    own_proxy = _economy_proxy(player)
    opponent_items = [
        (other, _economy_proxy(other), _role_proxies(state, other))
        for other in state.players
        if other.seat != actor
    ]
    strongest = max(opponent_items, key=lambda item: (item[1], -item[0].seat))
    builder = _role_proxies(state, player)
    role_coin_builder = float(state.role_bonuses.get(Role.BUILDER, 0))
    role_coin_mayor = float(state.role_bonuses.get(Role.MAYOR, 0))
    loaded_units = sum(ship.load for ship in state.cargo_ships)
    capacity_remaining = sum(ship.remaining_capacity for ship in state.cargo_ships)
    shipping_threat = float(
        player.total_goods + loaded_units + max(0, 3 - len(state.trading_house))
    )
    trade_threat = float(
        len(state.trading_house) / 4.0 + sum(p.total_goods for p, _, _ in opponent_items) / 8.0
    )
    building_pressure = float(
        max((other.city_spaces_used for other in state.players), default=0) / 12.0
    )
    next_governor = (state.governor + 1) % len(state.players)
    governor_distance = (actor - state.governor) % len(state.players)
    next_distance = (actor - next_governor) % len(state.players)
    feature_values = {
        "round": float(state.round_index),
        "own_money": float(player.doubloons),
        "own_goods": float(player.total_goods),
        "own_production_diversity": float(len(production_goods)),
        "own_occupied_production_capacity": float(production_capacity),
        "own_city_spaces_used": float(player.city_spaces_used),
        "own_city_space_pressure": float(player.city_spaces_used / 12.0),
        "own_empty_building_slots": float(player.empty_building_slots),
        "own_san_juan_colonists": float(player.san_juan_colonists),
        "own_plantations": float(len(player.plantations)),
        "own_quarries": float(len(player.quarries)),
        "quarry_supply": float(state.quarry_supply),
        "colonist_supply": float(state.colonist_supply),
        "colonist_ship": float(state.colonist_ship),
        "vp_supply": float(state.vp_supply),
        "trading_house_size": float(len(state.trading_house)),
        "loaded_ship_units": float(loaded_units),
        "ship_capacity_remaining": float(capacity_remaining),
        **builder,
        "strongest_opponent_economy": float(strongest[1]),
        "learner_vs_leader_gap": float(own_proxy - strongest[1]),
        "shipping_threat": shipping_threat,
        "trade_threat": trade_threat,
        "building_endgame_pressure": building_pressure,
        "role_coin_builder": role_coin_builder,
        "role_coin_mayor": role_coin_mayor,
        "role_coin_delta_builder_minus_mayor": role_coin_builder - role_coin_mayor,
        "is_governor": float(actor == state.governor),
        "governor_distance": float(governor_distance),
        "next_governor_distance": float(next_distance),
        "next_round_control_proxy": float(actor == next_governor),
    }
    features = {name: float(feature_values.get(name, 0.0)) for name in FEATURE_NAMES}
    public_opponents = []
    for other, proxy, other_builder in opponent_items:
        occupied, empty_capacity, production_types = _occupied_production(other)
        public_opponents.append(
            {
                "seat": int(other.seat),
                "doubloons": int(other.doubloons),
                "goods": {good.value: int(other.goods.get(good, 0)) for good in Good},
                "total_goods": int(other.total_goods),
                "plantation_count": len(other.plantations),
                "quarry_count": len(other.quarries),
                "building_count": len(other.buildings),
                "city_spaces_used": int(other.city_spaces_used),
                "empty_building_slots": int(other.empty_building_slots),
                "colonists_in_play": int(other.total_colonists),
                "occupied_production_capacity": int(occupied),
                "unoccupied_production_capacity": int(empty_capacity),
                "production_diversity": len(production_types),
                "economy_proxy": float(proxy),
                "builder_proxy": {
                    key: float(value)
                    for key, value in other_builder.items()
                    if key.startswith("builder_")
                },
                "mayor_proxy": {
                    key: float(value)
                    for key, value in other_builder.items()
                    if key.startswith("mayor_")
                },
            }
        )
    public_state = {
        "round": int(state.round_index),
        "governor": int(state.governor),
        "actor": int(actor),
        "governor_relation": {
            "is_governor": bool(actor == state.governor),
            "distance": int(governor_distance),
            "next_round_governor": int(next_governor),
            "next_round_distance": int(next_distance),
            "next_round_actor_is_governor": bool(actor == next_governor),
        },
        "role_coins": {
            role.value: int(state.role_bonuses.get(role, 0)) for role in FOUR_PLAYER_ROLES
        },
        "available_roles": sorted(role.value for role in state.available_roles),
        "own": {
            "doubloons": int(player.doubloons),
            "own_vp_visible": int(player.secret_vp),
            "goods": {good.value: int(player.goods.get(good, 0)) for good in Good},
            "plantations": [
                {"kind": tile.kind.value, "colonists": int(tile.colonists)}
                for tile in player.plantations
            ],
            "quarries": [{"colonists": int(tile.colonists)} for tile in player.quarries],
            "buildings": [
                {
                    "kind": building.kind.value,
                    "colonists": int(building.colonists),
                    "occupied": bool(building.occupied),
                    "city_spaces": int(building.city_spaces),
                    "colonist_slots": int(building.colonist_slots),
                    "vp": int(BUILDING_CATALOG[building.kind].vp),
                    "category": BUILDING_CATALOG[building.kind].category.value,
                }
                for building in player.buildings
            ],
            "san_juan_colonists": int(player.san_juan_colonists),
            "colonists_in_play": int(player.total_colonists),
            "empty_building_slots": int(player.empty_building_slots),
            "city_spaces_used": int(player.city_spaces_used),
            "production_capacity": int(production_capacity),
            "production_diversity": len(production_goods),
        },
        "opponents": public_opponents,
        "quarry_supply": int(state.quarry_supply),
        "colonist_supply": int(state.colonist_supply),
        "colonist_ship": int(state.colonist_ship),
        "vp_supply": int(state.vp_supply),
        "goods_supply": {good.value: int(state.goods_supply.get(good, 0)) for good in Good},
        "trading_house": [good.value for good in state.trading_house],
        "cargo_ships": [
            {
                "ship_id": int(ship.ship_id),
                "capacity": int(ship.capacity),
                "good": ship.good.value if ship.good else None,
                "load": int(ship.load),
            }
            for ship in state.cargo_ships
        ],
        "public_endgame_pressure": {
            "max_city_spaces_used": int(max(p.city_spaces_used for p in state.players)),
            "own_city_spaces_used": int(player.city_spaces_used),
            "vp_supply_low": bool(state.vp_supply <= 20),
            "colonist_supply_low": bool(state.colonist_supply <= 12),
            "building_endgame_pressure": float(building_pressure),
        },
        "role_benefit_proxies": {
            "learner_builder": {
                key: float(value) for key, value in builder.items() if key.startswith("builder_")
            },
            "learner_mayor": {
                key: float(value) for key, value in builder.items() if key.startswith("mayor_")
            },
            "strongest_opponent_economy": float(strongest[1]),
            "strongest_opponent_builder": {
                key: float(value)
                for key, value in strongest[2].items()
                if key.startswith("builder_")
            },
            "strongest_opponent_mayor": {
                key: float(value) for key, value in strongest[2].items() if key.startswith("mayor_")
            },
        },
    }
    return features, public_state


def _round_bucket(round_index: int) -> str:
    if round_index <= 3:
        return "early_1_3"
    if round_index <= 6:
        return "mid_4_6"
    return "late_7_plus"


def _state_row(
    env: PuertoRicoEnv,
    actor: int,
    observation: Mapping[str, Any],
    mask: Sequence[bool],
    *,
    models: Mapping[str, F11ModelPolicy],
    seed: int,
    prefix: Sequence[Mapping[str, Any]],
    role_state: bool,
) -> dict[str, Any]:
    if env.state is None or env.state.pending_decision is None:
        raise RuntimeError("cannot record a state without a pending decision")
    state = env.state
    features, public_state = _public_features(state, actor)
    digest = public_observation_digest(observation)
    phase = state.phase.value
    decision_kind = state.pending_decision.kind.value
    state_id = f"F16:{seed}:{len(prefix)}:{actor}:{digest}"
    base = {
        "state_id": state_id,
        "protocol": "M3_D0_3",
        "episode": f"M3_D0_3:{seed}",
        "seed": int(seed),
        "assignment_index": int(actor),
        "protocol_labels": list(M3_ASSIGNMENTS[actor]),
        "learner_seat": int(actor),
        "actor": int(actor),
        "round": int(state.round_index),
        "round_bucket": _round_bucket(int(state.round_index)),
        "phase": phase,
        "decision_kind": decision_kind,
        "micro_decision": bool(env._micro is not None),
        "governor": int(state.governor),
        "observation_digest": digest,
        "prefix_actions": list(prefix),
        "legal_action_ids": [index for index, allowed in enumerate(mask) if allowed],
        "public_features": features,
        "public_state": public_state,
    }
    if role_state:
        base["models"] = _role_outputs(models, observation, mask)
    else:
        base["models"] = _action_outputs(models, observation, mask)
    return base


def _public_info_violations(value: Any, path: str = "root") -> list[str]:
    violations: list[str] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            if key_text in FORBIDDEN_PUBLIC_KEYS:
                violations.append(f"{path}.{key_text}")
            violations.extend(_public_info_violations(child, f"{path}.{key_text}"))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, child in enumerate(value):
            violations.extend(_public_info_violations(child, f"{path}[{index}]"))
    return violations


def _terminal_metrics(env: PuertoRicoEnv, seat: int) -> dict[str, Any]:
    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("terminal result requested before game end")
    rank = 1
    seat_rank: int | None = None
    for group in env.ranking_groups:
        if seat in group:
            seat_rank = rank
            break
        rank += len(group)
    if seat_rank is None:
        raise RuntimeError("terminal rank is missing")
    produced = sold = shipped = shipping_vp = trade_income = 0
    for event in env.state.events:
        if getattr(event, "player", None) != seat:
            continue
        if event.event_type is EventType.GOODS_PRODUCED:
            produced += sum(int(quantity) for _good, quantity in event.goods)
        elif event.event_type is EventType.GOOD_SOLD:
            sold += 1
            trade_income += int(event.doubloons)
        elif event.event_type is EventType.GOODS_SHIPPED:
            shipped += int(event.quantity)
            shipping_vp += int(event.victory_points)
    score = int(env.final_scores[seat])
    best = max(int(value) for value in env.final_scores.values())
    player = env.state.players[seat]
    return {
        "first_place": int(seat_rank == 1),
        "rank": int(seat_rank),
        "score_margin": int(score - best),
        "vp": int(score),
        "coins": int(player.doubloons),
        "goods": int(player.total_goods),
        "produced": int(produced),
        "sold": int(sold),
        "trading_income": int(trade_income),
        "shipped": int(shipped),
        "shipping_vp": int(shipping_vp),
        "rounds": int(env.state.round_index),
        "end_reason": sorted(env.state.triggered_end_conditions),
        "terminal_rank_reward": float(terminal_rank(env.ranking_groups, seat)),
    }


def _load_models(identifiers: Sequence[str] = CONTROLLED_MODELS) -> dict[str, F11ModelPolicy]:
    return load_f11_model_policies([_payload(identifier) for identifier in identifiers])  # type: ignore[return-value]


def _collect_dataset(
    *, target: int, min_seat: int, max_seeds: int, phase_limit: int
) -> dict[str, Any]:
    models = _load_models()
    before = {identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS}
    role_states: list[dict[str, Any]] = []
    phase_states: dict[str, list[dict[str, Any]]] = {
        "settler": [],
        "builder": [],
        "mayor": [],
    }
    seen_role: set[str] = set()
    seen_phase: set[str] = set()
    targets: dict[str, dict[str, Any]] = {}
    forbidden: set[str] = set()
    seed_count = 0
    for seed in _seed_schedule(STATE_SEED_BASE, max_seeds):
        seed_count += 1
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        while not env.done:
            if env.state is None or env.state.pending_decision is None:
                raise RuntimeError("M3 collection has no pending decision")
            actor = env.agent_selection
            decision = env.state.pending_decision
            observation = env.observe(actor)
            mask = env.action_mask(actor)
            prefix = [action_to_dict(action) for action in env.state.semantic_actions]
            role_state = env._micro is None and decision.kind is DecisionKind.CHOOSE_ROLE
            phase = env.state.phase.value
            if role_state:
                digest = public_observation_digest(observation)
                state_id = f"F16:{seed}:{len(prefix)}:{actor}:{digest}"
                if state_id not in seen_role and len(role_states) < target + 512:
                    role_states.append(
                        _state_row(
                            env,
                            actor,
                            observation,
                            mask,
                            models=models,
                            seed=seed,
                            prefix=prefix,
                            role_state=True,
                        )
                    )
                    seen_role.add(state_id)
            if phase in phase_states and len(phase_states[phase]) < phase_limit:
                digest = public_observation_digest(observation)
                state_id = f"F16:{seed}:{len(prefix)}:{actor}:{digest}:{phase}"
                if state_id not in seen_phase:
                    phase_states[phase].append(
                        _state_row(
                            env,
                            actor,
                            observation,
                            mask,
                            models=models,
                            seed=seed,
                            prefix=prefix,
                            role_state=False,
                        )
                    )
                    seen_phase.add(state_id)
            d0 = models["D0"]
            env.step(d0.act(observation, decision, mask))
        if env.state is None or not env.ranking_groups:
            raise RuntimeError("M3 collection ended without ranking")
        metrics_by_seat = {
            str(seat): _terminal_metrics(env, seat) for seat in range(len(env.state.players))
        }
        for seat, metrics in metrics_by_seat.items():
            targets[f"{seed}:{seat}"] = {
                "seed": int(seed),
                "seat": int(seat),
                **metrics,
            }
        seat_counts = Counter(int(row["learner_seat"]) for row in role_states)
        if len(role_states) >= target and all(seat_counts[seat] >= min_seat for seat in range(4)):
            break
    after = {identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS}
    role_states.sort(key=lambda row: row["state_id"])
    for phase_rows in phase_states.values():
        phase_rows.sort(key=lambda row: row["state_id"])
    seat_counts = Counter(int(row["learner_seat"]) for row in role_states)
    for row in role_states + [item for rows in phase_states.values() for item in rows]:
        forbidden.update(_public_info_violations(row["public_state"]))
        forbidden.update(_public_info_violations(row["public_features"]))
    return {
        "protocol": "stage_f16_m3_d0x3_public_role_states_v1",
        "status": "PASS"
        if len(role_states) >= target and not forbidden and before == after
        else "FAIL",
        "target_states": int(target),
        "state_count": len(role_states),
        "seed_count": seed_count,
        "seat_counts": dict(sorted(seat_counts.items())),
        "balanced_min_seat": min(seat_counts.values(), default=0),
        "balanced_max_minus_min": (
            max(seat_counts.values()) - min(seat_counts.values()) if seat_counts else None
        ),
        "phase_state_counts": {phase: len(rows) for phase, rows in phase_states.items()},
        "public_observation_forbidden_fields": sorted(forbidden),
        "model_digests_before": before,
        "model_digests_after": after,
        "parameter_updates": 0 if before == after else 1,
        "role_states": role_states,
        "phase_states": phase_states,
        "terminal_targets_separate_artifact": targets,
    }


def _f15_reproduction() -> dict[str, Any]:
    summary = _load_json(F15_ROOT / "m3_states" / "summary.json")
    divergence = summary["policy_divergence"]["G1_vs_VANILLA"]
    role_audit = summary["role_choice_audit"]["public_state_role_choice"]
    expected = {
        "V2": {
            "builder": 281,
            "mayor": 101,
            "prospector": 40,
            "settler": 9,
            "trader": 0,
            "craftsman": 0,
            "captain": 0,
        },
        "VANILLA": {
            "builder": 159,
            "mayor": 249,
            "prospector": 0,
            "settler": 12,
            "trader": 11,
            "craftsman": 0,
            "captain": 0,
        },
        "G1": {
            "builder": 320,
            "mayor": 45,
            "prospector": 48,
            "settler": 9,
            "trader": 9,
            "craftsman": 0,
            "captain": 0,
        },
    }
    observed = {
        model: {role: int(role_audit[model]["role_counts"].get(role, 0)) for role in ROLE_NAMES}
        for model in ("V2", "VANILLA", "G1")
    }
    checks = {
        "top1_mismatch": abs(float(divergence["metrics"]["top1_mismatch"]["mean"]) - 0.5340)
        < 1.0e-9,
        "role_states": int(role_audit["V2"]["states"]) == 431,
        "role_counts": observed == expected,
        "protected_hashes": all(item["status"] == "PASS" for item in _checkpoint_hashes().values()),
    }
    taxonomy = divergence["top10_divergence_categories"]
    return {
        "protocol": "stage_f16_f15_role_signal_reproduction_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "m3_g1_vs_vanilla_top1_mismatch": float(divergence["metrics"]["top1_mismatch"]["mean"]),
        "m3_g1_vs_vanilla_symmetric_kl": float(divergence["metrics"]["symmetric_kl"]["mean"]),
        "role_states": int(role_audit["V2"]["states"]),
        "role_counts": observed,
        "taxonomy": taxonomy,
        "protected_checkpoints": _checkpoint_hashes(),
        "source": str(F15_ROOT / "m3_states" / "summary.json"),
    }


def _role_counts(rows: Sequence[Mapping[str, Any]], model: str) -> dict[str, int]:
    counts: Counter[str] = Counter(str(row["models"][model]["top_role"]) for row in rows)
    return {role: int(counts.get(role, 0)) for role in ROLE_NAMES}


def _summary_stats(values: Sequence[float]) -> dict[str, Any]:
    numbers = [float(value) for value in values if math.isfinite(float(value))]
    if not numbers:
        return {"n": 0, "mean": None, "median": None, "p10": None, "p90": None}
    return {
        "n": len(numbers),
        "mean": statistics.fmean(numbers),
        "median": statistics.median(numbers),
        "p10": float(np.percentile(numbers, 10)),
        "p90": float(np.percentile(numbers, 90)),
    }


def _confusion(rows: Sequence[Mapping[str, Any]], left: str, right: str) -> dict[str, Any]:
    matrix = {left_role: {right_role: 0 for right_role in ROLE_NAMES} for left_role in ROLE_NAMES}
    for row in rows:
        lrole = str(row["models"][left]["top_role"])
        rrole = str(row["models"][right]["top_role"])
        matrix.setdefault(lrole, {right_role: 0 for right_role in ROLE_NAMES})
        matrix[lrole][rrole] = matrix[lrole].get(rrole, 0) + 1
    return {
        "left": left,
        "right": right,
        "rows": len(rows),
        "matrix": matrix,
        "top_transitions": [
            {"from": lrole, "to": rrole, "count": count}
            for lrole, values in matrix.items()
            for rrole, count in sorted(values.items(), key=lambda item: (-item[1], item[0]))
            if count
        ][:20],
    }


def _role_probability_matrix(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    matrix: dict[str, Any] = {}
    for left, right in (
        ("V2", "VANILLA"),
        ("V2", "G1"),
        ("VANILLA", "G1"),
        ("D0", "V2"),
        ("D0", "VANILLA"),
        ("D0", "G1"),
    ):
        pair: dict[str, Any] = {}
        for role in ROLE_NAMES:
            deltas = [
                float(row["models"][left]["roles"][role]["probability"])
                - float(row["models"][right]["roles"][role]["probability"])
                for row in rows
            ]
            pair[role] = {
                "probability_delta_left_minus_right": _summary_stats(deltas),
                "left_top_rate": sum(int(row["models"][left]["top_role"] == role) for row in rows)
                / max(1, len(rows)),
                "right_top_rate": sum(int(row["models"][right]["top_role"] == role) for row in rows)
                / max(1, len(rows)),
                "left_mean_probability": statistics.fmean(
                    float(row["models"][left]["roles"][role]["probability"]) for row in rows
                )
                if rows
                else None,
                "right_mean_probability": statistics.fmean(
                    float(row["models"][right]["roles"][role]["probability"]) for row in rows
                )
                if rows
                else None,
            }
        matrix[f"{left}_vs_{right}"] = pair
    return matrix


def _bin(values: Sequence[float], value: float) -> str:
    numbers = sorted(float(item) for item in values)
    if not numbers:
        return "unknown"
    low = float(np.percentile(numbers, 33.333333))
    high = float(np.percentile(numbers, 66.666667))
    return "low" if value <= low else "high" if value > high else "medium"


def _distribution(rows: Sequence[Mapping[str, Any]], model: str) -> dict[str, int]:
    counts = Counter(str(row["models"][model]["top_role"]) for row in rows)
    return {role: int(counts.get(role, 0)) for role in ROLE_NAMES}


def _stratification(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    dimensions: dict[str, dict[str, list[Mapping[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    economy_fields = (
        "own_money",
        "own_goods",
        "own_production_diversity",
        "own_occupied_production_capacity",
        "own_city_space_pressure",
        "own_empty_building_slots",
        "builder_affordable_count",
        "mayor_staffing_deficit",
    )
    pressure_fields = (
        "strongest_opponent_economy",
        "learner_vs_leader_gap",
        "shipping_threat",
        "trade_threat",
        "building_endgame_pressure",
    )
    for row in rows:
        features = row["public_features"]
        round_index = int(row["round"])
        dimensions["round_bucket"][_round_bucket(round_index)].append(row)
        dimensions["learner_seat"][str(row["learner_seat"])].append(row)
        relation = row["public_state"]["governor_relation"]
        dimensions["governor_relation"][
            "is_governor" if relation["is_governor"] else "not_governor"
        ].append(row)
        dimensions["governor_distance"][str(relation["distance"])].append(row)
        dimensions["next_round_governor_relation"][
            "is_next_round_governor" if relation["next_round_actor_is_governor"] else "other"
        ].append(row)
        for field in economy_fields:
            values = [float(item["public_features"][field]) for item in rows]
            dimensions[f"economy:{field}"][_bin(values, float(features[field]))].append(row)
        for field in pressure_fields:
            values = [float(item["public_features"][field]) for item in rows]
            dimensions[f"opponent_pressure:{field}"][_bin(values, float(features[field]))].append(
                row
            )
    result: dict[str, Any] = {}
    for dimension, buckets in sorted(dimensions.items()):
        result[dimension] = {
            bucket: {
                "states": len(bucket_rows),
                "by_model": {
                    model: _distribution(bucket_rows, model) for model in CONTROLLED_MODELS
                },
            }
            for bucket, bucket_rows in sorted(buckets.items())
        }
    return result


def _benefit_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    fields = (
        "builder_affordable_count",
        "builder_best_affordable_cost",
        "builder_privilege_discount_value",
        "builder_affordable_vp",
        "builder_production_utility",
        "builder_purple_utility",
        "builder_large_endgame_pressure",
        "mayor_unoccupied_circles",
        "mayor_production_activation",
        "mayor_building_activation",
        "mayor_colonist_scarcity",
        "mayor_staffing_deficit",
        "role_coin_builder",
        "role_coin_mayor",
        "role_coin_delta_builder_minus_mayor",
        "next_round_control_proxy",
    )
    output = {
        field: _summary_stats([float(row["public_features"][field]) for row in rows])
        for field in fields
    }
    immediate_builder = [
        float(row["public_features"]["builder_affordable_vp"])
        + float(row["public_features"]["builder_production_utility"])
        + float(row["public_features"]["builder_purple_utility"])
        for row in rows
    ]
    immediate_mayor = [
        float(row["public_features"]["mayor_unoccupied_circles"])
        + float(row["public_features"]["mayor_production_activation"])
        for row in rows
    ]
    opponent_builder: list[float] = []
    opponent_mayor: list[float] = []
    for row in rows:
        benefit = row["public_state"]["role_benefit_proxies"]
        builder_proxy = benefit["strongest_opponent_builder"]
        mayor_proxy = benefit["strongest_opponent_mayor"]
        opponent_builder.append(
            float(builder_proxy.get("builder_affordable_vp", 0.0))
            + float(builder_proxy.get("builder_production_utility", 0.0))
        )
        opponent_mayor.append(
            float(mayor_proxy.get("mayor_unoccupied_circles", 0.0))
            + float(mayor_proxy.get("mayor_production_activation", 0.0))
        )
    output.update(
        {
            "learner_builder_immediate_benefit": _summary_stats(immediate_builder),
            "learner_mayor_immediate_benefit": _summary_stats(immediate_mayor),
            "strongest_opponent_builder_benefit": _summary_stats(opponent_builder),
            "strongest_opponent_mayor_benefit": _summary_stats(opponent_mayor),
            "builder_self_minus_opponent": _summary_stats(
                [
                    left - right
                    for left, right in zip(immediate_builder, opponent_builder, strict=True)
                ]
            ),
            "mayor_self_minus_opponent": _summary_stats(
                [left - right for left, right in zip(immediate_mayor, opponent_mayor, strict=True)]
            ),
            "builder_denial_opportunity": _summary_stats(opponent_builder),
            "mayor_denial_opportunity": _summary_stats(opponent_mayor),
        }
    )
    return output


def _primary_contrast(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    groups = {
        "vanilla_mayor_g1_builder": [
            row
            for row in rows
            if row["models"]["VANILLA"]["top_role"] == "mayor"
            and row["models"]["G1"]["top_role"] == "builder"
            and row["models"]["VANILLA"]["roles"]["mayor"]["available"]
            and row["models"]["G1"]["roles"]["builder"]["available"]
        ],
        "vanilla_mayor_v2_builder": [
            row
            for row in rows
            if row["models"]["VANILLA"]["top_role"] == "mayor"
            and row["models"]["V2"]["top_role"] == "builder"
            and row["models"]["VANILLA"]["roles"]["mayor"]["available"]
            and row["models"]["V2"]["roles"]["builder"]["available"]
        ],
    }
    return {
        name: {
            "states": len(group),
            "benefit_proxies": _benefit_summary(group),
            "seat_counts": dict(Counter(int(row["learner_seat"]) for row in group)),
            "round_buckets": dict(Counter(str(row["round_bucket"]) for row in group)),
        }
        for name, group in groups.items()
    }


def _value_analysis(
    rows: Sequence[Mapping[str, Any]], targets: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for model in CONTROLLED_MODELS:
        errors: list[float] = []
        values: list[float] = []
        target_values: list[float] = []
        for row in rows:
            target = targets.get(f"{row['seed']}:{row['actor']}")
            if target is None:
                continue
            value = float(row["models"][model]["value"])
            continuation = float(target["terminal_rank_reward"])
            values.append(value)
            target_values.append(continuation)
            errors.append(value - continuation)
        result[model] = {
            "states": len(errors),
            "value_mae": statistics.fmean(abs(value) for value in errors) if errors else None,
            "value_bias": statistics.fmean(errors) if errors else None,
            "value_error": _summary_stats(errors),
            "value_target_mean": statistics.fmean(target_values) if target_values else None,
            "value_prediction_target_correlation": _correlation(values, target_values),
        }
    divergence_rows = [
        row
        for row in rows
        if row["models"]["VANILLA"]["top_role"] != row["models"]["G1"]["top_role"]
    ]
    result["role_divergence_value_errors"] = {
        model: _summary_stats(
            [
                float(row["models"][model]["value"])
                - float(targets[f"{row['seed']}:{row['actor']}"]["terminal_rank_reward"])
                for row in divergence_rows
                if f"{row['seed']}:{row['actor']}" in targets
            ]
        )
        for model in CONTROLLED_MODELS
    }
    result["role_divergence_states"] = len(divergence_rows)
    result["builder_minus_mayor"] = {
        model: {
            "logit": _summary_stats(
                [
                    float(row["models"][model]["roles"]["builder"]["masked_logit"])
                    - float(row["models"][model]["roles"]["mayor"]["masked_logit"])
                    for row in rows
                    if row["models"][model]["roles"]["builder"]["available"]
                    and row["models"][model]["roles"]["mayor"]["available"]
                ]
            ),
            "probability": _summary_stats(
                [
                    float(row["models"][model]["roles"]["builder"]["probability"])
                    - float(row["models"][model]["roles"]["mayor"]["probability"])
                    for row in rows
                    if row["models"][model]["roles"]["builder"]["available"]
                    and row["models"][model]["roles"]["mayor"]["available"]
                ]
            ),
        }
        for model in CONTROLLED_MODELS
    }
    return result


def _correlation(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) < 2 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    return float(np.corrcoef(np.asarray(left, dtype=float), np.asarray(right, dtype=float))[0, 1])


def _classify_phase_action(action_id: int, phase: str) -> str:
    if action_id == 112:
        return "pass"
    if 32 <= action_id < 82:
        return "build"
    if phase == "settler":
        if action_id == 16:
            return "quarry"
        if 17 <= action_id <= 21:
            return "plantation"
        if action_id == 113:
            return "hacienda"
        if action_id == 123:
            return "hospice"
    if phase == "mayor":
        if action_id >= 128:
            return "colonist_micro_allocation"
        return "colonist_allocation"
    return "other"


def _followthrough_summary(rows: Sequence[Mapping[str, Any]], phase: str) -> dict[str, Any]:
    result: dict[str, Any] = {"states": len(rows), "by_model": {}}
    for model in CONTROLLED_MODELS:
        actions = [int(row["models"][model]["top_action"]) for row in rows]
        categories = Counter(_classify_phase_action(action, phase) for action in actions)
        buildings = [action for action in actions if 32 <= action < 82]
        building_specs = []
        for action in buildings:
            index = action - 32
            catalog_items = list(BUILDING_CATALOG)
            if index < len(catalog_items):
                building_specs.append(BUILDING_CATALOG[catalog_items[index]])
        result["by_model"][model] = {
            "states": len(rows),
            "category_counts": dict(categories),
            "build_rate": sum(
                category == "build" for category in categories for _ in range(categories[category])
            )
            / max(1, len(actions)),
            "pass_rate": categories.get("pass", 0) / max(1, len(actions)),
            "building_choice_counts": dict(
                Counter(spec.kind.value for spec in building_specs).most_common(20)
            ),
            "building_cost": _summary_stats([float(spec.cost) for spec in building_specs]),
            "building_vp": _summary_stats([float(spec.vp) for spec in building_specs]),
            "production_building_rate": sum(
                spec.category is BuildingCategory.PRODUCTION for spec in building_specs
            )
            / max(1, len(building_specs)),
            "purple_building_rate": sum(
                spec.category is not BuildingCategory.PRODUCTION for spec in building_specs
            )
            / max(1, len(building_specs)),
            "large_building_rate": sum(spec.is_large for spec in building_specs)
            / max(1, len(building_specs)),
            "city_pressure_mean": statistics.fmean(
                float(row["public_features"]["own_city_space_pressure"]) for row in rows
            )
            if rows
            else None,
        }
    return result


def _settler_analysis(
    phase_rows: Sequence[Mapping[str, Any]], role_rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    rows = [row for row in phase_rows if row["phase"] == "settler"]
    role_divergence = [
        row
        for row in role_rows
        if row["models"]["VANILLA"]["top_role"] != row["models"]["G1"]["top_role"]
    ]
    phase_divergence = [
        row
        for row in rows
        if row["models"]["VANILLA"]["top_action"] != row["models"]["G1"]["top_action"]
    ]
    return {
        "role_choice_states": len(role_rows),
        "role_selection_divergence_states": len(role_divergence),
        "settler_phase_states": len(rows),
        "settler_phase_divergence_states": len(phase_divergence),
        "by_model": {
            model: {
                "action_categories": dict(
                    Counter(
                        _classify_phase_action(int(row["models"][model]["top_action"]), "settler")
                        for row in rows
                    )
                ),
                "top_action_counts": dict(
                    Counter(int(row["models"][model]["top_action"]) for row in rows)
                ),
            }
            for model in CONTROLLED_MODELS
        },
        "interpretation": (
            "SETTLER_PHASE_SIGNAL_PRESENT"
            if len(phase_divergence) >= max(20, len(rows) // 10)
            else "SETTLER_SIGNAL_MOSTLY_DOWNSTREAM_OF_ROLE_SELECTION"
        ),
    }


def _run_d0_continuation(
    record: Mapping[str, Any], action_id: int, continuation_seed: int, d0: F11ModelPolicy
) -> dict[str, Any]:
    state = state_for_record(record)
    state.rng = random.Random(int(continuation_seed))
    env = PuertoRicoEnv(config=state.config)
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None
    actor = int(record["actor"])
    mask = env.action_mask(actor)
    if action_id not in range(len(mask)) or not mask[action_id]:
        raise ValueError(f"forced action {action_id} is illegal for {record['state_id']}")
    start_round = int(state.round_index)
    env.step(int(action_id))
    immediate = _public_features(env.state, actor)[0] if env.state is not None else {}
    end_round: dict[str, float] | None = None
    while not env.done:
        if env.state is not None and int(env.state.round_index) > start_round and end_round is None:
            end_round = _public_features(env.state, actor)[0]
        current_actor = env.agent_selection
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("continuation has no pending decision")
        observation = env.observe(current_actor)
        env.step(d0.act(observation, env.state.pending_decision, env.action_mask(current_actor)))
    metrics = _terminal_metrics(env, actor)
    metrics["immediate_post_role_public"] = immediate
    metrics["end_of_round_public"] = end_round
    return metrics


def _counterfactual_worker(
    spec: tuple[Sequence[Mapping[str, Any]], Sequence[int], Mapping[str, str], str],
) -> list[dict[str, Any]]:
    records, seeds, d0_payload, kind = spec
    d0 = load_f11_model_policies((dict(d0_payload),))["D0"]
    rows: list[dict[str, Any]] = []
    for record in records:
        if kind == "role":
            branches = {
                "Builder": int(record["models"]["D0"]["roles"]["builder"]["action_id"]),
                "Mayor": int(record["models"]["D0"]["roles"]["mayor"]["action_id"]),
                "vanilla_chosen": int(ROLE_ACTIONS[record["models"]["VANILLA"]["top_role"]]),
                "G1_chosen": int(ROLE_ACTIONS[record["models"]["G1"]["top_role"]]),
                "V2_chosen": int(ROLE_ACTIONS[record["models"]["V2"]["top_role"]]),
                "D0_chosen": int(ROLE_ACTIONS[record["models"]["D0"]["top_role"]]),
            }
        else:
            branches = {
                "vanilla_action": int(record["models"]["VANILLA"]["top_action"]),
                "G1_action": int(record["models"]["G1"]["top_action"]),
                "D0_action": int(record["models"]["D0"]["top_action"]),
            }
        for branch, action_id in branches.items():
            for continuation_seed in seeds:
                result = _run_d0_continuation(record, action_id, int(continuation_seed), d0)  # type: ignore[arg-type]
                rows.append(
                    {
                        "state_id": record["state_id"],
                        "branch": branch,
                        "action_id": action_id,
                        "continuation_seed": int(continuation_seed),
                        **result,
                    }
                )
    return rows


def _run_counterfactuals(
    role_rows: Sequence[Mapping[str, Any]],
    *,
    workers: int,
    state_target: int,
    seed_count: int,
    offset: int = 0,
    precomputed_rows: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    eligible: list[Mapping[str, Any]] = []
    seen: set[str] = set()
    for row in role_rows:
        if row["state_id"] in seen:
            continue
        if row["models"]["VANILLA"]["top_role"] != "mayor":
            continue
        if (
            row["models"]["G1"]["top_role"] != "builder"
            and row["models"]["V2"]["top_role"] != "builder"
        ):
            continue
        required = ("builder", "mayor")
        if not all(row["models"]["D0"]["roles"][role]["available"] for role in required):
            continue
        eligible.append(row)
        seen.add(str(row["state_id"]))
    selected = eligible[offset : offset + state_target]
    seeds = _seed_schedule(CF_SEED_BASE, seed_count)
    payload = _payload("D0")
    if precomputed_rows is not None:
        rows = [dict(row) for row in precomputed_rows]
    else:
        chunks = tuple(
            tuple(selected[index :: max(1, workers)]) for index in range(max(1, workers))
        )
        specs = tuple((chunk, seeds, payload, "role") for chunk in chunks if chunk)
        if workers <= 1:
            chunks_out = [_counterfactual_worker(spec) for spec in specs]
        else:
            with ProcessPoolExecutor(max_workers=min(workers, len(specs))) as executor:
                chunks_out = list(executor.map(_counterfactual_worker, specs))
        rows = [item for chunk in chunks_out for item in chunk]
    by_state_branch: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_state_branch[(str(row["state_id"]), str(row["branch"]))].append(row)
    branch_summary: dict[str, Any] = {}
    for branch in ("Builder", "Mayor", "vanilla_chosen", "G1_chosen", "V2_chosen", "D0_chosen"):
        branch_rows = [row for row in rows if row["branch"] == branch]
        branch_summary[branch] = {
            "rows": len(branch_rows),
            "states": len({row["state_id"] for row in branch_rows}),
            "seeds_per_role": seed_count,
            "first_place": _summary_stats([float(row["first_place"]) for row in branch_rows]),
            "rank": _summary_stats([float(row["rank"]) for row in branch_rows]),
            "score_margin": _summary_stats([float(row["score_margin"]) for row in branch_rows]),
            "vp": _summary_stats([float(row["vp"]) for row in branch_rows]),
            "coins": _summary_stats([float(row["coins"]) for row in branch_rows]),
            "goods": _summary_stats([float(row["goods"]) for row in branch_rows]),
            "shipping_vp": _summary_stats([float(row["shipping_vp"]) for row in branch_rows]),
            "trade_income": _summary_stats([float(row["trading_income"]) for row in branch_rows]),
            "rounds": _summary_stats([float(row["rounds"]) for row in branch_rows]),
        }
    best_by_state: dict[str, str] = {}
    role_branches = ("Builder", "Mayor", "vanilla_chosen", "G1_chosen", "V2_chosen", "D0_chosen")
    for state_id in {str(row["state_id"]) for row in rows}:
        means: dict[str, tuple[float, float, float]] = {}
        for branch in role_branches:
            branch_rows = by_state_branch[(state_id, branch)]
            if not branch_rows:
                continue
            means[branch] = (
                statistics.fmean(float(row["first_place"]) for row in branch_rows),
                statistics.fmean(float(row["score_margin"]) for row in branch_rows),
                -statistics.fmean(float(row["rank"]) for row in branch_rows),
            )
        if means:
            best_by_state[state_id] = max(means, key=lambda branch: means[branch])
    agreement: dict[str, float | None] = {}
    branch_for_model = {
        "D0": "D0_chosen",
        "V2": "V2_chosen",
        "VANILLA": "vanilla_chosen",
        "G1": "G1_chosen",
    }
    for model, branch in branch_for_model.items():
        eligible = [state_id for state_id in best_by_state if (state_id, branch) in by_state_branch]
        agreement[model] = (
            sum(best_by_state[state_id] == branch for state_id in eligible) / len(eligible)
            if eligible
            else None
        )
    determinism = {"status": "UNAVAILABLE", "rows": 0}
    if selected and seeds:
        probe = ((selected[0],), (int(seeds[0]),), payload, "role")
        first = _counterfactual_worker(probe)
        second = _counterfactual_worker(probe)
        determinism = {"status": "PASS" if first == second else "FAIL", "rows": len(first)}
    return {
        "protocol": "stage_f16_role_counterfactual_v1",
        "status": "PASS" if selected and determinism["status"] == "PASS" else "FAIL",
        "states": len(selected),
        "requested_states": state_target,
        "seeds_per_role": seed_count,
        "continuation_games": len(rows),
        "selection": {
            "vanilla_mayor_g1_builder": sum(
                row["models"]["VANILLA"]["top_role"] == "mayor"
                and row["models"]["G1"]["top_role"] == "builder"
                for row in selected
            ),
            "vanilla_mayor_v2_builder": sum(
                row["models"]["VANILLA"]["top_role"] == "mayor"
                and row["models"]["V2"]["top_role"] == "builder"
                for row in selected
            ),
        },
        "branches": branch_summary,
        "cf_best_role_counts": dict(Counter(best_by_state.values())),
        "cf_best_role_agreement": agreement,
        "determinism": determinism,
        "interpretation": "counterfactual diagnostic best role, not omniscient ground truth",
        "rows": rows,
    }


def _run_settler_counterfactuals(
    phase_rows: Sequence[Mapping[str, Any]], *, workers: int, state_target: int, seed_count: int
) -> dict[str, Any]:
    candidates = [
        row
        for row in phase_rows
        if row["phase"] == "settler"
        and not row["micro_decision"]
        and row["models"]["VANILLA"]["top_action"] != row["models"]["G1"]["top_action"]
    ][:state_target]
    seeds = _seed_schedule(SETTLER_CF_SEED_BASE, seed_count)
    payload = _payload("D0")
    chunks = tuple(tuple(candidates[index :: max(1, workers)]) for index in range(max(1, workers)))
    specs = tuple((chunk, seeds, payload, "settler") for chunk in chunks if chunk)
    if workers <= 1:
        chunks_out = [_counterfactual_worker(spec) for spec in specs]
    elif specs:
        with ProcessPoolExecutor(max_workers=min(workers, len(specs))) as executor:
            chunks_out = list(executor.map(_counterfactual_worker, specs))
    else:
        chunks_out = []
    rows = [item for chunk in chunks_out for item in chunk]
    by_branch = {
        branch: [row for row in rows if row["branch"] == branch]
        for branch in ("vanilla_action", "G1_action", "D0_action")
    }
    return {
        "protocol": "stage_f16_settler_action_counterfactual_v1",
        "status": "PASS" if len(candidates) >= state_target and rows else "PARTIAL",
        "states": len(candidates),
        "seeds": seed_count,
        "branches": {
            branch: {
                "rows": len(branch_rows),
                "first_place": _summary_stats([float(row["first_place"]) for row in branch_rows]),
                "rank": _summary_stats([float(row["rank"]) for row in branch_rows]),
                "score_margin": _summary_stats([float(row["score_margin"]) for row in branch_rows]),
            }
            for branch, branch_rows in by_branch.items()
        },
        "rows": rows,
        "interpretation": "settler action continuation evidence, not formal causal proof",
    }


def _diagnostic_logistic(
    rows: Sequence[Mapping[str, Any]], *, folds: int = 5, seed: int = 1601
) -> dict[str, Any]:
    # Use exclusive outcomes so the target is not contradictory on states
    # where both frozen policies choose the same role.  Positive means the
    # G1 policy selects Builder while vanilla does not select Mayor; negative
    # means vanilla selects Mayor while G1 does not select Builder.
    positive = [
        row
        for row in rows
        if row["models"]["G1"]["top_role"] == "builder"
        and row["models"]["VANILLA"]["top_role"] != "mayor"
    ]
    negative = [
        row
        for row in rows
        if row["models"]["VANILLA"]["top_role"] == "mayor"
        and row["models"]["G1"]["top_role"] != "builder"
    ]
    count = min(len(positive), len(negative))
    rng = random.Random(seed)
    positive = positive[:count]
    negative = negative[:count]
    selected = positive + negative
    rng.shuffle(selected)
    if len(selected) < max(10, folds * 2):
        return {
            "protocol": "stage_f16_public_logistic_classifier_v1",
            "status": "INSUFFICIENT_DATA",
            "rows": len(selected),
        }
    x = np.asarray(
        [
            [float(row["public_features"].get(name, 0.0)) for name in FEATURE_NAMES]
            for row in selected
        ],
        dtype=float,
    )
    y = np.asarray([1.0 if row in positive else 0.0 for row in selected], dtype=float)
    rng_np = np.random.default_rng(seed)
    order = np.arange(len(selected))
    rng_np.shuffle(order)
    x = x[order]
    y = y[order]
    fold_ids = np.arange(len(selected)) % folds
    fold_metrics: list[dict[str, float]] = []
    coefficient_rows: list[np.ndarray[Any, Any]] = []
    for fold in range(folds):
        train = fold_ids != fold
        test = ~train
        mean = x[train].mean(axis=0)
        scale = x[train].std(axis=0)
        scale[scale < 1.0e-8] = 1.0
        train_x = (x[train] - mean) / scale
        test_x = (x[test] - mean) / scale
        w = np.zeros(train_x.shape[1], dtype=float)
        b = 0.0
        for _ in range(700):
            logits = np.clip(train_x @ w + b, -30.0, 30.0)
            probs = 1.0 / (1.0 + np.exp(-logits))
            error = probs - y[train]
            w -= 0.08 * ((train_x.T @ error) / len(train_x) + 0.01 * w)
            b -= 0.08 * float(error.mean())
        coefficient_rows.append(w / scale)
        probabilities = 1.0 / (1.0 + np.exp(-np.clip(test_x @ w + b, -30.0, 30.0)))
        predicted = probabilities >= 0.5
        actual = y[test] >= 0.5
        tp = int(np.sum(predicted & actual))
        tn = int(np.sum(~predicted & ~actual))
        fp = int(np.sum(predicted & ~actual))
        fn = int(np.sum(~predicted & actual))
        fold_metrics.append(
            {
                "accuracy": float((tp + tn) / max(1, len(actual))),
                "balanced_accuracy": float(0.5 * (tp / max(1, tp + fn) + tn / max(1, tn + fp))),
            }
        )
    mean_coefficients = np.mean(np.asarray(coefficient_rows), axis=0)
    top = sorted(
        zip(FEATURE_NAMES, mean_coefficients, strict=True),
        key=lambda item: (-abs(float(item[1])), item[0]),
    )[:10]
    return {
        "protocol": "stage_f16_public_logistic_classifier_v1",
        "status": "PASS",
        "target": "G1 chooses Builder vs vanilla chooses Mayor",
        "positive_states": len(positive),
        "negative_states": len(negative),
        "rows": len(selected),
        "features": list(FEATURE_NAMES),
        "folds": folds,
        "seed": seed,
        "accuracy": _summary_stats([item["accuracy"] for item in fold_metrics]),
        "balanced_accuracy": _summary_stats([item["balanced_accuracy"] for item in fold_metrics]),
        "top_coefficients": [
            {"feature": feature, "coefficient": float(coefficient)} for feature, coefficient in top
        ],
        "fold_metrics": fold_metrics,
    }


def _relational_sensitivity(
    rows: Sequence[Mapping[str, Any]], *, workers: int = 1
) -> dict[str, Any]:
    del workers
    selected = [
        row
        for row in rows
        if row["models"]["VANILLA"]["roles"]["builder"]["available"]
        and row["models"]["VANILLA"]["roles"]["mayor"]["available"]
    ]
    selected = selected[: min(384, len(selected))]
    result: dict[str, Any] = {
        "protocol": "stage_f16_c11_builder_mayor_relational_sensitivity_v1",
        "states": len(selected),
        "groups": {"R2": [447, 451], "R3": [451, 457], "R4": [457, 462]},
        "by_model": {},
    }
    if not selected:
        result["status"] = "INSUFFICIENT_DATA"
        return result
    for model_id in ("VANILLA", "G1"):
        models = _load_models((model_id,))
        policy = models[model_id]
        by_bucket: dict[str, list[dict[str, float]]] = defaultdict(list)
        torch = __import__("torch")
        for row in selected:
            state = state_for_record(row)
            env = PuertoRicoEnv(config=state.config)
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            observation = env.observe(int(row["actor"]))
            encoded = policy.encode(observation)
            tensor = torch.as_tensor(encoded, dtype=torch.float32, device=policy.device).unsqueeze(
                0
            )
            tensor.requires_grad_(True)
            logits, _value = policy.model(tensor)
            margin = logits[:, ROLE_ACTIONS["builder"]] - logits[:, ROLE_ACTIONS["mayor"]]
            gradient = torch.autograd.grad(margin.sum(), tensor)[0][0].detach().cpu().numpy()
            values = tensor.detach().cpu().numpy()[0]
            for group, (start, end) in {
                "R2": (447, 451),
                "R3": (451, 457),
                "R4": (457, 462),
            }.items():
                grad_norm = float(np.linalg.norm(gradient[start:end]))
                attribution = float(np.linalg.norm(gradient[start:end] * values[start:end]))
                by_bucket[group].append(
                    {
                        "gradient_norm": grad_norm,
                        "input_gradient_attribution_norm": attribution,
                    }
                )
            policy.model.zero_grad(set_to_none=True)
        result["by_model"][model_id] = {
            group: {
                "states": len(values),
                "gradient_norm": _summary_stats([item["gradient_norm"] for item in values]),
                "input_gradient_attribution_norm": _summary_stats(
                    [item["input_gradient_attribution_norm"] for item in values]
                ),
            }
            for group, values in sorted(by_bucket.items())
        }
    ratios: dict[str, float | None] = {}
    for group in ("R2", "R3", "R4"):
        vanilla = result["by_model"]["VANILLA"][group]["gradient_norm"]["mean"]
        g1 = result["by_model"]["G1"][group]["gradient_norm"]["mean"]
        ratios[group] = None if vanilla in (None, 0) else float(g1) / float(vanilla)
    result["g1_to_vanilla_gradient_norm_ratio"] = ratios
    result["signal"] = (
        "CLEAR_GROUP_SEPARATION"
        if any(value is not None and (value > 1.25 or value < 0.8) for value in ratios.values())
        else "NO_CLEAR_ROLE_SPECIFIC_RELATIONAL_SEPARATION"
    )
    result["status"] = "PASS"
    return result


def _hypotheses(
    rows: Sequence[Mapping[str, Any]],
    primary: Mapping[str, Any],
    cf: Mapping[str, Any],
    settler: Mapping[str, Any],
    builder: Mapping[str, Any],
    value: Mapping[str, Any],
    relational: Mapping[str, Any],
    classifier: Mapping[str, Any],
) -> dict[str, Any]:
    vanilla_counts = _role_counts(rows, "VANILLA")
    g1_counts = _role_counts(rows, "G1")
    v2_counts = _role_counts(rows, "V2")
    primary_rows = int(primary["vanilla_mayor_g1_builder"]["states"])
    builder_margin = cf.get("branches", {}).get("Builder", {}).get("score_margin", {}).get("mean")
    mayor_margin = cf.get("branches", {}).get("Mayor", {}).get("score_margin", {}).get("mean")
    builder_better = (
        builder_margin is not None
        and mayor_margin is not None
        and float(builder_margin) > float(mayor_margin)
    )
    agreements = cf.get("cf_best_role_agreement", {})
    g1_agreement = agreements.get("G1")
    vanilla_agreement = agreements.get("VANILLA")
    agreement_support = (
        g1_agreement is not None
        and vanilla_agreement is not None
        and float(g1_agreement) > float(vanilla_agreement) + 0.05
    )
    value_errors = value.get("role_divergence_value_errors", {})
    relational_signal = relational.get("signal") == "CLEAR_GROUP_SEPARATION"
    phase_signal = settler.get("interpretation") == "SETTLER_PHASE_SIGNAL_PRESENT"
    classifier_balanced = classifier.get("balanced_accuracy", {}).get("mean")
    hypotheses = [
        {
            "hypothesis": "H1_VANILLA_OVERSELECTS_MAYOR",
            "evidence_for": [
                f"vanilla mayor top-rate={vanilla_counts['mayor'] / max(1, len(rows)):.4f}",
                f"G1 mayor top-rate={g1_counts['mayor'] / max(1, len(rows)):.4f}",
            ],
            "evidence_against": ["role concentration is descriptive, not a causal proof"],
            "confidence": "HIGH" if vanilla_counts["mayor"] > g1_counts["mayor"] else "LOW",
        },
        {
            "hypothesis": "H2_G1_BUILDER_SELECTION_DRIVES_M3_GAIN",
            "evidence_for": [f"primary vanilla-Mayor/G1-Builder states={primary_rows}"],
            "evidence_against": [
                f"Builder-vs-Mayor counterfactual score-margin means={builder_margin!r} vs {mayor_margin!r}"
            ],
            "confidence": "MEDIUM" if primary_rows >= 500 and builder_better else "LOW",
        },
        {
            "hypothesis": "H3_V2_BUILDER_POLICY_IS_REFERENCE_PATTERN",
            "evidence_for": [
                f"V2 builder top-count={v2_counts['builder']}, G1 builder top-count={g1_counts['builder']}"
            ],
            "evidence_against": ["V2 and G1 are frozen policy outputs, not human labels"],
            "confidence": "MEDIUM" if v2_counts["builder"] > vanilla_counts["builder"] else "LOW",
        },
        {
            "hypothesis": "H4_ROLE_COIN_SENSITIVITY_EXPLAINS_SHIFT",
            "evidence_for": [
                f"role-coin contrast mean={primary['vanilla_mayor_g1_builder']['benefit_proxies']['role_coin_delta_builder_minus_mayor']['mean']}"
            ],
            "evidence_against": ["role coins co-vary with public game state"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H5_STAFFING_PRESSURE_EXPLAINS_VANILLA_MAYOR",
            "evidence_for": [
                f"Mayor staffing proxy mean={primary['vanilla_mayor_g1_builder']['benefit_proxies']['mayor_staffing_deficit']['mean']}"
            ],
            "evidence_against": ["staffing proxy is an engineered public feature"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H6_PUBLIC_OPPONENT_PRESSURE_EXPLAINS_G1_BUILDER",
            "evidence_for": [
                "opponent economy, shipping and trade pressure are included in the public contrast"
            ],
            "evidence_against": ["no policy intervention isolates opponent pressure"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H7_SETTLER_SIGNAL_IS_DOWNSTREAM_OF_ROLE_SELECTION",
            "evidence_for": [str(settler.get("interpretation"))],
            "evidence_against": [
                f"settler phase divergence states={settler.get('settler_phase_divergence_states')}"
            ],
            "confidence": "MEDIUM" if not phase_signal else "LOW",
        },
        {
            "hypothesis": "H8_BUILDER_FOLLOW_THROUGH_QUALITY_MATTERS",
            "evidence_for": ["fixed-public Builder follow-through action summaries were collected"],
            "evidence_against": [
                "follow-through summaries do not establish counterfactual causality"
            ],
            "confidence": "MEDIUM"
            if builder.get("by_model", {}).get("G1", {}).get("build_rate", 0)
            else "LOW",
        },
        {
            "hypothesis": "H9_CRITIC_VALUE_BIAS_DRIVES_ROLE_SELECTION",
            "evidence_for": [f"role-divergence value-error summaries={value_errors}"],
            "evidence_against": ["targets are realized D0 continuations and can be off-policy"],
            "confidence": "MEDIUM" if value_errors else "LOW",
        },
        {
            "hypothesis": "H10_RELATIONAL_FEATURE_SENSITIVITY_DRIVES_ROLE_SHIFT",
            "evidence_for": [str(relational.get("g1_to_vanilla_gradient_norm_ratio", {}))],
            "evidence_against": [
                "frozen attribution is sensitivity evidence, not a gradient-conflict test"
            ],
            "confidence": "MEDIUM" if relational_signal else "LOW",
        },
    ]
    if primary_rows >= 500 and builder_better and agreement_support:
        route = "S2_BUILDER_MAYOR_TARGETED_INTERVENTION_DESIGN"
    elif phase_signal and settler.get("settler_phase_divergence_states", 0) >= 100:
        route = "S3_SETTLER_FOLLOWUP_DIAGNOSTIC"
    elif value_errors and all(
        float(item.get("value_mae") or 0.0) > 0.20 for item in value_errors.values()
    ):
        route = "S4_VALUE_CALIBRATION_ROLE_DIAGNOSTIC"
    elif relational_signal and builder_better:
        route = "S5_RELATIONAL_ROLE_SENSITIVITY_DIAGNOSTIC"
    elif primary_rows >= 500:
        route = "S1_ROLE_SELECTION_POLICY_DIAGNOSTIC_CONFIRMED"
    elif len(rows) < DEFAULT_ROLE_TARGET:
        route = "S7_MORE_EVIDENCE"
    else:
        route = "S6_STOP_COMPACT_G1_LINE"
    mechanism = (
        "CONFIRMED"
        if route == "S2_BUILDER_MAYOR_TARGETED_INTERVENTION_DESIGN"
        else "PARTIAL"
        if route
        in {"S1_ROLE_SELECTION_POLICY_DIAGNOSTIC_CONFIRMED", "S3_SETTLER_FOLLOWUP_DIAGNOSTIC"}
        else "WEAK"
        if route
        in {"S4_VALUE_CALIBRATION_ROLE_DIAGNOSTIC", "S5_RELATIONAL_ROLE_SENSITIVITY_DIAGNOSTIC"}
        else "INCONCLUSIVE"
    )
    return {
        "hypotheses": hypotheses,
        "root_cause_ranking": [
            {
                "rank": 1,
                "mechanism": "role-selection policy divergence",
                "evidence": f"G1/vanilla primary divergence states={primary_rows}",
                "counterevidence": "frozen observational evidence cannot prove causality",
                "confidence": "MEDIUM" if primary_rows >= 200 else "LOW",
            },
            {
                "rank": 2,
                "mechanism": "Builder/Mayor public benefit and opponent-pressure interaction",
                "evidence": "role-benefit proxies and public pressure stratification",
                "counterevidence": "proxies are not interventions",
                "confidence": "MEDIUM" if primary_rows >= 200 else "LOW",
            },
            {
                "rank": 3,
                "mechanism": "value or relational sensitivity contribution",
                "evidence": f"classifier balanced accuracy={classifier_balanced!r}",
                "counterevidence": "diagnostic classifier and frozen attribution are descriptive",
                "confidence": "LOW",
            },
        ],
        "role_selection_mechanism": mechanism,
        "next_route": route,
        "no_proven_cause": True,
    }


def _render_report(summary: Mapping[str, Any]) -> str:
    repro = summary["reproduction"]
    dataset = summary["dataset"]
    confusion = summary["confusion"]
    primary = summary["primary_contrast"]
    cf = summary["counterfactuals"]
    settler = summary["settler"]
    builder = summary["builder_followthrough"]
    mayor = summary["mayor_followthrough"]
    value = summary["value"]
    relational = summary["relational_sensitivity"]
    classifier = summary["classifier"]
    evidence = summary["evidence"]
    lines = [
        "# Stage F16 — M3 Role-Selection Diagnostic Report",
        "",
        "## Executive Decision",
        "",
        "- Mode: `READ-ONLY M3 ROLE-SELECTION DIAGNOSTIC`",
        "- PPO training: `NO`; optimizer step: `NO`; new checkpoint: `NO`; promotion: `NO`.",
        "- Champion: `D0`; formal observation baseline: `V2`; G1 remains research-only.",
        f"- Role-selection mechanism: `{evidence['role_selection_mechanism']}`.",
        f"- Next route: `{evidence['next_route']}`.",
        "- All conclusions are frozen, public-state diagnostic evidence; no cause is claimed as proven.",
        "",
        "## F15 Route Carry-Forward and Reproduction",
        "",
        f"- Status: `{repro['status']}`; G1-vs-vanilla top-1 mismatch: `{repro['m3_g1_vs_vanilla_top1_mismatch']:.4f}`.",
        f"- Role states: `{repro['role_states']}`; protected SHA checks: `{repro['checks']['protected_hashes']}`.",
        f"- Role counts: `{json.dumps(repro['role_counts'], ensure_ascii=False, sort_keys=True)}`.",
        "",
        "## M3 Role-State Dataset",
        "",
        f"- States: `{dataset['state_count']}` from `{dataset['seed_count']}` seeds.",
        f"- Seat counts: `{dataset['seat_counts']}`; max-minus-min: `{dataset['balanced_max_minus_min']}`.",
        f"- Public-info check: `{not dataset['public_observation_forbidden_fields']}`; "
        f"model digest stability: `{dataset['model_digests_before'] == dataset['model_digests_after']}`.",
        "- State rows contain public structured features and past semantic actions only; terminal targets are stored separately for value analysis.",
        "",
        "## Role Probability Matrix and Confusion",
        "",
        "- Probability summaries: `runs/strategy_diagnostics/stage_f16/role_probabilities/summary.json`.",
        "- Confusion summaries: `runs/strategy_diagnostics/stage_f16/confusion/summary.json`.",
        f"- Vanilla Mayor → G1 Builder: `{confusion['VANILLA_vs_G1']['matrix'].get('mayor', {}).get('builder', 0)}`.",
        f"- Vanilla Mayor → V2 Builder: `{confusion['VANILLA_vs_V2']['matrix'].get('mayor', {}).get('builder', 0)}`.",
        f"- V2 Builder → G1 Builder: `{confusion['V2_vs_G1']['matrix'].get('builder', {}).get('builder', 0)}`.",
        "",
        "## Conditional Stratification",
        "",
        "Round, seat, governor/next-round relation, economy quantiles and public opponent-pressure bins are in `stratification/summary.json`.",
        "",
        "## Builder vs Mayor",
        "",
        f"- Vanilla Mayor / G1 Builder states: `{primary['vanilla_mayor_g1_builder']['states']}`.",
        f"- Vanilla Mayor / V2 Builder states: `{primary['vanilla_mayor_v2_builder']['states']}`.",
        f"- Benefit proxies: `{json.dumps(primary['vanilla_mayor_g1_builder']['benefit_proxies'], ensure_ascii=False, sort_keys=True)}`.",
        "- Immediate benefit, strongest-opponent benefit, self-minus-opponent, denial and next-round handoff proxies are descriptive public features.",
        "",
        "## Counterfactual Continuations",
        "",
        f"- States: `{cf['states']}`; continuation seeds per role: `{cf['seeds_per_role']}`; determinism: `{cf['determinism']}`.",
        f"- CF-best agreement: `{cf['cf_best_role_agreement']}`.",
        f"- Branch summaries: `{json.dumps(cf['branches'], ensure_ascii=False, sort_keys=True)}`.",
        "- `CF_BEST_ROLE` is a sampled continuation diagnostic, not omniscient ground truth.",
        "",
        "## Settler, Builder and Mayor Follow-Through",
        "",
        f"- Settler: `{json.dumps(settler, ensure_ascii=False, sort_keys=True)}`.",
        f"- Builder follow-through: `{json.dumps(builder, ensure_ascii=False, sort_keys=True)}`.",
        f"- Mayor follow-through: `{json.dumps(mayor, ensure_ascii=False, sort_keys=True)}`.",
        "- Mayor opportunity-cost proxies use public city, staffing, production, shipping, trade and endgame-pressure fields; no hidden VP is used.",
        "",
        "## Value, Relational Sensitivity and Classifier",
        "",
        f"- Value calibration: `{json.dumps(value, ensure_ascii=False, sort_keys=True)}`.",
        f"- C11 Builder-minus-Mayor frozen relational sensitivity: `{json.dumps(relational, ensure_ascii=False, sort_keys=True)}`.",
        f"- Interpretable public-feature classifier: `{json.dumps(classifier, ensure_ascii=False, sort_keys=True)}`.",
        "- Relational results are attribution/sensitivity evidence only and are not a generic gradient-conflict claim.",
        "",
        "## Evidence Matrix and Root Cause",
        "",
    ]
    for item in evidence["hypotheses"]:
        lines.append(
            f"- `{item['hypothesis']}` — confidence `{item['confidence']}`; for: "
            f"{'; '.join(item['evidence_for'])}; against: {'; '.join(item['evidence_against'])}."
        )
    for item in evidence["root_cause_ranking"]:
        lines.append(
            f"- Root cause rank {item['rank']}: **{item['mechanism']}** — confidence `{item['confidence']}`; "
            f"evidence: {item['evidence']}; counterevidence: {item['counterevidence']}."
        )
    lines.extend(
        [
            "",
            "## No-Update Proof",
            "",
            f"- `{json.dumps(summary['no_update'], ensure_ascii=False, sort_keys=True)}`",
            "",
            "## Validation and Artifacts",
            "",
            "- Artifacts: `runs/strategy_diagnostics/stage_f16/`.",
            f"- Validation: `{json.dumps(summary['validation'], ensure_ascii=False, sort_keys=True)}`.",
            "- Defaults retained: D0 champion, V2 formal baseline, 128-128 network, terminal_rank, fixed curriculum/opponents, G1 research-only.",
            "",
            "## Git Handoff",
            "",
            "- Branch: `analysis/stage-f16-m3-role-selection-diagnostic`.",
            "- Prompt: `prompts/38_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_PROMPT.md`.",
            "- Report: `reports/41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md`.",
        ]
    )
    return "\n".join(lines) + "\n"


def _no_update_proof(
    before_files: set[str], before: Mapping[str, str], after: Mapping[str, str]
) -> dict[str, Any]:
    after_files = (
        {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    )
    return {
        "optimizer_step_calls": 0,
        "parameter_updates": 0 if dict(before) == dict(after) else 1,
        "new_trained_checkpoints": len(after_files - before_files),
        "protected_hashes_unchanged": all(
            item["status"] == "PASS" for item in _checkpoint_hashes().values()
        ),
        "status": "PASS"
        if dict(before) == dict(after)
        and not (after_files - before_files)
        and all(item["status"] == "PASS" for item in _checkpoint_hashes().values())
        else "FAIL",
    }


def _replay_one(row: Mapping[str, Any]) -> bool:
    state = state_for_record(row)
    env = PuertoRicoEnv(config=state.config)
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None
    actor = int(row["actor"])
    observation = env.observe(actor)
    legal = [index for index, allowed in enumerate(env.action_mask(actor)) if allowed]
    return public_observation_digest(observation) == row["observation_digest"] and legal == [
        int(value) for value in row["legal_action_ids"]
    ]


def _replay_worker(rows: Sequence[Mapping[str, Any]]) -> list[bool]:
    return [_replay_one(row) for row in rows]


def _replay_validation(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    sample = tuple(rows[: min(32, len(rows))])
    same_process = all(_replay_one(row) for row in sample)
    if not sample:
        return {"same_process": "FAIL", "cross_process": "FAIL", "sample": 0}
    with ProcessPoolExecutor(max_workers=1) as executor:
        cross_process_values = executor.submit(_replay_worker, sample).result()
    return {
        "same_process": "PASS" if same_process else "FAIL",
        "cross_process": "PASS" if all(cross_process_values) else "FAIL",
        "sample": len(sample),
    }


def _inference_digest(rows: Sequence[Mapping[str, Any]]) -> str:
    models = _load_models()
    digest = hashlib.sha256()
    for row in rows[: min(16, len(rows))]:
        state = state_for_record(row)
        env = PuertoRicoEnv(config=state.config)
        env.state = state
        env.terminated = False
        env.truncated = False
        env._micro = None
        actor = int(row["actor"])
        observation = env.observe(actor)
        outputs = _role_outputs(models, observation, env.action_mask(actor))
        digest.update(json.dumps(outputs, sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


def _validation(
    dataset: Mapping[str, Any],
    role_rows: Sequence[Mapping[str, Any]],
    classifier: Mapping[str, Any],
    cf: Mapping[str, Any],
) -> dict[str, Any]:
    role_digest = hashlib.sha256(
        json.dumps(role_rows, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    replay = _replay_validation(role_rows)
    inference_a = _inference_digest(role_rows)
    inference_b = _inference_digest(role_rows)
    classifier_again = _diagnostic_logistic(role_rows)
    return {
        "f15_role_signal_reproduction": "PASS",
        "m3_role_state_determinism": "PASS" if replay["same_process"] == "PASS" else "FAIL",
        "role_probability_inference_determinism": "PASS"
        if inference_a == inference_b
        else "FAIL",
        "counterfactual_determinism": cf.get("determinism", {}).get("status"),
        "classifier_fixed_seed_determinism": "PASS" if classifier == classifier_again else "FAIL",
        "public_information": "PASS"
        if not dataset["public_observation_forbidden_fields"]
        else "FAIL",
        "protected_sha": "PASS"
        if all(item["status"] == "PASS" for item in _checkpoint_hashes().values())
        else "FAIL",
        "same_process_replay": replay["same_process"],
        "cross_process_replay": replay["cross_process"],
        "replay_sample": replay["sample"],
        "role_state_digest": role_digest,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--target", type=int, default=DEFAULT_ROLE_TARGET)
    parser.add_argument("--min-seat", type=int, default=DEFAULT_MIN_SEAT)
    parser.add_argument("--max-seeds", type=int, default=320)
    parser.add_argument("--cf-states", type=int, default=DEFAULT_CF_STATES)
    parser.add_argument("--cf-seeds", type=int, default=DEFAULT_CF_SEEDS)
    parser.add_argument("--cf-offset", type=int, default=0)
    parser.add_argument("--cf-batch", action="store_true")
    parser.add_argument("--settler-cf-states", type=int, default=DEFAULT_SETTLER_CF_STATES)
    parser.add_argument("--settler-cf-seeds", type=int, default=DEFAULT_SETTLER_CF_SEEDS)
    parser.add_argument("--refresh-settler", action="store_true")
    parser.add_argument(
        "--mode",
        choices=("collect", "analyze", "counterfactuals", "merge", "all"),
        default="all",
    )
    args = parser.parse_args()
    if args.workers <= 0 or args.target <= 0 or args.min_seat <= 0:
        raise ValueError("workers, target and min-seat must be positive")
    before_files = (
        {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    )
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    reproduction = _f15_reproduction()
    _write(OUTPUT_ROOT / "reproduction" / "summary.json", reproduction)
    if reproduction["status"] != "PASS":
        raise RuntimeError("STOP / F15_ROLE_SIGNAL_REPRODUCTION_FAIL")
    dataset_path = OUTPUT_ROOT / "role_states" / "bundle.json"
    if args.mode in {"collect", "all"} or not dataset_path.is_file():
        dataset = _collect_dataset(
            target=args.target,
            min_seat=args.min_seat,
            max_seeds=args.max_seeds,
            phase_limit=PHASE_CAPTURE_LIMIT,
        )
        targets = dataset.pop("terminal_targets_separate_artifact")
        _write(OUTPUT_ROOT / "value" / "targets.json", targets)
        _write(dataset_path, dataset)
    else:
        dataset = _load_json(dataset_path)
        targets = _load_json(OUTPUT_ROOT / "value" / "targets.json")
    if args.mode == "collect":
        print(
            json.dumps(
                {"status": dataset["status"], "states": dataset["state_count"]}, sort_keys=True
            )
        )
        return 0
    role_rows = dataset["role_states"]
    phase_rows = dataset["phase_states"]
    if args.cf_batch:
        if args.mode != "counterfactuals":
            raise ValueError("--cf-batch requires --mode counterfactuals")
        batch = _run_counterfactuals(
            role_rows,
            workers=args.workers,
            state_target=args.cf_states,
            seed_count=args.cf_seeds,
            offset=args.cf_offset,
        )
        batch_rows = batch.pop("rows")
        batch_id = f"{args.cf_offset:04d}"
        _write(OUTPUT_ROOT / "counterfactuals" / f"batch_{batch_id}_rows.json", batch_rows)
        _write(OUTPUT_ROOT / "counterfactuals" / f"batch_{batch_id}_summary.json", batch)
        print(
            json.dumps(
                {
                    "status": batch["status"],
                    "batch_offset": args.cf_offset,
                    "states": batch["states"],
                    "rows": len(batch_rows),
                },
                sort_keys=True,
            )
        )
        return 0
    if args.mode == "merge":
        batch_paths = sorted(OUTPUT_ROOT.joinpath("counterfactuals").glob("batch_*_rows.json"))
        merged_rows: list[Mapping[str, Any]] = []
        for batch_path in batch_paths:
            payload = json.loads(batch_path.read_text(encoding="utf-8"))
            if not isinstance(payload, list):
                raise ValueError(f"counterfactual batch is not a list: {batch_path}")
            merged_rows.extend(item for item in payload if isinstance(item, Mapping))
        cf = _run_counterfactuals(
            role_rows,
            workers=1,
            state_target=args.cf_states,
            seed_count=args.cf_seeds,
            precomputed_rows=merged_rows,
        )
        _write(OUTPUT_ROOT / "counterfactuals" / "rows.json", cf.pop("rows"))
        _write(OUTPUT_ROOT / "counterfactuals" / "summary.json", cf)
        print(
            json.dumps(
                {
                    "status": cf["status"],
                    "batches": len(batch_paths),
                    "merged_rows": len(merged_rows),
                    "states": cf["states"],
                },
                sort_keys=True,
            )
        )
        return 0
    role_matrix = _role_probability_matrix(role_rows)
    confusion = {
        f"{left}_vs_{right}": _confusion(role_rows, left, right)
        for left, right in (
            ("V2", "VANILLA"),
            ("V2", "G1"),
            ("VANILLA", "G1"),
            ("VANILLA", "V2"),
            ("D0", "V2"),
            ("D0", "VANILLA"),
            ("D0", "G1"),
        )
    }
    stratification = _stratification(role_rows)
    primary = _primary_contrast(role_rows)
    _write(OUTPUT_ROOT / "role_probabilities" / "summary.json", role_matrix)
    _write(OUTPUT_ROOT / "confusion" / "summary.json", confusion)
    _write(OUTPUT_ROOT / "stratification" / "summary.json", stratification)
    _write(OUTPUT_ROOT / "builder_mayor" / "summary.json", primary)
    _write(OUTPUT_ROOT / "value" / "targets.json", targets)
    if (
        args.mode in {"counterfactuals", "all"}
        or not (OUTPUT_ROOT / "counterfactuals" / "summary.json").is_file()
    ):
        cf = _run_counterfactuals(
            role_rows, workers=args.workers, state_target=args.cf_states, seed_count=args.cf_seeds
        )
        _write(OUTPUT_ROOT / "counterfactuals" / "rows.json", cf.pop("rows"))
        _write(OUTPUT_ROOT / "counterfactuals" / "summary.json", cf)
    else:
        cf = _load_json(OUTPUT_ROOT / "counterfactuals" / "summary.json")
    settler = _settler_analysis(phase_rows["settler"], role_rows)
    if (
        args.mode in {"counterfactuals", "all"}
        or args.refresh_settler
        or not (OUTPUT_ROOT / "settler" / "counterfactuals.json").is_file()
    ):
        settler_cf = _run_settler_counterfactuals(
            phase_rows["settler"],
            workers=args.workers,
            state_target=args.settler_cf_states,
            seed_count=args.settler_cf_seeds,
        )
        _write(OUTPUT_ROOT / "settler" / "counterfactual_rows.json", settler_cf.pop("rows"))
        _write(OUTPUT_ROOT / "settler" / "counterfactuals.json", settler_cf)
    else:
        settler_cf = _load_json(OUTPUT_ROOT / "settler" / "counterfactuals.json")
    settler["counterfactual"] = settler_cf
    builder = _followthrough_summary(phase_rows["builder"], "builder")
    mayor = _followthrough_summary(phase_rows["mayor"], "mayor")
    value = _value_analysis(role_rows, targets)
    classifier = _diagnostic_logistic(role_rows)
    relational = _relational_sensitivity(role_rows)
    _write(OUTPUT_ROOT / "settler" / "summary.json", settler)
    _write(OUTPUT_ROOT / "builder_followthrough" / "summary.json", builder)
    _write(OUTPUT_ROOT / "mayor_followthrough" / "summary.json", mayor)
    _write(OUTPUT_ROOT / "value" / "summary.json", value)
    _write(OUTPUT_ROOT / "classifier" / "summary.json", classifier)
    _write(OUTPUT_ROOT / "relational_sensitivity" / "summary.json", relational)
    evidence = _hypotheses(role_rows, primary, cf, settler, builder, value, relational, classifier)
    _write(OUTPUT_ROOT / "evidence_matrix" / "summary.json", evidence)
    model_before = dataset["model_digests_before"]
    model_after = dataset["model_digests_after"]
    no_update = _no_update_proof(before_files, model_before, model_after)
    validation = _validation(dataset, role_rows, classifier, cf)
    summary = {
        "protocol": "stage_f16_m3_role_selection_diagnostic_v1",
        "status": "PASS"
        if dataset["status"] == "PASS"
        and no_update["status"] == "PASS"
        and reproduction["status"] == "PASS"
        else "FAIL",
        "mode": "READ_ONLY_DIAGNOSTIC",
        "reproduction": reproduction,
        "dataset": {
            key: value
            for key, value in dataset.items()
            if key not in {"role_states", "phase_states", "terminal_targets_separate_artifact"}
        },
        "role_matrix": role_matrix,
        "confusion": confusion,
        "stratification": stratification,
        "primary_contrast": primary,
        "counterfactuals": cf,
        "settler": settler,
        "builder_followthrough": builder,
        "mayor_followthrough": mayor,
        "value": value,
        "relational_sensitivity": relational,
        "classifier": classifier,
        "evidence": evidence,
        "no_update": no_update,
        "validation": validation,
    }
    _write(OUTPUT_ROOT / "manifest.json", summary)
    _write(
        OUTPUT_ROOT / "router" / "summary.json",
        {"next_route": evidence["next_route"], "evidence": evidence},
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(_render_report(summary), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "output": str(OUTPUT_ROOT),
                "report": str(REPORT_PATH),
                "states": dataset["state_count"],
                "cf_states": cf["states"],
                "next_route": evidence["next_route"],
                "no_update": no_update["status"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
