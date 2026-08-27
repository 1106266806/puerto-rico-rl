"""Run the Expert Bot Pool v3 scenario, privacy, replay, and freeze checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.bots.expert_bots import (
    GenericStrongPlayBot,
    HaciendaHospiceExpansionBotV3,
    QuarryBuildingBotV3,
    SingleLuxuryDiversifiedBotV3,
)
from puerto_rico.bots.expert_tactics import SharedTacticalLayer
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, PlantationType
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_v3 import (
    EXPERT_BOT_LABELS,
    expert_pool_v3_manifest,
    play_expert_v3_game,
    validate_expert_pool_v3_registry,
)
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_e3_protocol import validate_seed_manifests


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _observation(seed: int) -> dict[str, Any]:
    state = new_game(seed=seed)
    return {key: value.copy() for key, value in policy_observation(state, state.governor).items()}


def _set_building(
    observation: dict[str, Any], kind: BuildingKind, *, count: int, occupied: int = 0
) -> None:
    index = list(BuildingKind).index(kind)
    observation["buildings"][0, index, 0] = count
    observation["buildings"][0, index, 1] = occupied


def _set_plantation(
    observation: dict[str, Any], kind: PlantationType, *, count: int, occupied: int = 0
) -> None:
    index = list(PlantationType).index(kind)
    observation["island"][0, index, 0] = count
    observation["island"][0, index, 1] = occupied


def _generic_rollout() -> dict[str, Any]:
    env = PuertoRicoEnv()
    env.reset(seed=78000)
    policies = {seat: GenericStrongPlayBot() for seat in range(4)}
    decisions = 0
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            return {"status": "FAIL", "reason": "missing pending decision"}
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        action_id = policies[actor].act(env.observe(actor), decision, mask)
        if not mask[action_id]:
            return {"status": "FAIL", "reason": "generic fallback selected illegal action"}
        env.step(action_id)
        decisions += 1
        if decisions > 4000:
            return {"status": "FAIL", "reason": "generic fallback exceeded rollout bound"}
    return {"status": "PASS", "decisions": decisions, "state_hash": env.replay_id}


def _scenario_checks() -> dict[str, Any]:
    sld = SingleLuxuryDiversifiedBotV3()
    sld_observation = _observation(78001)
    sld_observation["global_features"][0] = 9
    sld_plan_b = sld._plan_b_active(sld_observation)

    qb = QuarryBuildingBotV3()
    qb_observation = _observation(78002)
    opening_value = qb.quarry_marginal_value(qb_observation)
    qb_observation["global_features"][0] = 11
    late_value = qb.quarry_marginal_value(qb_observation)
    qb_plan_b = qb._plan_b_active(qb_observation)

    hhe = HaciendaHospiceExpansionBotV3()
    hhe_observation = _observation(78003)
    hhe_observation["global_features"][0] = 10
    hhe_observation["global_features"][5] = 2
    _set_plantation(hhe_observation, PlantationType.CORN, count=10, occupied=1)
    stop_rule = hhe.expansion_stop_rule(hhe_observation)

    checks = {
        "sld_plan_b_after_late_uncommitted_route": sld_plan_b,
        "sld_late_factory_harbor_abort": sld._factory_harbor_abort(sld_observation),
        "qb_cash_gap_nonnegative": qb.cash_needed_for_next_build_targets(qb_observation) >= 0,
        "qb_quarry_value_declines_late": opening_value > late_value,
        "qb_plan_b_after_failed_timing": qb_plan_b,
        "hhe_expansion_stop_rule": bool(stop_rule["stop"] and stop_rule["reasons"]),
        "hhe_plan_b_after_stop": hhe._plan_b_active(hhe_observation),
        "tactical_threat_is_public": SharedTacticalLayer.score_opponent_threat(hhe_observation)
        >= 0,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "hhe_stop_rule": stop_rule,
        "qb_values": {"opening": opening_value, "late": late_value},
    }


def _hidden_and_determinism_checks() -> dict[str, Any]:
    state = new_game(seed=78004)
    if state.pending_decision is None:
        return {"status": "FAIL", "reason": "missing setup decision"}
    first = policy_observation(state, state.governor)
    mask = ActionCodec.legal_action_mask(state, state.pending_decision)
    bot = HaciendaHospiceExpansionBotV3()
    first_action = bot.act(first, state.pending_decision, mask)
    state.players[(state.governor + 1) % 4].secret_vp = 97
    state.plantation_deck.reverse()
    second = policy_observation(state, state.governor)
    hidden_unchanged = all((first[key] == second[key]).all() for key in first)
    same_action = first_action == bot.act(second, state.pending_decision, mask)
    first_game = play_expert_v3_game(
        seed=78005,
        labels=("SLD_v2", "QB_v2", "HHE_v2", "R"),
        permutation_index=0,
    )
    second_game = play_expert_v3_game(
        seed=78005,
        labels=("SLD_v2", "QB_v2", "HHE_v2", "R"),
        permutation_index=0,
    )
    return {
        "status": "PASS"
        if hidden_unchanged
        and same_action
        and first_game["state_hash"] == second_game["state_hash"]
        else "FAIL",
        "hidden_observation_unchanged": hidden_unchanged,
        "same_first_action": same_action,
        "replay_hash_equal": first_game["state_hash"] == second_game["state_hash"],
        "state_hash": first_game["state_hash"],
    }


def _report_checks(report_dir: Path) -> dict[str, Any]:
    paths = sorted(path for path in report_dir.glob("*.json") if path.name != "manifest.json")
    forbidden = {"secret_vp", "plantation_deck", "rng_state", "hidden_deck"}
    errors: list[str] = []
    for path in paths:
        payload = _read(path)
        if not payload.get("state_hash") or not payload.get("decision_trace"):
            errors.append(f"incomplete report: {path.name}")
        for item in payload.get("decision_trace", []):
            legal = item.get("legal_action_ids", [])
            if item.get("action_id") not in legal:
                errors.append(f"illegal trace action: {path.name}:{item.get('decision_index')}")
            explanation = item.get("policy_explanation")
            encoded = json.dumps(explanation, ensure_ascii=False).lower()
            if any(name.lower() in encoded for name in forbidden):
                errors.append(f"hidden field in policy explanation: {path.name}")
    return {
        "status": "PASS" if paths and not errors else "FAIL",
        "report_count": len(paths),
        "errors": errors,
    }


def _calibration_checks(calibration_dir: Path) -> dict[str, Any]:
    manifest_path = calibration_dir / "manifest.json"
    errors: list[str] = []
    if not manifest_path.is_file():
        return {"status": "FAIL", "errors": ["missing calibration manifest"]}
    manifest = _read(manifest_path)
    if not manifest.get("required_suites_complete"):
        errors.append("required calibration suites incomplete")
    group_to_label = {"SLD": "SLD_v2", "QB": "QB_v2", "HHE": "HHE_v2"}
    examples: dict[str, int] = {label: 0 for label in EXPERT_BOT_LABELS}
    for suite in manifest.get("suites", []):
        result_path = calibration_dir / suite / "result.json"
        if not result_path.is_file():
            errors.append(f"missing suite result: {suite}")
            continue
        result = _read(result_path)
        for group, behavior in result.get("behavior", {}).items():
            label = group_to_label.get(group, group)
            if label in examples:
                examples[label] += len(behavior.get("representative_behaviors", []))
    errors.extend(
        f"{label} has fewer than five representative behaviors"
        for label, count in examples.items()
        if count < 5
    )
    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "examples": examples}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, default=Path("runs/expert_bot_calibration/v3"))
    parser.add_argument("--reports", type=Path, default=Path("runs/game_reports/expert_bots_v3"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_calibration/v3/freeze_validation.json"),
    )
    args = parser.parse_args()
    registry = validate_expert_pool_v3_registry()
    scenarios = _scenario_checks()
    generic = _generic_rollout()
    hidden = _hidden_and_determinism_checks()
    reports = _report_checks(args.reports)
    calibration = _calibration_checks(args.calibration)
    seeds = validate_seed_manifests()
    checks = {
        "registry": registry["status"] == "PASS",
        "exactly_three_expert_bots": tuple(expert_pool_v3_manifest()["labels"])
        == EXPERT_BOT_LABELS,
        "scenarios": scenarios["status"] == "PASS",
        "generic_fallback_rollout": generic["status"] == "PASS",
        "hidden_info_and_determinism": hidden["status"] == "PASS",
        "battle_reports": reports["status"] == "PASS",
        "calibration": calibration["status"] == "PASS",
        "seed_manifest": seeds["status"] == "PASS",
    }
    decisions = {
        label: "FROZEN" if all(checks.values()) else "NEEDS_REVISION" for label in EXPERT_BOT_LABELS
    }
    result = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "pool_decision": "READY"
        if all(decision == "FROZEN" for decision in decisions.values())
        else "NOT_READY",
        "expert_bots_in_track_a_training": False,
        "checks": checks,
        "decisions": decisions,
        "registry": registry,
        "scenarios": scenarios,
        "generic_fallback": generic,
        "hidden_info_and_determinism": hidden,
        "battle_reports": reports,
        "calibration": calibration,
        "seeds": seeds,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
