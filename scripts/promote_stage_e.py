"""Promote exactly one Stage E checkpoint into the frozen historical pool."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    current_git_commit,
    load_checkpoint,
)
from puerto_rico.rl.stage_e import HistoricalPolicyPool, HistoricalSnapshot, sha256_file


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_e_limited_self_play_v1":
        raise ValueError("unsupported Stage E configuration protocol")
    return payload


def _load_ppo_config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--pool-state", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--snapshot-id", choices=("E1", "E2", "E3"), required=True)
    parser.add_argument("--global-step", type=int, required=True)
    parser.add_argument("--gate-report", type=Path, required=True)
    args = parser.parse_args()

    stage_config = _load_stage_config(args.stage_config)
    gate = json.loads(args.gate_report.read_text(encoding="utf-8"))
    if not isinstance(gate, dict) or gate.get("status") != "PASS":
        raise ValueError("only a PASS promotion gate can admit a historical snapshot")
    if args.global_step <= 0:
        raise ValueError("promoted global step must be positive")
    if not args.checkpoint.exists():
        raise FileNotFoundError(f"promotion checkpoint does not exist: {args.checkpoint}")

    config = _load_ppo_config(Path(str(stage_config["base_config"])))
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(args.checkpoint, model, updater.optimizer, config)
    actual_step = int(payload["global_env_steps"])
    if actual_step != args.global_step:
        raise ValueError(
            f"promotion global step mismatch: checkpoint={actual_step} requested={args.global_step}"
        )
    pool = (
        HistoricalPolicyPool.load(args.pool_state)
        if args.pool_state.exists()
        else HistoricalPolicyPool.from_stage_config(stage_config)
    )
    pool.assert_integrity()
    snapshot = HistoricalSnapshot(
        snapshot_id=args.snapshot_id,
        checkpoint=str(args.checkpoint),
        config=str(stage_config["base_config"]),
        sha256=sha256_file(args.checkpoint),
        global_step=actual_step,
        source_commit=current_git_commit(),
        promotion_metrics=gate,
        initial=False,
    )
    pool.promote(snapshot)
    pool.save(args.pool_state)
    print(
        json.dumps(
            {
                "status": "PROMOTED",
                "snapshot": snapshot.to_dict(),
                "pool": pool.to_dict(),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
