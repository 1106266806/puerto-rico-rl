"""Run the read-only Stage F13 full blocker-resolution design diagnostics.

The runner loads the protected C11 milestones and the unchanged F4 frozen
opponent pool.  It performs frozen rollout collection and backward-only PPO
gradient diagnostics.  It deliberately does not construct an optimizer,
call ``optimizer.step()``, write a checkpoint, or change model parameters.
"""

# ruff: noqa: E402

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Final, cast

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_ROOT / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.compact_observation_contract import (
    C11_CANDIDATE_ID,
    build_compact_policy,
    encode_compact_observation,
    encode_compact_observations,
    validate_compact_observation_vector,
)
from puerto_rico.rl.observation import validate_policy_observation
from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    encode_policy_observation,
    require_torch,
    seed_everything,
)
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f3 import public_observation_digest
from puerto_rico.rl.stage_f4 import (
    F4PPORollout,
    f4_compositions_from_config,
    f4_registry_manifest,
    verify_frozen_opponents,
)
from puerto_rico.rl.stage_f13 import (
    CONTROL_RETENTION_SET,
    F13_PROVENANCE_SEED_START,
    F13_SET_NAMES,
    MIXED_SET,
    OTHER_SET,
    aggregate_group_gradients,
    audit_ppo_weighting,
    canonical_json_digest,
    f13_set_for_bucket,
    f14_design_contract,
    g1_or_vanilla_trunk_gradient,
    partition_trainable_parameters,
    ppo_gradient_vectors,
    project_mixed_gradient,
    projection_metrics,
    provenance_sequence_digest,
)

ROOT: Final[Path] = _ROOT
OUT: Final[Path] = ROOT / "runs" / "strategy_diagnostics" / "stage_f13"
REPORT_DATA: Final[Path] = OUT / "stage_f13_full_design.json"
STAGE_CONFIG_PATH: Final[Path] = ROOT / "configs" / "ppo_stage_f4_targeted_mixed_table.json"
F11_ROOT: Final[Path] = ROOT / "runs" / "ppo_baseline" / "stage_f11_compact_ablation"
MILESTONES: Final[tuple[int, ...]] = (1_325_000, 1_350_000, 1_375_000, 1_400_000)
ACTION_SPACE_SIZE: Final[int] = ActionCodec.action_space_size
DEFAULT_STEPS: Final[int] = 4096
DEFAULT_SEED_COUNT: Final[int] = 8
DEFAULT_BATCHES: Final[int] = 32
COLLECTION_SEED_GAP: Final[int] = 100_000_019
DETERMINISM_STEPS: Final[int] = 256


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def array_digest(value: np.ndarray[Any, Any]) -> str:
    """Digest dtype, shape, and bytes without lossy JSON conversion."""

    array = np.asarray(value)
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(repr(tuple(array.shape)).encode("ascii"))
    digest.update(np.ascontiguousarray(array).tobytes())
    return digest.hexdigest().upper()


def parameter_digest(model: Any) -> str:
    digest = hashlib.sha256()
    for name, value in sorted(model.state_dict().items()):
        digest.update(name.encode("utf-8"))
        digest.update(repr(tuple(value.shape)).encode("ascii"))
        digest.update(value.detach().cpu().numpy().tobytes())
    return digest.hexdigest().upper()


def config_from_payload(payload: Mapping[str, Any]) -> PPOConfig:
    values = dict(payload)
    values["hidden_dims"] = tuple(values.get("hidden_dims", (256, 256)))
    values["eval_seeds"] = tuple(values.get("eval_seeds", ()))
    config = PPOConfig(**values)
    config.validate()
    return config


class FrozenModelPolicy:
    """Deterministic historical policy loaded without an optimizer."""

    def __init__(self, model: Any, device: str) -> None:
        self.model = model
        self.device = device
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)

    def act(
        self,
        observation: Mapping[str, Any],
        decision: Any,
        legal_action_mask: Sequence[bool],
    ) -> int:
        del decision
        torch = require_torch()
        encoded = encode_policy_observation(observation)
        tensor = torch.as_tensor(encoded, dtype=torch.float32, device=self.device).unsqueeze(0)
        mask = torch.as_tensor(legal_action_mask, dtype=torch.bool, device=self.device).unsqueeze(0)
        with torch.inference_mode():
            logits, _value = self.model(tensor)
            masked = torch.where(mask, logits, torch.full_like(logits, -1.0e9))
            return int(masked.argmax(dim=-1)[0].item())


