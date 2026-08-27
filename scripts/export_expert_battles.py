"""Export local, gitignored battle reports for the Expert Bot pool."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_bots import QuarryBuildingBot, SingleLuxuryDiversifiedBot
from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.stage_e import HistoricalPolicyPool

SUITES: tuple[tuple[str, tuple[str, ...], int], ...] = (
    ("sld_vs_rrr", ("SLD", "RandomBot0", "RandomBot1", "RandomBot2"), 37000),
    (
        "sld_vs_sss",
        ("SLD", "StrategicHeuristicBot0", "StrategicHeuristicBot1", "StrategicHeuristicBot2"),
        37001,
    ),
    ("qb_vs_rrr", ("QB", "RandomBot0", "RandomBot1", "RandomBot2"), 37002),
    (
        "qb_vs_sss",
        ("QB", "StrategicHeuristicBot0", "StrategicHeuristicBot1", "StrategicHeuristicBot2"),
        37003,
    ),
    ("sld_qb_r_s", ("SLD", "QB", "RandomBot0", "StrategicHeuristicBot0"), 37004),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/game_reports/expert_bots_v1"),
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e1_retention_repair.json"),
    )
    args = parser.parse_args()
    config: dict[str, Any] = json.loads(args.config.read_text(encoding="utf-8"))
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()
    manifest: dict[str, Any] = {
        "protocol": "expert_bot_battle_reports_v1",
        "status": "LOCAL ONLY / GIT IGNORED",
        "expert_bots_in_stage_e1_training": False,
        "games": [],
    }
    for game_id, labels, seed in SUITES:
        policies: dict[str, Any] = {
            "SLD": SingleLuxuryDiversifiedBot(),
            "QB": QuarryBuildingBot(),
        }
        payload = play_battle(
            game_id=game_id,
            seed=seed,
            labels=labels,
            policies=policies,
        )
        json_path, markdown_path = write_battle_report(payload, args.output)
        manifest["games"].append(
            {
                "game_id": game_id,
                "seed": seed,
                "labels": list(labels),
                "json": str(json_path),
                "markdown": str(markdown_path),
                "state_hash": payload["state_hash"],
                "rounds": payload["battle_summary"]["total_rounds"],
                "final_scores": payload["battle_summary"]["final_scores"],
            }
        )
        print(f"battle={game_id} seed={seed} json={json_path} markdown={markdown_path}")
    (args.output / "manifest.json").parent.mkdir(parents=True, exist_ok=True)
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
