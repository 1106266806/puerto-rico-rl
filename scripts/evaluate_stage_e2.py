"""Run the evaluation-only Stage E.2 behavior diagnosis."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.stage_e2 import load_config, run_diagnostic_evaluation


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e2_behavior_diagnosis.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e2_diagnosis"),
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.workers <= 0:
        raise ValueError("workers must be positive")
    config = load_config(args.config)
    result = run_diagnostic_evaluation(config, args.output, workers=args.workers)
    print(
        json.dumps(
            {
                "status": result["manifest"]["status"],
                "games": result["manifest"]["game_count"],
                "divergence_cases": result["manifest"]["divergence_case_count"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
