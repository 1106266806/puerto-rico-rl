"""Compute a Stage E promotion gate from an already completed evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import evaluate_promotion_gate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--phase", choices=("e1", "e2", "e3"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--health-json", type=Path, default=None)
    parser.add_argument("--deterministic-pass", action="store_true")
    parser.add_argument("--recovery-pass", action="store_true")
    args = parser.parse_args()

    stage_config: dict[str, Any] = json.loads(args.stage_config.read_text(encoding="utf-8"))
    evaluation: dict[str, Any] = json.loads(args.summary.read_text(encoding="utf-8"))
    results = evaluation.get("results")
    if not isinstance(results, dict):
        raise ValueError("Stage E evaluation summary has no results object")
    health: dict[str, int] = {
        "nan_count": 0,
        "inf_count": 0,
        "illegal_actions": 0,
        "empty_mask_failures": 0,
    }
    if args.health_json is not None:
        loaded = json.loads(args.health_json.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("Stage E health file must contain an object")
        health.update({key: int(value) for key, value in loaded.items()})
    gate = evaluate_promotion_gate(
        args.phase,
        results,
        health=health,
        deterministic_pass=args.deterministic_pass,
        recovery_pass=args.recovery_pass,
        **{key: value for key, value in stage_config["promotion_gate"].items()},
    )
    write_json(args.output, gate)
    print(json.dumps(gate, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