def load_frozen_model(
    path: Path, *, representation: str, requires_grad: bool
) -> tuple[Any, PPOConfig, dict[str, Any]]:
    """Load model weights directly; never load or construct optimizer state."""

    torch = require_torch()
    payload = cast(dict[str, Any], torch.load(path, map_location="cpu", weights_only=False))
    config = config_from_payload(cast(Mapping[str, Any], payload["config"]))
    if representation == "compact-c11":
        model = build_compact_policy(config, C11_CANDIDATE_ID)
    elif representation == "formal-v2":
        model = build_policy(config)
    else:
        raise ValueError(f"unsupported frozen representation: {representation}")
    model.load_state_dict(payload["model_state"])
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(requires_grad)
    return model, config, payload


def load_frozen_pool() -> tuple[dict[str, FrozenModelPolicy], dict[str, Any], dict[str, str]]:
    """Verify and load the unchanged F4 historical/opponent registry."""

    stage_config = cast(dict[str, Any], read_json(STAGE_CONFIG_PATH))
    verification = verify_frozen_opponents(stage_config, ROOT)
    if verification.get("status") != "PASS":
        raise RuntimeError(f"F4 frozen registry verification failed: {verification}")
    raw_pool = verification.get("pool")
    if not isinstance(raw_pool, Mapping):
        raise RuntimeError("F4 verification did not return a historical pool")
    pool = HistoricalPolicyPool.from_dict(raw_pool)
    pool.assert_integrity()
    policies: dict[str, FrozenModelPolicy] = {}
    for snapshot in pool.snapshots:
        model, config, _payload = load_frozen_model(
            Path(snapshot.checkpoint), representation="formal-v2", requires_grad=False
        )
        policies[snapshot.snapshot_id] = FrozenModelPolicy(model, config.device)
    registry = cast(dict[str, Any], f4_registry_manifest())
    hashes = {snapshot.snapshot_id: snapshot.sha256 for snapshot in pool.snapshots}
    for group_name in ("strategic", "expert"):
        group = registry.get(group_name, {})
        if isinstance(group, Mapping):
            for item in group.get("bots", []):
                if isinstance(item, Mapping):
                    key = "source_sha256" if group_name == "strategic" else "config_hash"
                    hashes[str(item["label"])] = str(item[key])
    return policies, registry, hashes


