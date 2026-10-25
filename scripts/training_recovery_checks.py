"""Strict checks shared by the real F34 loader and read-only recovery rehearsal."""

from __future__ import annotations

import copy
import pickle
from collections.abc import Mapping
from typing import Any

from puerto_rico.rl.stage_f4 import _decode
from scripts.stage_f20 import snapshot_opponents
from scripts.train_stage_f20 import _digest


def validate_complete_payload(payload: Mapping[str, Any]) -> None:
    """A weight-only or partially initialized Adam payload cannot resume F34."""
    stage = payload["stage_f24_state"]
    collector = stage["collector_state"]
    required = {
        "protocol",
        "phase",
        "episodes_started",
        "episodes_completed",
        "episode_returns",
        "episode_lengths",
        "episode_cursor",
        "curriculum_cursor",
        "seed_cursor",
        "distribution",
        "sample_weighted_scheduler",
        "active_assignments",
        "learner_seat_state",
        "lanes",
        "opponent_registry",
        "opponent_hashes",
        "rng_state",
        "health",
        "no_new_snapshots",
    }
    if required - collector.keys():
        raise ValueError("incomplete collector state")
    rng = collector["rng_state"]
    if set(rng) != {"python", "numpy", "torch_cpu_b64", "environment_rng"}:
        raise ValueError("incomplete RNG streams")
    if len(rng["environment_rng"]) != 4 or any(x is None for x in rng["environment_rng"]):
        raise ValueError("incomplete active environment RNG streams")
    adam = payload["optimizer_state"]
    parameters = [p for group in adam["param_groups"] for p in group["params"]]
    if not parameters or set(parameters) != set(adam["state"]):
        raise ValueError("incomplete Adam parameter state")
    for value in adam["state"].values():
        if {"step", "exp_avg", "exp_avg_sq"} - value.keys() or float(value["step"]) <= 0:
            raise ValueError("incomplete Adam moments/step")
    samples, updates = stage["added_samples"], stage["added_updates"]
    identity = stage["recovery_identity"]
    if (
        type(samples) is not int
        or type(updates) is not int
        or samples != updates * 2048
        or not 0 < samples <= identity["target_samples"]
        or payload["global_env_steps"] != identity["parent_global_steps"] + samples
        or payload["update_count"] != identity["parent_update_count"] + updates
        or stage["parent_update_count"] != identity["parent_update_count"]
        or collector["distribution"]["total_samples"] != samples
        or payload["episode_cursor"] != collector["episode_cursor"]
        or stage["telemetry"]["completed_games"] != collector["episodes_completed"]
    ):
        raise ValueError("complete recovery counters differ")


def collector_digest(value: Mapping[str, Any]) -> str:
    """Compare decoded games, not pickle storage addresses or serialization order."""
    result = copy.deepcopy(dict(value))
    for lane in result["lanes"]:
        lane["environment"] = _decode(lane["environment"])
    return _digest(result)


def opponents_digest(value: Any) -> str:
    result = copy.deepcopy(value)
    for opponents in result:
        for record in opponents.values():
            if record["state"] is not None:
                record["state"] = pickle.loads(record["state"])
    return _digest(result)


def verify_restored_runtime(
    payload: Mapping[str, Any], model: Any, optimizer: Any, collector: Any
) -> dict[str, str]:
    """Prove actual loaded model, Adam, RNG, games, curriculum and bots match disk."""
    validate_complete_payload(payload)
    stage = payload["stage_f24_state"]
    expected = {
        "model": _digest(payload["model_state"]),
        "adam": _digest(payload["optimizer_state"]),
        "collector": collector_digest(stage["collector_state"]),
        "opponents": opponents_digest(stage["opponents"]),
    }
    actual = {
        "model": _digest(model.state_dict()),
        "adam": _digest(optimizer.state_dict()),
        "collector": collector_digest(collector.state_snapshot()),
        "opponents": opponents_digest(snapshot_opponents(collector)),
    }
    if actual != expected:
        raise ValueError(
            f"loaded recovery state differs: {[k for k in actual if actual[k] != expected[k]]}"
        )
    return actual
