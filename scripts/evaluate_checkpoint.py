"""Evaluate a PPO checkpoint against a fixed seat-rotated opponent protocol."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    write_json,
)
from puerto_rico.rl.ppo_runner import evaluate_policy


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--seed", type=int, nargs="*", default=None)
    parser.add_argument("--stochastic", action="store_true")
    parser.add_argument(
        "--opponent",
        choices=("random", "heuristic", "strategic"),
        default="random",
        help="fixed policy used by the three non-PPO seats",
    )
    args = parser.parse_args()
    payload = json.loads(args.config.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    optimizer = __import__("torch").optim.Adam(model.parameters(), lr=config.learning_rate)
    load_checkpoint(args.checkpoint, model, optimizer, config)
    seeds = tuple(args.seed) if args.seed else config.eval_seeds
    metrics = evaluate_policy(
        model,
        seeds,
        config,
        deterministic=not args.stochastic,
        opponent=args.opponent,
    )
    output = args.output or args.checkpoint.parent.parent / "evaluation" / "checkpoint_eval.json"
    write_json(output, metrics)
    print(
        json.dumps({key: value for key, value in metrics.items() if key != "rows"}, sort_keys=True)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
