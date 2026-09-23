"""F20 G1 preflight and bounded, disposable PPO/recovery validation.

Formal pilot, training and evaluation are intentionally unavailable until G1
passes and the remaining F20 scheduler/evaluator is implemented.
"""

from __future__ import annotations

import argparse
import dataclasses
import enum
import hashlib
import json
import random
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    seed_everything,
)
from puerto_rico.rl.stage_f4 import (  # noqa: E402
    F4PPORollout,
    f4_compositions_from_config,
    verify_frozen_opponents,
)
from scripts.stage_f20 import (  # noqa: E402
    PARENT_STEP,
    PROTOCOL,
    F20PPOUpdater,
    RoleSidecar,
    load_f20_checkpoint,
    restore_f20_collector,
    save_f20_checkpoint,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

G1_ROOT = ROOT / "runs" / "ppo_baseline" / "stage_f20_role_exploration" / "g1"
G1_SEED = 910_000_019


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _inputs() -> tuple[dict[str, Any], dict[str, Any], PPOConfig, Path]:
    contract = _read_json(ROOT / "configs" / "ppo_stage_f20_role_exploration.json")
    if contract.get("protocol") != PROTOCOL or contract.get("formal_training_enabled") is not False:
        raise ValueError("F20 G1 contract identity/authorization differs")
    parent = ROOT / str(contract["starting_champion"]["checkpoint"])
    if not parent.is_file() or _sha256(parent) != contract["starting_champion"]["sha256"]:
        raise ValueError("F20 D0 parent missing or SHA-256 differs")
    source = _read_json(ROOT / str(contract["f4_source_config"]))
    ppo_payload = _read_json(ROOT / str(contract["ppo_config"]))
    ppo_payload["hidden_dims"] = tuple(ppo_payload["hidden_dims"])
    ppo_payload["eval_seeds"] = tuple(ppo_payload["eval_seeds"])
    config = PPOConfig(**ppo_payload)
    config.validate()
    if (
        config.rollout_steps,
        config.num_envs,
        config.minibatch_size,
        config.update_epochs,
        config.hidden_dims,
        config.reward_type,
    ) != (512, 4, 512, 4, (128, 128), "terminal_rank"):
        raise ValueError("F20 PPO base configuration differs")
    return contract, source, config, parent


def preflight() -> dict[str, Any]:
    started = time.perf_counter()
    contract, source, config, parent = _inputs()
    checked = verify_frozen_opponents(source, ROOT)
    if checked["status"] != "PASS":
        raise ValueError(f"F20 frozen opponents differ: {checked['errors']}")
    f19 = _read_json(ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json")
    if f19.get("status") != "PASS" or f19.get("source_input_model_and_historical_hashes") != "PASS":
        raise ValueError("F19 integrity is incomplete")
    return {
        "status": "PASS",
        "protocol": PROTOCOL,
        "parent_sha256": _sha256(parent),
        "config": config.to_dict(),
        "frozen_registry_hash": checked["registry"]["registry_hash"],
        "curriculum_compositions": len(f4_compositions_from_config(source)),
        "seconds": time.perf_counter() - started,
    }


def _runtime(
    *, resume: Path | None = None
) -> tuple[Any, Any, F4PPORollout, F20PPOUpdater, PPOConfig, dict[str, str]]:
    torch = require_torch()
    contract, source, config, parent = _inputs()
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    identity = {
        "parent": str(contract["starting_champion"]["sha256"]),
        "ppo_config": _sha256(ROOT / str(contract["ppo_config"])),
        "f4_config": _sha256(ROOT / str(contract["f4_source_config"])),
        **{
            path.as_posix(): _sha256(ROOT / path)
            for path in (
                Path("src/puerto_rico/rl/ppo.py"),
                Path("src/puerto_rico/rl/stage_f4.py"),
                Path("scripts/stage_f20.py"),
                Path("src/puerto_rico/rl/action_codec.py"),
                Path("src/puerto_rico/rl/observation.py"),
                Path("src/puerto_rico/rl/crossplay.py"),
                Path("scripts/train_stage_f20.py"),
            )
        },
    }
    saved: dict[str, Any] | None = None
    if resume is None:
        parent_payload = load_checkpoint(parent, model, optimizer, config)
        if int(parent_payload["global_env_steps"]) != PARENT_STEP:
            raise ValueError("F20 parent global step differs")
    else:
        _payload, saved = load_f20_checkpoint(
            resume,
            model,
            optimizer,
            config,
            run_id="G1_A",
            target=524_288,
            source_hashes=identity,
        )
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    collector_state: Mapping[str, Any] | None = None
    if saved is None:
        seed_everything(G1_SEED)
    else:
        collector_state = saved["collector_state"]
    sidecar = RoleSidecar(4, config.num_envs)
    collector = F4PPORollout(
        model,
        config,
        f4_compositions_from_config(source),
        frozen,
        phase="stage_f20_g1",
        episode_start=int(collector_state["episode_cursor"]) if collector_state is not None else 0,
        distribution_state=collector_state["distribution"] if collector_state is not None else None,
        health_state=collector_state["health"] if collector_state is not None else None,
        training_seed_base=G1_SEED,
        training_seed_stride=1_000_003,
        scheduler_state=collector_state["sample_weighted_scheduler"]
        if collector_state is not None
        else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=sidecar.hook,
    )
    if saved is not None:
        restore_f20_collector(collector, saved)
    updater = F20PPOUpdater(model, config, optimizer)
    return model, optimizer, collector, updater, config, identity


def _one_update(
    collector: F4PPORollout, updater: F20PPOUpdater
) -> tuple[dict[str, Any], dict[str, float]]:
    sidecar = RoleSidecar(4, collector.config.num_envs)
    collector.sample_hook = sidecar.hook
    buffer, rollout_stats = collector.collect(steps=4)
    flags = sidecar.verify(buffer)
    update_stats = updater.update(buffer, flags, 0.0)
    if not all(np.isfinite(v) for v in update_stats.values()):
        raise FloatingPointError("F20 G1 update produced nonfinite metrics")
    return rollout_stats, update_stats


def _digest(value: Any) -> str:
    payload = json.dumps(_canonical(value), sort_keys=True, separators=(",", ":"))
    return _sha_bytes(payload.encode("utf-8"))


def _sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical(value: Any) -> Any:
    """Compare checkpoint state by values, excluding pickle storage addresses."""

    torch = require_torch()
    if isinstance(value, torch.Tensor):
        array = value.detach().cpu().contiguous().numpy()
        return {
            "tensor": str(array.dtype),
            "shape": list(array.shape),
            "sha256": _sha_bytes(array.tobytes()),
        }
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        return {
            "array": str(array.dtype),
            "shape": list(array.shape),
            "sha256": _sha_bytes(array.tobytes()),
        }
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, random.Random):
        return {"rng": _canonical(value.getstate())}
    if isinstance(value, enum.Enum):
        return {
            "enum": f"{type(value).__module__}.{type(value).__qualname__}",
            "value": _canonical(value.value),
        }
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "class": f"{type(value).__module__}.{type(value).__qualname__}",
            "fields": {
                field.name: _canonical(getattr(value, field.name))
                for field in dataclasses.fields(value)
            },
        }
    if isinstance(value, Mapping):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, (set, frozenset)):
        entries = [_canonical(item) for item in value]
        return sorted(entries, key=lambda item: json.dumps(item, sort_keys=True))
    if isinstance(value, bytes):
        return {"bytes_sha256": _sha_bytes(value)}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if hasattr(value, "__dict__"):
        return {
            "class": f"{type(value).__module__}.{type(value).__qualname__}",
            "fields": _canonical(vars(value)),
        }
    raise TypeError(f"unsupported G1 comparison value: {type(value)}")


