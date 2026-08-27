"""Export representative local battle reports for Expert Bot Pool v3."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_e3_protocol import SEED_MANIFEST, validate_seed_manifests

REPORT_CASES: dict[str, tuple[str, ...]] = {
    "sld_vs_sss": (
        "SLD_v2",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
    ),
    "qb_vs_sss": (
        "QB_v2",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
    ),
    "hhe_vs_sss": (
        "HHE_v2",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
    ),
    "sld_qb_hhe_r": ("SLD_v2", "QB_v2", "HHE_v2", "RandomBot"),
    "sld_qb_hhe_d0": ("SLD_v2", "QB_v2", "HHE_v2", "D0"),
}


def _default_d0_payload(root: Path) -> dict[str, str]:
    checkpoint = root / (
        "runs/ppo_baseline/stage_d_curriculum/phase3/"
        "resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt"
    )
    return {
        "id": "D0",
        "checkpoint": str(checkpoint),
        "config": str(root / "configs/ppo_stage_c.json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/game_reports/expert_bots_v3"),
    )
    parser.add_argument("--seed", type=int, default=SEED_MANIFEST["EXPERT_GUARD_SEEDS"]["start"])
    args = parser.parse_args()
    if validate_seed_manifests()["status"] != "PASS":
        raise RuntimeError("Stage E.3 seed manifest is invalid")
    root = Path(__file__).resolve().parents[1]
    d0 = _default_d0_payload(root)
    if not Path(d0["checkpoint"]).is_file():
        raise FileNotFoundError(d0["checkpoint"])
    d0["sha256"] = sha256_file(d0["checkpoint"])
    model_policies = load_model_policies([d0])
    records: dict[str, Any] = {}
    for index, (name, labels) in enumerate(REPORT_CASES.items()):
        payload = play_battle(
            game_id=f"expert_v3_{name}_{args.seed}",
            seed=args.seed + index,
            labels=labels,
            policies=model_policies,
            permutation_index=index,
        )
        json_path, markdown_path = write_battle_report(payload, args.output)
        records[name] = {
            "labels": list(labels),
            "seed": args.seed + index,
            "state_hash": payload["state_hash"],
            "json": str(json_path),
            "markdown": str(markdown_path),
            "decision_count": len(payload["decision_trace"]),
        }
    manifest = {
        "protocol": "expert_bot_pool_v3_local_battle_reports",
        "status": "PASS",
        "reports": records,
        "expert_bots_in_track_a_training": False,
        "git_policy": "local ignored artifact under runs/game_reports/",
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
