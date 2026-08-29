"""Validate Stage F.2 checkpoint loading and deterministic continuation."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pickle
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from puerto_rico.core.replay import state_hash  # noqa: E402
from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.expert_v4 import expert_pool_v4_manifest  # noqa: E402
from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    PPOUpdater,
    build_policy,
    load_checkpoint,
    write_json,
)
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file  # noqa: E402
from puerto_rico.rl.stage_f2 import (  # noqa: E402
    F2_PHASE,
    StageF2PPORollout,
    compositions_from_config,
    load_stage_f2_state,
    restore_f2_rng_state,
    validate_f2_config,
)


def _absolute(value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _ppo_config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    result = PPOConfig(**payload)
    result.validate()
    return result


def _stage_config(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage F.2 config must be an object")
    contract = validate_f2_config(payload)
    if contract["status"] != "PASS":
        raise ValueError(f"Stage F.2 config contract failed: {contract}")
    return payload


def _pool_config(stage_config: Mapping[str, Any]) -> dict[str, Any]:
    result = cast(dict[str, Any], json.loads(json.dumps(dict(stage_config))))
    result["base_config"] = str(_absolute(result["base_config"]))
    result["starting_champion"]["checkpoint"] = str(
        _absolute(result["starting_champion"]["checkpoint"])
    )
    for candidate in result["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute(candidate["checkpoint"]))
        candidate["config"] = str(_absolute(candidate["config"]))
    return result


def _pool_payloads(pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    return [
        {
            "id": str(item["id"]),
            "checkpoint": str(_absolute(item["checkpoint"])),
            "config": str(_absolute(item["config"])),
        }
        for item in pool.candidate_payloads()
    ]


def _digest_arrays(batch: Mapping[str, Any]) -> str:
    digest = hashlib.sha256()
    for key in sorted(batch):
        value = batch[key]
        digest.update(key.encode("utf-8"))
        digest.update(value.dtype.str.encode("ascii"))
        digest.update(repr(value.shape).encode("ascii"))
        digest.update(value.tobytes())
    return digest.hexdigest().upper()


def _digest_model(model: Any) -> str:
    digest = hashlib.sha256()
    for key, value in model.state_dict().items():
        digest.update(key.encode("utf-8"))
        digest.update(value.detach().cpu().numpy().tobytes())
    return digest.hexdigest().upper()


def _digest_json(value: Any) -> str:
    return (
        hashlib.sha256(
            json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
                "utf-8"
            )
        )
        .hexdigest()
        .upper()
    )


def _digest_optimizer(optimizer: Any) -> str:
    """Hash optimizer tensors without relying on pickle object identity."""

    payload = optimizer.state_dict()
    digest = hashlib.sha256()
    for parameter_id, state in sorted(payload["state"].items(), key=lambda item: int(item[0])):
        digest.update(str(parameter_id).encode("ascii"))
        for key in sorted(state):
            value = state[key]
            digest.update(str(key).encode("utf-8"))
            if hasattr(value, "detach"):
                array = value.detach().cpu().contiguous().numpy()
                digest.update(str(array.dtype).encode("ascii"))
                digest.update(repr(tuple(array.shape)).encode("ascii"))
                digest.update(array.tobytes())
            else:
                digest.update(
                    json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode(
                        "utf-8"
                    )
                )
    for group in payload["param_groups"]:
        digest.update(
            json.dumps(group, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
        )
    return digest.hexdigest().upper()


def _canonical_state(state: Mapping[str, Any]) -> dict[str, Any]:
    """Replace runtime environment pickles with semantic environment hashes."""

    canonical = cast(dict[str, Any], json.loads(json.dumps(state, ensure_ascii=False)))
    lanes = canonical.get("lanes")
    if not isinstance(lanes, list):
        return canonical
    for lane in lanes:
        if not isinstance(lane, dict):
            continue
        environment = lane.pop("environment", None)
        if not isinstance(environment, str):
            continue
        restored = pickle.loads(base64.b64decode(environment.encode("ascii")))
        lane["environment_state_hash"] = state_hash(restored.state)
    return canonical


def _child(args: argparse.Namespace) -> None:
    stage_config = _stage_config(_absolute(args.stage_config))
    base_config = _absolute(stage_config["base_config"])
    config = _ppo_config(base_config)
    checkpoint = _absolute(args.checkpoint)
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(checkpoint, model, updater.optimizer, config)
    stage_state = load_stage_f2_state(checkpoint, config)
    if stage_state is None:
        raise ValueError("checkpoint has no Stage F.2 state")
    if int(payload["global_env_steps"]) != int(stage_state["global_env_steps"]):
        raise ValueError("checkpoint and Stage F.2 global step differ")

    pool = HistoricalPolicyPool.from_stage_config(_pool_config(stage_config))
    saved_pool = stage_state.get("historical_frozen_opponent_registry")
    if isinstance(saved_pool, Mapping):
        pool = HistoricalPolicyPool.from_dict(saved_pool)
    pool.assert_integrity()
    frozen = load_model_policies(_pool_payloads(pool))
    manifest = expert_pool_v4_manifest()
    if stage_state.get("opponent_registry", {}).get("registry_hash") != manifest["registry_hash"]:
        raise ValueError("expert registry hash drift during recovery validation")
    compositions = compositions_from_config(stage_config)
    scheduler_state = stage_state.get("sample_weighted_scheduler")
    if not isinstance(scheduler_state, Mapping):
        raise ValueError("checkpoint has no sample-weighted scheduler state")
    distribution = stage_state.get("distribution")
    health = stage_state.get("health")
    collector = StageF2PPORollout(
        model,
        config,
        F2_PHASE,
        compositions,
        frozen,
        episode_start=int(stage_state["episode_cursor"]),
        distribution_state=distribution if isinstance(distribution, Mapping) else None,
        health_state=health if isinstance(health, Mapping) else None,
        training_seed_base=int(stage_config["training_seed"]["base"]),
        training_seed_stride=int(stage_config["training_seed"]["stride"]),
        scheduler_state=scheduler_state,
        stage_state=stage_state,
        opponent_registry=manifest,
        opponent_hashes=stage_state.get("opponent_hashes", {}),
    )
    rng_state = stage_state.get("rng_state")
    if not isinstance(rng_state, Mapping):
        raise ValueError("checkpoint has no complete RNG state")
    restore_f2_rng_state(rng_state, collector.lanes)

    steps = int(args.steps)
    if steps <= 0 or steps % config.rollout_steps:
        raise ValueError("recovery steps must be a positive multiple of rollout_steps")
    update_stats: list[dict[str, float]] = []
    for _ in range(steps // config.rollout_steps):
        buffer, _rollout_stats = collector.collect()
        stats = updater.update(buffer)
        if not all(float(value) == float(value) for value in stats.values()):
            raise FloatingPointError("recovery continuation produced a non-finite metric")
        update_stats.append(stats)
    state = collector.state_snapshot()
    result = {
        "global_env_steps": int(payload["global_env_steps"]) + steps,
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "starting_update_count": int(payload["update_count"]),
        "ending_update_count": int(payload["update_count"]) + len(update_stats),
        "episode_cursor": collector.next_episode_id,
        "buffer_digest": _digest_arrays(buffer.flattened()),
        "model_digest": _digest_model(model),
        "optimizer_digest": _digest_optimizer(updater.optimizer),
        "optimizer_state_entries": len(updater.optimizer.state_dict()["state"]),
        "state_digest": _digest_json(_canonical_state(state)),
        "state": state,
        "health": dict(collector.health),
        "update_stats": update_stats,
        "checkpoint_sha256": sha256_file(checkpoint),
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


def _run_child(checkpoint: Path, stage_config: Path, steps: int) -> dict[str, Any]:
    environment = os.environ.copy()
    previous = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = str(SRC) if not previous else str(SRC) + os.pathsep + previous
    completed = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--child",
            "--checkpoint",
            str(checkpoint),
            "--stage-config",
            str(stage_config),
            "--steps",
            str(steps),
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=900,
    )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("Stage F.2 recovery child produced no result")
    value = json.loads(lines[-1])
    if not isinstance(value, dict):
        raise ValueError("Stage F.2 recovery child result is not an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument(
        "--stage-config",
        type=Path,
        default=Path("configs/ppo_stage_f2_cross_round_sample_weighted.json"),
    )
    parser.add_argument("--steps", type=int, default=4096)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        _child(args)
        return 0
    if args.output is None:
        raise ValueError("--output is required for the parent recovery validation")

    checkpoint = _absolute(args.checkpoint)
    stage_config = _absolute(args.stage_config)
    first = _run_child(checkpoint, stage_config, args.steps)
    second = _run_child(checkpoint, stage_config, args.steps)
    comparable = (
        "global_env_steps",
        "ending_update_count",
        "episode_cursor",
        "buffer_digest",
        "model_digest",
        "optimizer_digest",
        "optimizer_state_entries",
        "state_digest",
    )
    same_continuation = all(first[key] == second[key] for key in comparable)
    health_pass = all(
        int(first["health"].get(key, 0)) == 0
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )
    result = {
        "protocol": "stage_f2_recovery_determinism_validation_v1",
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "steps": int(args.steps),
        "first": first,
        "second": second,
        "continuation": {
            "same_checkpoint_hash": first["checkpoint_sha256"] == second["checkpoint_sha256"],
            "same_starting_counters": all(
                first[key] == second[key]
                for key in ("starting_global_env_steps", "starting_update_count")
            ),
            "same_continuation": same_continuation,
            "health_pass": health_pass,
            "optimizer_loaded": int(first["optimizer_state_entries"]) > 0,
        },
        "recovery_status": "PASS" if same_continuation and health_pass else "FAIL",
        "determinism_status": "PASS" if same_continuation else "FAIL",
    }
    write_json(args.output, result)
    recovery_path = args.output.parent / "recovery" / "result.json"
    determinism_path = args.output.parent / "determinism" / "result.json"
    write_json(recovery_path, {**result, "status": result["recovery_status"]})
    write_json(determinism_path, {**result, "status": result["determinism_status"]})
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["recovery_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
