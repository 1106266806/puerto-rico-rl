"""Export local Stage E.2 diagnosis and Expert Bot v2 battle reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies, play_assigned_game
from puerto_rico.rl.expert_v2 import run_expert_table, unique_assignments
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e2 import load_config, model_payloads, seed_set


def _diagnostic_cases() -> tuple[tuple[str, tuple[str, ...], str, str], ...]:
    return (
        (
            "d0_strong_win_vs_sss",
            ("P0", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
            "P0",
            "SSS",
        ),
        (
            "d0_close_vs_sss",
            ("P0", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
            "P0",
            "SSS",
        ),
        (
            "p2_bad_loss_vs_sss",
            ("P2", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
            "P2",
            "SSS",
        ),
        (
            "p2_best_vs_sss",
            ("P2", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
            "P2",
            "SSS",
        ),
        ("d0_representative_vs_d0_cubed", ("P0", "D0", "D0", "D0"), "P0", "D0_cubed"),
        ("p2_strong_vs_d0_cubed", ("P2", "D0", "D0", "D0"), "P2", "D0_cubed"),
        (
            "p1_representative_loss_vs_sss",
            ("P1", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
            "P1",
            "SSS",
        ),
        ("p1_representative_win_vs_d0_cubed", ("P1", "D0", "D0", "D0"), "P1", "D0_cubed"),
    )


def _learner_score(row: dict[str, Any], learner: str) -> int:
    return int(next(player["score"] for player in row["players"] if player["label"] == learner))


def _choose_sample(
    rows: list[dict[str, Any]], learner: str, name: str
) -> dict[str, Any]:
    if not rows:
        raise ValueError(f"no rows available for report sample {name}")
    if "strong_win" in name or "best" in name or "win" in name:
        return max(rows, key=lambda row: (_learner_score(row, learner), -int(row["seed"])))
    if "bad_loss" in name or "loss" in name:
        return min(rows, key=lambda row: (_learner_score(row, learner), int(row["seed"])))
    if "close" in name:
        return min(
            rows,
            key=lambda row: (
                abs(
                    _learner_score(row, learner)
                    - max(int(player["score"]) for player in row["players"])
                ),
                int(row["seed"]),
            ),
        )
    return rows[len(rows) // 2]


def export_diagnostic_reports(
    config: dict[str, Any], output: Path
) -> list[dict[str, Any]]:
    policies = load_model_policies(model_payloads(config))
    policies["P0"] = policies["D0"]
    seeds = seed_set(config, "diag_replay")
    selected: list[dict[str, Any]] = []
    for game_id, labels, learner, ecology in _diagnostic_cases():
        rows = [
            play_assigned_game(
                seed=seed,
                permutation_index=0,
                labels=labels,
                model_policies=policies,
            )
            for seed in seeds
        ]
        chosen = _choose_sample(rows, learner, game_id)
        payload = play_battle(
            game_id=game_id,
            seed=int(chosen["seed"]),
            labels=labels,
            policies=policies,
        )
        json_path, markdown_path = write_battle_report(payload, output)
        selected.append(
            {
                "game_id": game_id,
                "seed": int(chosen["seed"]),
                "labels": list(labels),
                "learner": learner,
                "ecology": ecology,
                "learner_score": _learner_score(chosen, learner),
                "json": str(json_path),
                "markdown": str(markdown_path),
                "state_hash": payload["state_hash"],
            }
        )
    write_json(
        output / "selection.json",
        {
            "protocol": "stage_e2_diagnostic_report_selection_v1",
            "seed_set": "diag_replay",
            "candidate_seeds": list(seeds),
            "samples": selected,
        },
    )
    return selected


def export_expert_reports(config: dict[str, Any], output: Path) -> list[dict[str, Any]]:
    policies = load_model_policies(
        [
            {
                "id": "D0",
                "checkpoint": str(config["official_champion"]["checkpoint"]),
                "config": "configs/ppo_stage_c.json",
            }
        ]
    )
    seeds = seed_set(config, "expert_v2_reports")
    suites = {
        "hhe_vs_rrr": ("HHE", "RandomBot0", "RandomBot1", "RandomBot2"),
        "hhe_vs_sss": (
            "HHE",
            "StrategicHeuristicBot",
            "StrategicHeuristicBot",
            "StrategicHeuristicBot",
        ),
        "sld_qb_hhe_r": ("SLD", "QB", "HHE", "RandomBot"),
        "sld_qb_hhe_s": ("SLD", "QB", "HHE", "StrategicHeuristicBot"),
        "sld_qb_hhe_d0": ("SLD", "QB", "HHE", "D0"),
    }
    selected: list[dict[str, Any]] = []
    for index, (game_id, labels) in enumerate(suites.items()):
        assignments = unique_assignments(labels)
        rows = run_expert_table(
            seeds=seeds[:1], assignments=assignments, candidate_payloads=(
                [
                    {
                        "id": "D0",
                        "checkpoint": str(config["official_champion"]["checkpoint"]),
                        "config": "configs/ppo_stage_c.json",
                    }
                ]
                if "D0" in labels
                else []
            ),
            workers=4,
        )
        chosen = rows[index % len(rows)]
        payload = play_battle(
            game_id=game_id,
            seed=int(chosen["seed"]),
            labels=tuple(chosen["labels"]),
            policies=policies,
            permutation_index=int(chosen["permutation_index"]),
        )
        json_path, markdown_path = write_battle_report(payload, output)
        selected.append(
            {
                "game_id": game_id,
                "seed": int(chosen["seed"]),
                "labels": chosen["labels"],
                "json": str(json_path),
                "markdown": str(markdown_path),
                "state_hash": payload["state_hash"],
            }
        )
    write_json(
        output / "manifest.json",
        {
            "protocol": "expert_bot_battle_reports_v2",
            "status": "LOCAL ONLY / GIT IGNORED",
            "expert_bots_in_ppo_training": False,
            "seed_set": "expert_v2_reports",
            "seeds": list(seeds),
            "games": selected,
        },
    )
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e2_behavior_diagnosis.json"),
    )
    parser.add_argument(
        "--diagnostic-output",
        type=Path,
        default=Path("runs/game_reports/stage_e2_diagnosis"),
    )
    parser.add_argument(
        "--expert-output",
        type=Path,
        default=Path("runs/game_reports/expert_bots_v2"),
    )
    args = parser.parse_args()
    config = load_config(args.config)
    diagnostics = export_diagnostic_reports(config, args.diagnostic_output)
    experts = export_expert_reports(config, args.expert_output)
    print(json.dumps({"diagnostic_reports": len(diagnostics), "expert_reports": len(experts)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
