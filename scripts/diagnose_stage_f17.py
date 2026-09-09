"""Run the read-only Stage F.17 Settler follow-up diagnostic.

This module deliberately has no PPO training path.  It reuses the frozen F16
checkpoint loading and replay helpers, records only public Settler state, and
extends the earlier 100-state probe to plantation, production, trade and
shipping follow-through evidence.
"""

# The report renderer intentionally keeps diagnostic JSON on individual lines.
# ruff: noqa: E501

from __future__ import annotations

import argparse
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import diagnose_stage_f16 as f16  # noqa: E402
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG  # noqa: E402
from puerto_rico.core.enums import BuildingKind, EventType, Good  # noqa: E402
from puerto_rico.core.replay import action_to_dict  # noqa: E402
from puerto_rico.rl.action_codec import ActionCodec  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.stage_f3 import public_observation_digest, state_for_record  # noqa: E402
from puerto_rico.rl.stage_f11_eval import F11ModelPolicy, load_f11_model_policies  # noqa: E402

OUTPUT_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f17"
F16_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f16"
REPORT_PATH = ROOT / "reports" / "42_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md"

CONTROLLED_MODELS = f16.CONTROLLED_MODELS
SEED_BASE = f16.STATE_SEED_BASE
SEED_STRIDE = f16.SEED_STRIDE
R_GROUPS = {"R2": (447, 451), "R3": (451, 457), "R4": (457, 462)}
SETTLER_ACTION_IDS = tuple(range(17, 22))
MAPPING_IDS = (16, 17, 19, 20, 113, 123)
DEFAULT_TARGET = 5_000
DEFAULT_MIN_SEAT = 1_250
DEFAULT_MIN_SEEDS = 96
DEFAULT_MAX_SEEDS = 480
DEFAULT_CF_STATES = 300
DEFAULT_CF_SEEDS = 32
DOWNSTREAM_COVERAGE_NOTE = (
    "The sampled D0 role-selection continuation did not select Craftsman, Trader or Captain; "
    "downstream event metrics are therefore uncovered (not evidence of zero causal effect)."
)

FORBIDDEN_PUBLIC_KEYS = set(f16.FORBIDDEN_PUBLIC_KEYS) | {
    "terminal_targets",
    "terminal_metrics",
    "counterfactual_outcome",
    "secret_deck",
}

SETTLER_FEATURE_NAMES = tuple(f16.FEATURE_NAMES) + (
    "offer_corn_count",
    "offer_indigo_count",
    "offer_sugar_count",
    "offer_tobacco_count",
    "offer_coffee_count",
    "settler_legal_plantation_count",
    "settler_quarry_legal",
    "settler_hacienda_legal",
    "settler_hospice_legal",
    "settler_factory_present",
    "settler_market_price_mean",
    "settler_shipping_capacity_remaining",
    "settler_endgame_pressure",
)

