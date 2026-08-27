"""Validate Stage E checkpoint recovery, optimizer continuity, and determinism."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import PPOConfig, PPOUpdater, build_policy, load_checkpoint, write_json
from puerto_rico.rl.stage_e import load_stage_e_state, sha256_file


def _config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    result = PPOConfig(**payload)
    result.validate()
    return result


def _load_payload(path: Path, config: PPOConfig) -> tuple[dict[str, Any], int]:
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(path, model, updater.optimizer, config)
    return payload, len(updater.optimizer.state_dict()["state"])


def _summary(run_dir: Path) -> dict[str, Any]:
    payload: Any = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage E recovery summary must contain an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-config", type=Path, default=Path("configs/ppo_stage_c.json"))
    parser.add_argument("--reference-checkpoint", type=Path, required=True)
    parser.add_argument("--first-run", type=Path, required=True)
    parser.add_argument("--second-run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    config = _config(args.base_config)
    reference_sha = sha256_file(args.reference_checkpoint)
    reference_payload, _reference_optimizer_entries = _load_payload(
        args.reference_checkpoint, config
    )
    expected_start_step = int(reference_payload["global_env_steps"])
    expected_start_update = int(reference_payload["update_count"])
    expected_start_cursor = int(reference_payload.get("episode_cursor", 0))
    first_summary = _summary(args.first_run)
    second_summary = _summary(args.second_run)
    first_metadata: dict[str, Any] = json.loads(
        (args.first_run / "metadata.json").read_text(encoding="utf-8")
    )
    second_metadata: dict[str, Any] = json.loads(
        (args.second_run / "metadata.json").read_text(encoding="utf-8")
    )
    first_checkpoint = Path(str(first_summary["checkpoints"][-1]["path"]))
    second_checkpoint = Path(str(second_summary["checkpoints"][-1]["path"]))
    first_payload, first_optimizer_entries = _load_payload(first_checkpoint, config)
    second_payload, second_optimizer_entries = _load_payload(second_checkpoint, config)
    first_stage = load_stage_e_state(first_checkpoint, config)
    second_stage = load_stage_e_state(second_checkpoint, config)
    continuity = {
        "reference_checkpoint_exists": args.reference_checkpoint.exists(),
        "reference_checkpoint_hash": all(
            metadata.get("starting_checkpoint_sha256") == reference_sha
            for metadata in (first_metadata, second_metadata)
        ),
        "starting_global_step": all(
            int(metadata["starting_global_env_steps"])
            == expected_start_step
            for metadata in (first_metadata, second_metadata)
        ),
        "starting_update_count": all(
            int(metadata["starting_update_count"]) == expected_start_update
            for metadata in (first_metadata, second_metadata)
        ),
        "starting_episode_cursor": all(
            int(metadata["episode_cursor"]) == expected_start_cursor
            for metadata in (first_metadata, second_metadata)
        ),
        "optimizer_state_loaded": first_optimizer_entries > 0 and second_optimizer_entries > 0,
        "same_final_checkpoint_bytes": sha256_file(first_checkpoint)
        == sha256_file(second_checkpoint),
        "same_final_step": int(first_summary["final_global_env_steps"])
        == int(second_summary["final_global_env_steps"]),
        "same_final_update": int(first_summary["update_count"])
        == int(second_summary["update_count"]),
        "same_final_episode_cursor": int(first_summary["episode_cursor"])
        == int(second_summary["episode_cursor"]),
        "same_stage_state": first_stage == second_stage,
        "schema": all(
            payload.get(field) == expected
            for payload in (first_payload, second_payload)
            for field, expected in (
                ("action_schema_version", 3),
                ("observation_schema_version", 2),
                ("ruleset_version", "basic-4p-v1"),
            )
        ),
        "reward": all(
            payload.get("config", {}).get("reward_type") == "terminal_rank"
            for payload in (first_payload, second_payload)
        ),
    }
    result = {
        "protocol": "stage_e_recovery_validation_v1",
        "reference_checkpoint": str(args.reference_checkpoint),
        "reference_checkpoint_sha256": reference_sha,
        "first_run": str(args.first_run),
        "second_run": str(args.second_run),
        "first_checkpoint": str(first_checkpoint),
        "second_checkpoint": str(second_checkpoint),
        "first_checkpoint_sha256": sha256_file(first_checkpoint),
        "second_checkpoint_sha256": sha256_file(second_checkpoint),
        "first_optimizer_state_entries": first_optimizer_entries,
        "second_optimizer_state_entries": second_optimizer_entries,
        "continuity": continuity,
        "status": "PASS" if all(continuity.values()) else "FAIL",
    }
    write_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
