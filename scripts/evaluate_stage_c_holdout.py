"""Compare selected PPO checkpoints on a fixed strategic-opponent holdout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    write_json,
)
from puerto_rico.rl.ppo_runner import evaluate_policy


def _load_config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _evaluate_candidate(
    *,
    label: str,
    checkpoint: Path,
    config_path: Path,
    seeds: tuple[int, ...],
) -> dict[str, Any]:
    config = _load_config(config_path)
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    optimizer = __import__("torch").optim.Adam(model.parameters(), lr=config.learning_rate)
    load_checkpoint(checkpoint, model, optimizer, config)
    result = evaluate_policy(
        model,
        seeds,
        config,
        deterministic=True,
        opponent="strategic",
    )
    return {
        "label": label,
        "checkpoint": str(checkpoint),
        "config": str(config_path),
        "reward_type": config.reward_type,
        "metrics": result,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--winner-checkpoint", type=Path, required=True)
    parser.add_argument("--winner-config", type=Path, required=True)
    parser.add_argument("--rank-checkpoint", type=Path, required=True)
    parser.add_argument("--rank-config", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, default=1000)
    parser.add_argument("--num-seeds", type=int, default=63)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.num_seeds <= 0:
        parser.error("--num-seeds must be positive")
    seeds = tuple(range(args.seed_start, args.seed_start + args.num_seeds))
    candidates = [
        _evaluate_candidate(
            label="winner_only_1m",
            checkpoint=args.winner_checkpoint,
            config_path=args.winner_config,
            seeds=seeds,
        ),
        _evaluate_candidate(
            label="terminal_rank_500k",
            checkpoint=args.rank_checkpoint,
            config_path=args.rank_config,
            seeds=seeds,
        ),
    ]
    payload = {
        "protocol": "ppo_stage_c_fixed_strategic_holdout_v1",
        "opponent": "strategic",
        "deterministic_policy": True,
        "seed_start": args.seed_start,
        "num_seeds": args.num_seeds,
        "games_per_candidate": args.num_seeds * 4,
        "candidates": candidates,
    }
    output = args.output or Path("runs/ppo_baseline/stage_c_holdout/evaluation/summary.json")
    write_json(output, payload)
    print(
        json.dumps(
            {
                "protocol": payload["protocol"],
                "opponent": payload["opponent"],
                "seed_start": args.seed_start,
                "num_seeds": args.num_seeds,
                "candidates": [
                    {
                        "label": candidate["label"],
                        **{
                            key: candidate["metrics"][key]
                            for key in (
                                "games",
                                "first_place_rate",
                                "joint_first_rate",
                                "average_rank",
                                "average_vp",
                                "average_score_margin",
                            )
                        },
                    }
                    for candidate in candidates
                ],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