def _summary(
    model: Any,
    optimizer: Any,
    collector: F4PPORollout,
    rollout: Mapping[str, Any],
    update: Mapping[str, float],
) -> dict[str, Any]:
    collector_state = collector.state_snapshot()
    collector_state.pop("lanes")
    collector_state["active_game_states"] = [
        {
            "state": _canonical(lane.env.state),
            "opponents": {str(seat): _digest(policy) for seat, policy in lane.opponents.items()},
        }
        for lane in collector.lanes
    ]
    return {
        "model_digest": _digest(model.state_dict()),
        "optimizer_digest": _digest(optimizer.state_dict()),
        "collector_digest": _digest(collector_state),
        "rollout": {
            key: value
            for key, value in rollout.items()
            if key not in {"rollout_seconds", "env_steps_per_second"}
        },
        "update": dict(update),
    }


def g1_smoke(root: Path = G1_ROOT) -> dict[str, Any]:
    started = time.perf_counter()
    _contract, _source, _config, parent = _inputs()
    before = _sha256(parent)
    model, optimizer, collector, updater, config, identity = _runtime()
    first_rollout, first_update = _one_update(collector, updater)
    root.mkdir(parents=True, exist_ok=True)
    checkpoint = save_f20_checkpoint(
        root / "g1_recovery.pt",
        model,
        optimizer,
        config,
        collector,
        run_id="G1_A",
        target=524_288,
        global_steps=PARENT_STEP + 16,
        update_count=1,
        seed=G1_SEED,
        source_hashes=identity,
    )
    second_rollout, second_update = _one_update(collector, updater)
    expected = _summary(model, optimizer, collector, second_rollout, second_update)
    expected_path = root / "uninterrupted_second_update.json"
    expected_path.write_text(json.dumps(expected, sort_keys=True, default=str), encoding="utf-8")
    command = [
        sys.executable,
        str(ROOT / "scripts/train_stage_f20.py"),
        "--mode",
        "g1-child",
        "--root",
        str(root),
    ]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if completed.returncode:
        raise RuntimeError(f"F20 cross-process recovery failed: {completed.stderr[-3000:]}")
    actual = _read_json(root / "restored_second_update.json")
    if actual != expected:
        differences = sorted(key for key in expected if expected[key] != actual.get(key))
        raise RuntimeError(f"F20 cross-process recovery differs at {differences}")
    if _sha256(parent) != before:
        raise RuntimeError("F20 parent checkpoint changed during G1")
    return {
        "status": "PASS",
        "first_rollout": first_rollout["health"],
        "first_update": first_update,
        "second_update_equal": True,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": _sha256(checkpoint),
        "parent_sha256_unchanged": before,
        "seconds": time.perf_counter() - started,
    }


def _child(root: Path) -> None:
    model, optimizer, collector, updater, _config, _identity = _runtime(
        resume=root / "g1_recovery.pt"
    )
    rollout, update = _one_update(collector, updater)
    value = _summary(model, optimizer, collector, rollout, update)
    (root / "restored_second_update.json").write_text(
        json.dumps(value, sort_keys=True, default=str), encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("preflight", "g1", "g1-child", "pilot", "train", "all"),
        default="preflight",
    )
    parser.add_argument("--root", type=Path, default=G1_ROOT)
    args = parser.parse_args()
    if args.mode in {"pilot", "train", "all"}:
        raise RuntimeError("formal F20 modes are not implemented at G1; do not launch training")
    if args.mode == "g1-child":
        _child(args.root)
        return 0
    result = preflight()
    if args.mode == "g1":
        result["smoke"] = g1_smoke(args.root)
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
