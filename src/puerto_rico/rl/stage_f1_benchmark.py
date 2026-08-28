"""Bounded Stage F.1 paired strategy benchmark and local evidence helpers.

This module is evaluation-only.  It runs deterministic heuristic/model tables
against fixed public opponents; it never enters the PPO collector or writes a
checkpoint.  The benchmark is intentionally smaller than Prompt 15 while
covering the same seats and seeds for every old/new pair.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import mean
from typing import Any

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies, play_assigned_game
from puerto_rico.rl.expert_v3 import extract_behavior_metrics
from puerto_rico.rl.stage_e import sha256_file

STAGE_F1_BENCHMARK_PROTOCOL = "stage_f1_cross_round_paired_benchmark_v1"
STAGE_F1_REPORT_PROTOCOL = "stage_f1_cross_round_local_reports_v1"
STAGE_F1_BENCHMARK_SEED_START = 92_000
STAGE_F1_BENCHMARK_SEED_COUNT = 6

_PAIR_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "StrategicHeuristicBot",
        "old": "StrategicHeuristicBotLegacy",
        "new": "StrategicHeuristicBot",
        "expert_opponents": ("SLD_v3", "QB_v3", "HHE_v3"),
    },
    {
        "name": "SLD",
        "old": "SLD_v2",
        "new": "SLD_v3",
        "expert_opponents": ("StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    },
    {
        "name": "QB",
        "old": "QB_v2",
        "new": "QB_v3",
        "expert_opponents": ("StrategicHeuristicBot", "SLD_v3", "HHE_v3"),
    },
    {
        "name": "HHE",
        "old": "HHE_v2",
        "new": "HHE_v3",
        "expert_opponents": ("StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    },
)


def _rotated_assignments(candidate: str, opponents: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    if len(opponents) != 3:
        raise ValueError("paired benchmark tables require exactly three opponents")
    assignments: list[tuple[str, ...]] = []
    for seat in range(4):
        labels = list(opponents)
        labels.insert(seat, candidate)
        assignments.append(tuple(labels))
    return tuple(assignments)


def _load_d0_payload(root: Path, config_path: Path) -> dict[str, str]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, Mapping):
        raise ValueError("Stage F config must contain an object")
    starting = config.get("starting_champion")
    if not isinstance(starting, Mapping):
        raise ValueError("Stage F config has no starting champion")
    checkpoint = (root / str(starting["checkpoint"])).resolve()
    base_config = (root / str(config["base_config"])).resolve()
    if not checkpoint.is_file() or not base_config.is_file():
        raise FileNotFoundError(checkpoint if not checkpoint.is_file() else base_config)
    actual = sha256_file(checkpoint)
    expected = str(starting["sha256"]).upper()
    if actual != expected:
        raise ValueError(f"official D0 SHA-256 mismatch: {actual} != {expected}")
    return {"id": "D0", "checkpoint": str(checkpoint), "config": str(base_config)}


def _candidate_record(row: Mapping[str, Any], label: str) -> dict[str, Any]:
    players = [player for player in row["players"] if str(player["label"]) == label]
    if len(players) != 1:
        raise ValueError(f"benchmark row does not contain exactly one {label} player")
    player = players[0]
    return {
        "seed": int(row["seed"]),
        "context": str(row["context"]),
        "candidate_seat": int(row["candidate_seat"]),
        "rank": int(player["rank"]),
        "score": int(player["score"]),
        "score_margin": int(player["score_margin"]),
        "episode_length": int(row["episode_length"]),
    }


def _summary(
    rows: Sequence[Mapping[str, Any]], label: str, *, include_context: bool = True
) -> dict[str, Any]:
    values = [_candidate_record(row, label) for row in rows]
    if not values:
        raise ValueError(f"no paired benchmark rows for {label}")
    return {
        "label": label,
        "games": len(values),
        "first_place_rate": sum(item["rank"] == 1 for item in values) / len(values),
        "average_rank": mean(item["rank"] for item in values),
        "average_score": mean(item["score"] for item in values),
        "average_score_margin": mean(item["score_margin"] for item in values),
        "average_episode_length": mean(item["episode_length"] for item in values),
        "by_context": (
            {
                context: _summary(
                    [row for row in rows if str(row["context"]) == context],
                    label,
                    include_context=False,
                )
                for context in ("RRR", "SSS", "D0", "EXPERT_MIXED")
                if any(str(row["context"]) == context for row in rows)
            }
            if include_context
            else {}
        ),
    }


def _paired_change(
    old_rows: Sequence[Mapping[str, Any]],
    new_rows: Sequence[Mapping[str, Any]],
    old_label: str,
    new_label: str,
) -> dict[str, Any]:
    old_values = {
        (int(row["seed"]), str(row["context"]), int(row["candidate_seat"])): _candidate_record(
            row, old_label
        )
        for row in old_rows
    }
    new_values = {
        (int(row["seed"]), str(row["context"]), int(row["candidate_seat"])): _candidate_record(
            row, new_label
        )
        for row in new_rows
    }
    if set(old_values) != set(new_values):
        raise ValueError("old/new paired benchmark keys are not identical")
    values = [
        {
            "key": list(key),
            "old_rank": old_values[key]["rank"],
            "new_rank": new_values[key]["rank"],
            "rank_improvement": old_values[key]["rank"] - new_values[key]["rank"],
            "old_score": old_values[key]["score"],
            "new_score": new_values[key]["score"],
            "score_delta": new_values[key]["score"] - old_values[key]["score"],
        }
        for key in sorted(old_values)
    ]
    return {
        "old": _summary(old_rows, old_label),
        "new": _summary(new_rows, new_label),
        "games": len(values),
        "paired_rank_better_rate": mean(item["rank_improvement"] > 0 for item in values),
        "paired_rank_not_worse_rate": mean(item["rank_improvement"] >= 0 for item in values),
        "average_rank_improvement": mean(item["rank_improvement"] for item in values),
        "average_score_delta": mean(item["score_delta"] for item in values),
        "comparisons": values,
    }


def run_paired_benchmark(
    root: str | Path,
    *,
    config_path: str | Path | None = None,
    seed_start: int = STAGE_F1_BENCHMARK_SEED_START,
    seed_count: int = STAGE_F1_BENCHMARK_SEED_COUNT,
) -> dict[str, Any]:
    """Run the four old/new pairs with identical seats and seeds."""

    if seed_count <= 0:
        raise ValueError("paired benchmark seed_count must be positive")
    root_path = Path(root).resolve()
    stage_config_path = (
        root_path / "configs/ppo_stage_f_retention_multiecology.json"
        if config_path is None
        else Path(config_path).resolve()
    )
    d0_payload = _load_d0_payload(root_path, stage_config_path)
    model_policies = load_model_policies([d0_payload])
    seeds = tuple(range(int(seed_start), int(seed_start) + int(seed_count)))
    contexts = {
        "RRR": ("RandomBot0", "RandomBot1", "RandomBot2"),
        "SSS": (
            "StrategicHeuristicBot0",
            "StrategicHeuristicBot1",
            "StrategicHeuristicBot2",
        ),
        "D0": ("D0",) * 3,
    }
    rows: list[dict[str, Any]] = []
    changes: dict[str, Any] = {}
    for spec in _PAIR_SPECS:
        pair_rows: dict[str, list[dict[str, Any]]] = {"old": [], "new": []}
        for version_key in ("old", "new"):
            candidate = str(spec[version_key])
            context_opponents = {
                **contexts,
                "EXPERT_MIXED": tuple(spec["expert_opponents"]),
            }
            for context, opponents in context_opponents.items():
                assignments = _rotated_assignments(candidate, opponents)
                for seed in seeds:
                    for candidate_seat, labels in enumerate(assignments):
                        row = play_assigned_game(
                            seed=seed,
                            permutation_index=candidate_seat,
                            labels=labels,
                            model_policies=model_policies,
                        )
                        row.update(
                            {
                                "pair": str(spec["name"]),
                                "version": version_key,
                                "context": context,
                                "candidate_seat": candidate_seat,
                            }
                        )
                        pair_rows[version_key].append(row)
                        rows.append(row)
        changes[str(spec["name"])] = _paired_change(
            pair_rows["old"], pair_rows["new"], str(spec["old"]), str(spec["new"])
        )
    return {
        "protocol": STAGE_F1_BENCHMARK_PROTOCOL,
        "seed_start": int(seed_start),
        "seed_count": int(seed_count),
        "seats_per_context": 4,
        "contexts": ["RRR", "SSS", "D0", "EXPERT_MIXED"],
        "pair_games": {name: change["games"] for name, change in changes.items()},
        "total_games": len(rows),
        "d0": {
            "checkpoint": d0_payload["checkpoint"],
            "sha256": sha256_file(d0_payload["checkpoint"]),
        },
        "pairs": changes,
        "rows": rows,
        "no_training": True,
        "expert_bots_in_track_a_training": False,
    }


def validate_battle_replay(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Replay one battle payload through the core and compare its state hash."""

    state = new_game(seed=int(payload["seed"]), governor=payload.get("requested_governor"))
    for action_payload in payload["semantic_actions"]:
        apply_action(state, action_from_dict(action_payload))
    actual = state_hash(state)
    expected = str(payload["state_hash"])
    return {
        "status": "PASS" if actual == expected else "FAIL",
        "expected": expected,
        "actual": actual,
    }


