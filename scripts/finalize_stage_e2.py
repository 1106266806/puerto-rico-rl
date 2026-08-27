"""Finalize E.2 aggregates from already-written diagnostic game rows."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e2 import (
    aggregate_rows,
    bootstrap_outcome_metrics,
    collect_action_divergence,
    identities,
    load_config,
    model_payloads,
    seed_set,
)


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
    args = parser.parse_args()
    config = load_config(args.config)
    raw_path = args.output / "raw_games.json"
    rows = json.loads(raw_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("diagnostic raw_games.json must contain a non-empty list")
    aggregate = aggregate_rows(rows)
    bootstrap = bootstrap_outcome_metrics(rows, seed_set(config, "diag_bootstrap"))
    policies = load_model_policies(model_payloads(config))
    policies["P0"] = policies["D0"]
    divergence = collect_action_divergence(
        model_policies=policies,
        seeds=seed_set(config, "diag_replay"),
        max_cases=int(config["diagnosis"]["max_divergence_cases"]),
    )
    write_json(args.output / "behavior_metrics" / "summary.json", aggregate)
    write_json(args.output / "bootstrap" / "summary.json", bootstrap)
    write_json(args.output / "divergence_cases" / "cases.json", divergence)
    manifest_path = args.output / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.is_file()
        else {
            "protocol": "ppo_stage_e2_behavior_diagnosis_v2",
            "trained": False,
            "expert_bots_in_track_a": False,
            "learners": ["P0", "P1", "P2"],
            "ecologies": ["D0_cubed", "SSS", "ABC", "S_D0_A", "SS_D0"],
            "candidates": {
                key: value.to_dict() for key, value in identities(config).items()
            },
            "game_count": len(rows),
        }
    )
    manifest["divergence_case_count"] = len(divergence)
    manifest["game_count"] = len(rows)
    manifest["status"] = "COMPLETE"
    manifest["bootstrap"] = {
        "seed_set": "diag_bootstrap",
        "seeds": list(seed_set(config, "diag_bootstrap")),
        "metrics": list(bootstrap),
    }
    write_json(manifest_path, manifest)
    write_json(
        args.output / "progress.json",
        {
            "completed": [
                f"{learner}/{ecology}"
                for learner in ("P0", "P1", "P2")
                for ecology in ("D0_cubed", "SSS", "ABC", "S_D0_A", "SS_D0")
            ],
            "games": len(rows),
            "status": "COMPLETE",
            "workers": manifest.get("workers", 4),
        },
    )
    print(
        json.dumps(
            {
                "status": "COMPLETE",
                "games": len(rows),
                "groups": len(aggregate),
                "divergence_cases": len(divergence),
                "bootstrap_groups": len(bootstrap),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
