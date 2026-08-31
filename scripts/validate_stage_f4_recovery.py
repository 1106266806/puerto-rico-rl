"""Validate Stage F.4 checkpoint recovery and one-step determinism."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.ppo import PPOUpdater, build_policy, configure_torch_threads, load_checkpoint
from puerto_rico.rl.stage_e import HistoricalPolicyPool
from puerto_rico.rl.stage_f4 import (
    F4PPORollout,
    checkpoint_identity_f4,
    f4_compositions_from_config,
    f4_registry_manifest,
    load_stage_f4_state,
    restore_f4_rng_state,
    validate_scheduler_resume_and_determinism,
)


def _absolute(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _base_config(path: Path) -> Any:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    from puerto_rico.rl.ppo import PPOConfig

    config = PPOConfig(**payload)
    config.validate()
    return config


def _pool_payloads(
    root: Path, stage_config: dict[str, Any]
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    config = json.loads(json.dumps(stage_config))
    config["base_config"] = str(_absolute(root, config["base_config"]))
    config["starting_champion"]["checkpoint"] = str(
        _absolute(root, config["starting_champion"]["checkpoint"])
    )
    for candidate in config["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute(root, candidate["checkpoint"]))
        candidate["config"] = str(_absolute(root, candidate["config"]))
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()
    payloads = [
        {"id": item.snapshot_id, "checkpoint": item.checkpoint, "config": item.config}
        for item in pool.snapshots
    ]
    return payloads, pool.to_dict()


def _make_collector(
    *,
    checkpoint: Path,
    config: Any,
    stage_config: dict[str, Any],
    root: Path,
    state: dict[str, Any],
) -> tuple[Any, Any, F4PPORollout]:
    t_model = build_policy(config).to(config.device)
    updater = PPOUpdater(t_model, config)
    load_checkpoint(checkpoint, t_model, updater.optimizer, config)
    payloads, pool_state = _pool_payloads(root, stage_config)
    frozen = load_model_policies(payloads)
    registry = f4_registry_manifest()
    hashes = {str(item["id"]): str(item["sha256"]) for item in pool_state["snapshots"]}
    hashes.update(
        {str(item["label"]): str(item["config_hash"]) for item in registry["expert"]["bots"]}
    )
    hashes.update(
        {str(item["label"]): str(item["source_sha256"]) for item in registry["strategic"]["bots"]}
    )
    collector = F4PPORollout(
        t_model,
        config,
        f4_compositions_from_config(stage_config),
        frozen,
        episode_start=int(state["episode_cursor"]),
        distribution_state=state.get("distribution"),
        health_state=state.get("health"),
        training_seed_base=int(stage_config["training_seed"]["base"]),
        training_seed_stride=int(stage_config["training_seed"]["stride"]),
        scheduler_state=state.get("sample_weighted_scheduler"),
        stage_state=state,
        opponent_registry=registry,
        opponent_hashes=hashes,
    )
    restore_f4_rng_state(state["rng_state"], collector.lanes)
    return t_model, updater, collector


def _compare_buffers(left: Any, right: Any) -> bool:
    first = left.flattened()
    second = right.flattened()
    if set(first) != set(second):
        return False
    return all(np.array_equal(first[key], second[key]) for key in first)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f4_targeted_mixed_table.json")
    )
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    stage_config = json.loads(_absolute(root, args.config).read_text(encoding="utf-8"))
    checkpoint = _absolute(root, args.checkpoint)
    base = _absolute(root, stage_config["base_config"])
    config = _base_config(base)
    configure_torch_threads(config.torch_num_threads)
    state = load_stage_f4_state(checkpoint, config)
    if state is None:
        raise RuntimeError("checkpoint has no Stage F.4 recovery state")
    identity = checkpoint_identity_f4(checkpoint, config)
    if identity["optimizer_state_entries"] <= 0:
        raise RuntimeError("checkpoint optimizer state is empty")
    first_model, first_updater, first = _make_collector(
        checkpoint=checkpoint, config=config, stage_config=stage_config, root=root, state=state
    )
    del first_model, first_updater
    second_model, second_updater, second = _make_collector(
        checkpoint=checkpoint, config=config, stage_config=stage_config, root=root, state=state
    )
    del second_model, second_updater
    first_buffer, _ = first.collect(steps=1)
    second_buffer, _ = second.collect(steps=1)
    one_step_determinism = _compare_buffers(first_buffer, second_buffer)
    scheduler_check = validate_scheduler_resume_and_determinism()
    result = {
        "protocol": "stage_f4_recovery_validation_v1",
        "checkpoint": identity,
        "recovery_state_present": True,
        "one_step_determinism": one_step_determinism,
        "scheduler_resume_determinism": scheduler_check,
        "cursor_continuity": first.next_episode_id == second.next_episode_id,
        "health": first.health,
        "status": "PASS"
        if one_step_determinism
        and scheduler_check["status"] == "PASS"
        and not any(first.health.values())
        else "FAIL",
    }
    output = (
        _absolute(root, args.output)
        if args.output
        else checkpoint.parent.parent / "recovery" / "validation.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {"status": result["status"], "one_step_determinism": one_step_determinism},
            sort_keys=True,
        )
    )
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
