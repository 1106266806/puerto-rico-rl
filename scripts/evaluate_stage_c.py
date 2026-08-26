"""Run the fixed Stage C evaluation protocol for all milestone checkpoints."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, cast

from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    write_json,
)
from puerto_rico.rl.ppo_runner import OpponentKind, evaluate_policy


def _load_config(path: Path) -> PPOConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _evaluate_checkpoint(
    checkpoint: Path,
    config: PPOConfig,
    seeds: tuple[int, ...],
    opponent: OpponentKind,
    deterministic: bool,
) -> dict[str, Any]:
    model = build_policy(config).to(config.device)
    optimizer = require_torch().optim.Adam(model.parameters(), lr=config.learning_rate)
    load_checkpoint(checkpoint, model, optimizer, config)
    return evaluate_policy(
        model,
        seeds,
        config,
        deterministic=deterministic,
        opponent=opponent,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--checkpoint-steps",
        type=int,
        nargs="+",
        default=(100_000, 500_000, 1_000_000),
    )
    parser.add_argument(
        "--opponent",
        choices=("random", "heuristic", "strategic"),
        nargs="+",
        default=("random", "heuristic"),
    )
    parser.add_argument("--seed", type=int, nargs="*", default=None)
    parser.add_argument("--stochastic", action="store_true")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    config = _load_config(args.config)
    configure_torch_threads(config.torch_num_threads)
    seeds = tuple(args.seed) if args.seed else config.eval_seeds
    if len(seeds) * 4 < 250:
        raise ValueError("Stage C formal evaluation requires at least 250 rotated games")

    evaluation_dir = args.run_dir / "evaluation"
    summary: dict[str, Any] = {
        "protocol": {
            "seeds": list(seeds),
            "games_per_checkpoint_and_opponent": len(seeds) * 4,
            "seat_rotation": [0, 1, 2, 3],
            "deterministic_policy": not args.stochastic,
            "action_schema_version": 3,
            "observation_schema_version": 2,
            "ruleset_version": "basic-4p-v1",
        },
        "evaluations": [],
    }
    for step in args.checkpoint_steps:
        checkpoint = args.run_dir / "checkpoints" / f"step_{step:09d}.pt"
        if not checkpoint.is_file():
            raise FileNotFoundError(f"missing Stage C checkpoint: {checkpoint}")
        for opponent_value in args.opponent:
            opponent = cast(OpponentKind, opponent_value)
            metrics = _evaluate_checkpoint(
                checkpoint,
                config,
                seeds,
                opponent,
                deterministic=not args.stochastic,
            )
            artifact = evaluation_dir / f"formal_step_{step:09d}_{opponent}.json"
            write_json(artifact, metrics)
            summary["evaluations"].append(
                {
                    "checkpoint_step": step,
                    "checkpoint": str(checkpoint),
                    "opponent": opponent,
                    "artifact": str(artifact),
                    "first_place_rate": metrics["first_place_rate"],
                    "joint_first_rate": metrics["joint_first_rate"],
                    "average_rank": metrics["average_rank"],
                    "average_vp": metrics["average_vp"],
                    "average_score_margin": metrics["average_score_margin"],
                    "per_seat": metrics["per_seat"],
                }
            )
            print(
                f"step={step} opponent={opponent} games={metrics['games']} "
                f"first={metrics['first_place_rate']:.4f} "
                f"rank={metrics['average_rank']:.3f} vp={metrics['average_vp']:.3f}"
            )

    output = args.output or evaluation_dir / "stage_c_formal_summary.json"
    write_json(output, summary)
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
