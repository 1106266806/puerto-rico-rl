"""Validate Expert Bot determinism, information boundaries, and battle replay."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.bots.expert_bots import QuarryBuildingBot, SingleLuxuryDiversifiedBot
from puerto_rico.core.engine import new_game
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.battle_report import play_battle
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import HistoricalPolicyPool


def _same_observation(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if set(left) != set(right):
        return False
    return all(np.array_equal(left[key], right[key]) for key in left)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e1_retention_repair.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_calibration/v1/validation.json"),
    )
    args = parser.parse_args()
    config: dict[str, Any] = json.loads(args.config.read_text(encoding="utf-8"))
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()

    state = new_game(seed=36020)
    decision = state.pending_decision
    if decision is None:
        raise RuntimeError("expert validation game has no initial decision")
    before = policy_observation(state, state.governor)
    mask = ActionCodec.legal_action_mask(state, decision)
    bot_results: dict[str, Any] = {}
    for bot in (SingleLuxuryDiversifiedBot(), QuarryBuildingBot()):
        first_action = bot.act(before, decision, mask)
        state.players[(state.governor + 1) % 4].secret_vp = 99
        state.plantation_deck.reverse()
        after = policy_observation(state, state.governor)
        second_action = type(bot)().act(after, decision, mask)
        bot_results[bot.strategy_id] = {
            "first_action": first_action,
            "second_action_after_hidden_mutation": second_action,
            "same_action": first_action == second_action,
            "legal_first": bool(mask[first_action]),
            "observation_unchanged": _same_observation(before, after),
            "explanation_fields": sorted(bot.last_explanation),
        }

    first_battle = play_battle(
        game_id="expert_validation_a",
        seed=37020,
        labels=("SLD", "QB", "RandomBot0", "StrategicHeuristicBot0"),
        policies={},
    )
    second_battle = play_battle(
        game_id="expert_validation_b",
        seed=37020,
        labels=("SLD", "QB", "RandomBot0", "StrategicHeuristicBot0"),
        policies={},
    )
    battle_determinism = first_battle["state_hash"] == second_battle["state_hash"]
    training_source = Path("scripts/train_stage_e1.py").read_text(encoding="utf-8")
    track_a_isolated = "puerto_rico.bots.expert_bots" not in training_source
    checks = {
        "pool_integrity": True,
        "bot_hidden_mutation_checks": all(
            value["same_action"]
            and value["legal_first"]
            and value["observation_unchanged"]
            for value in bot_results.values()
        ),
        "battle_determinism": battle_determinism,
        "track_a_isolated": track_a_isolated,
    }
    result = {
        "protocol": "expert_bot_validation_v1",
        "config": str(args.config),
        "bots": bot_results,
        "battle_state_hashes": [first_battle["state_hash"], second_battle["state_hash"]],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "FAIL",
    }
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