def c11_encoder(observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
    return encode_compact_observation(observation, C11_CANDIDATE_ID, validate=False)


def c11_batch_encoder(observations: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return encode_compact_observations(observations, C11_CANDIDATE_ID, validate=False)


def c11_validator(observation: Mapping[str, Any]) -> None:
    validate_policy_observation(observation)
    validate_compact_observation_vector(c11_encoder(observation), C11_CANDIDATE_ID)


def make_stage_config() -> dict[str, Any]:
    return cast(dict[str, Any], read_json(STAGE_CONFIG_PATH))


def collect_one(
    model: Any,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, FrozenModelPolicy],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    *,
    seed: int,
    steps: int,
) -> dict[str, Any]:
    """Collect one bounded F4-native rollout with immutable row provenance."""

    if steps <= 0:
        raise ValueError("collection steps must be positive")
    seed_everything(seed)
    records: list[dict[str, Any]] = []
    holder: dict[str, F4PPORollout] = {}
    offset_holder = {"value": 0}

    def sample_hook(
        step_index: int,
        env_index: int,
        lane: Any,
        observation: Mapping[str, Any],
        row: Any,
        reward: float,
        done: bool,
    ) -> None:
        collector = holder["collector"]
        episode_id = int(lane.episode_id)
        bucket = str(collector.sample_scheduler._episode_buckets[str(episode_id)])
        assignment = collector._episode_assignments[episode_id]
        encoded = np.asarray(row[3], dtype=np.float32)
        mask = np.asarray(row[4], dtype=np.bool_)
        records.append(
            {
                "sample_index": int(
                    offset_holder["value"] + step_index * config.num_envs + env_index
                ),
                "episode_id": episode_id,
                "learner_seat": int(lane.ppo_seat),
                "source_bucket_id": bucket,
                "source_composition_id": assignment.composition.name,
                "source_set_id": f13_set_for_bucket(bucket),
                "observation_digest": public_observation_digest(observation),
                "input_digest": array_digest(encoded),
                "mask_digest": array_digest(mask),
                "action": int(row[0]),
                "old_logprob": float(row[1]),
                "old_value": float(row[2]),
                "reward": float(reward),
                "done": bool(done),
            }
        )

    collector = F4PPORollout(
        model,
        config,
        f4_compositions_from_config(stage_config),
        frozen_policies,
        phase="stage_f13_full_frozen_collection",
        training_seed_base=int(seed),
        training_seed_stride=1_000_003,
        opponent_registry=registry,
        opponent_hashes=dict(opponent_hashes),
        observation_encoder=c11_encoder,
        batch_observation_encoder=c11_batch_encoder,
        observation_validator=c11_validator,
        policy_input_dimension=462,
        sample_hook=sample_hook,
    )
    holder["collector"] = collector
    chunk_flats: list[dict[str, np.ndarray[Any, Any]]] = []
    info: dict[str, Any] = {}
    remaining = int(steps)
    while remaining:
        chunk_steps = min(remaining, config.rollout_steps)
        buffer, info = collector.collect(chunk_steps)
        chunk_flats.append(
            {key: np.asarray(value).copy() for key, value in buffer.flattened().items()}
        )
        offset_holder["value"] += chunk_steps * config.num_envs
        remaining -= chunk_steps
    flat = {
        key: np.concatenate([chunk[key] for chunk in chunk_flats], axis=0)
        for key in chunk_flats[0]
    }
    if len(records) != flat["actions"].shape[0]:
        raise RuntimeError("F13 provenance hook row count does not match rollout buffer")
    records.sort(key=lambda item: int(item["sample_index"]))
    for index, record in enumerate(records):
        if int(record["sample_index"]) != index:
            raise RuntimeError("F13 provenance sample indices are not contiguous")
        if int(record["action"]) != int(flat["actions"][index]):
            raise RuntimeError("F13 provenance action does not match rollout buffer")
        if int(record["episode_id"]) != int(flat["episode_ids"][index]):
            raise RuntimeError("F13 provenance episode does not match rollout buffer")
        if int(record["learner_seat"]) != int(flat["ppo_seats"][index]):
            raise RuntimeError("F13 provenance seat does not match rollout buffer")
    return {
        "seed": int(seed),
        "flat": flat,
        "records": records,
        "info": info,
        "distribution": collector.distribution_snapshot(),
        "scheduler_state": collector.sample_scheduler.state_snapshot(),
        "provenance_digest": provenance_sequence_digest(records),
        "public_digest": canonical_json_digest([item["observation_digest"] for item in records]),
    }


def collection_digest(collection: Mapping[str, Any]) -> dict[str, str]:
    flat = cast(Mapping[str, np.ndarray[Any, Any]], collection["flat"])
    return {
        "provenance": str(collection["provenance_digest"]),
        "public_observation": str(collection["public_digest"]),
        "scheduler": canonical_json_digest(collection["scheduler_state"]),
        "observations": array_digest(flat["observations"]),
        "masks": array_digest(flat["action_masks"]),
        "actions": array_digest(flat["actions"]),
        "log_probs": array_digest(flat["log_probs"]),
        "values": array_digest(flat["values"]),
        "rewards": array_digest(flat["rewards"]),
        "dones": array_digest(flat["dones"]),
    }


def determinism_probe(
    model: Any,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, FrozenModelPolicy],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    *,
    seed: int,
    steps: int,
) -> dict[str, Any]:
    first = collect_one(
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        seed=seed,
        steps=steps,
    )
    second = collect_one(
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        seed=seed,
        steps=steps,
    )
    left = collection_digest(first)
    right = collection_digest(second)
    return {
        "seed": int(seed),
        "steps": int(steps),
        "status": "PASS" if left == right else "FAIL",
        "first": left,
        "second": right,
        "identical": left == right,
    }


def collect_seed_worker(arguments: tuple[int, int, int]) -> dict[str, Any]:
    """Collect one seed in an isolated process without sharing mutable state."""

    step, seed, steps = arguments
    stage_config = make_stage_config()
    frozen_policies, registry, opponent_hashes = load_frozen_pool()
    checkpoint = F11_ROOT / "arm_b_c11" / "checkpoints" / f"B_C11_step_{step:09d}.pt"
    model, config, _payload = load_frozen_model(
        checkpoint, representation="compact-c11", requires_grad=False
    )
    configure_torch_threads(config.torch_num_threads)
    return collect_one(
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        seed=seed,
        steps=steps,
    )


