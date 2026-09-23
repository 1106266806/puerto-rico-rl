"""F20 role-neutral PPO instrumentation and exact recovery, separate from F4."""

from __future__ import annotations

import hashlib
import json
import math
import os
import pickle
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.ppo import (
    PPOConfig,
    RolloutBuffer,
    load_checkpoint,
    require_torch,
    save_checkpoint,
)
from puerto_rico.rl.stage_f4 import F4PPORollout, restore_f4_rng_state

PROTOCOL = "stage_f20_role_exploration_v1"
PARENT_STEP = 1_300_000
SAMPLES_PER_ROLLOUT = 2_048
TRAINING_TARGETS = (524_288, 1_048_576, 2_097_152)
FORMAL_ROLLOUT_STEPS = 512
FORMAL_NUM_ENVS = 4
SEED_STRIDE = 1_000_003
PILOT_SAMPLES = 16_384
ROOT_NAME = "stage_f20_role_exploration"
ROLE_ACTION_IDS = frozenset(ActionCodec.encode(ChooseRole(role)) for role in Role)


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def atomic_json(path: str | Path, payload: Mapping[str, Any]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, output)


def read_json(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"F20 expected a JSON object: {path}")
    return value


def clock_seconds(manifest: Mapping[str, Any]) -> tuple[float, float]:
    start = datetime.fromisoformat(str(manifest["started_at_utc"])).timestamp()
    end = datetime.fromisoformat(str(manifest["deadline_at_utc"])).timestamp()
    if abs(end - start - 43_200) > 0.01:
        raise ValueError("F20 budget clock differs from twelve hours")
    return start, end


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def progression_intersects(
    start_a: int,
    stride_a: int,
    count_a: int,
    start_b: int,
    stride_b: int,
    count_b: int,
) -> bool:
    """Exact intersection of two bounded positive integer progressions."""
    if min(stride_a, stride_b, count_a, count_b) <= 0:
        raise ValueError("F20 progression requires positive stride/count")
    low = max(start_a, start_b)
    high = min(start_a + stride_a * (count_a - 1), start_b + stride_b * (count_b - 1))
    if low > high:
        return False
    divisor = math.gcd(stride_a, stride_b)
    delta = start_b - start_a
    if delta % divisor:
        return False
    reduced_b = stride_b // divisor
    index = (
        (delta // divisor * pow(stride_a // divisor, -1, reduced_b)) % reduced_b
        if reduced_b > 1
        else 0
    )
    first = start_a + stride_a * index
    period = stride_a * reduced_b
    first += -((first - low) // period) * period
    return first <= high


def choose_target(
    now: float,
    started_at: float,
    cycle_seconds: float,
    dev_seconds: float,
    holdout_seconds: float,
) -> int | None:
    if min(cycle_seconds, dev_seconds, holdout_seconds) <= 0 or now < started_at:
        raise ValueError("F20 pilot timing is invalid")
    if 1.25 * holdout_seconds > 2.5 * 3600:
        return None
    available = started_at + 8 * 3600 - now
    feasible = [
        target
        for target in TRAINING_TARGETS
        if 1.25 * (cycle_seconds * target / PILOT_SAMPLES + dev_seconds) <= available
    ]
    return max(feasible, default=None)


def make_seed_plan(
    historical_values: set[int],
    historical_intervals: Sequence[tuple[int, int]],
    historical_progressions: Sequence[tuple[int, int, int]],
    *,
    start: int = 210_000_000,
    candidate_limit: int = 10_000,
) -> dict[str, Any]:
    """Allocate disjoint future game seeds using exact integer intersections."""
    specifications = (
        [(f"TRAIN_r{replicate}", 2_097_152 + 4, SEED_STRIDE) for replicate in range(3)]
        + [(f"PILOT_TRAIN_r{replicate}", PILOT_SAMPLES + 4, SEED_STRIDE) for replicate in range(3)]
        + [
            ("PILOT_EVAL", 6, 1),
            ("DEV", 12, 1),
            ("HOLDOUT", 96, 1),
            ("REPLAY", 16, 1),
        ]
    )
    occupied = list(historical_progressions)
    occupied.extend((first, 1, count) for first, count in historical_intervals)
    occupied.extend((value, 1, 1) for value in historical_values)
    plan: dict[str, Any] = {}
    for name, count, stride in specifications:
        for candidate in range(start, start + candidate_limit):
            if candidate >= 2**32:
                raise ValueError("F20 global RNG seed exceeds uint32")
            proposed = (candidate, stride, count)
            if all(not progression_intersects(*proposed, *prior) for prior in occupied):
                occupied.append(proposed)
                plan[name] = {"base": candidate, "count": count, "stride": stride}
                break
        else:
            raise ValueError(f"F20 cannot allocate seed namespace {name} in 10000 candidates")
    return plan


def eval_key(
    split: str,
    candidate_id: str,
    checkpoint_samples: int,
    protocol: str,
    seed_index: int,
    seed: int,
    focal: int,
) -> tuple[str, str, int, str, int, int, int]:
    if split not in {"PILOT_EVAL", "DEV", "HOLDOUT"}:
        raise ValueError("invalid F20 evaluation split")
    if focal not in range(4) or seed_index < 0 or checkpoint_samples < 0:
        raise ValueError("invalid F20 evaluation key")
    return split, candidate_id, checkpoint_samples, protocol, seed_index, seed, focal


def expected_game_counts() -> dict[str, int]:
    pilot = 6 * 13 * 4 * 2
    dev = 12 * 13 * 4 * (6 * 3 + 1)
    holdout = 96 * 13 * 4 * (6 + 1)
    if (pilot, dev, holdout) != (624, 11_856, 34_944):
        raise AssertionError("F20 evaluation count changed")
    return {"pilot": pilot, "dev": dev, "holdout": holdout, "formal": dev + holdout}


def balanced_assignments(template: Sequence[str], seed_index: int) -> tuple[tuple[str, ...], ...]:
    """Four paired focal seats with opponent order rotated across seed indices."""

    if len(template) != 4 or template.count("E") != 1 or seed_index < 0:
        raise ValueError("invalid F20 opponent template or seed index")
    opponents = tuple(item for item in template if item != "E")
    orders = tuple(sorted(set(permutations(opponents))))
    order = orders[seed_index % len(orders)]
    result: list[tuple[str, ...]] = []
    for focal in range(4):
        labels = [""] * 4
        labels[focal] = "E"
        for offset, token in enumerate(order, start=1):
            labels[(focal + offset) % 4] = token
        result.append(tuple(labels))
    return tuple(result)


def focal_policy_map(frozen: Mapping[str, Any], candidate: Any) -> dict[str, Any]:
    """Never overwrite historical A/B/C when evaluating the F20 focal policy."""

    if "E" in frozen:
        raise ValueError("F20 focal key already belongs to frozen pool")
    result = dict(frozen)
    result["E"] = candidate
    return result


def crossed_paired_ci(
    gain: np.ndarray[Any, Any], bootstrap_seed: int = 20020
) -> tuple[float, tuple[float, float]]:
    """Resample training replicates and original game seeds jointly."""

    if gain.ndim != 3 or gain.shape[0] != 3 or gain.shape[2] != 96:
        raise ValueError("F20 gain must have 3 replicates and 96 original seeds")
    if not np.isfinite(gain).all():
        raise ValueError("F20 gain contains NaN or Inf")
    rng = np.random.default_rng(bootstrap_seed)
    boot = np.empty(10_000, dtype=np.float64)
    for index in range(len(boot)):
        reps = rng.integers(0, 3, 3)
        seeds = rng.integers(0, 96, 96)
        boot[index] = gain[reps][:, :, seeds].mean()
    low, high = np.quantile(boot, [0.025, 0.975])
    return float(gain.mean()), (float(low), float(high))


def evidence_label(
    execution_status: str,
    *,
    ba_primary: bool,
    bd_primary: bool,
    b_consistency: bool,
    b_retention: bool,
    ad_primary: bool,
    a_retention: bool,
) -> str:
    """Apply the preregistered F20 decision order without model judgment."""

    if execution_status != "COMPLETE":
        return "NOT_ASSESSED"
    if ba_primary:
        if bd_primary and b_consistency and b_retention:
            return "ROLE_EXPLORATION_REPLICATION_CANDIDATE"
        return "TRADEOFF_OR_INSUFFICIENT"
    if ad_primary and a_retention:
        return "LONG_TRAINING_SIGNAL_ONLY"
    return "NO_SUPPORTED_IMPROVEMENT"


def can_dispatch(kind: str, started_at: float, now: float) -> bool:
    """Keep restart-safe training and holdout dispatch deadlines."""

    limits = {"train": 8 * 3600, "holdout": 10.75 * 3600}
    if kind not in limits or now < started_at:
        raise ValueError("invalid F20 dispatch clock or unit kind")
    return now - started_at < limits[kind]


def active_unit_deadline(kind: str, started_at: float, dispatched_at: float) -> float:
    """Bound an already-started unit by 15 minutes and its phase cutoff."""

    limits = {"train": 8.25 * 3600, "holdout": 11 * 3600}
    if kind not in limits or not can_dispatch(kind, started_at, dispatched_at):
        raise ValueError("F20 unit was dispatched outside its allowed window")
    return min(dispatched_at + 900, started_at + limits[kind], started_at + 12 * 3600)


def check_deadline(deadline_at: float | None) -> None:
    if deadline_at is not None and time.time() >= deadline_at:
        raise TimeoutError("F20 active unit deadline reached")


@contextmanager
def collector_decision_deadline(
    collector: F4PPORollout, deadline_at: float | None
) -> Iterator[None]:
    """Check before every player observation without persisting wrappers."""
    if deadline_at is None:
        yield
        return
    originals = [
        (lane.env, lane.env.__dict__.get("observe"), lane.env.observe) for lane in collector.lanes
    ]
    try:
        for env, _saved, original in originals:

            def guarded(actor: int, *, _original: Any = original) -> Any:
                check_deadline(deadline_at)
                return _original(actor)

            env.observe = guarded
        yield
    finally:
        for env, saved, _original in originals:
            if saved is None:
                del env.__dict__["observe"]
            else:
                env.observe = saved


def validate_eval_shard(
    rows: Sequence[Mapping[str, Any]],
    *,
    split: str,
    candidate_id: str,
    protocol: str,
    seed_index: int,
    seed: int,
    model_sha256: str,
    source_hashes: Mapping[str, str],
    checkpoint_samples: int | None = None,
) -> None:
    """Reject incomplete or stale four-seat evaluation shards before reuse."""

    from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES

    if split not in {"PILOT_EVAL", "DEV", "HOLDOUT"} or protocol not in F4_PROTOCOL_TEMPLATES:
        raise ValueError("F20 evaluation shard has unknown split or protocol")
    expected_assignments = balanced_assignments(F4_PROTOCOL_TEMPLATES[protocol], seed_index)
    if len(rows) != 4 or {int(row.get("focal", -1)) for row in rows} != set(range(4)):
        raise ValueError("F20 evaluation shard is incomplete or duplicated")
    for row in rows:
        focal = int(row["focal"])
        expected = {
            "split": split,
            "candidate_id": candidate_id,
            "protocol": protocol,
            "seed_index": seed_index,
            "seed": seed,
            "focal": focal,
            "labels": list(expected_assignments[focal]),
            "permutation_index": focal,
            "model_sha256": model_sha256,
            "source_hashes": dict(source_hashes),
        }
        if checkpoint_samples is not None:
            expected["checkpoint_samples"] = checkpoint_samples
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError("F20 evaluation shard identity differs")
        if row.get("terminal_rank") not in (1, 2, 3, 4):
            raise ValueError("F20 evaluation shard has no terminal rank")


def sampled_role_flag(mask: Sequence[bool] | np.ndarray[Any, Any]) -> bool:
    """Classify the decision using the actual pre-step sampling mask."""

    legal = {index for index, allowed in enumerate(mask) if allowed}
    if not legal:
        raise ValueError("F20 sampling mask is empty")
    is_role = bool(legal & ROLE_ACTION_IDS)
    if is_role and not legal <= ROLE_ACTION_IDS:
        raise ValueError("F20 sampling mask mixes role and other action domains")
    return is_role


def extra_role_coef(arm: str, trained_samples: int, target: int) -> float:
    """Use only F20-added samples for the fixed role-entropy schedule."""

    if arm == "A":
        return 0.0
    if arm != "B" or target <= 0 or not 0 <= trained_samples <= target:
        raise ValueError("invalid F20 arm or schedule counter")
    progress = trained_samples / target
    if progress <= 0.20:
        return 0.04
    if progress >= 0.80:
        return 0.0
    return 0.04 * (0.80 - progress) / 0.60


def update_extra(arm: str, trained_samples: int, target: int) -> float:
    """Close a complete rollout before it crosses the 80 percent boundary."""

    if (
        target not in TRAINING_TARGETS
        or trained_samples < 0
        or trained_samples % SAMPLES_PER_ROLLOUT
        or trained_samples + SAMPLES_PER_ROLLOUT > target
    ):
        raise ValueError("invalid F20 rollout boundary")
    if 5 * (trained_samples + SAMPLES_PER_ROLLOUT) > 4 * target:
        return 0.0
    return extra_role_coef(arm, trained_samples, target)


class RoleSidecar:
    """Keep the role flag alongside, never inside, the rollout observation."""

    def __init__(self, steps: int, num_envs: int) -> None:
        if steps <= 0 or num_envs <= 0:
            raise ValueError("invalid F20 sidecar shape")
        self.steps = steps
        self.num_envs = num_envs
        self.flags = np.zeros(steps * num_envs, dtype=np.bool_)
        self.seen = np.zeros(steps * num_envs, dtype=np.bool_)
        self.actions = np.full(steps * num_envs, -1, dtype=np.int64)
        self.masks: list[np.ndarray[Any, Any] | None] = [None] * (steps * num_envs)

    def hook(
        self,
        step_index: int,
        env_index: int,
        _lane: Any,
        _observation: Mapping[str, Any],
        row: Any,
        _reward: float,
        _done: bool,
    ) -> None:
        if not 0 <= step_index < self.steps or not 0 <= env_index < self.num_envs:
            raise IndexError("F20 sidecar hook index is outside rollout")
        index = step_index * self.num_envs + env_index
        if self.seen[index]:
            raise ValueError("F20 sidecar received a duplicate learner decision")
        mask = np.asarray(row[4], dtype=np.bool_)
        self.flags[index] = sampled_role_flag(mask)
        self.actions[index] = int(row[0])
        self.masks[index] = mask.copy()
        self.seen[index] = True

    def verify(self, buffer: RolloutBuffer) -> np.ndarray[Any, Any]:
        flat = buffer.flattened()
        expected = self.steps * self.num_envs
        if len(flat["actions"]) != expected or not self.seen.all():
            raise ValueError("F20 sidecar misses rollout decisions")
        for index, mask in enumerate(self.masks):
            if mask is None or not np.array_equal(mask, flat["action_masks"][index]):
                raise ValueError(f"F20 sidecar mask mismatch at {index}")
        if not np.array_equal(self.actions, flat["actions"]):
            raise ValueError("F20 sidecar actions are misaligned")
        return self.flags.copy()


class F20PPOUpdater:
    """Mirror PPOUpdater's operation order, adding only neutral role entropy."""

    def __init__(self, model: Any, config: PPOConfig, optimizer: Any | None = None) -> None:
        torch = require_torch()
        self.model = model
        self.config = config
        self.optimizer = optimizer or torch.optim.Adam(model.parameters(), lr=config.learning_rate)

    def update(
        self,
        buffer: RolloutBuffer,
        is_role: np.ndarray[Any, Any],
        extra: float,
        deadline_at: float | None = None,
    ) -> dict[str, float]:
        torch = require_torch()
        from puerto_rico.rl.ppo import masked_categorical

        self.model.train()
        batch = buffer.flattened()
        device = torch.device(self.config.device)
        observations = torch.as_tensor(batch["observations"], dtype=torch.float32, device=device)
        masks = torch.as_tensor(batch["action_masks"], dtype=torch.bool, device=device)
        actions = torch.as_tensor(batch["actions"], dtype=torch.int64, device=device)
        old_log_probs = torch.as_tensor(batch["log_probs"], dtype=torch.float32, device=device)
        advantages = torch.as_tensor(batch["advantages"], dtype=torch.float32, device=device)
        returns = torch.as_tensor(batch["returns"], dtype=torch.float32, device=device)
        if not torch.isfinite(advantages).all() or not torch.isfinite(returns).all():
            raise FloatingPointError("F20 rollout contains nonfinite advantages/returns")
        if not np.isfinite(extra) or not 0 <= extra <= 0.04:
            raise ValueError("invalid F20 extra entropy coefficient")
        if is_role.shape != (observations.shape[0],) or is_role.dtype != np.bool_:
            raise ValueError("F20 role sidecar shape/dtype mismatch")
        flags = torch.as_tensor(is_role, dtype=torch.bool, device=device)
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        minibatch = min(self.config.minibatch_size, sample_count)
        metrics: list[dict[str, float]] = []
        for _ in range(self.config.update_epochs):
            permutation = torch.randperm(sample_count, device=device)
            for start in range(0, sample_count, minibatch):
                check_deadline(deadline_at)
                indices = permutation[start : start + minibatch]
                logits, values = self.model(observations[indices])
                distribution = masked_categorical(logits, masks[indices])
                new_log_probs = distribution.log_prob(actions[indices])
                entropy = distribution.entropy().mean()
                ratio = (new_log_probs - old_log_probs[indices]).exp()
                unclipped = ratio * advantages[indices]
                clipped = ratio.clamp(1.0 - self.config.clip_coef, 1.0 + self.config.clip_coef)
                policy_loss = -torch.minimum(unclipped, clipped * advantages[indices]).mean()
                value_loss = 0.5 * (returns[indices] - values).pow(2).mean()
                loss = (
                    policy_loss
                    + self.config.value_coef * value_loss
                    - self.config.entropy_coef * entropy
                )
                if extra != 0.0:
                    role_entropy = (
                        distribution.entropy() * flags[indices].to(torch.float32)
                    ).mean()
                    loss = loss - extra * role_entropy
                if not torch.isfinite(loss):
                    raise FloatingPointError("F20 PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F20 PPO gradient became NaN or Inf")
                self.optimizer.step()
                metrics.append(
                    {
                        "policy_loss": float(policy_loss.detach().cpu()),
                        "value_loss": float(value_loss.detach().cpu()),
                        "entropy": float(entropy.detach().cpu()),
                        "approx_kl": float(
                            (old_log_probs[indices] - new_log_probs).mean().detach().cpu()
                        ),
                        "clip_fraction": float(
                            (torch.abs(ratio - 1.0) > self.config.clip_coef)
                            .float()
                            .mean()
                            .detach()
                            .cpu()
                        ),
                        "grad_norm": float(grad_norm.detach().cpu()),
                    }
                )
        if not metrics:
            raise RuntimeError("F20 PPO produced no minibatch updates")
        return {key: float(np.mean([metric[key] for metric in metrics])) for key in metrics[0]}


def snapshot_opponents(collector: F4PPORollout) -> list[dict[int, dict[str, Any]]]:
    """Preserve local bot state omitted by F4's lane reconstruction."""

    from puerto_rico.rl.crossplay import PPOModelPolicy

    snapshots: list[dict[int, dict[str, Any]]] = []
    for lane in collector.lanes:
        assignment = collector._episode_assignments[lane.episode_id]
        opponents: dict[int, dict[str, Any]] = {}
        for seat, policy in lane.opponents.items():
            token = assignment.opponents_by_seat[seat]
            identity = f"{type(policy).__module__}.{type(policy).__qualname__}"
            raw = (
                None
                if isinstance(policy, PPOModelPolicy)
                else pickle.dumps(policy, protocol=pickle.HIGHEST_PROTOCOL)
            )
            opponents[seat] = {"token": token, "class": identity, "state": raw}
        snapshots.append(opponents)
    return snapshots


def restore_opponents(
    collector: F4PPORollout, snapshots: Sequence[Mapping[int, Mapping[str, Any]]]
) -> None:
    """Reattach exact active non-neural policies after F4 restores environments."""

    if len(snapshots) != len(collector.lanes):
        raise ValueError("F20 opponent lane count differs")
    for lane, opponents in zip(collector.lanes, snapshots, strict=True):
        assignment = collector._episode_assignments[lane.episode_id]
        if set(opponents) != set(lane.opponents):
            raise ValueError("F20 opponent seat set differs")
        for seat, record in opponents.items():
            live = lane.opponents[seat]
            identity = f"{type(live).__module__}.{type(live).__qualname__}"
            if record["token"] != assignment.opponents_by_seat[seat] or record["class"] != identity:
                raise ValueError("F20 opponent identity differs")
            raw = record["state"]
            if raw is not None:
                decoded = pickle.loads(raw)
                if type(decoded) is not type(live):
                    raise ValueError("F20 restored opponent type differs")
                lane.opponents[seat] = decoded


def save_f20_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    collector: F4PPORollout,
    *,
    run_id: str,
    target: int,
    global_steps: int,
    update_count: int,
    seed: int,
    source_hashes: Mapping[str, str],
    recovery_identity: Mapping[str, Any] | None = None,
    telemetry_state: Mapping[str, Any] | None = None,
) -> Path:
    """Atomically store the complete state after one PPO update."""

    if target not in TRAINING_TARGETS or global_steps < PARENT_STEP:
        raise ValueError("invalid F20 checkpoint counters")
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    try:
        save_checkpoint(
            temporary,
            model,
            optimizer,
            config,
            global_steps,
            update_count,
            seed,
            collector.next_episode_id,
        )
        torch = require_torch()
        payload = torch.load(temporary, map_location=config.device, weights_only=False)
        payload["stage_f20_state"] = {
            "protocol": PROTOCOL,
            "run_id": run_id,
            "target": target,
            "source_hashes": dict(source_hashes),
            "collector_state": collector.state_snapshot(),
            "opponents": snapshot_opponents(collector),
            "recovery_identity": dict(recovery_identity) if recovery_identity is not None else None,
            "telemetry_state": dict(telemetry_state) if telemetry_state is not None else None,
        }
        torch.save(payload, temporary)
        check = torch.load(temporary, map_location=config.device, weights_only=False)
        if check["stage_f20_state"]["run_id"] != run_id:
            raise ValueError("F20 checkpoint readback differs")
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
    return output


def load_f20_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    run_id: str,
    target: int,
    source_hashes: Mapping[str, str],
    recovery_identity: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate F20 identity before a caller reconstructs the collector."""

    torch = require_torch()
    preview = torch.load(Path(path), map_location=config.device, weights_only=False)
    if not isinstance(preview, Mapping):
        raise ValueError("F20 recovery payload is malformed")
    state = preview.get("stage_f20_state")
    if not isinstance(state, dict) or state.get("protocol") != PROTOCOL:
        raise ValueError("missing or incompatible F20 recovery state")
    if (
        state.get("run_id") != run_id
        or state.get("target") != target
        or state.get("source_hashes") != dict(source_hashes)
        or state.get("recovery_identity")
        != (dict(recovery_identity) if recovery_identity is not None else None)
    ):
        raise ValueError("F20 recovery identity differs")
    payload = load_checkpoint(path, model, optimizer, config)
    state = payload.get("stage_f20_state")
    if not isinstance(state, dict):
        raise ValueError("F20 recovery state changed between validation and load")
    if int(payload["global_env_steps"]) < PARENT_STEP:
        raise ValueError("F20 checkpoint precedes D0")
    return payload, state


def restore_f20_collector(collector: F4PPORollout, state: Mapping[str, Any]) -> None:
    """Finish F4 environment restoration, then policies, then RNG."""

    raw_collector = state["collector_state"]
    restore_opponents(collector, state["opponents"])
    restore_f4_rng_state(raw_collector["rng_state"], collector.lanes)