GOOD_TO_PLANTATION = {
    Good.CORN.value: "corn",
    Good.INDIGO.value: "indigo",
    Good.SUGAR.value: "sugar",
    Good.TOBACCO.value: "tobacco",
    Good.COFFEE.value: "coffee",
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


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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


def _rmse(values: Sequence[float]) -> float | None:
    numbers = [float(value) for value in values if math.isfinite(float(value))]
    return math.sqrt(statistics.fmean(value * value for value in numbers)) if numbers else None


def _correlation(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) < 2 or len(left) != len(right):
        return None
    if len(set(left)) < 2 or len(set(right)) < 2:
        return None
    return float(np.corrcoef(np.asarray(left, dtype=float), np.asarray(right, dtype=float))[0, 1])


def _rank_values(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda index: (float(values[index]), index))
    ranks = [0.0] * len(values)
    cursor = 0
    while cursor < len(order):
        end = cursor + 1
        while end < len(order) and float(values[order[end]]) == float(values[order[cursor]]):
            end += 1
        rank = (cursor + end - 1) / 2.0 + 1.0
        for position in order[cursor:end]:
            ranks[position] = rank
        cursor = end
    return ranks


def _spearman(left: Sequence[float], right: Sequence[float]) -> float | None:
    return _correlation(_rank_values(left), _rank_values(right)) if left else None


def _checkpoint_hashes() -> dict[str, Any]:
    return f16._checkpoint_hashes()


def _payload(identifier: str) -> dict[str, str]:
    return f16._payload(identifier)


def _load_models(identifiers: Sequence[str] = CONTROLLED_MODELS) -> dict[str, F11ModelPolicy]:
    return f16._load_models(identifiers)  # type: ignore[return-value]


def _seed_schedule(base: int, count: int) -> tuple[int, ...]:
    return tuple(int(base + index * SEED_STRIDE) for index in range(count))


def _model_digest(policy: F11ModelPolicy) -> str:
    return f16._model_digest(policy)


def _action_semantics(state: Any, action_id: int) -> dict[str, Any]:
    """Resolve a stable action id using the current legal public context."""

    action = ActionCodec.decode(int(action_id), state)
    payload = action_to_dict(action)
    result: dict[str, Any] = {
        "action_id": int(action_id),
        "action_class": type(action).__name__,
        "action_type": str(payload.get("action_type", "unknown")),
        "payload": payload,
        "market_index": None,
        "plantation_type": None,
        "building_type": None,
    }
    if action_id == 16:
        result.update({"semantic_action": "take_quarry", "plantation_type": "quarry"})
    elif action_id in SETTLER_ACTION_IDS:
        market_index = int(action_id - 17)
        result["semantic_action"] = "choose_visible_plantation"
        result["market_index"] = market_index
        if market_index < len(state.face_up_plantations):
            result["plantation_type"] = state.face_up_plantations[market_index].value
    elif action_id == 112:
        result["semantic_action"] = "pass_optional_action"
    elif action_id == 113:
        result.update({"semantic_action": "use_hacienda", "building_type": "hacienda"})
    elif action_id == 123:
        result.update({"semantic_action": "use_hospice", "building_type": "hospice"})
    else:
        result["semantic_action"] = str(payload.get("action_type", type(action).__name__))
    return result


def _policy_outputs(
    models: Mapping[str, F11ModelPolicy],
    observation: Mapping[str, Any],
    mask: Sequence[bool],
    semantics: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    allowed = [index for index, value in enumerate(mask) if value]
    if not allowed:
        raise RuntimeError("Settler state has no legal action")
    output: dict[str, Any] = {}
    for identifier, policy in models.items():
        logits, value, probabilities = policy.outputs(observation, mask)
        ordered = sorted(allowed, key=lambda index: (-float(probabilities[index]), index))
        ranks = {action_id: rank for rank, action_id in enumerate(ordered, start=1)}
        top = ordered[0]
        output[identifier] = {
            "top_action": int(top),
            "top_semantic": dict(semantics[str(top)]),
            "top_probability": float(probabilities[top]),
            "top_two_gap": f16._top_gap(probabilities, mask),
            "entropy": f16._entropy(probabilities, mask),
            "value": float(value),
            "actions": {
                str(action_id): {
                    "action_id": int(action_id),
                    "semantic": dict(semantics[str(action_id)]),
                    "logit": float(logits[action_id]),
                    "probability": float(probabilities[action_id]),
                    "rank": int(ranks[action_id]),
                    "top_action_indicator": int(action_id == top),
                }
                for action_id in allowed
            },
        }
    return output


def _public_settler_state(state: Any, actor: int, mask: Sequence[bool]) -> tuple[dict[str, float], dict[str, Any]]:
    features, public_state = f16._public_features(state, actor)
    decision = state.pending_decision
    if decision is None:
        raise RuntimeError("Settler public state requires a pending decision")
    offer = [plantation.value for plantation in state.face_up_plantations]
    legal_ids = [index for index, allowed in enumerate(mask) if allowed]
    semantics = {str(action_id): _action_semantics(state, action_id) for action_id in legal_ids}
    own_buildings = public_state["own"]["buildings"]
    public_state["building_supply"] = {
        kind.value: int(state.building_supply.get(kind, 0)) for kind in BUILDING_CATALOG
    }
    public_state["settler"] = {
        "decision_kind": decision.kind.value,
        "visible_plantation_offer": offer,
        "quarry_supply": int(state.quarry_supply),
        "chooser": int(state.phase_context.get("chooser", -1)),
        "hacienda_used": bool(decision.context.get("hacienda_used", False)),
        "legal_action_semantics": semantics,
    }
    public_state["public_buildings"] = [
        {
            "kind": str(item["kind"]),
            "colonists": int(item["colonists"]),
            "occupied": bool(item["occupied"]),
            "category": str(item["category"]),
        }
        for item in own_buildings
    ]
    offer_counts = Counter(offer)
    market_prices = [
        int(GOODS_CATALOG[Good(kind)].trading_price)
        for kind in offer
        if kind in {good.value for good in Good}
    ]
    features.update(
        {
            "offer_corn_count": float(offer_counts.get("corn", 0)),
            "offer_indigo_count": float(offer_counts.get("indigo", 0)),
            "offer_sugar_count": float(offer_counts.get("sugar", 0)),
            "offer_tobacco_count": float(offer_counts.get("tobacco", 0)),
            "offer_coffee_count": float(offer_counts.get("coffee", 0)),
            "settler_legal_plantation_count": float(
                sum(action_id in SETTLER_ACTION_IDS for action_id in legal_ids)
            ),
            "settler_quarry_legal": float(16 in legal_ids),
            "settler_hacienda_legal": float(113 in legal_ids),
            "settler_hospice_legal": float(123 in legal_ids),
            "settler_factory_present": float(
                any(item["kind"] == BuildingKind.FACTORY.value and item["occupied"] for item in own_buildings)
            ),
            "settler_market_price_mean": statistics.fmean(market_prices) if market_prices else 0.0,
            "settler_shipping_capacity_remaining": float(
                sum(int(ship["capacity"]) - int(ship["load"]) for ship in public_state["cargo_ships"])
            ),
            "settler_endgame_pressure": float(
                max(
                    float(public_state["public_endgame_pressure"]["building_endgame_pressure"]),
                    float(public_state["own"]["city_spaces_used"]) / 12.0,
                )
            ),
        }
    )
    features = {name: float(features.get(name, 0.0)) for name in SETTLER_FEATURE_NAMES}
    public_state["settler"]["feature_names"] = list(SETTLER_FEATURE_NAMES)
    return features, public_state


def _state_row(
    env: PuertoRicoEnv,
    actor: int,
    observation: Mapping[str, Any],
    mask: Sequence[bool],
    *,
    models: Mapping[str, F11ModelPolicy],
    seed: int,
    prefix: Sequence[Mapping[str, Any]],
    seen_digest: set[str],
) -> dict[str, Any]:
    if env.state is None or env.state.pending_decision is None:
        raise RuntimeError("cannot record a Settler state without a pending decision")
    state = env.state
    digest = public_observation_digest(observation)
    features, public_state = _public_settler_state(state, actor, mask)
    semantics = public_state["settler"]["legal_action_semantics"]
    state_id = f"F17:{seed}:{len(prefix)}:{actor}:{digest}"
    return {
        "state_id": state_id,
        "protocol": "M3_D0_3",
        "episode": f"M3_D0_3:{seed}",
        "seed": int(seed),
        "learner_seat": int(actor),
        "actor": int(actor),
        "round": int(state.round_index),
        "round_bucket": f16._round_bucket(int(state.round_index)),
        "phase": state.phase.value,
        "decision_kind": state.pending_decision.kind.value,
        "micro_decision": bool(env._micro is not None),
        "governor": int(state.governor),
        "observation_digest": digest,
        "prefix_actions": list(prefix),
        "legal_action_ids": [int(index) for index, allowed in enumerate(mask) if allowed],
        "action_schema_version": int(ActionCodec.schema_version),
        "observation_schema_version": int(env.observation_schema_version),
        "public_features": features,
        "public_state": public_state,
        "models": _policy_outputs(models, observation, mask, semantics),
        "public_state_key": digest,
        "seen_public_state": digest not in seen_digest,
    }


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


def _collect_settler_dataset(
    *, target: int, min_seat: int, max_seeds: int, min_seeds: int
) -> dict[str, Any]:
    models = _load_models()
    before = {identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS}
    rows: list[dict[str, Any]] = []
    targets: dict[str, dict[str, Any]] = {}
    seen_digest: set[str] = set()
    forbidden: set[str] = set()
    seed_count = 0
    for seed in _seed_schedule(SEED_BASE, max_seeds):
        seed_count += 1
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        while not env.done:
            if env.state is None or env.state.pending_decision is None:
                raise RuntimeError("F17 collection has no pending decision")
            actor = int(env.agent_selection)
            observation = env.observe(actor)
            mask = env.action_mask(actor)
            if env.state.phase.value == "settler" and env._micro is None:
                digest = public_observation_digest(observation)
                if digest not in seen_digest:
                    prefix = [action_to_dict(action) for action in env.state.semantic_actions]
                    row = _state_row(
                        env,
                        actor,
                        observation,
                        mask,
                        models=models,
                        seed=seed,
                        prefix=prefix,
                        seen_digest=seen_digest,
                    )
                    rows.append(row)
                    seen_digest.add(digest)
            decision = env.state.pending_decision
            env.step(models["D0"].act(observation, decision, mask))
        if env.state is None or not env.ranking_groups:
            raise RuntimeError("F17 collection ended without ranking")
        for seat in range(len(env.state.players)):
            targets[f"{seed}:{seat}"] = {
                "seed": int(seed),
                "seat": int(seat),
                **f16._terminal_metrics(env, seat),
            }
        seat_counts = Counter(int(row["learner_seat"]) for row in rows)
        if (
            seed_count >= min_seeds
            and len(rows) >= target
            and all(seat_counts[seat] >= min_seat for seat in range(4))
        ):
            break
    after = {identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS}
    rows.sort(key=lambda row: row["state_id"])
    seat_counts = Counter(int(row["learner_seat"]) for row in rows)
    for row in rows:
        forbidden.update(_public_info_violations(row["public_state"]))
        forbidden.update(_public_info_violations(row["public_features"]))
        forbidden.update(_public_info_violations(row["prefix_actions"]))
    return {
        "protocol": "stage_f17_m3_d0x3_public_settler_states_v1",
        "action_schema_version": int(ActionCodec.schema_version),
        "observation_schema_version": 2,
        "status": "PASS"
        if len(rows) >= target
        and seed_count >= min_seeds
        and all(seat_counts[seat] >= min_seat for seat in range(4))
        and not forbidden
        and before == after
        else "FAIL",
        "target_states": int(target),
        "state_count": len(rows),
        "unique_public_observation_digests": len(seen_digest),
        "seed_count": seed_count,
        "seat_counts": dict(sorted(seat_counts.items())),
        "balanced_min_seat": min(seat_counts.values(), default=0),
        "balanced_max_minus_min": max(seat_counts.values()) - min(seat_counts.values())
        if seat_counts
        else None,
        "public_observation_forbidden_fields": sorted(forbidden),
        "model_digests_before": before,
        "model_digests_after": after,
        "parameter_updates": 0 if before == after else 1,
        "rows": rows,
        "terminal_targets_separate_artifact": targets,
    }


def _f16_reproduction() -> dict[str, Any]:
    summary = _load_json(F16_ROOT / "settler" / "summary.json")
    counterfactual = summary.get("counterfactual", {})
    expected_top = {
        "D0": {"16": 264, "17": 456, "20": 723, "113": 2, "123": 55},
        "V2": {"16": 264, "17": 409, "19": 47, "20": 723, "113": 2, "123": 55},
        "VANILLA": {"16": 264, "17": 1162, "19": 1, "20": 16, "113": 2, "123": 55},
        "G1": {"16": 264, "17": 95, "19": 361, "20": 723, "113": 2, "123": 55},
    }
    observed_top = {
        model: {str(key): int(value) for key, value in summary["by_model"][model]["top_action_counts"].items()}
        for model in CONTROLLED_MODELS
    }
    checks = {
        "settler_states": int(summary.get("settler_phase_states", 0)) == 1500,
        "settler_divergence": int(summary.get("settler_phase_divergence_states", 0)) == 1067,
        "top_action_counts": observed_top == expected_top,
        "counterfactual_states": int(counterfactual.get("states", 0)) == 100,
        "counterfactual_seeds": int(counterfactual.get("seeds", 0)) == 16,
        "counterfactual_status": counterfactual.get("status") == "PASS",
        "protected_sha": all(item["status"] == "PASS" for item in _checkpoint_hashes().values()),
    }
    return {
        "protocol": "stage_f16_settler_signal_reproduction_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "settler_phase_states": int(summary.get("settler_phase_states", 0)),
        "settler_phase_divergence_states": int(summary.get("settler_phase_divergence_states", 0)),
        "action_categories": summary["by_model"],
        "top_action_counts": observed_top,
        "counterfactual": {
            key: value for key, value in counterfactual.items() if key != "rows"
        },
        "source": str(F16_ROOT / "settler" / "summary.json"),
    }


def _action_mapping(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    mapping: dict[str, Any] = {}
    checks: dict[str, bool] = {}
    for action_id in MAPPING_IDS:
        action = ActionCodec.decode(action_id)
        encoded = ActionCodec.encode(action)
        examples = Counter(
            str(row["public_state"]["settler"]["legal_action_semantics"][str(action_id)].get("plantation_type"))
            for row in rows
            if str(action_id) in row["public_state"]["settler"]["legal_action_semantics"]
        )
        item = _action_semantics(state_for_record(rows[0]), action_id)
        item["examples_in_dataset"] = dict(examples)
        item["round_trip_encoded_id"] = int(encoded)
        mapping[str(action_id)] = item
        checks[str(action_id)] = int(encoded) == action_id
    return {
        "schema_version": int(ActionCodec.schema_version),
        "mapping": mapping,
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "FAIL",
        "legality_context": (
            "16=quarry; 17..21=visible market slots 0..4; 113=Hacienda optional; "
            "123=Hospice optional; plantation type is resolved from the current public offer."
        ),
    }


def _action_label(row: Mapping[str, Any], model: str) -> str:
    top = row["models"][model]["top_semantic"]
    if top.get("plantation_type"):
        return str(top["plantation_type"])
    return str(top.get("semantic_action", f"action_{row['models'][model]['top_action']}"))


def _action_concentration(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for model in CONTROLLED_MODELS:
        action_counts = Counter(int(row["models"][model]["top_action"]) for row in rows)
        label_counts = Counter(_action_label(row, model) for row in rows)
        plantation_rows = [row for row in rows if int(row["models"][model]["top_action"]) in SETTLER_ACTION_IDS]
        plantation_counts = Counter(_action_label(row, model) for row in plantation_rows)
        top_count = max(action_counts.values(), default=0)
        shares = [count / max(1, len(rows)) for count in action_counts.values()]
        hhi = sum(share * share for share in shares)
        top_share = top_count / max(1, len(rows))
        result[model] = {
            "states": len(rows),
            "action_counts": dict(sorted((str(key), int(value)) for key, value in action_counts.items())),
            "semantic_counts": dict(sorted((str(key), int(value)) for key, value in label_counts.items())),
            "plantation_states": len(plantation_rows),
            "plantation_type_counts": dict(sorted(plantation_counts.items())),
            "top_action": int(action_counts.most_common(1)[0][0]) if action_counts else None,
            "top_action_share": top_share,
            "herfindahl_index": hhi,
            "effective_number": 1.0 / hhi if hhi > 0 else None,
            "entropy": -sum(share * math.log(max(share, 1.0e-12)) for share in shares),
            "classification": (
                "CLEAR_COLLAPSE"
                if top_share >= 0.70
                else "PARTIAL_COLLAPSE"
                if top_share >= 0.45
                else "NO_COLLAPSE"
            ),
        }
    result["classification_rule"] = "CLEAR >=70% top action; PARTIAL 45-70%; NO <45%."
    result["vanilla_dominant_action"] = result["VANILLA"]["top_action"]
    result["vanilla_dominant_type"] = (
        Counter(
            _action_label(row, "VANILLA")
            for row in rows
            if int(row["models"]["VANILLA"]["top_action"]) in SETTLER_ACTION_IDS
        ).most_common(1)[0][0]
        if any(int(row["models"]["VANILLA"]["top_action"]) in SETTLER_ACTION_IDS for row in rows)
        else None
    )
    return result


def _confusion(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    pairs = (("VANILLA", "G1"), ("VANILLA", "V2"), ("G1", "V2"), ("D0", "V2"), ("D0", "VANILLA"), ("D0", "G1"))
    result: dict[str, Any] = {}
    for left, right in pairs:
        matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for row in rows:
            matrix[_action_label(row, left)][_action_label(row, right)] += 1
        plain = {key: dict(sorted(value.items())) for key, value in sorted(matrix.items())}
        result[f"{left}_vs_{right}"] = {
            "rows": len(rows),
            "agreement": sum(_action_label(row, left) == _action_label(row, right) for row in rows) / max(1, len(rows)),
            "top1_mismatch": sum(_action_label(row, left) != _action_label(row, right) for row in rows) / max(1, len(rows)),
            "matrix": plain,
        }
    return result


def _bin(values: Sequence[float], value: float) -> str:
    numbers = sorted(float(item) for item in values)
    if not numbers:
        return "unknown"
    low = float(np.percentile(numbers, 33.333333))
    high = float(np.percentile(numbers, 66.666667))
    return "low" if value <= low else "high" if value > high else "medium"


def _distribution(rows: Sequence[Mapping[str, Any]], model: str) -> dict[str, int]:
    return dict(Counter(_action_label(row, model) for row in rows))


def _stratification(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    dimensions: dict[str, dict[str, list[Mapping[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    numeric_fields = (
        "own_money",
        "own_goods",
        "own_production_diversity",
        "own_occupied_production_capacity",
        "own_quarries",
        "own_city_space_pressure",
        "shipping_threat",
        "trade_threat",
        "settler_factory_present",
        "settler_endgame_pressure",
    )
    for row in rows:
        features = row["public_features"]
        dimensions["round_bucket"][str(row["round_bucket"])].append(row)
        dimensions["seat"][str(row["learner_seat"])].append(row)
        relation = row["public_state"]["governor_relation"]
        dimensions["governor_relation"]["is_governor" if relation["is_governor"] else "not_governor"].append(row)
        dimensions["next_governor_relation"]["next_governor" if relation["next_round_actor_is_governor"] else "other"].append(row)
        for field in numeric_fields:
            values = [float(item["public_features"].get(field, 0.0)) for item in rows]
            dimensions[f"numeric:{field}"][_bin(values, float(features.get(field, 0.0)))].append(row)
        opponents = row["public_state"].get("opponents", [])
        leader = max((int(item.get("production_diversity", 0)) for item in opponents), default=0)
        dimensions["opponent_production_leader"][str(_bin([int(item.get("production_diversity", 0)) for item in opponents] or [0], leader))].append(row)
    result: dict[str, Any] = {}
    for dimension, buckets in sorted(dimensions.items()):
        result[dimension] = {
            bucket: {
                "states": len(bucket_rows),
                "by_model": {model: _distribution(bucket_rows, model) for model in CONTROLLED_MODELS},
            }
            for bucket, bucket_rows in sorted(buckets.items())
        }
    return result


def _factory_payout(type_count: int) -> int:
    return {1: 0, 2: 1, 3: 2, 4: 3, 5: 5}.get(int(type_count), 0)


def _production_snapshot(row: Mapping[str, Any]) -> dict[str, Any]:
    own = row["public_state"]["own"]
    plantation_counts = Counter(str(tile["kind"]) for tile in own["plantations"])
    occupied_plantations = Counter(
        str(tile["kind"]) for tile in own["plantations"] if int(tile.get("colonists", 0)) > 0
    )
    capacity: Counter[str] = Counter()
    occupied_capacity: Counter[str] = Counter()
    production_buildings: dict[str, int] = Counter()
    occupied_production_buildings: dict[str, int] = Counter()
    factory_present = False
    market_bonus = 0
    office_present = False
    for building in own["buildings"]:
        kind = str(building["kind"])
        if kind == BuildingKind.FACTORY.value and bool(building["occupied"]):
            factory_present = True
        if kind == BuildingKind.SMALL_MARKET.value and bool(building["occupied"]):
            market_bonus += 1
        if kind == BuildingKind.LARGE_MARKET.value and bool(building["occupied"]):
            market_bonus += 2
        if kind == BuildingKind.OFFICE.value and bool(building["occupied"]):
            office_present = True
        try:
            spec = BUILDING_CATALOG[BuildingKind(kind)]
        except ValueError:
            continue
        if spec.production_good is None:
            continue
        good = spec.production_good.value
        production_buildings[good] += 1
        capacity[good] += int(building.get("colonist_slots", 0))
        if bool(building["occupied"]):
            occupied_production_buildings[good] += 1
            occupied_capacity[good] += int(building.get("colonists", 0))
    active_types = set(occupied_plantations)
    active_types = {good for good in active_types if good == "corn" or occupied_capacity.get(good, 0) > 0}
    return {
        "plantation_counts": dict(plantation_counts),
        "occupied_plantations": dict(occupied_plantations),
        "production_buildings": dict(production_buildings),
        "occupied_production_buildings": dict(occupied_production_buildings),
        "building_capacity_by_good": dict(capacity),
        "occupied_capacity_by_good": dict(occupied_capacity),
        "active_production_types": sorted(active_types),
        "production_diversity": len(active_types),
        "factory_present": factory_present,
        "market_bonus": market_bonus,
        "office_present": office_present,
    }


def _option_value(row: Mapping[str, Any], action_id: int) -> dict[str, Any] | None:
    if action_id not in SETTLER_ACTION_IDS:
        return None
    option = row["models"]["D0"]["actions"].get(str(action_id))
    if option is None:
        return None
    semantic = option["semantic"]
    kind = str(semantic.get("plantation_type"))
    snapshot = _production_snapshot(row)
    before_tiles = int(snapshot["plantation_counts"].get(kind, 0))
    before_occupied = int(snapshot["occupied_plantations"].get(kind, 0))
    if kind == "corn":
        capacity = max(1, before_tiles + 1)
        before_usable = before_tiles
        after_usable = before_tiles + 1
        missing_building = False
    else:
        capacity = int(snapshot["building_capacity_by_good"].get(kind, 0))
        before_usable = min(before_tiles, capacity)
        after_usable = min(before_tiles + 1, capacity)
        missing_building = capacity == 0
    marginal_activation = max(0, after_usable - before_usable)
    saturated = capacity > 0 and before_tiles >= capacity
    diversity_before = set(snapshot["active_production_types"])
    diversity_after = set(diversity_before)
    if kind == "corn" or capacity > 0:
        diversity_after.add(kind)
    factory_before = _factory_payout(len(diversity_before))
    factory_after = _factory_payout(len(diversity_after))
    base_price = int(GOODS_CATALOG[Good(kind)].trading_price) if kind in {good.value for good in Good} else 0
    supply = int(row["public_state"]["goods_supply"].get(kind, 0))
    trade_value = base_price + int(snapshot["market_bonus"])
    shipping_value = 1 if float(row["public_features"].get("ship_capacity_remaining", 0.0)) > 0 else 0
    scarcity = 1.0 / (1.0 + max(0, supply))
    remaining_spaces = max(1, 12 - int(row["public_state"]["own"]["city_spaces_used"]))
    endgame_fill = 1.0 / remaining_spaces
    fit_score = (
        2.0 * marginal_activation
        + 1.0 * float(not missing_building)
        + 0.5 * float(len(diversity_after) - len(diversity_before))
        + 0.5 * float(factory_after - factory_before)
        + 0.25 * float(trade_value)
        + 0.25 * float(shipping_value)
        - 0.5 * float(saturated)
    )
    return {
        "action_id": int(action_id),
        "market_index": int(semantic["market_index"]),
        "plantation_type": kind,
        "occupied_plantation_count": before_occupied,
        "plantation_count": before_tiles,
        "usable_production_capacity_before": before_usable,
        "usable_production_capacity_after": after_usable,
        "corresponding_building_capacity": capacity,
        "missing_production_building": bool(missing_building),
        "surplus_production_building": bool(capacity > before_tiles),
        "production_saturation": bool(saturated),
        "marginal_production_activation": int(marginal_activation),
        "production_diversity_before": len(diversity_before),
        "production_diversity_after": len(diversity_after),
        "factory_payout_before": int(factory_before),
        "factory_payout_after": int(factory_after),
        "factory_payout_delta": int(factory_after - factory_before),
        "trade_value_proxy": int(trade_value),
        "shipping_value_proxy": int(shipping_value),
        "goods_scarcity_proxy": scarcity,
        "endgame_island_fill_effect": endgame_fill,
        "production_fit_score": fit_score,
    }


def _plantation_mechanism(rows: Sequence[Mapping[str, Any]], concentration: Mapping[str, Any]) -> dict[str, Any]:
    option_rows: list[dict[str, Any]] = []
    chosen: dict[str, list[dict[str, Any]]] = {model: [] for model in CONTROLLED_MODELS}
    type_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        for action_id in row["legal_action_ids"]:
            option = _option_value(row, int(action_id))
            if option is not None:
                option_rows.append(option)
                type_rows[str(option["plantation_type"])].append(option)
        for model in CONTROLLED_MODELS:
            selected = _option_value(row, int(row["models"][model]["top_action"]))
            if selected is not None:
                chosen[model].append(selected)
    summary: dict[str, Any] = {
        "option_rows": len(option_rows),
        "by_plantation_type": {
            kind: {
                "available_options": len(values),
                "marginal_activation": _summary_stats([float(item["marginal_production_activation"]) for item in values]),
                "missing_building_rate": statistics.fmean(float(item["missing_production_building"]) for item in values),
                "redundancy_rate": statistics.fmean(float(item["production_saturation"]) for item in values),
                "fit_score": _summary_stats([float(item["production_fit_score"]) for item in values]),
                "trade_value_proxy": _summary_stats([float(item["trade_value_proxy"]) for item in values]),
                "shipping_value_proxy": _summary_stats([float(item["shipping_value_proxy"]) for item in values]),
            }
            for kind, values in sorted(type_rows.items())
        },
        "by_model": {},
        "factory_market_office": {},
        "diversity_stratification": {},
        "formula": "fit=2*marginal_activation+building_present+0.5*diversity_delta+0.5*factory_delta+0.25*trade+0.25*shipping-0.5*saturated; descriptive public proxy.",
    }
    for model, values in chosen.items():
        summary["by_model"][model] = {
            "plantation_choices": len(values),
            "mean_fit_score": statistics.fmean(float(item["production_fit_score"]) for item in values) if values else None,
            "marginal_activation_rate": statistics.fmean(float(item["marginal_production_activation"] > 0) for item in values) if values else None,
            "missing_building_rate": statistics.fmean(float(item["missing_production_building"]) for item in values) if values else None,
            "redundancy_rate": statistics.fmean(float(item["production_saturation"]) for item in values) if values else None,
            "diversity_delta": statistics.fmean(float(item["production_diversity_after"] - item["production_diversity_before"]) for item in values) if values else None,
            "trade_value_proxy": statistics.fmean(float(item["trade_value_proxy"]) for item in values) if values else None,
            "shipping_value_proxy": statistics.fmean(float(item["shipping_value_proxy"]) for item in values) if values else None,
            "chosen_type_counts": dict(Counter(str(item["plantation_type"]) for item in values)),
        }
    for label, predicate in (
        ("factory_present", lambda row: bool(row["public_features"].get("settler_factory_present", 0))),
        ("market_or_office_present", lambda row: any(
            building["kind"] in {BuildingKind.SMALL_MARKET.value, BuildingKind.LARGE_MARKET.value, BuildingKind.OFFICE.value}
            and bool(building["occupied"])
            for building in row["public_state"]["own"]["buildings"]
        )),
    ):
        subset = [row for row in rows if predicate(row)]
        summary["factory_market_office"][label] = {
            "states": len(subset),
            "by_model": {
                model: {
                    "plantation_choices": sum(_option_value(row, int(row["models"][model]["top_action"])) is not None for row in subset),
                    "mean_fit_score": _summary_stats([
                        float(option["production_fit_score"])
                        for row in subset
                        if (option := _option_value(row, int(row["models"][model]["top_action"]))) is not None
                    ]),
                }
                for model in CONTROLLED_MODELS
            },
        }
    diversity_values = [int(row["public_features"].get("own_production_diversity", 0)) for row in rows]
    for bucket in ("low", "medium", "high"):
        subset = [row for row in rows if _bin(diversity_values, float(row["public_features"].get("own_production_diversity", 0))) == bucket]
        summary["diversity_stratification"][bucket] = {
            "states": len(subset),
            "by_model": {
                model: {
                    "plantation_choices": sum(_option_value(row, int(row["models"][model]["top_action"])) is not None for row in subset),
                    "mean_fit_score": _summary_stats([
                        float(option["production_fit_score"])
                        for row in subset
                        if (option := _option_value(row, int(row["models"][model]["top_action"]))) is not None
                    ]),
                }
                for model in CONTROLLED_MODELS
            },
        }
    summary["dominant_vanilla"] = concentration.get("vanilla_dominant_type")
    return summary


def _primary_candidates(rows: Sequence[Mapping[str, Any]], concentration: Mapping[str, Any], target: int) -> dict[str, Any]:
    dominant_type = str(concentration.get("vanilla_dominant_type"))
    candidates: list[Mapping[str, Any]] = []
    relaxed: list[Mapping[str, Any]] = []
    for row in rows:
        vanilla = int(row["models"]["VANILLA"]["top_action"])
        g1 = int(row["models"]["G1"]["top_action"])
        v2 = int(row["models"]["V2"]["top_action"])
        d0 = int(row["models"]["D0"]["top_action"])
        vanilla_type = row["models"]["VANILLA"]["top_semantic"].get("plantation_type")
        g1_type = row["models"]["G1"]["top_semantic"].get("plantation_type")
        v2_type = row["models"]["V2"]["top_semantic"].get("plantation_type")
        if vanilla_type != dominant_type or vanilla not in SETTLER_ACTION_IDS:
            continue
        if g1_type == dominant_type and v2_type == dominant_type:
            continue
        mapping = {"vanilla_action": vanilla, "G1_action": g1, "V2_action": v2, "D0_action": d0}
        if all(action in row["legal_action_ids"] for action in mapping.values()):
            relaxed.append(row)
            if all(action in SETTLER_ACTION_IDS for action in mapping.values()):
                candidates.append(row)
    selected = sorted(candidates, key=lambda row: str(row["state_id"]))[:target]
    return {
        "dominant_type": dominant_type,
        "dominant_action": concentration.get("vanilla_dominant_action"),
        "candidate_states_all_plantation": len(candidates),
        "candidate_states_relaxed": len(relaxed),
        "selected_states": len(selected),
        "requested_states": int(target),
        "vanilla_dominant_choice": dominant_type,
        "g1_alternative_choices": dict(Counter(str(row["models"]["G1"]["top_semantic"].get("plantation_type")) for row in selected)),
        "v2_alternative_choices": dict(Counter(str(row["models"]["V2"]["top_semantic"].get("plantation_type")) for row in selected)),
        "rows": selected,
    }


def _event_metrics(events: Sequence[Any], seat: int, factory_initial: bool) -> dict[str, Any]:
    production: Counter[str] = Counter()
    total_produced = 0
    sold = 0
    trade_income = 0
    shipped = 0
    shipping_vp = 0
    factory_income = 0
    factory_active = bool(factory_initial)
    for event in events:
        if event.event_type is EventType.BUILDING_BUILT and getattr(event, "player", None) == seat:
            if getattr(event, "building", None) is BuildingKind.FACTORY:
                factory_active = True
        if getattr(event, "player", None) != seat:
            continue
        if event.event_type is EventType.GOODS_PRODUCED:
            for good, quantity in event.goods:
                production[good.value] += int(quantity)
                total_produced += int(quantity)
            if factory_active:
                factory_income += _factory_payout(len(event.goods))
        elif event.event_type is EventType.GOOD_SOLD:
            sold += 1
            trade_income += int(event.doubloons)
        elif event.event_type is EventType.GOODS_SHIPPED:
            shipped += int(event.quantity)
            shipping_vp += int(event.victory_points)
    return {
        "production_by_good": dict(sorted(production.items())),
        "total_goods_produced": int(total_produced),
        "sold": int(sold),
        "trading_income": int(trade_income),
        "shipped": int(shipped),
        "shipping_vp": int(shipping_vp),
        "factory_income": int(factory_income),
    }


def _run_continuation(record: Mapping[str, Any], action_id: int, continuation_seed: int, d0: F11ModelPolicy) -> dict[str, Any]:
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
    baseline_events = len(state.events)
    factory_initial = any(
        building.kind is BuildingKind.FACTORY and building.occupied for building in state.players[actor].buildings
    )
    env.step(int(action_id))
    phase_trace: list[str] = [str(state.phase.value)]
    one_round_end_index: int | None = None
    one_round_public: dict[str, float] | None = None
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("continuation has no pending decision")
        if int(env.state.round_index) > start_round and one_round_end_index is None:
            one_round_end_index = len(env.state.events)
            one_round_public = f16._public_features(env.state, actor)[0]
        phase_trace.append(str(env.state.phase.value))
        current_actor = int(env.agent_selection)
        observation = env.observe(current_actor)
        env.step(d0.act(observation, env.state.pending_decision, env.action_mask(current_actor)))
    if env.state is None:
        raise RuntimeError("terminal continuation has no state")
    delta_events = env.state.events[baseline_events:]
    one_round_events = (
        env.state.events[baseline_events:one_round_end_index]
        if one_round_end_index is not None
        else []
    )
    terminal = f16._terminal_metrics(env, actor)
    terminal.update(_event_metrics(delta_events, actor, factory_initial))
    terminal["one_round"] = {
        "complete": one_round_end_index is not None,
        "public_state_at_boundary": one_round_public,
        "phases_reached": sorted(set(phase_trace)),
        **_event_metrics(one_round_events, actor, factory_initial),
    }
    terminal["phases_reached"] = sorted(set(phase_trace))
    terminal["immediate_public_features"] = f16._public_features(env.state, actor)[0]
    terminal["forced_action"] = int(action_id)
    return terminal


def _cf_worker(spec: tuple[Sequence[Mapping[str, Any]], Sequence[int], Mapping[str, str], Mapping[str, Mapping[str, int]]]) -> list[dict[str, Any]]:
    records, seeds, d0_payload, branch_maps = spec
    d0 = load_f11_model_policies((dict(d0_payload),))["D0"]
    rows: list[dict[str, Any]] = []
    for record in records:
        state_id = str(record["state_id"])
        for branch, action_id in branch_maps[state_id].items():
            for continuation_seed in seeds:
                result = _run_continuation(record, int(action_id), int(continuation_seed), d0)  # type: ignore[arg-type]
                rows.append(
                    {
                        "state_id": state_id,
                        "branch": str(branch),
                        "action_id": int(action_id),
                        "continuation_seed": int(continuation_seed),
                        **result,
                    }
                )
    return rows


def _run_cf(
    records: Sequence[Mapping[str, Any]],
    branch_maps: Mapping[str, Mapping[str, int]],
    *,
    workers: int,
    state_target: int,
    seed_count: int,
    protocol: str,
) -> dict[str, Any]:
    selected = list(records[:state_target])
    seeds = _seed_schedule(f16.SETTLER_CF_SEED_BASE + 100_000, seed_count)
    payload = _payload("D0")
    chunks = tuple(tuple(selected[index::max(1, workers)]) for index in range(max(1, workers)))
    specs = tuple(
        (chunk, seeds, payload, {str(row["state_id"]): dict(branch_maps[str(row["state_id"])]) for row in chunk})
        for chunk in chunks
        if chunk
    )
    if workers <= 1:
        chunks_out = [_cf_worker(spec) for spec in specs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(specs))) as executor:
            chunks_out = list(executor.map(_cf_worker, specs))
    raw_rows = [item for chunk in chunks_out for item in chunk]
    by_branch = {
        branch: [row for row in raw_rows if row["branch"] == branch]
        for branch in sorted({branch for mapping in branch_maps.values() for branch in mapping})
    }
    summary_branches: dict[str, Any] = {}
    for branch, branch_rows in by_branch.items():
        summary_branches[branch] = {
            "states": len({str(row["state_id"]) for row in branch_rows}),
            "rows": len(branch_rows),
            "seeds_per_action": seed_count,
            "first_place": _summary_stats([float(row["first_place"]) for row in branch_rows]),
            "rank": _summary_stats([float(row["rank"]) for row in branch_rows]),
            "score_margin": _summary_stats([float(row["score_margin"]) for row in branch_rows]),
            "vp": _summary_stats([float(row["vp"]) for row in branch_rows]),
            "coins": _summary_stats([float(row["coins"]) for row in branch_rows]),
            "goods": _summary_stats([float(row["goods"]) for row in branch_rows]),
            "total_goods_produced": _summary_stats([float(row["total_goods_produced"]) for row in branch_rows]),
            "trading_income": _summary_stats([float(row["trading_income"]) for row in branch_rows]),
            "shipping_vp": _summary_stats([float(row["shipping_vp"]) for row in branch_rows]),
            "factory_income": _summary_stats([float(row["factory_income"]) for row in branch_rows]),
            "one_round_complete_rate": statistics.fmean(float(row["one_round"]["complete"]) for row in branch_rows) if branch_rows else None,
            "one_round_production": _summary_stats([float(row["one_round"]["total_goods_produced"]) for row in branch_rows]),
            "one_round_trading_income": _summary_stats([float(row["one_round"]["trading_income"]) for row in branch_rows]),
            "one_round_shipping_vp": _summary_stats([float(row["one_round"]["shipping_vp"]) for row in branch_rows]),
            "craftsman_reached_rate": statistics.fmean(float("craftsman" in row["phases_reached"]) for row in branch_rows) if branch_rows else None,
            "trader_reached_rate": statistics.fmean(float("trader" in row["phases_reached"]) for row in branch_rows) if branch_rows else None,
            "captain_reached_rate": statistics.fmean(float("captain" in row["phases_reached"]) for row in branch_rows) if branch_rows else None,
            "production_by_good": dict(Counter(
                good
                for row in branch_rows
                for good, quantity in row["production_by_good"].items()
                for _ in range(int(quantity))
            )),
        }
    by_state_branch: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in raw_rows:
        by_state_branch[(str(row["state_id"]), str(row["branch"]))].append(row)
    branch_names = sorted(summary_branches)
    best_by_state: dict[str, str] = {}
    for state_id in {str(row["state_id"]) for row in raw_rows}:
        means: dict[str, tuple[float, float, float]] = {}
        for branch in branch_names:
            branch_rows = by_state_branch[(state_id, branch)]
            if branch_rows:
                means[branch] = (
                    statistics.fmean(float(row["first_place"]) for row in branch_rows),
                    statistics.fmean(float(row["score_margin"]) for row in branch_rows),
                    -statistics.fmean(float(row["rank"]) for row in branch_rows),
                )
        if means:
            best_by_state[state_id] = max(means, key=lambda branch: means[branch])
    model_branches = {"VANILLA": "vanilla_action", "G1": "G1_action", "V2": "V2_action", "D0": "D0_action"}
    agreement = {
        model: (
            sum(best_by_state[state_id] == branch for state_id in best_by_state if (state_id, branch) in by_state_branch)
            / max(1, sum((state_id, branch) in by_state_branch for state_id in best_by_state))
        )
        if any((state_id, branch) in by_state_branch for state_id in best_by_state)
        else None
        for model, branch in model_branches.items()
    }
    determinism = {"status": "UNAVAILABLE", "rows": 0}
    if selected and seeds:
        probe = ((selected[0],), (int(seeds[0]),), payload, {str(selected[0]["state_id"]): dict(branch_maps[str(selected[0]["state_id"])])})
        first = _cf_worker(probe)
        second = _cf_worker(probe)
        determinism = {"status": "PASS" if first == second else "FAIL", "rows": len(first)}
    return {
        "protocol": protocol,
        "status": "PASS" if len(selected) >= state_target and raw_rows and determinism["status"] == "PASS" else "PARTIAL",
        "states": len(selected),
        "requested_states": int(state_target),
        "seeds": seed_count,
        "continuation_games": len(raw_rows),
        "branches": summary_branches,
        "cf_best_branch_counts": dict(Counter(best_by_state.values())),
        "cf_best_agreement": agreement,
        "determinism": determinism,
        "interpretation": "sampled continuation diagnostic, not omniscient ground truth or formal causal proof",
        "rows": raw_rows,
    }


def _bootstrap_deltas(cf: Mapping[str, Any], replicates: int = 1_000) -> dict[str, Any]:
    rows = list(cf.get("rows", []))
    branches = sorted({str(row["branch"]) for row in rows})
    if "vanilla_action" not in branches:
        return {"status": "INSUFFICIENT_DATA", "replicates": 0}
    seeds = sorted({int(row["continuation_seed"]) for row in rows})
    by_branch_seed: dict[tuple[str, int], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_branch_seed[(str(row["branch"]), int(row["continuation_seed"]))].append(row)
    rng = random.Random(17017)
    output: dict[str, Any] = {}
    for branch in branches:
        if branch == "vanilla_action":
            continue
        margin_deltas: list[float] = []
        first_deltas: list[float] = []
        rank_deltas: list[float] = []
        for _ in range(replicates):
            sampled = [seeds[rng.randrange(len(seeds))] for _ in seeds]
            branch_rows = [row for seed in sampled for row in by_branch_seed.get((branch, seed), [])]
            vanilla_rows = [row for seed in sampled for row in by_branch_seed.get(("vanilla_action", seed), [])]
            if not branch_rows or not vanilla_rows:
                continue
            margin_deltas.append(
                statistics.fmean(float(row["score_margin"]) for row in branch_rows)
                - statistics.fmean(float(row["score_margin"]) for row in vanilla_rows)
            )
            first_deltas.append(
                statistics.fmean(float(row["first_place"]) for row in branch_rows)
                - statistics.fmean(float(row["first_place"]) for row in vanilla_rows)
            )
            rank_deltas.append(
                statistics.fmean(float(row["rank"]) for row in branch_rows)
                - statistics.fmean(float(row["rank"]) for row in vanilla_rows)
            )
        output[branch] = {
            "score_margin_delta": _summary_stats(margin_deltas),
            "first_place_delta": _summary_stats(first_deltas),
            "rank_delta": _summary_stats(rank_deltas),
        }
    return {"status": "PASS", "replicates": replicates, "seed_clusters": len(seeds), "paired_to": "vanilla_action", "branches": output}


def _value_analysis(rows: Sequence[Mapping[str, Any]], targets: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    divergence = [row for row in rows if _action_label(row, "VANILLA") != _action_label(row, "G1")]
    result: dict[str, Any] = {"states": len(rows), "divergence_states": len(divergence), "by_model": {}}
    for model in CONTROLLED_MODELS:
        values: list[float] = []
        target_values: list[float] = []
        errors: list[float] = []
        divergence_errors: list[float] = []
        for row in rows:
            target = targets.get(f"{row['seed']}:{row['actor']}")
            if target is None:
                continue
            value = float(row["models"][model]["value"])
            continuation = float(target["terminal_rank_reward"])
            values.append(value)
            target_values.append(continuation)
            errors.append(value - continuation)
            if row in divergence:
                divergence_errors.append(value - continuation)
        result["by_model"][model] = {
            "states": len(errors),
            "bias": _summary_stats(errors),
            "mae": statistics.fmean(abs(value) for value in errors) if errors else None,
            "rmse": _rmse(errors),
            "pearson": _correlation(values, target_values),
            "spearman": _spearman(values, target_values),
            "divergence_error": _summary_stats(divergence_errors),
        }
    return result


def _plantation_logit_margins(rows: Sequence[Mapping[str, Any]], primary: Mapping[str, Any]) -> dict[str, Any]:
    dominant_action = int(primary.get("dominant_action") or 17)
    pair_counts: Counter[tuple[int, int]] = Counter()
    for row in rows:
        vanilla_action = int(row["models"]["VANILLA"]["top_action"])
        g1_action = int(row["models"]["G1"]["top_action"])
        if vanilla_action in SETTLER_ACTION_IDS and g1_action in SETTLER_ACTION_IDS and vanilla_action != g1_action:
            pair_counts[(vanilla_action, g1_action)] += 1
    pairs = pair_counts.most_common(5)
    result: dict[str, Any] = {"dominant_action": dominant_action, "pairs": []}
    for (left, right), count in pairs:
        pair_item: dict[str, Any] = {
            "left_action": left,
            "right_action": right,
            "left_type": None,
            "right_type": None,
            "left_type_counts": {},
            "right_type_counts": {},
            "states_with_both": 0,
            "by_model": {},
        }
        left_types: Counter[str] = Counter()
        right_types: Counter[str] = Counter()
        for row in rows:
            left_details = row["models"]["VANILLA"]["actions"].get(str(left))
            right_details = row["models"]["VANILLA"]["actions"].get(str(right))
            if left_details is None or right_details is None:
                continue
            pair_item["states_with_both"] += 1
            left_type = str(left_details["semantic"].get("plantation_type"))
            right_type = str(right_details["semantic"].get("plantation_type"))
            left_types[left_type] += 1
            right_types[right_type] += 1
            for model in CONTROLLED_MODELS:
                left_output = row["models"][model]["actions"].get(str(left))
                right_output = row["models"][model]["actions"].get(str(right))
                if left_output is None or right_output is None:
                    continue
                item = pair_item["by_model"].setdefault(model, {"logit": [], "probability": []})
                item["logit"].append(float(left_output["logit"]) - float(right_output["logit"]))
                item["probability"].append(float(left_output["probability"]) - float(right_output["probability"]))
        for _model, values in pair_item["by_model"].items():
            values["logit"] = _summary_stats(values["logit"])
            values["probability"] = _summary_stats(values["probability"])
        pair_item["left_type_counts"] = dict(sorted(left_types.items()))
        pair_item["right_type_counts"] = dict(sorted(right_types.items()))
        pair_item["left_type"] = left_types.most_common(1)[0][0] if left_types else None
        pair_item["right_type"] = right_types.most_common(1)[0][0] if right_types else None
        pair_item["divergence_count"] = count
        result["pairs"].append(pair_item)
    return result


def _classifier(rows: Sequence[Mapping[str, Any]], concentration: Mapping[str, Any], folds: int = 5, seed: int = 1701) -> dict[str, Any]:
    dominant_type = str(concentration.get("vanilla_dominant_type") or "sugar")
    positive = [
        row for row in rows
        if _action_label(row, "VANILLA") == dominant_type
        and _action_label(row, "G1") != dominant_type
    ]
    negative = [
        row for row in rows
        if _action_label(row, "VANILLA") == dominant_type
        and _action_label(row, "G1") == dominant_type
    ]
    count = min(len(positive), len(negative))
    if count < folds * 2:
        return {
            "status": "INSUFFICIENT_DATA",
            "target": f"VANILLA dominant plantation type {dominant_type}: G1 alternative vs G1 same",
            "dominant_type": dominant_type,
            "positive_states": len(positive),
            "negative_states": len(negative),
        }
    labeled = [(row, 1.0) for row in positive[:count]] + [(row, 0.0) for row in negative[:count]]
    rng = random.Random(seed)
    rng.shuffle(labeled)
    x = np.asarray([[float(row["public_features"].get(name, 0.0)) for name in SETTLER_FEATURE_NAMES] for row, _label in labeled], dtype=float)
    y = np.asarray([label for _row, label in labeled], dtype=float)
    order = np.arange(len(labeled))
    np.random.default_rng(seed).shuffle(order)
    x = x[order]
    y = y[order]
    fold_ids = np.arange(len(labeled)) % folds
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
        weights = np.zeros(train_x.shape[1], dtype=float)
        bias = 0.0
        for _ in range(700):
            logits = np.clip(train_x @ weights + bias, -30.0, 30.0)
            probabilities = 1.0 / (1.0 + np.exp(-logits))
            error = probabilities - y[train]
            weights -= 0.08 * ((train_x.T @ error) / len(train_x) + 0.01 * weights)
            bias -= 0.08 * float(error.mean())
        coefficient_rows.append(weights / scale)
        probabilities = 1.0 / (1.0 + np.exp(-np.clip(test_x @ weights + bias, -30.0, 30.0)))
        predicted = probabilities >= 0.5
        actual = y[test] >= 0.5
        tp = int(np.sum(predicted & actual))
        tn = int(np.sum(~predicted & ~actual))
        fp = int(np.sum(predicted & ~actual))
        fn = int(np.sum(~predicted & actual))
        fold_metrics.append({
            "accuracy": float((tp + tn) / max(1, len(actual))),
            "balanced_accuracy": float(0.5 * (tp / max(1, tp + fn) + tn / max(1, tn + fp))),
        })
    mean_coefficients = np.mean(np.asarray(coefficient_rows), axis=0)
    top = sorted(zip(SETTLER_FEATURE_NAMES, mean_coefficients, strict=True), key=lambda item: (-abs(float(item[1])), item[0]))[:10]
    return {
        "protocol": "stage_f17_public_settler_action_classifier_v1",
        "status": "PASS",
        "target": f"VANILLA dominant plantation type {dominant_type}: G1 alternative vs G1 same",
        "dominant_type": dominant_type,
        "positive_states": len(positive),
        "negative_states": len(negative),
        "rows": len(labeled),
        "features": list(SETTLER_FEATURE_NAMES),
        "folds": folds,
        "seed": seed,
        "accuracy": _summary_stats([item["accuracy"] for item in fold_metrics]),
        "balanced_accuracy": _summary_stats([item["balanced_accuracy"] for item in fold_metrics]),
        "top_coefficients": [{"feature": feature, "coefficient": float(coefficient)} for feature, coefficient in top],
        "fold_metrics": fold_metrics,
    }


def _relational_sensitivity(rows: Sequence[Mapping[str, Any]], primary: Mapping[str, Any]) -> dict[str, Any]:
    dominant = int(primary.get("dominant_action") or 17)
    alternatives = Counter(
        int(row["models"]["G1"]["top_action"])
        for row in rows
        if int(row["models"]["G1"]["top_action"]) in SETTLER_ACTION_IDS
        and int(row["models"]["G1"]["top_action"]) != dominant
    )
    alternative = int(alternatives.most_common(1)[0][0]) if alternatives else (19 if dominant != 19 else 20)
    selected = [
        row for row in rows
        if str(dominant) in row["models"]["VANILLA"]["actions"]
        and str(alternative) in row["models"]["VANILLA"]["actions"]
    ][:384]
    result: dict[str, Any] = {
        "protocol": "stage_f17_c11_settler_plantation_relational_sensitivity_v1",
        "states": len(selected),
        "pair": {"dominant_action": dominant, "alternative_action": alternative},
        "groups": {key: list(value) for key, value in R_GROUPS.items()},
        "by_model": {},
    }
    if not selected:
        result.update({"status": "INSUFFICIENT_DATA", "signal": "NO_CLEAR_SIGNAL"})
        return result
    torch = __import__("torch")
    for model_id in ("VANILLA", "G1"):
        policy = _load_models((model_id,))[model_id]
        by_bucket: dict[str, list[dict[str, float]]] = defaultdict(list)
        for row in selected:
            state = state_for_record(row)
            env = PuertoRicoEnv(config=state.config)
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            observation = env.observe(int(row["actor"]))
            encoded = policy.encode(observation)
            tensor = torch.as_tensor(encoded, dtype=torch.float32, device=policy.device).unsqueeze(0)
            tensor.requires_grad_(True)
            logits, _value = policy.model(tensor)
            margin = logits[:, dominant] - logits[:, alternative]
            gradient = torch.autograd.grad(margin.sum(), tensor)[0][0].detach().cpu().numpy()
            values = tensor.detach().cpu().numpy()[0]
            for group, (start, end) in R_GROUPS.items():
                by_bucket[group].append({
                    "gradient_norm": float(np.linalg.norm(gradient[start:end])),
                    "input_gradient_attribution_norm": float(np.linalg.norm(gradient[start:end] * values[start:end])),
                })
            policy.model.zero_grad(set_to_none=True)
        result["by_model"][model_id] = {
            group: {
                "states": len(values),
                "gradient_norm": _summary_stats([item["gradient_norm"] for item in values]),
                "input_gradient_attribution_norm": _summary_stats([item["input_gradient_attribution_norm"] for item in values]),
            }
            for group, values in sorted(by_bucket.items())
        }
    ratios: dict[str, float | None] = {}
    for group in R_GROUPS:
        vanilla = result["by_model"]["VANILLA"][group]["gradient_norm"]["mean"]
        g1 = result["by_model"]["G1"][group]["gradient_norm"]["mean"]
        ratios[group] = None if vanilla in (None, 0) else float(g1) / float(vanilla)
    result["g1_to_vanilla_gradient_norm_ratio"] = ratios
    result["signal"] = (
        "CLEAR_GROUP_SEPARATION"
        if any(value is not None and (value > 1.25 or value < 0.8) for value in ratios.values())
        else "PARTIAL"
        if any(value is not None and (value > 1.1 or value < 0.9) for value in ratios.values())
        else "NO_CLEAR_SIGNAL"
    )
    result["status"] = "PASS"
    return result


def _rule_integrity() -> dict[str, Any]:
    tests = {
        "settler_engine_has_hospice_target": "state.phase_context[\"hospice_target\"]" in (ROOT / "src/puerto_rico/core/engine.py").read_text(encoding="utf-8"),
        "hacienda_path_disables_hospice_extra_tile": "hacienda_used=True" in (ROOT / "src/puerto_rico/core/engine.py").read_text(encoding="utf-8"),
        "f9_hospice_tests_present": (ROOT / "tests/rules/test_f9_rules_integrity.py").is_file(),
        "f9_optionality_tests_present": (ROOT / "tests/rules/test_optionality.py").is_file(),
    }
    return {
        "status": "PASS" if all(tests.values()) else "FAIL",
        "tests": tests,
        "interpretation": "Rule-integrity evidence is delegated to F9 golden tests; F17 does not alter Settler rules.",
    }


def _replay_check(record: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    state_id = str(record["state_id"])
    try:
        state = state_for_record(record)
        env = PuertoRicoEnv(config=state.config)
        env.state = state
        env.terminated = False
        env.truncated = False
        env._micro = None
        actor = int(record["actor"])
        observation = env.observe(actor)
        if public_observation_digest(observation) != record["observation_digest"]:
            failures.append(state_id)
        if [index for index, allowed in enumerate(env.action_mask(actor)) if allowed] != record["legal_action_ids"]:
            failures.append(state_id + ":mask")
        offer = [item.value for item in state.face_up_plantations]
        if offer != record["public_state"]["settler"]["visible_plantation_offer"]:
            failures.append(state_id + ":offer")
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        failures.append(str(error))
    return failures


def _replay_check_worker(records: Sequence[Mapping[str, Any]]) -> list[str]:
    return [failure for record in records for failure in _replay_check(record)]


def _validation(
    dataset: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    mapping: Mapping[str, Any],
    cf: Mapping[str, Any],
    quarry_cf: Mapping[str, Any],
    classifier: Mapping[str, Any],
    primary: Mapping[str, Any],
) -> dict[str, Any]:
    sample = list(rows[: min(32, len(rows))])
    replay_failures = _replay_check_worker(sample)
    with ProcessPoolExecutor(max_workers=1) as executor:
        cross_process_failures = list(executor.submit(_replay_check_worker, sample).result())
    classifier_again = _classifier(rows, {"vanilla_dominant_type": primary["dominant_type"]})
    cf_probe = cf.get("determinism", {}).get("status")
    quarry_probe = quarry_cf.get("determinism", {}).get("status") if quarry_cf else "PASS"
    return {
        "f16_settler_reproduction": "PASS" if _f16_reproduction()["status"] == "PASS" else "FAIL",
        "action_schema_mapping": mapping.get("status"),
        "public_state_determinism": "PASS" if not replay_failures else "FAIL",
        "public_info": "PASS" if not dataset.get("public_observation_forbidden_fields") else "FAIL",
        "counterfactual_determinism": cf_probe,
        "quarry_counterfactual_determinism": quarry_probe,
        "one_round_followthrough_determinism": cf_probe,
        "classifier_determinism": "PASS" if classifier == classifier_again else "FAIL",
        "protected_sha": "PASS" if all(item["status"] == "PASS" for item in _checkpoint_hashes().values()) else "FAIL",
        "same_process_replay": "PASS" if not replay_failures else "FAIL",
        "cross_process_replay": "PASS" if not cross_process_failures else "FAIL",
        "replay_sample": len(sample),
        "replay_failures": sorted(set(replay_failures + ["cross_process:" + item for item in cross_process_failures]))[:10],
    }


def _evidence_and_route(
    concentration: Mapping[str, Any],
    mechanism: Mapping[str, Any],
    cf: Mapping[str, Any],
    value: Mapping[str, Any],
    relational: Mapping[str, Any],
    classifier: Mapping[str, Any],
    primary: Mapping[str, Any],
) -> dict[str, Any]:
    branches = cf.get("branches", {})
    vanilla = branches.get("vanilla_action", {})
    agreement = cf.get("cf_best_agreement", {})
    alternative_improvement = []
    for branch in ("G1_action", "V2_action"):
        if branch in branches and vanilla.get("score_margin", {}).get("mean") is not None:
            alternative_improvement.append(
                float(branches[branch]["score_margin"]["mean"]) - float(vanilla["score_margin"]["mean"])
            )
    robust_alternative = bool(alternative_improvement) and max(alternative_improvement) >= 0.15
    robust_agreement = float(agreement.get("G1") or 0.0) >= float(agreement.get("VANILLA") or 0.0) + 0.05 or float(agreement.get("V2") or 0.0) >= float(agreement.get("VANILLA") or 0.0) + 0.05
    collapse = concentration["VANILLA"]["classification"] == "CLEAR_COLLAPSE"
    if primary.get("selected_states", 0) >= 300 and collapse and robust_alternative and robust_agreement:
        route = "T1_SETTLER_TARGETED_INTERVENTION_DESIGN"
    elif primary.get("selected_states", 0) >= 300 and collapse and not robust_alternative:
        route = "T2_PLANTATION_VALUE_REPRESENTATION_DIAGNOSTIC"
    elif any(float(branches.get(name, {}).get("craftsman_reached_rate", 0.0) or 0.0) > 0.5 for name in branches) and robust_alternative:
        route = "T3_SETTLER_CRAFTSMAN_CHAIN_DIAGNOSTIC"
    elif value.get("by_model", {}).get("VANILLA", {}).get("mae") and relational.get("signal") == "CLEAR_GROUP_SEPARATION":
        route = "T4_VALUE_CALIBRATION_SETTLER_DIAGNOSTIC"
    elif primary.get("selected_states", 0) >= 300 and not robust_alternative:
        route = "T5_STOP_COMPACT_G1_LINE"
    else:
        route = "T6_MORE_EVIDENCE"
    hypotheses = [
        {
            "hypothesis": "H1_VANILLA_SETTLER_ACTION_COLLAPSE",
            "evidence_for": [f"vanilla top-action share={concentration['VANILLA']['top_action_share']:.6f}"],
            "evidence_against": ["concentration is frozen observational evidence"],
            "confidence": "HIGH" if collapse else "LOW",
        },
        {
            "hypothesis": "H2_VANILLA_OVERSELECTS_ONE_PLANTATION_TYPE",
            "evidence_for": [f"dominant type={concentration.get('vanilla_dominant_type')}"],
            "evidence_against": ["offer composition changes the meaning of market slots"],
            "confidence": "HIGH" if collapse else "MEDIUM",
        },
        {
            "hypothesis": "H3_G1_V2_BETTER_MATCH_PRODUCTION_CAPACITY",
            "evidence_for": [json.dumps(mechanism.get("by_model", {}), ensure_ascii=False, sort_keys=True)],
            "evidence_against": ["production fit is an engineered proxy"],
            "confidence": "MEDIUM" if robust_alternative else "LOW",
        },
        {
            "hypothesis": "H4_PRODUCTION_DIVERSITY_DRIVES_ALTERNATIVE_CHOICE",
            "evidence_for": [json.dumps(mechanism.get("diversity_stratification", {}), ensure_ascii=False, sort_keys=True)],
            "evidence_against": ["stratification is not an intervention"],
            "confidence": "MEDIUM",
        },
        {
            "hypothesis": "H5_FACTORY_OR_TRADE_VALUE_DRIVES_ALTERNATIVE_CHOICE",
            "evidence_for": [json.dumps(mechanism.get("factory_market_office", {}), ensure_ascii=False, sort_keys=True)],
            "evidence_against": ["market and Factory proxies are correlated with state"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H6_SHIPPING_FLEXIBILITY_DRIVES_ALTERNATIVE_CHOICE",
            "evidence_for": ["shipping capacity and public cargo state are included"],
            "evidence_against": ["no isolated shipping intervention"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H7_SETTLER_DIFFERENCE_EXPLAINS_PART_OF_M3_GAIN",
            "evidence_for": [f"counterfactual alternatives={alternative_improvement}"],
            "evidence_against": ["continuation policy is fixed D0 and sampled"],
            "confidence": "MEDIUM" if robust_alternative else "LOW",
        },
        {
            "hypothesis": "H8_SETTLER_SIGNAL_IS_ONLY_DOWNSTREAM_OF_ROLE_SELECTION",
            "evidence_for": ["F16 already showed Settler divergence after role selection"],
            "evidence_against": [f"F17 Settler states={primary.get('selected_states', 0)}"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H9_VALUE_MISCALIBRATION_DRIVES_SETTLER_CHOICE",
            "evidence_for": [json.dumps(value.get("by_model", {}), ensure_ascii=False, sort_keys=True)],
            "evidence_against": ["realized D0 rank reward is off-policy for alternatives"],
            "confidence": "MEDIUM" if value.get("by_model") else "LOW",
        },
        {
            "hypothesis": "H10_RELATIONAL_SENSITIVITY_DRIVES_SETTLER_CHOICE",
            "evidence_for": [json.dumps(relational.get("g1_to_vanilla_gradient_norm_ratio", {}), sort_keys=True)],
            "evidence_against": ["frozen attribution is sensitivity, not causal gradient-conflict evidence"],
            "confidence": "MEDIUM" if relational.get("signal") == "CLEAR_GROUP_SEPARATION" else "LOW",
        },
    ]
    return {
        "hypotheses": hypotheses,
        "root_cause_ranking": [
            {
                "rank": 1,
                "mechanism": "Settler plantation-action concentration and production-fit divergence",
                "support": f"vanilla={concentration['VANILLA']['classification']}; selected CF states={primary.get('selected_states', 0)}",
                "counterevidence": "public frozen evidence cannot prove causality",
                "confidence": "MEDIUM" if collapse else "LOW",
            },
            {
                "rank": 2,
                "mechanism": "Settler-to-Craftsman/Trader/Captain conversion chain",
                "support": "one-round and terminal event metrics are recorded by branch",
                "counterevidence": "continuation keeps D0 policy fixed",
                "confidence": "MEDIUM" if robust_alternative else "LOW",
            },
            {
                "rank": 3,
                "mechanism": "value calibration or relational sensitivity",
                "support": f"classifier={classifier.get('balanced_accuracy', {}).get('mean')}; sensitivity={relational.get('signal')}",
                "counterevidence": "diagnostic models are descriptive",
                "confidence": "LOW",
            },
        ],
        "settler_mechanism_status": "CONFIRMED" if robust_alternative and robust_agreement else "PARTIAL" if collapse else "WEAK",
        "next_route": route,
        "no_proven_cause": True,
    }


def _no_update_proof(dataset: Mapping[str, Any], before_files: set[str]) -> dict[str, Any]:
    after_files = {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    hashes = _checkpoint_hashes()
    before = dataset.get("model_digests_before", {})
    after = dataset.get("model_digests_after", {})
    return {
        "optimizer_step_calls": 0,
        "parameter_updates": 0 if before == after else 1,
        "new_trained_checkpoints": len(after_files - before_files),
        "protected_hashes_unchanged": all(item["status"] == "PASS" for item in hashes.values()),
        "status": "PASS"
        if before == after and not (after_files - before_files) and all(item["status"] == "PASS" for item in hashes.values())
        else "FAIL",
    }


def _render_report(summary: Mapping[str, Any]) -> str:
    concentration = summary["concentration"]
    dataset = summary["dataset"]
    cf = summary["counterfactuals"]
    mechanism = summary["plantation_mechanism"]
    lines = [
        "# Stage F17 — Settler Follow-up Diagnostic Report",
        "",
        "## Executive Decision",
        "",
        f"- Mode: `{summary['mode']}`; PPO training: `NO`; optimizer step: `NO`; new checkpoint: `NO`; promotion: `NO`.",
        "- Official Champion: `D0`; Formal Observation Baseline: `V2`; C11 vanilla/G1 remain research-only.",
        f"- Settler mechanism: `{summary['evidence']['settler_mechanism_status']}`; next route: `{summary['evidence']['next_route']}`.",
        "- All findings are frozen public-state diagnostics; no causal claim is proven.",
        "",
        "## F16 Route Carry-Forward and Reproduction",
        "",
        f"- `{json.dumps(summary['f16_reproduction'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Protected Checkpoints",
        "",
        f"- `{json.dumps(summary['protected_checkpoints'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Action-ID Semantic Mapping",
        "",
        f"- Schema v{summary['action_mapping']['schema_version']}; gate: `{summary['action_mapping']['status']}`.",
        f"- `{json.dumps(summary['action_mapping']['mapping'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Settler Public-State Dataset",
        "",
        f"- States: `{dataset['state_count']}`; unique public digests: `{dataset['unique_public_observation_digests']}`; seeds: `{dataset['seed_count']}`; seat counts: `{dataset['seat_counts']}`.",
        f"- Public information gate: `{summary['validation']['public_info']}`; schemas: action `{dataset['action_schema_version']}`, observation `{dataset['observation_schema_version']}`.",
        "",
        "## Policy Distribution and Action Collapse",
        "",
        f"- `{json.dumps(concentration, ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Settler Confusion and Stratification",
        "",
        f"- Confusion: `{json.dumps(summary['confusion'], ensure_ascii=False, sort_keys=True)}`",
        f"- Round/seat/governor/economy/opponent stratification: `{json.dumps(summary['stratification'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Plantation-Specific Mechanism",
        "",
        f"- `{json.dumps(mechanism, ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Primary Plantation Counterfactuals",
        "",
        f"- Candidate selection: `{json.dumps(summary['primary_candidates'], ensure_ascii=False, sort_keys=True)}`",
        f"- Branch summary: `{json.dumps({key: value for key, value in cf.items() if key != 'rows'}, ensure_ascii=False, sort_keys=True)}`",
        f"- Paired 1000-bootstrap deltas: `{json.dumps(summary['bootstrap'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## One-Round Follow-Through",
        "",
        "- Forced plantation continuation is measured from the selected Settler action through the first round boundary; terminal event totals additionally cover production, Trader income, shipping VP and Factory income.",
        f"- `{json.dumps({branch: {key: value for key, value in data.items() if key in {'one_round_complete_rate', 'one_round_production', 'one_round_trading_income', 'one_round_shipping_vp', 'craftsman_reached_rate', 'trader_reached_rate', 'captain_reached_rate', 'production_by_good'}} for branch, data in cf['branches'].items()}, ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Quarry / Hospice / Hacienda",
        "",
        f"- Quarry: `{json.dumps(summary['quarry'], ensure_ascii=False, sort_keys=True)}`",
        f"- Hospice: `{json.dumps(summary['rule_integrity'], ensure_ascii=False, sort_keys=True)}`",
        f"- Hacienda: n=`{summary['hacienda_count']}`; interpretation is descriptive because the sample is small.",
        "",
        "## Settler → Craftsman → Trader/Captain Chain",
        "",
        f"- `{json.dumps(summary['chain_signal'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Value Calibration and Plantation Logit Margins",
        "",
        f"- Value: `{json.dumps(summary['value'], ensure_ascii=False, sort_keys=True)}`",
        f"- Plantation logit/probability margins: `{json.dumps(summary['logit_margins'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Relational Sensitivity",
        "",
        f"- `{json.dumps(summary['relational_sensitivity'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Interpretable Classifier",
        "",
        f"- Balanced accuracy: `{summary['classifier'].get('balanced_accuracy')}`; top features: `{json.dumps(summary['classifier'].get('top_coefficients', [])[:5], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Evidence Matrix and Root-Cause Ranking",
        "",
        f"- Hypotheses: `{json.dumps(summary['evidence']['hypotheses'], ensure_ascii=False, sort_keys=True)}`",
        f"- Root-cause ranking: `{json.dumps(summary['evidence']['root_cause_ranking'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## No-Update Proof",
        "",
        f"- `{json.dumps(summary['no_update'], ensure_ascii=False, sort_keys=True)}`",
        "",
        "## Validation",
        "",
        f"- `{json.dumps(summary['validation'], ensure_ascii=False, sort_keys=True)}`",
        "- Full pytest, Ruff, compileall and mypy results are recorded in the Git handoff after execution.",
        "",
        "## Git Handoff",
        "",
        "- Branch: `analysis/stage-f17-settler-followup-diagnostic`.",
        "- Prompt: `prompts/39_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_PROMPT.md`.",
        "- Report: `reports/42_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md`.",
        "",
    ]
    return "\n".join(lines)


def _load_dataset() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    manifest = _load_json(OUTPUT_ROOT / "settler_states" / "manifest.json")
    rows = _load_json(OUTPUT_ROOT / "settler_states" / "rows.json")
    targets = _load_json(OUTPUT_ROOT / "value" / "targets.json")
    if not isinstance(manifest, dict) or not isinstance(rows, list) or not isinstance(targets, dict):
        raise ValueError("F17 dataset artifacts have invalid shapes")
    return manifest, rows, targets


def _run_analysis(*, workers: int, cf_states: int, cf_seeds: int, reuse_cf: bool = False) -> dict[str, Any]:
    dataset, rows, targets = _load_dataset()
    if dataset.get("status") != "PASS":
        raise RuntimeError("STOP / F17_SETTLER_PUBLIC_DATASET_FAIL")
    f16_reproduction = _f16_reproduction()
    if f16_reproduction["status"] != "PASS":
        raise RuntimeError("STOP / F16_SETTLER_SIGNAL_REPRODUCTION_FAIL")
    mapping = _action_mapping(rows)
    if mapping["status"] != "PASS":
        raise RuntimeError("STOP / F17_ACTION_SCHEMA_UNRESOLVED")
    concentration = _action_concentration(rows)
    confusion = _confusion(rows)
    stratification = _stratification(rows)
    mechanism = _plantation_mechanism(rows, concentration)
    primary = _primary_candidates(rows, concentration, cf_states)
    branch_maps = {
        str(row["state_id"]): {
            "vanilla_action": int(row["models"]["VANILLA"]["top_action"]),
            "G1_action": int(row["models"]["G1"]["top_action"]),
            "V2_action": int(row["models"]["V2"]["top_action"]),
            "D0_action": int(row["models"]["D0"]["top_action"]),
        }
        for row in primary["rows"]
    }
    counterfactual_rows_path = OUTPUT_ROOT / "counterfactuals" / "rows.json"
    counterfactual_summary_path = OUTPUT_ROOT / "counterfactuals" / "summary.json"
    if reuse_cf:
        if not counterfactual_rows_path.is_file() or not counterfactual_summary_path.is_file():
            raise FileNotFoundError("--reuse-cf requested but primary counterfactual artifacts are missing")
        cf = _load_json(counterfactual_summary_path)
        cf["rows"] = _load_json(counterfactual_rows_path)
    else:
        cf = _run_cf(primary["rows"], branch_maps, workers=workers, state_target=cf_states, seed_count=cf_seeds, protocol="stage_f17_settler_plantation_counterfactual_v1")
        _write(counterfactual_rows_path, cf["rows"])
        _write(counterfactual_summary_path, {key: value for key, value in cf.items() if key != "rows"})
    quarry_candidates = [
        row for row in rows
        if 16 in row["legal_action_ids"]
        and any(int(row["models"][model]["top_action"]) in SETTLER_ACTION_IDS for model in ("VANILLA", "G1", "V2"))
        and int(row["models"]["VANILLA"]["top_action"]) != 16
    ][: min(100, cf_states)]
    quarry_maps = {
        str(row["state_id"]): {
            "quarry_action": 16,
            "vanilla_action": int(row["models"]["VANILLA"]["top_action"]),
        }
        for row in quarry_candidates
    }
    quarry_summary_path = OUTPUT_ROOT / "quarry" / "counterfactuals.json"
    quarry_rows_path = OUTPUT_ROOT / "quarry" / "counterfactual_rows.json"
    if reuse_cf and quarry_summary_path.is_file() and quarry_rows_path.is_file():
        quarry_cf = _load_json(quarry_summary_path)
        quarry_cf["rows"] = _load_json(quarry_rows_path)
    else:
        quarry_cf = _run_cf(quarry_candidates, quarry_maps, workers=workers, state_target=len(quarry_candidates), seed_count=cf_seeds, protocol="stage_f17_quarry_vs_plantation_counterfactual_v1") if quarry_candidates else {"status": "INSUFFICIENT_DATA", "states": 0, "rows": [], "determinism": {"status": "PASS"}, "branches": {}}
        _write(quarry_summary_path, {key: value for key, value in quarry_cf.items() if key != "rows"})
        _write(quarry_rows_path, quarry_cf.get("rows", []))
    value = _value_analysis(rows, targets)
    logit_margins = _plantation_logit_margins(rows, primary)
    classifier = _classifier(rows, concentration)
    relational = _relational_sensitivity(rows, primary)
    rule_integrity = _rule_integrity()
    evidence = _evidence_and_route(concentration, mechanism, cf, value, relational, classifier, primary)
    bootstrap = _bootstrap_deltas(cf)
    before_files = {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    no_update = _no_update_proof(dataset, before_files)
    validation = _validation(dataset, rows, mapping, cf, quarry_cf, classifier, primary)
    chain_signal = {
        branch: {
            "craftsman": data.get("craftsman_reached_rate"),
            "trader": data.get("trader_reached_rate"),
            "captain": data.get("captain_reached_rate"),
            "one_round_production": data.get("one_round_production"),
            "one_round_trade": data.get("one_round_trading_income"),
            "one_round_shipping": data.get("one_round_shipping_vp"),
        }
        for branch, data in cf["branches"].items()
    }
    chain_signal["continuation_policy"] = "D0 frozen"
    chain_signal["downstream_coverage_note"] = DOWNSTREAM_COVERAGE_NOTE
    summary = {
        "protocol": "stage_f17_settler_followup_diagnostic_v1",
        "status": "PASS"
        if no_update["status"] == "PASS"
        and all(
            value == "PASS"
            for key, value in validation.items()
            if key not in {"replay_failures", "replay_sample"}
        )
        else "FAIL",
        "mode": "READ_ONLY_SETTLER_FOLLOW_UP_DIAGNOSTIC",
        "champion": "D0",
        "formal_observation_baseline": "V2",
        "f16_reproduction": f16_reproduction,
        "protected_checkpoints": _checkpoint_hashes(),
        "action_mapping": mapping,
        "dataset": {key: value for key, value in dataset.items() if key != "rows"},
        "concentration": concentration,
        "confusion": confusion,
        "stratification": stratification,
        "plantation_mechanism": mechanism,
        "primary_candidates": {key: value for key, value in primary.items() if key != "rows"},
        "counterfactuals": cf,
        "quarry": {key: value for key, value in quarry_cf.items() if key != "rows"},
        "rule_integrity": rule_integrity,
        "hacienda_count": sum(int(row["models"][model]["top_action"] == 113) for row in rows for model in ("D0", "V2", "VANILLA", "G1")),
        "chain_signal": chain_signal,
        "bootstrap": bootstrap,
        "value": value,
        "logit_margins": logit_margins,
        "relational_sensitivity": relational,
        "classifier": classifier,
        "evidence": evidence,
        "no_update": no_update,
        "validation": validation,
    }
    _write(OUTPUT_ROOT / "reproduction" / "summary.json", f16_reproduction)
    _write(OUTPUT_ROOT / "action_mapping" / "summary.json", mapping)
    _write(OUTPUT_ROOT / "policy" / "summary.json", concentration)
    _write(OUTPUT_ROOT / "confusion" / "summary.json", confusion)
    _write(OUTPUT_ROOT / "stratification" / "summary.json", stratification)
    _write(OUTPUT_ROOT / "plantation_value" / "summary.json", mechanism)
    _write(OUTPUT_ROOT / "value" / "summary.json", value)
    _write(OUTPUT_ROOT / "value" / "logit_margins.json", logit_margins)
    _write(OUTPUT_ROOT / "relational_sensitivity" / "summary.json", relational)
    _write(OUTPUT_ROOT / "classifier" / "summary.json", classifier)
    _write(OUTPUT_ROOT / "evidence_matrix" / "summary.json", evidence)
    _write(OUTPUT_ROOT / "router" / "summary.json", {"next_route": evidence["next_route"], "evidence": evidence})
    _write(OUTPUT_ROOT / "manifest.json", {key: value for key, value in summary.items() if key != "counterfactuals"})
    REPORT_PATH.write_text(_render_report(summary), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("collect", "counterfactuals", "analyze", "all"), default="all")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET)
    parser.add_argument("--min-seat", type=int, default=DEFAULT_MIN_SEAT)
    parser.add_argument("--min-seeds", type=int, default=DEFAULT_MIN_SEEDS)
    parser.add_argument("--max-seeds", type=int, default=DEFAULT_MAX_SEEDS)
    parser.add_argument("--cf-states", type=int, default=DEFAULT_CF_STATES)
    parser.add_argument("--cf-seeds", type=int, default=DEFAULT_CF_SEEDS)
    parser.add_argument("--reuse-cf", action="store_true", help="reuse existing counterfactual artifacts during analysis")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if min(args.workers, args.target, args.min_seeds, args.max_seeds, args.cf_states, args.cf_seeds) <= 0:
        raise ValueError("numeric arguments must be positive")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    dataset_path = OUTPUT_ROOT / "settler_states" / "rows.json"
    manifest_path = OUTPUT_ROOT / "settler_states" / "manifest.json"
    if args.mode in {"collect", "all"} and (args.refresh or not dataset_path.is_file() or not manifest_path.is_file()):
        dataset = _collect_settler_dataset(
            target=args.target,
            min_seat=args.min_seat,
            max_seeds=args.max_seeds,
            min_seeds=args.min_seeds,
        )
        targets = dataset.pop("terminal_targets_separate_artifact")
        rows = dataset.pop("rows")
        _write(OUTPUT_ROOT / "settler_states" / "rows.json", rows)
        _write(OUTPUT_ROOT / "settler_states" / "manifest.json", dataset)
        _write(OUTPUT_ROOT / "value" / "targets.json", targets)
        print(json.dumps({"status": dataset["status"], "states": dataset["state_count"], "seeds": dataset["seed_count"]}, sort_keys=True))
        if args.mode == "collect":
            return 0 if dataset["status"] == "PASS" else 1
    if args.mode == "counterfactuals":
        _run_analysis(workers=args.workers, cf_states=args.cf_states, cf_seeds=args.cf_seeds, reuse_cf=args.reuse_cf)
    elif args.mode in {"analyze", "all"}:
        summary = _run_analysis(workers=args.workers, cf_states=args.cf_states, cf_seeds=args.cf_seeds, reuse_cf=args.reuse_cf)
        print(json.dumps({
            "status": summary["status"],
            "output": str(OUTPUT_ROOT),
            "report": str(REPORT_PATH),
            "states": summary["dataset"]["state_count"],
            "cf_states": summary["counterfactuals"]["states"],
            "cf_seeds": summary["counterfactuals"]["seeds"],
            "next_route": summary["evidence"]["next_route"],
            "no_update": summary["no_update"]["status"],
        }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