def write_representative_reports(
    root: str | Path,
    *,
    output_dir: str | Path,
    seed: int = 92_100,
) -> dict[str, Any]:
    """Write local-only battle reports and replay/determinism evidence."""

    root_path = Path(root).resolve()
    stage_config = root_path / "configs/ppo_stage_f_retention_multiecology.json"
    d0_payload = _load_d0_payload(root_path, stage_config)
    model_policies = load_model_policies([d0_payload])
    cases = {
        "strategic_new_vs_rrr": ("StrategicHeuristicBot", "RandomBot0", "RandomBot1", "RandomBot2"),
        "strategic_legacy_vs_rrr": (
            "StrategicHeuristicBotLegacy",
            "RandomBot0",
            "RandomBot1",
            "RandomBot2",
        ),
        "expert_v4_mixed_d0": ("SLD_v3", "QB_v3", "HHE_v3", "D0"),
        "expert_v2_mixed_d0": ("SLD_v2", "QB_v2", "HHE_v2", "D0"),
        "strategic_new_expert_mixed": ("StrategicHeuristicBot", "SLD_v3", "QB_v3", "HHE_v3"),
    }
    output_path = Path(output_dir)
    reports: dict[str, Any] = {}
    replay_checks: dict[str, Any] = {}
    for index, (name, labels) in enumerate(cases.items()):
        case_seed = int(seed) + index
        payload = play_battle(
            game_id=f"stage_f1_{name}_{case_seed}",
            seed=case_seed,
            labels=labels,
            policies=model_policies,
            permutation_index=index,
        )
        json_path, markdown_path = write_battle_report(payload, output_path)
        reports[name] = {
            "labels": list(labels),
            "seed": case_seed,
            "state_hash": payload["state_hash"],
            "json": str(json_path),
            "markdown": str(markdown_path),
            "behavior": extract_behavior_metrics(payload),
        }
        replay_checks[name] = validate_battle_replay(payload)
    deterministic_labels = ("SLD_v3", "QB_v3", "HHE_v3", "D0")
    first = play_battle(
        game_id="stage_f1_determinism_a",
        seed=int(seed) + 100,
        labels=deterministic_labels,
        policies=model_policies,
        permutation_index=0,
    )
    second = play_battle(
        game_id="stage_f1_determinism_b",
        seed=int(seed) + 100,
        labels=deterministic_labels,
        policies=model_policies,
        permutation_index=0,
    )
    deterministic = {
        "status": "PASS"
        if first["state_hash"] == second["state_hash"]
        and first["semantic_actions"] == second["semantic_actions"]
        else "FAIL",
        "state_hash_a": first["state_hash"],
        "state_hash_b": second["state_hash"],
        "semantic_actions_equal": first["semantic_actions"] == second["semantic_actions"],
    }
    return {
        "protocol": STAGE_F1_REPORT_PROTOCOL,
        "status": "PASS"
        if all(item["status"] == "PASS" for item in replay_checks.values())
        and deterministic["status"] == "PASS"
        else "FAIL",
        "reports": reports,
        "replay_validation": replay_checks,
        "determinism": deterministic,
        "config_sha256": hashlib.sha256(
            (root_path / "configs/ppo_stage_f2_cross_round_sample_weighted.json").read_bytes()
        )
        .hexdigest()
        .upper(),
        "config": str(root_path / "configs/ppo_stage_f2_cross_round_sample_weighted.json"),
        "expert_bots_in_track_a_training": False,
        "local_only": True,
    }


__all__ = [
    "STAGE_F1_BENCHMARK_PROTOCOL",
    "STAGE_F1_BENCHMARK_SEED_COUNT",
    "STAGE_F1_BENCHMARK_SEED_START",
    "STAGE_F1_REPORT_PROTOCOL",
    "run_paired_benchmark",
    "validate_battle_replay",
    "write_representative_reports",
]
