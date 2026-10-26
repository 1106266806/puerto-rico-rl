"""Unchanged real PPO, with explicit complete SharedPPORollout persistence."""

from __future__ import annotations

import copy
import dataclasses
import enum
import math
import pickle
import random
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import torch

from ops_reliability.assets import commit, verify_transaction
from ops_reliability.common import BACKUP, PRIMARY, PROTOCOL, read, seed, sha
from ops_reliability.units import hard_unit, unit_lease
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    seed_everything,
)
from puerto_rico.rl.ppo_runner import SharedPPORollout
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state

COLLECTOR_FIELDS = (
    "_next_episode_id",
    "episodes_started",
    "episodes_completed",
    "episode_returns",
    "episode_lengths",
    "_initialized",
)


def config_from(value: dict[str, Any]) -> PPOConfig:
    value = dict(value)
    value["hidden_dims"] = tuple(value["hidden_dims"])
    value["eval_seeds"] = tuple(value["eval_seeds"])
    config = PPOConfig(**value)
    config.validate()
    return config


def equal(left: Any, right: Any, path: str = "state") -> None:
    """Compare decoded scientific values, including all environment RNG streams."""
    if type(left) is not type(right):
        raise ValueError(f"type differs at {path}: {type(left)} / {type(right)}")
    if isinstance(left, torch.Tensor):
        if left.dtype != right.dtype or left.shape != right.shape or not torch.equal(left, right):
            raise ValueError(f"tensor differs at {path}")
    elif isinstance(left, np.ndarray):
        if (
            left.dtype != right.dtype
            or left.shape != right.shape
            or not np.array_equal(left, right)
        ):
            raise ValueError(f"array differs at {path}")
    elif isinstance(left, random.Random):
        equal(left.getstate(), right.getstate(), path + ".rng")
    elif isinstance(left, enum.Enum):
        if left != right:
            raise ValueError(f"enum differs at {path}")
    elif isinstance(left, Mapping):
        if left.keys() != right.keys():
            raise ValueError(f"mapping keys differ at {path}")
        for key in left:
            equal(left[key], right[key], f"{path}[{key}]")
    elif isinstance(left, (list, tuple)):
        if len(left) != len(right):
            raise ValueError(f"length differs at {path}")
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            equal(a, b, f"{path}[{i}]")
    elif isinstance(left, (set, frozenset)):
        if left != right:
            raise ValueError(f"set differs at {path}")
    elif dataclasses.is_dataclass(left) and not isinstance(left, type):
        for field in dataclasses.fields(left):
            equal(getattr(left, field.name), getattr(right, field.name), path + "." + field.name)
    elif hasattr(left, "__dict__"):
        equal(vars(left), vars(right), path + ".attributes")
    elif left != right:
        raise ValueError(f"value differs at {path}")


def finite(value: Any) -> None:
    if isinstance(value, torch.Tensor):
        if value.is_floating_point() and not bool(torch.isfinite(value).all()):
            raise FloatingPointError("model/Adam tensor nonfinite")
    elif isinstance(value, np.ndarray):
        if np.issubdtype(value.dtype, np.floating) and not bool(np.isfinite(value).all()):
            raise FloatingPointError("rollout array nonfinite")
    elif isinstance(value, Mapping):
        for entry in value.values():
            finite(entry)
    elif isinstance(value, (list, tuple)):
        for entry in value:
            finite(entry)
    elif isinstance(value, float) and not math.isfinite(value):
        raise FloatingPointError("scientific scalar nonfinite")


def collector_snapshot(collector: SharedPPORollout) -> dict[str, Any]:
    return {
        "fields": {name: copy.deepcopy(getattr(collector, name)) for name in COLLECTOR_FIELDS},
        "lanes": pickle.dumps(collector.lanes, protocol=pickle.HIGHEST_PROTOCOL),
    }


def restore_collector(collector: SharedPPORollout, value: dict[str, Any]) -> None:
    if set(value["fields"]) != set(COLLECTOR_FIELDS):
        raise ValueError("collector fields incomplete")
    lanes = pickle.loads(value["lanes"])
    if len(lanes) != collector.config.num_envs:
        raise ValueError("active lane count differs")
    collector.lanes = lanes
    collector.vector_env.envs[:] = [lane.env for lane in lanes]
    for name, item in value["fields"].items():
        setattr(collector, name, item)


def decoded_state(value: dict[str, Any]) -> dict[str, Any]:
    result = dict(value)
    result["collector"] = {
        "fields": value["collector"]["fields"],
        "lanes": pickle.loads(value["collector"]["lanes"]),
    }
    return result


def build_runtime(
    inputs: Path, replicate: int, state: dict[str, Any] | None = None
) -> tuple[Any, PPOUpdater, SharedPPORollout, PPOConfig]:
    configure_torch_threads(1)
    torch.use_deterministic_algorithms(True)
    original = config_from(read(inputs / "ppo_config.json"))
    model = build_policy(original).to("cpu")
    updater = PPOUpdater(model, original)
    load_checkpoint(inputs / "f21.pt", model, updater.optimizer, original)
    config = dataclasses.replace(original, seed=seed("training", replicate))
    updater.config = config
    seed_everything(config.seed)
    collector = SharedPPORollout(model, config)
    if state is not None:
        if state["protocol"] != PROTOCOL or state["config"] != config.to_dict():
            raise ValueError("training recovery protocol/config differs")
        if state["replicate"] != replicate:
            raise ValueError("training recovery seed differs")
        finite(state["model"])
        finite(state["optimizer"])
        model.load_state_dict(state["model"], strict=True)
        updater.optimizer.load_state_dict(state["optimizer"])
        restore_collector(collector, state["collector"])
        restore_rng_state(state["rng"])
        model.train(state["training_mode"])
        if state["samples"] != state["updates"] * 2048:
            raise ValueError("restored sample/update counters differ")
        equal(
            decoded_state(snapshot(model, updater, collector, config, replicate, state["updates"])),
            decoded_state(state),
        )
    return model, updater, collector, config


