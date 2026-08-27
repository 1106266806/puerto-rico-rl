"""Validate Stage F checkpoint continuity and deterministic evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_ppo_config
from puerto_rico.rl.ppo import PPOUpdater, build_policy, load_checkpoint, write_json
from puerto_rico.rl.stage_f import load_stage_f_state, sha256_file
from puerto_rico.rl.stage_f_eval import run_protocols


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _load_checkpoint(path: Path, config: Any) -> tuple[dict[str, Any], dict[str, Any], int]:
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(path, model, updater.optimizer, config)
    state = load_stage_f_state(path, config)
    if state is None:
        raise ValueError(f"Stage F state is missing: {path}")
    return payload, state, len(updater.optimizer.state_dict()["state"])


def _digest(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest().upper()


def _frozen_payloads(root: Path, config_payload: dict[str, Any]) -> list[dict[str, str]]:
    base_config = root / str(config_payload["base_config"])
    source = config_payload["starting_champion"]
    payloads = [
        {
            "id": "D0",
            "checkpoint": str(root / str(source["checkpoint"])),
            "config": str(base_config),
        }
    ]
    payloads.extend(
        {
            "id": str(item["id"]),
            "checkpoint": str(root / str(item["checkpoint"])),
            "config": str(root / str(item["config"])),
        }
        for item in config_payload["frozen_candidates"]
    )
    return payloads


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f_retention_multiecology.json")
    )
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--baseline-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    config_payload = _load_object(
        root / args.config if not args.config.is_absolute() else args.config
    )
    base_config_path = root / str(config_payload["base_config"])
    config = load_ppo_config(base_config_path)
    checkpoint = root / args.checkpoint if not args.checkpoint.is_absolute() else args.checkpoint
    baseline = (
        root / args.baseline_checkpoint
        if not args.baseline_checkpoint.is_absolute()
        else args.baseline_checkpoint
    )
    payload_a, state_a, optimizer_entries_a = _load_checkpoint(checkpoint, config)
    payload_b, state_b, optimizer_entries_b = _load_checkpoint(checkpoint, config)

    required_state = {
        "model": bool(payload_a.get("model_state")),
        "optimizer": bool(payload_a.get("optimizer_state")),
        "global_step": int(state_a.get("global_env_steps", -1)) == 1_450_000,
        "update_count": int(state_a.get("update_count", -1)) > 0,
        "episode_cursor": "episode_cursor" in state_a,
        "curriculum_cursor": "curriculum_cursor" in state_a,
        "seed_cursor": "seed_cursor" in state_a,
        "opponent_registry": bool(state_a.get("historical_frozen_opponent_registry")),
        "bucket_sampler": bool(state_a.get("bucket_sampler")),
        "rng_state": bool(state_a.get("rng_state")),
    }
    recovery = {
        "required_state": required_state,
        "all_required_state_present": all(required_state.values()),
        "optimizer_state_loaded": optimizer_entries_a > 0 and optimizer_entries_b > 0,
        "same_checkpoint_counters": all(
            payload_a.get(field) == payload_b.get(field)
            for field in ("global_env_steps", "update_count", "episode_cursor")
        ),
        "same_stage_state": state_a == state_b,
        "checkpoint_sha256": sha256_file(checkpoint),
        "global_env_steps": state_a.get("global_env_steps"),
        "update_count": state_a.get("update_count"),
        "episode_cursor": state_a.get("episode_cursor"),
        "curriculum_cursor": state_a.get("curriculum_cursor"),
        "seed_cursor": state_a.get("seed_cursor"),
        "expert_registry_hash": state_a.get("expert_pool_registry", {}).get("registry_hash"),
        "new_historical_snapshots": state_a.get("new_historical_snapshots"),
    }

    seed_spec = config_payload["seed_sets"]["DETERMINISM_SEEDS"]
    seeds = tuple(range(int(seed_spec["start"]), int(seed_spec["start"]) + int(seed_spec["count"])))
    frozen = _frozen_payloads(root, config_payload)
    first = run_protocols(
        seeds=seeds,
        protocols=("Q2_SSS",),
        candidate_checkpoint=checkpoint,
        baseline_checkpoint=baseline,
        base_config=base_config_path,
        frozen_payloads=frozen,
        workers=1,
    )
    second = run_protocols(
        seeds=seeds,
        protocols=("Q2_SSS",),
        candidate_checkpoint=checkpoint,
        baseline_checkpoint=baseline,
        base_config=base_config_path,
        frozen_payloads=frozen,
        workers=1,
    )
    deterministic = {
        "seed_set": {"start": seeds[0], "count": len(seeds), "seeds": list(seeds)},
        "protocols": ["Q2_SSS"],
        "first_digest": _digest(first),
        "second_digest": _digest(second),
        "same_result_digest": _digest(first) == _digest(second),
    }
    result = {
        "protocol": "stage_f_recovery_determinism_validation_v1",
        "checkpoint": str(checkpoint),
        "baseline_checkpoint": str(baseline),
        "recovery": recovery,
        "determinism": deterministic,
        "status": "PASS"
        if recovery["all_required_state_present"]
        and recovery["optimizer_state_loaded"]
        and recovery["same_checkpoint_counters"]
        and recovery["same_stage_state"]
        and deterministic["same_result_digest"]
        else "FAIL",
    }
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