def combine_collections(collections: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not collections:
        raise ValueError("cannot combine an empty collection list")
    flat_keys = tuple(cast(Mapping[str, Any], collections[0]["flat"]).keys())
    flat = {
        key: np.concatenate(
            [cast(Mapping[str, np.ndarray[Any, Any]], item["flat"])[key] for item in collections],
            axis=0,
        )
        for key in flat_keys
    }
    records: list[dict[str, Any]] = []
    for collection in collections:
        records.extend(cast(list[dict[str, Any]], collection["records"]))
    for index, record in enumerate(records):
        record["global_sample_index"] = index
    set_counts = Counter(str(item["source_set_id"]) for item in records)
    bucket_counts = Counter(str(item["source_bucket_id"]) for item in records)
    return {
        "flat": flat,
        "records": records,
        "set_counts": dict(set_counts),
        "bucket_counts": dict(bucket_counts),
        "row_count": len(records),
        "provenance_digest": provenance_sequence_digest(records),
        "public_digest": canonical_json_digest([item["observation_digest"] for item in records]),
    }


def diagnostic_slice(
    dataset: Mapping[str, Any], *, max_rows: int = 8_192
) -> tuple[dict[str, np.ndarray[Any, Any]], list[dict[str, Any]]]:
    """Take a deterministic, unbalanced random slice for repeated gradient probes."""

    records = cast(list[dict[str, Any]], dataset["records"])
    flat = cast(Mapping[str, np.ndarray[Any, Any]], dataset["flat"])
    if len(records) <= max_rows:
        return {key: np.asarray(value) for key, value in flat.items()}, list(records)
    rng = np.random.default_rng(13_000_036)
    indices = np.sort(rng.choice(len(records), size=max_rows, replace=False))
    return (
        {key: np.asarray(value)[indices] for key, value in flat.items()},
        [records[int(index)] for index in indices],
    )


def save_dataset(path: Path, dataset: Mapping[str, Any]) -> None:
    flat = cast(Mapping[str, np.ndarray[Any, Any]], dataset["flat"])
    records = cast(Sequence[Mapping[str, Any]], dataset["records"])
    set_to_code = {name: index for index, name in enumerate(F13_SET_NAMES)}
    np.savez_compressed(
        path,
        observations=flat["observations"],
        action_masks=flat["action_masks"],
        actions=flat["actions"],
        log_probs=flat["log_probs"],
        values=flat["values"],
        rewards=flat["rewards"],
        dones=flat["dones"],
        advantages=flat["advantages"],
        returns=flat["returns"],
        episode_ids=flat["episode_ids"],
        ppo_seats=flat["ppo_seats"],
        source_set_codes=np.asarray(
            [set_to_code[str(item["source_set_id"])] for item in records], dtype=np.int8
        ),
        sample_weights=np.ones(len(records), dtype=np.float32),
    )
    write_json(
        path.with_suffix(".metadata.json"),
        {
            "row_count": int(dataset["row_count"]),
            "set_counts": dict(dataset["set_counts"]),
            "bucket_counts": dict(dataset["bucket_counts"]),
            "provenance_digest": dataset["provenance_digest"],
            "public_digest": dataset["public_digest"],
            "records": list(records),
        },
    )


def stratified_batches(
    labels: np.ndarray[Any, Any], batch_count: int
) -> list[np.ndarray[Any, Any]]:
    if batch_count <= 0:
        raise ValueError("batch count must be positive")
    rng = np.random.default_rng(13_000_035)
    parts: dict[str, list[np.ndarray[Any, Any]]] = {}
    for name in F13_SET_NAMES:
        indices = np.flatnonzero(labels == name)
        if len(indices) < batch_count:
            raise RuntimeError(f"not enough {name} rows for {batch_count} update-like batches")
        shuffled = rng.permutation(indices)
        parts[name] = [
            np.asarray(item, dtype=np.int64)
            for item in np.array_split(shuffled, batch_count)
        ]
    batches: list[np.ndarray[Any, Any]] = []
    for index in range(batch_count):
        merged = np.concatenate([parts[name][index] for name in F13_SET_NAMES])
        rng.shuffle(merged)
        batches.append(merged)
    return batches


def finite_stats(values: Sequence[float]) -> dict[str, float]:
    array = np.asarray(values, dtype=np.float64)
    if array.size == 0 or not np.isfinite(array).all():
        raise ValueError("diagnostic statistic values must be non-empty and finite")
    return {
        "mean": float(array.mean()),
        "median": float(np.quantile(array, 0.50)),
        "p10": float(np.quantile(array, 0.10)),
        "p25": float(np.quantile(array, 0.25)),
        "p75": float(np.quantile(array, 0.75)),
        "p90": float(np.quantile(array, 0.90)),
        "p95": float(np.quantile(array, 0.95)),
        "min": float(array.min()),
        "max": float(array.max()),
    }


def concatenate_named_gradients(
    gradients: Mapping[str, np.ndarray], names: Sequence[str]
) -> np.ndarray:
    return np.concatenate([np.asarray(gradients[name], dtype=np.float64) for name in names])


def make_batch(
    flat: Mapping[str, np.ndarray[Any, Any]], indices: np.ndarray[Any, Any]
) -> dict[str, Any]:
    return {
        key: np.asarray(flat[key])[indices]
        for key in ("observations", "action_masks", "actions", "log_probs", "advantages", "returns")
    }


def analyze_gradients(
    model: Any,
    flat: Mapping[str, np.ndarray[Any, Any]],
    records: Sequence[Mapping[str, Any]],
    *,
    batch_count: int,
) -> dict[str, Any]:
    labels = np.asarray([str(item["source_set_id"]) for item in records], dtype=object)
    batches = stratified_batches(labels, batch_count)
    partition = partition_trainable_parameters(model)
    batch_rows: list[dict[str, Any]] = []
    reconstruction_errors: list[float] = []
    distortion: list[float] = []
    retention: list[float] = []
    dot_before: list[float] = []
    dot_after: list[float] = []
    conflict_cosines: list[float] = []
    proxy_dots = {name: [] for name in F13_SET_NAMES}
    head_max_abs: list[float] = []
    head_max_relative: list[float] = []

    for batch_index, indices in enumerate(batches):
        batch = make_batch(flat, indices)
        advantages = np.asarray(batch["advantages"], dtype=np.float32)
        normalized = (advantages - advantages.mean()) / max(float(advantages.std()), 1.0e-8)
        full, full_loss = ppo_gradient_vectors(model, batch)
        grouped: dict[str, dict[str, np.ndarray]] = {}
        counts: dict[str, int] = {}
        for name in F13_SET_NAMES:
            local = np.asarray(labels[indices] == name)
            local_indices = np.flatnonzero(local)
            counts[name] = int(local_indices.size)
            subset = {key: value[local_indices] for key, value in batch.items()}
            grouped[name], _ = ppo_gradient_vectors(
                model,
                subset,
                normalized_advantages=normalized[local_indices],
            )

        max_relative_reconstruction = 0.0
        for parameter_name in partition.all_names():
            reconstructed = aggregate_group_gradients(
                {name: grouped[name][parameter_name] for name in F13_SET_NAMES}, counts
            )
            error = np.linalg.norm(reconstructed - full[parameter_name]) / (
                np.linalg.norm(full[parameter_name]) + 1.0e-12
            )
            max_relative_reconstruction = max(max_relative_reconstruction, float(error))
        reconstruction_errors.append(max_relative_reconstruction)

        shared = {
            name: concatenate_named_gradients(grouped[name], partition.groups["shared_trunk"])
            for name in F13_SET_NAMES
        }
        projected = project_mixed_gradient(shared[CONTROL_RETENTION_SET], shared[MIXED_SET])
        metrics = projection_metrics(shared[CONTROL_RETENTION_SET], shared[MIXED_SET], projected)
        g1_shared, fallback_status = g1_or_vanilla_trunk_gradient(shared, counts)
        all_vanilla_parts: list[np.ndarray] = []
        g1_parts: list[np.ndarray] = []
        for group in ("shared_trunk", "policy_head", "value_head"):
            group_vanilla = aggregate_group_gradients(
                {
                    name: concatenate_named_gradients(grouped[name], partition.groups[group])
                    for name in F13_SET_NAMES
                },
                counts,
            )
            all_vanilla_parts.append(group_vanilla)
            g1_parts.append(g1_shared if group == "shared_trunk" else group_vanilla)
        full_vanilla = np.concatenate(all_vanilla_parts)
        g1_final = np.concatenate(g1_parts)
        distortion_value = float(
            np.linalg.norm(g1_final - full_vanilla) / (np.linalg.norm(full_vanilla) + 1.0e-12)
        )
        distortion.append(distortion_value)
        retention.append(metrics["retention"])
        dot_before.append(metrics["dot_before"])
        dot_after.append(metrics["dot_after"])
        conflict_cosines.append(metrics["cosine_before"])

        max_head_abs = 0.0
        max_head_rel = 0.0
        for group in ("policy_head", "value_head"):
            vanilla_head = all_vanilla_parts[("policy_head", "value_head").index(group) + 1]
            g1_head = g1_parts[("policy_head", "value_head").index(group) + 1]
            difference = np.abs(g1_head - vanilla_head)
            max_head_abs = max(max_head_abs, float(difference.max(initial=0.0)))
            max_head_rel = max(
                max_head_rel,
                float(
                    np.linalg.norm(g1_head - vanilla_head)
                    / (np.linalg.norm(vanilla_head) + 1.0e-12)
                ),
            )
        head_max_abs.append(max_head_abs)
        head_max_relative.append(max_head_rel)

        for name in F13_SET_NAMES:
            proxy_dots[name].append(float(np.dot(g1_shared, shared[name])))
        batch_rows.append(
            {
                "batch_index": batch_index,
                "row_count": int(len(indices)),
                "n_c": counts[CONTROL_RETENTION_SET],
                "n_m": counts[MIXED_SET],
                "n_o": counts[OTHER_SET],
                "loss": full_loss,
                "dot_before": metrics["dot_before"],
                "dot_after": metrics["dot_after"],
                "cosine_before": metrics["cosine_before"],
                "cosine_after": metrics["cosine_after"],
                "control_norm": metrics["control_norm"],
                "mixed_norm": metrics["mixed_norm"],
                "projected_norm": metrics["projected_norm"],
                "projection_norm": metrics["projection_norm"],
                "retention": metrics["retention"],
                "distortion": distortion_value,
                "reconstruction_relative_error": max_relative_reconstruction,
                "fallback_status": fallback_status,
                "proxy_dot_control": proxy_dots[CONTROL_RETENTION_SET][-1],
                "proxy_dot_mixed": proxy_dots[MIXED_SET][-1],
                "proxy_dot_other": proxy_dots[OTHER_SET][-1],
            }
        )

    conflict_fraction = float(np.mean(np.asarray(dot_before) < 0.0))
    aligned_fraction = float(np.mean(np.asarray(dot_before) > 0.0))
    weak_fraction = float(np.mean(np.abs(np.asarray(conflict_cosines)) < 0.10))
    mixed_ascent_fraction = float(np.mean(np.asarray(proxy_dots[MIXED_SET]) < 0.0))
    signals: list[str] = []
    if sum(value > 0.25 for value in distortion) / len(distortion) > 0.25:
        signals.append("AGGRESSIVE_INTERVENTION_SIGNAL")
    if sum(value < 0.25 for value in retention) / len(retention) > 0.25:
        signals.append("MIXED_SIGNAL_COLLAPSE_RISK")
    if mixed_ascent_fraction > 0.50:
        signals.append("F13_FULL_DESIGN_BLOCKED: MIXED_OBJECTIVE_REVERSAL")
    return {
        "protocol": "stage_f13_gradient_probe_v1",
        "probe_row_count": len(records),
        "batch_count": len(batch_rows),
        "partition": {
            "groups": {key: list(value) for key, value in partition.groups.items()},
            "numel": dict(partition.numel),
        },
        "batches": batch_rows,
        "reconstruction_relative_error": finite_stats(reconstruction_errors),
        "dot_before": finite_stats(dot_before),
        "dot_after": finite_stats(dot_after),
        "retention": finite_stats(retention),
        "distortion": finite_stats(distortion),
        "head_preservation": {
            "max_abs": finite_stats(head_max_abs),
            "max_relative": finite_stats(head_max_relative),
        },
        "prevalence": {
            "conflict_fraction": conflict_fraction,
            "aligned_fraction": aligned_fraction,
            "weak_cosine_fraction": weak_fraction,
            "non_conflict_identity_count": int(sum(value >= 0.0 for value in dot_before)),
        },
        "first_order_proxy": {
            "dot": {name: finite_stats(values) for name, values in proxy_dots.items()},
            "mixed_objective_ascent_fraction": mixed_ascent_fraction,
            "causal_claim": False,
        },
        "signals": signals,
    }


def performance_benchmark(
    model: Any,
    config: PPOConfig,
    flat: Mapping[str, np.ndarray[Any, Any]],
    records: Sequence[Mapping[str, Any]],
    *,
    warmup: int = 20,
    repetitions: int = 20,
) -> dict[str, Any]:
    """Compare vanilla gradient preparation with the optimized G1 diagnostic path."""

    labels = np.asarray([str(item["source_set_id"]) for item in records], dtype=object)
    benchmark_batch_count = max(1, len(labels) // 512)
    batches = stratified_batches(labels, benchmark_batch_count)
    indices = batches[0]
    batch = make_batch(flat, indices)
    batch_labels = labels[indices]
    local_indices = {
        name: np.flatnonzero(batch_labels == name) for name in F13_SET_NAMES
    }

    def vanilla() -> None:
        ppo_gradient_vectors(model, batch)

    def split_and_project() -> None:
        advantages = np.asarray(batch["advantages"], dtype=np.float32)
        normalized = (advantages - advantages.mean()) / max(float(advantages.std()), 1.0e-8)
        # The operational F14 path needs full, control, and mixed gradients.
        # Other is reconstructed algebraically from the full gradient; the
        # diagnostic batch analysis above still computes all three groups.
        full, _ = ppo_gradient_vectors(model, batch)
        control_batch = {
            key: value[local_indices[CONTROL_RETENTION_SET]] for key, value in batch.items()
        }
        mixed_batch = {key: value[local_indices[MIXED_SET]] for key, value in batch.items()}
        control, _ = ppo_gradient_vectors(
            model,
            control_batch,
            normalized_advantages=normalized[local_indices[CONTROL_RETENTION_SET]],
        )
        mixed, _ = ppo_gradient_vectors(
            model,
            mixed_batch,
            normalized_advantages=normalized[local_indices[MIXED_SET]],
        )
        partition = partition_trainable_parameters(model)
        control_shared = concatenate_named_gradients(control, partition.groups["shared_trunk"])
        mixed_shared = concatenate_named_gradients(mixed, partition.groups["shared_trunk"])
        projected = project_mixed_gradient(control_shared, mixed_shared)
        del full, projected

    for _ in range(warmup):
        vanilla()
        split_and_project()
    vanilla_times: list[float] = []
    split_times: list[float] = []
    for _ in range(repetitions):
        started = time.perf_counter()
        vanilla()
        vanilla_times.append(time.perf_counter() - started)
        started = time.perf_counter()
        split_and_project()
        split_times.append(time.perf_counter() - started)
    vanilla_stats = finite_stats(vanilla_times)
    split_stats = finite_stats(split_times)
    ratios = np.asarray(split_times) / np.maximum(np.asarray(vanilla_times), 1.0e-12)
    ratio_stats = finite_stats(ratios.tolist())
    status = (
        "PASS"
        if ratio_stats["median"] <= 2.0 and ratio_stats["p90"] <= 2.5
        else "F13_FULL_DESIGN_BLOCKED: PERFORMANCE"
    )
    return {
        "warmup": warmup,
        "repetitions": repetitions,
        "vanilla_seconds": vanilla_stats,
        "provenance_split_projection_seconds": split_stats,
        "ratio": ratio_stats,
        "thresholds": {"median_max": 2.0, "p90_max": 2.5},
        "status": status,
    }


def checkpoint_manifest() -> dict[str, str]:
    paths = {
        "D0": ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_d_curriculum"
        / "phase3"
        / "resume_after_pause_1150000_to_1300000"
        / "checkpoints"
        / "step_001300000.pt"
    }
    for step in MILESTONES:
        paths[f"C11@{step}"] = F11_ROOT / "arm_b_c11" / "checkpoints" / f"B_C11_step_{step:09d}.pt"
    return {name: sha256_file(path) for name, path in paths.items()}


def run_milestone(
    step: int,
    *,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, FrozenModelPolicy],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    steps: int,
    seed_count: int,
    batch_count: int,
) -> dict[str, Any]:
    checkpoint = F11_ROOT / "arm_b_c11" / "checkpoints" / f"B_C11_step_{step:09d}.pt"
    model, config, payload = load_frozen_model(
        checkpoint, representation="compact-c11", requires_grad=False
    )
    configure_torch_threads(config.torch_num_threads)
    probe = determinism_probe(
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        seed=F13_PROVENANCE_SEED_START + 17 * COLLECTION_SEED_GAP,
        steps=min(DETERMINISM_STEPS, steps),
    )
    seeds = tuple(
        F13_PROVENANCE_SEED_START + index * COLLECTION_SEED_GAP
        for index in range(seed_count)
    )
    print(
        f"[F13] milestone={step} collecting {len(seeds)} seeds in isolated workers "
        f"({steps * config.num_envs} rows/seed)",
        flush=True,
    )
    with ProcessPoolExecutor(max_workers=len(seeds)) as executor:
        collections = list(
            executor.map(
                collect_seed_worker,
                [(step, seed, steps) for seed in seeds],
            )
        )
    dataset = combine_collections(collections)
    dataset_path = OUT / f"c11_{step:09d}_frozen_provenance.npz"
    save_dataset(dataset_path, dataset)
    probe_flat, probe_records = diagnostic_slice(dataset)
    # Reload the milestone after collection so the diagnostic model is
    # independent of every worker's inference-only model instance.
    model, config, payload = load_frozen_model(
        checkpoint, representation="compact-c11", requires_grad=True
    )
    before_parameters = parameter_digest(model)
    for parameter in model.parameters():
        parameter.requires_grad_(True)
    gradient_result = analyze_gradients(
        model,
        probe_flat,
        probe_records,
        batch_count=batch_count,
    )
    benchmark_result = performance_benchmark(
        model,
        config,
        probe_flat,
        probe_records,
    )
    after_parameters = parameter_digest(model)
    source_sets = {
        name: {
            "rows": int(dataset["set_counts"].get(name, 0)),
            "share": float(dataset["set_counts"].get(name, 0) / dataset["row_count"]),
        }
        for name in F13_SET_NAMES
    }
    seed_summaries = []
    for collection in collections:
        seed_summaries.append(
            {
                "seed": collection["seed"],
                "row_count": len(collection["records"]),
                "provenance_digest": collection["provenance_digest"],
                "public_observation_digest": collection["public_digest"],
                "bucket_counts": {
                    bucket: int(
                        sum(
                            str(item["source_bucket_id"]) == bucket
                            for item in collection["records"]
                        )
                    )
                    for bucket in (
                        "ANCHOR_HISTORICAL",
                        "STRATEGIC_DUAL",
                        "MIXED_STRATEGIC_EXPERT",
                        "EXPERT_CONTROL",
                        "CONVERSION_CHALLENGE",
                    )
                },
                "distribution": collection["distribution"],
            }
        )
    seed_share_stats: dict[str, dict[str, dict[str, float]]] = {
        "buckets": {},
        "sets": {},
    }
    for bucket in (
        "ANCHOR_HISTORICAL",
        "STRATEGIC_DUAL",
        "MIXED_STRATEGIC_EXPERT",
        "EXPERT_CONTROL",
        "CONVERSION_CHALLENGE",
    ):
        seed_share_stats["buckets"][bucket] = finite_stats(
            [item["bucket_counts"][bucket] / item["row_count"] for item in seed_summaries]
        )
    for source_set in F13_SET_NAMES:
        seed_share_stats["sets"][source_set] = finite_stats(
            [
                sum(str(record["source_set_id"]) == source_set for record in collection["records"])
                / len(collection["records"])
                for collection in collections
            ]
        )
    return {
        "step": step,
        "checkpoint": str(checkpoint.relative_to(ROOT)),
        "checkpoint_sha256": sha256_file(checkpoint),
        "checkpoint_global_env_steps": int(payload.get("global_env_steps", -1)),
        "config": config.to_dict(),
        "row_count": int(dataset["row_count"]),
        "bucket_counts": dict(dataset["bucket_counts"]),
        "source_sets": source_sets,
        "provenance_digest": dataset["provenance_digest"],
        "public_observation_digest": dataset["public_digest"],
        "seed_summaries": seed_summaries,
        "seed_share_stats": seed_share_stats,
        "determinism": probe,
        "gradient": gradient_result,
        "performance": benchmark_result,
        "no_update_proof": {
            "parameter_digest_before": before_parameters,
            "parameter_digest_after": after_parameters,
            "parameters_unchanged": before_parameters == after_parameters,
            "optimizer_constructed": False,
            "optimizer_step_called": False,
            "new_checkpoint_written": False,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    parser.add_argument("--seed-count", type=int, default=DEFAULT_SEED_COUNT)
    parser.add_argument("--batch-count", type=int, default=DEFAULT_BATCHES)
    parser.add_argument("--milestone", type=int, choices=MILESTONES, action="append")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.steps <= 0 or args.seed_count <= 0 or args.batch_count <= 0:
        raise SystemExit("steps, seed-count, and batch-count must be positive")
    milestones = tuple(args.milestone or MILESTONES)
    OUT.mkdir(parents=True, exist_ok=True)
    stage_config = make_stage_config()
    frozen_policies, registry, opponent_hashes = load_frozen_pool()
    before_checkpoints = checkpoint_manifest()
    results: list[dict[str, Any]] = []
    for step in milestones:
        result = run_milestone(
            step,
            stage_config=stage_config,
            frozen_policies=frozen_policies,
            registry=registry,
            opponent_hashes=opponent_hashes,
            steps=args.steps,
            seed_count=args.seed_count,
            batch_count=args.batch_count,
        )
        results.append(result)
        write_json(OUT / f"c11_{step:09d}_frozen_provenance.json", result)
    after_checkpoints = checkpoint_manifest()
    payload = {
        "protocol": "stage_f13_full_blocker_resolution_and_mitigation_design_v1",
        "status": "DIAGNOSTIC_COMPLETE",
        "collection": {
            "steps_per_seed": args.steps,
            "scheduler_seed_count": args.seed_count,
            "update_like_batch_count": args.batch_count,
            "native_scheduler_unchanged": True,
            "source_bucket_sampling_time_provenance": True,
        },
        "provenance_contract": {
            "sets": list(F13_SET_NAMES),
            "bucket_mapping": {
                "ANCHOR_HISTORICAL": CONTROL_RETENTION_SET,
                "STRATEGIC_DUAL": CONTROL_RETENTION_SET,
                "EXPERT_CONTROL": CONTROL_RETENTION_SET,
                "MIXED_STRATEGIC_EXPERT": MIXED_SET,
                "CONVERSION_CHALLENGE": OTHER_SET,
            },
            "no_reverse_inference": True,
            "no_multilabel_rows": True,
        },
        "weight_audit": audit_ppo_weighting(),
        "f14_design": f14_design_contract(v2_decision="RERUN_V2"),
        "protected_checkpoint_hashes_before": before_checkpoints,
        "protected_checkpoint_hashes_after": after_checkpoints,
        "protected_checkpoints_unchanged": before_checkpoints == after_checkpoints,
        "milestones": results,
        "overall_signals": sorted(
            {
                signal
                for item in results
                for signal in item["gradient"]["signals"]
            }
            | {
                item["performance"]["status"]
                for item in results
                if item["performance"]["status"] != "PASS"
            }
        ),
    }
    write_json(REPORT_DATA, payload)
    print(json.dumps({"output": str(REPORT_DATA), "signals": payload["overall_signals"]}, indent=2))


if __name__ == "__main__":
    main()