def snapshot(
    model: Any,
    updater: PPOUpdater,
    collector: SharedPPORollout,
    config: PPOConfig,
    replicate: int,
    updates: int,
) -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "replicate": replicate,
        "config": config.to_dict(),
        "updates": updates,
        "samples": updates * 2048,
        "model": copy.deepcopy(model.state_dict()),
        "optimizer": copy.deepcopy(updater.optimizer.state_dict()),
        "rng": capture_rng_state(),
        "collector": collector_snapshot(collector),
        "training_mode": model.training,
    }


def progress(case: Path, primary: Path = PRIMARY, backup: Path = BACKUP) -> tuple[int, Path | None]:
    previous: str | None = None
    checkpoint: Path | None = None
    count = 0
    for path in sorted((case / "updates").glob("u*/receipt.json")):
        receipt = verify_transaction(path.parent, primary_root=primary, backup_root=backup)
        identity = receipt["identity"]
        if identity["update"] != count + 1 or identity["previous_receipt"] != previous:
            raise ValueError("training receipt chain discontinuity")
        count += 1
        checkpoint = path.parent / identity["state_file"]
        previous = sha(path)
    return count, checkpoint


def run_training(
    case: Path,
    replicate: int,
    target: int,
    *,
    primary: Path = PRIMARY,
    backup: Path = BACKUP,
    cutoff: float | None = None,
) -> dict[str, Any]:
    if not 0 <= replicate < 3 or target not in (1, 2, 4, 8):
        raise ValueError("unsupported engineering training specification")
    started = time.time()
    completed, checkpoint = progress(case, primary, backup)
    if completed > target:
        raise ValueError("cannot move training cursor backward")
    state = torch.load(checkpoint, map_location="cpu", weights_only=False) if checkpoint else None
    model, updater, collector, config = build_runtime(primary / "inputs", replicate, state)
    last = sha(case / "updates" / f"u{completed:03d}" / "receipt.json") if completed else None
    for update in range(completed + 1, target + 1):
        lease = unit_lease(60, cutoff)
        with hard_unit(60):
            directory = case / "updates" / f"u{update:03d}"
            attempt = directory / "attempts" / uuid.uuid4().hex
            attempt.mkdir(parents=True, exist_ok=False)
            buffer, _timing = collector.collect()
            finite(vars(buffer))
            metrics = updater.update(buffer)
            current = snapshot(model, updater, collector, config, replicate, update)
            finite(metrics)
            finite(current["model"])
            finite(current["optimizer"])
            name = (attempt.relative_to(directory) / "state.pt").as_posix()
            torch.save(current, directory / name)
            decoded = torch.load(directory / name, map_location="cpu", weights_only=False)
            equal(decoded_state(current), decoded_state(decoded))
            identity = {
                "protocol": PROTOCOL,
                "replicate": replicate,
                "update": update,
                "samples": update * 2048,
                "previous_receipt": last,
                "state_file": name,
            }
            commit(
                directory,
                {name: directory / name},
                identity,
                lease,
                primary_root=primary,
                backup_root=backup,
            )
            last = sha(directory / "receipt.json")
    if target == 8 and not (case / "probe" / "receipt.json").exists():
        lease = unit_lease(60, cutoff)
        with hard_unit(60):
            directory = case / "probe"
            directory.mkdir(parents=True, exist_ok=True)
            buffer, _ = collector.collect()
            data = {
                "buffer": vars(buffer),
                "after": snapshot(model, updater, collector, config, replicate, 8),
            }
            finite(data["buffer"])
            name = uuid.uuid4().hex + ".pt"
            torch.save(data, directory / name)
            commit(
                directory,
                {name: directory / name},
                {
                    "protocol": PROTOCOL,
                    "replicate": replicate,
                    "probe_samples": 2048,
                    "data_file": name,
                },
                lease,
                primary_root=primary,
                backup_root=backup,
            )
    return {"updates": target, "samples": target * 2048, "wall_seconds": time.time() - started}


def compare_cases(
    cases: list[Path], primary: Path = PRIMARY, backup: Path = BACKUP
) -> dict[str, Any]:
    states, probes = [], []
    for case in cases:
        count, checkpoint = progress(case, primary, backup)
        if count != 8 or checkpoint is None:
            raise ValueError("eight committed updates required")
        states.append(decoded_state(torch.load(checkpoint, map_location="cpu", weights_only=False)))
        receipt = verify_transaction(case / "probe", primary_root=primary, backup_root=backup)
        data = torch.load(
            case / "probe" / receipt["identity"]["data_file"],
            map_location="cpu",
            weights_only=False,
        )
        data["after"] = decoded_state(data["after"])
        probes.append(data)
    for state, probe in zip(states[1:], probes[1:], strict=True):
        equal(states[0], state)
        equal(probes[0], probe)
    return {
        "status": "PASS",
        "cases": [str(p) for p in cases],
        "decoded_full_state_exact": True,
        "next_batch_exact": True,
    }
