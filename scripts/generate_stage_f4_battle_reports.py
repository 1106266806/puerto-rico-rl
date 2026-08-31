"""Generate local representative Stage F.4 battle reports.

These reports are intentionally written below ``runs/game_reports`` and are
ignored by Git.  When Stage F.4 has no promotion candidate, the index records
the required F.4 comparisons as not runnable while still providing D0 and
StageF2 reference battles.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies

ROOT = Path(__file__).resolve().parents[1]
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
STAGE_F2_CHECKPOINT = (
    ROOT
    / "runs"
    / "ppo_baseline"
    / "stage_f2_sample_weighted_cross_round"
    / "checkpoints"
    / "StageF2_best.pt"
)
DEFAULT_OUTPUT = ROOT / "runs" / "game_reports" / "stage_f4"
BATTLE_SEED_START = 117_000_000

TABLES: dict[str, tuple[str, ...]] = {
    "M2_SSS": (
        "SUBJECT",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
    ),
    "M3_D0_3": ("SUBJECT", "D0", "D0", "D0"),
    "M8_S_NEW_SLD_QB": ("SUBJECT", "StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    "M10_S_NEW_QB_HHE": ("SUBJECT", "StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    "M11_S_OLD_SLD_HHE": ("SUBJECT", "StrategicHeuristicBotOld", "SLD_v3", "HHE_v3"),
    "M13_EXPERT_TRIPLE": ("SUBJECT", "SLD_v3", "QB_v3", "HHE_v3"),
}


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not D0_CHECKPOINT.is_file() or not STAGE_F2_CHECKPOINT.is_file():
        raise FileNotFoundError("reference checkpoint missing")

    payloads = [
        {"id": "D0", "checkpoint": str(D0_CHECKPOINT), "config": str(BASE_CONFIG)},
        {
            "id": "StageF2_best",
            "checkpoint": str(STAGE_F2_CHECKPOINT),
            "config": str(BASE_CONFIG),
        },
    ]
    policies = load_model_policies(payloads)
    index: dict[str, Any] = {
        "protocol": "stage_f4_representative_battles_v1",
        "seed_namespace": {"start": BATTLE_SEED_START, "count": 12},
        "stage_f4_status": "NOT_RUN_NO_CANDIDATE",
        "reports": [],
        "missing_required_reports": [
            "StageF4 vs M8_S_NEW_SLD_QB",
            "StageF4 vs M10_S_NEW_QB_HHE",
            "StageF4 vs M11_S_OLD_SLD_HHE",
            "StageF4 vs M13_EXPERT_TRIPLE",
        ],
    }
    report_index = 0
    for subject in ("D0", "StageF2_best"):
        for table_name, template in TABLES.items():
            labels = tuple(subject if item == "SUBJECT" else item for item in template)
            game_id = (
                f"{subject.lower()}_{table_name.lower()}_seed_{BATTLE_SEED_START + report_index}"
            )
            payload = play_battle(
                game_id=game_id,
                seed=BATTLE_SEED_START + report_index,
                labels=labels,
                policies=policies,
                permutation_index=0,
            )
            json_path, markdown_path = write_battle_report(payload, args.output_dir)
            index["reports"].append(
                {
                    "subject": subject,
                    "table": table_name,
                    "seed": BATTLE_SEED_START + report_index,
                    "json": str(json_path),
                    "markdown": str(markdown_path),
                    "summary": payload["battle_summary"],
                }
            )
            report_index += 1
    _write(args.output_dir / "index.json", index)
    print(
        json.dumps(
            {
                "reports": len(index["reports"]),
                "stage_f4_status": index["stage_f4_status"],
                "output_dir": str(args.output_dir),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
