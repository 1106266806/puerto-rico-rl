"""Validate Stage E.1 recovery continuity and byte-identical replay."""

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


def _load(path: Path, config: PPOConfig) -> tuple[dict[str, Any], int, dict[str, Any] | None]:
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(path, model, updater.optimizer, config)
    return payload, len(updater.optimizer.state_dict()["state"]), load_stage_e_state(path, config)


def _summary(path: Path) -> dict[str, Any]:
    payload = json.loads((path / "summary.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"E1 recovery summary is not an object: {path}")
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
    reference_payload, reference_optimizer_entries, _ = _load(args.reference_checkpoint, config)
    expected = {
        "global_env_steps": int(reference_payload["global_env_steps"]),
        "update_count": int(reference_payload["update_count"]),
        "episode_cursor": int(reference_payload.get("episode_cursor", 0)),
    }
    summaries = [_summary(args.first_run), _summary(args.second_run)]
    metadata = [
        json.loads((run / "metadata.json").read_text(encoding="utf-8"))
        for run in (args.first_run, args.second_run)
    ]
    checkpoints = [Path(str(summary["checkpoints"][-1]["path"])) for summary in summaries]
    loaded = [_load(path, config) for path in checkpoints]
    final_payloads = [item[0] for item in loaded]
    optimizer_entries = [item[1] for item in loaded]
    stage_states = [item[2] for item in loaded]
    continuity = {
        "reference_checkpoint_exists": args.reference_checkpoint.exists(),
        "reference_checkpoint_hash": all(
            item.get("starting_checkpoint_sha256") == reference_sha for item in metadata
        ),
        "starting_counters": all(
            (
                int(item["starting_global_env_steps"]),
                int(item["starting_update_count"]),
                int(item["episode_cursor"]),
            )
            == (expected["global_env_steps"], expected["update_count"], expected["episode_cursor"])
            for item in metadata
        ),
        "optimizer_state_loaded": all(item > 0 for item in optimizer_entries),
        "reference_optimizer_present": reference_optimizer_entries > 0,
        "same_final_checkpoint_bytes": sha256_file(checkpoints[0]) == sha256_file(checkpoints[1]),
        "same_final_counters": all(
            int(summary["final_global_env_steps"]) == int(summaries[0]["final_global_env_steps"])
            and int(summary["update_count"]) == int(summaries[0]["update_count"])
            and int(summary["episode_cursor"]) == int(summaries[0]["episode_cursor"])
            for summary in summaries[1:]
        ),
        "same_stage_state": stage_states[0] == stage_states[1],
        "schema": all(
            payload.get(field) == value
            for payload in final_payloads
            for field, value in (
                ("action_schema_version", 3),
                ("observation_schema_version", 2),
                ("ruleset_version", "basic-4p-v1"),
            )
        ),
        "reward": all(
            payload.get("config", {}).get("reward_type") == "terminal_rank"
            for payload in final_payloads
        ),
    }
    result = {
        "protocol": "stage_e1_recovery_validation_v1",
        "reference_checkpoint": str(args.reference_checkpoint),
        "reference_checkpoint_sha256": reference_sha,
        "first_run": str(args.first_run),
        "second_run": str(args.second_run),
        "final_checkpoints": [str(path) for path in checkpoints],
        "final_checkpoint_sha256": [sha256_file(path) for path in checkpoints],
        "optimizer_state_entries": optimizer_entries,
        "continuity": continuity,
        "status": "PASS" if all(continuity.values()) else "FAIL",
    }
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
