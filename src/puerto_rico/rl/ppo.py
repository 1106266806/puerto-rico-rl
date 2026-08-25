"""Small, explicit Shared PPO implementation for the headless RL contract.

The module deliberately owns only policy learning concerns.  Puerto RicoEnv
and ActionCodec remain the authorities for rules, legal actions, and bounded
Mayor/Storage micro actions.  PyTorch is an optional ``.[rl]`` dependency;
importing this module without it is supported, while attempting to construct
or train a model raises an actionable error.
"""

from __future__ import annotations

import json
import math
import random
import subprocess
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import (
    OBSERVATION_SCHEMA_VERSION,
    POLICY_OBSERVATION_SPEC,
    validate_policy_observation,
)

try:  # Keep core/headless tests importable when the optional extra is absent.
    import torch
    from torch import nn
except ImportError:  # pragma: no cover - exercised by dependency checks
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]


PPO_SCHEMA_VERSION: Final[int] = 1
ENCODER_FIELDS: Final[tuple[str, ...]] = (
    "global_features",
    "players",
    "player_goods",
    "island",
    "buildings",
    "roles",
    "ships",
    "visible_plantations",
    "trading_house",
    "final_scores",
    "rank_by_player",
)
_FIELD_SCALE: Final[dict[str, float]] = {
    "global_features": 100.0,
    "players": 100.0,
    "player_goods": 12.0,
    "island": 12.0,
    "buildings": 12.0,
    "roles": 12.0,
    "ships": 12.0,
    "visible_plantations": 6.0,
    "trading_house": 6.0,
    "final_scores": 100.0,
    "rank_by_player": 4.0,
}


def require_torch() -> Any:
    """Return PyTorch or fail loudly with the install command."""

    if torch is None:
        raise RuntimeError(
            "Shared PPO requires PyTorch; install it with python -m pip install -e '.[rl]'"
        )
    return torch


def encode_policy_observation(
    observation: dict[str, np.ndarray[Any, Any]],
) -> np.ndarray[Any, Any]:
    """Flatten the fixed observation schema in an explicit, stable order.

    ``action_mask`` is validated and returned separately to the policy head;
    including it in the learned feature vector would duplicate the legality
    channel and make the encoder unnecessarily large.  Schema and field
    shapes/dtypes are checked before flattening, so a contract change cannot
    silently enter a checkpoint.
    """

    validate_policy_observation(observation)
    chunks = [
        np.asarray(observation[field], dtype=np.float32).reshape(-1) / _FIELD_SCALE[field]
        for field in ENCODER_FIELDS
    ]
    encoded = np.concatenate(chunks, dtype=np.float32)
    if not np.isfinite(encoded).all():
        raise ValueError("encoded policy observation contains NaN or Inf")
    return encoded


def policy_input_size() -> int:
    """Return the fixed MLP input width implied by schema v2."""

    return sum(math.prod(POLICY_OBSERVATION_SPEC.shapes[field]) for field in ENCODER_FIELDS)


def masked_logits(logits: Any, action_mask: Any) -> Any:
    """Apply a hard categorical mask and reject an all-false mask."""

    t = require_torch()
    values = logits if isinstance(logits, t.Tensor) else t.as_tensor(logits, dtype=t.float32)
    mask = action_mask if isinstance(action_mask, t.Tensor) else t.as_tensor(action_mask)
    mask = mask.to(device=values.device, dtype=t.bool)
    if values.ndim == 1:
        values = values.unsqueeze(0)
        mask = mask.unsqueeze(0)
        squeeze = True
    else:
        squeeze = False
    if values.shape != mask.shape:
        raise ValueError(
            f"logits/mask shape mismatch: {tuple(values.shape)} != {tuple(mask.shape)}"
        )
    if not t.isfinite(values).all():
        raise ValueError("policy logits contain NaN or Inf")
    if not t.all(mask.any(dim=-1)):
        raise ValueError("all-false action mask: refusing automatic pass or resampling")
    floor = t.full_like(values, -1.0e9)
    result = t.where(mask, values, floor)
    return result.squeeze(0) if squeeze else result


def masked_categorical(logits: Any, action_mask: Any) -> Any:
    """Build the one distribution used for sampling, log-prob, and entropy."""

    t = require_torch()
    return t.distributions.Categorical(logits=masked_logits(logits, action_mask))


def select_masked_action(
    logits: Any, action_mask: Any, deterministic: bool = False
) -> tuple[Any, Any, Any]:
    """Select an action and return ``(action, log_prob, entropy)``."""

    distribution = masked_categorical(logits, action_mask)
    action = distribution.probs.argmax(dim=-1) if deterministic else distribution.sample()
    return action, distribution.log_prob(action), distribution.entropy()


def compute_gae(
    rewards: np.ndarray[Any, Any],
    values: np.ndarray[Any, Any],
    dones: np.ndarray[Any, Any],
    last_value: np.ndarray[Any, Any] | float,
    gamma: float = 0.99,
    gae_lambda: float = 0.95,
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Compute terminal-aware GAE and returns for [time, environment] data."""

    reward_array = np.asarray(rewards, dtype=np.float32)
    value_array = np.asarray(values, dtype=np.float32)
    done_array = np.asarray(dones, dtype=np.bool_)
    if reward_array.shape != value_array.shape or reward_array.shape != done_array.shape:
        raise ValueError("rewards, values, and dones must have identical shapes")
    if reward_array.ndim not in (1, 2):
        raise ValueError("GAE expects one or two dimensions [time, env]")
    last = np.asarray(last_value, dtype=np.float32)
    if reward_array.ndim == 1:
        last = last.reshape(())
    else:
        last = np.broadcast_to(last, (reward_array.shape[1],))
    advantages = np.zeros_like(reward_array, dtype=np.float32)
    running = np.zeros_like(last, dtype=np.float32)
    for index in range(reward_array.shape[0] - 1, -1, -1):
        next_value = last if index == reward_array.shape[0] - 1 else value_array[index + 1]
        nonterminal = 1.0 - done_array[index].astype(np.float32)
        delta = reward_array[index] + gamma * next_value * nonterminal - value_array[index]
        running = delta + gamma * gae_lambda * nonterminal * running
        advantages[index] = running
    return advantages, advantages + value_array


@dataclass(frozen=True, slots=True)
class PPOConfig:
    """All baseline hyperparameters and reproducibility settings."""

    learning_rate: float = 3.0e-4
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_coef: float = 0.2
    value_coef: float = 0.5
    entropy_coef: float = 0.01
    max_grad_norm: float = 0.5
    rollout_steps: int = 128
    num_envs: int = 4
    minibatch_size: int = 256
    update_epochs: int = 4
    total_env_steps: int = 10_240
    seed: int = 0
    device: str = "cpu"
    torch_num_threads: int = 1
    reward_type: str = "terminal_rank"
    hidden_dims: tuple[int, ...] = (256, 256)
    evaluation_interval: int = 5_120
    checkpoint_interval: int = 5_120
    eval_seeds: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9)
    deterministic_evaluation: bool = True

    def validate(self) -> None:
        if self.learning_rate <= 0 or not 0 < self.gamma <= 1 or not 0 <= self.gae_lambda <= 1:
            raise ValueError("invalid PPO learning-rate/discount configuration")
        if not 0 < self.clip_coef < 1 or self.value_coef < 0 or self.entropy_coef < 0:
            raise ValueError("invalid PPO loss coefficients")
        if self.rollout_steps <= 0 or self.num_envs <= 0 or self.minibatch_size <= 0:
            raise ValueError("rollout_steps, num_envs, and minibatch_size must be positive")
        if self.update_epochs <= 0 or self.total_env_steps <= 0:
            raise ValueError("update_epochs and total_env_steps must be positive")
        if self.torch_num_threads <= 0:
            raise ValueError("torch_num_threads must be positive")
        if self.evaluation_interval <= 0 or self.checkpoint_interval <= 0:
            raise ValueError("evaluation_interval and checkpoint_interval must be positive")
        if not self.hidden_dims or any(width <= 0 for width in self.hidden_dims):
            raise ValueError("hidden_dims must contain positive widths")
        if self.reward_type not in {"winner_only", "terminal_rank", "terminal_score_margin"}:
            raise ValueError(f"unknown reward_type {self.reward_type!r}")

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["hidden_dims"] = list(self.hidden_dims)
        result["eval_seeds"] = list(self.eval_seeds)
        return result


class RolloutBuffer:
    """Fixed-size PPO storage retaining the exact masks used at sampling."""

    def __init__(self, steps: int, num_envs: int, input_size: int, action_size: int) -> None:
        if min(steps, num_envs, input_size, action_size) <= 0:
            raise ValueError("rollout dimensions must be positive")
        self.steps = steps
        self.num_envs = num_envs
        self.observations = np.zeros((steps, num_envs, input_size), dtype=np.float32)
        self.action_masks = np.zeros((steps, num_envs, action_size), dtype=np.bool_)
        self.actions = np.zeros((steps, num_envs), dtype=np.int64)
        self.log_probs = np.zeros((steps, num_envs), dtype=np.float32)
        self.values = np.zeros((steps, num_envs), dtype=np.float32)
        self.rewards = np.zeros((steps, num_envs), dtype=np.float32)
        self.dones = np.zeros((steps, num_envs), dtype=np.bool_)
        self.episode_ids = np.zeros((steps, num_envs), dtype=np.int64)
        self.ppo_seats = np.zeros((steps, num_envs), dtype=np.int64)
        self.advantages = np.zeros_like(self.rewards)
        self.returns = np.zeros_like(self.rewards)
        self.index = 0

    def add(
        self,
        env_index: int,
        observation: np.ndarray[Any, Any],
        action_mask: Sequence[bool],
        action: int,
        log_prob: float,
        value: float,
        reward: float,
        done: bool,
        episode_id: int,
        ppo_seat: int,
    ) -> tuple[int, int]:
        if self.index >= self.steps or not 0 <= env_index < self.num_envs:
            raise IndexError("rollout buffer is full")
        if observation.shape != (self.observations.shape[-1],):
            raise ValueError("observation has the wrong encoded shape")
        if len(action_mask) != self.action_masks.shape[-1] or not any(action_mask):
            raise ValueError("rollout action mask must be non-empty and fixed width")
        step = self.index
        self.observations[step, env_index, :] = observation
        self.action_masks[step, env_index, :] = np.asarray(action_mask, dtype=np.bool_)
        self.actions[step, env_index] = action
        self.log_probs[step, env_index] = log_prob
        self.values[step, env_index] = value
        self.rewards[step, env_index] = reward
        self.dones[step, env_index] = done
        self.episode_ids[step, env_index] = episode_id
        self.ppo_seats[step, env_index] = ppo_seat
        if env_index == self.num_envs - 1:
            self.index += 1
        return step, env_index

    def next_step(self) -> None:
        """Advance the time cursor after all lanes populated one row."""

        if self.index >= self.steps:
            raise IndexError("rollout buffer is full")
        self.index += 1

    def set_reward(self, step: int, env_index: int, reward: float) -> None:
        if not 0 <= step < self.index or not 0 <= env_index < self.num_envs:
            raise IndexError("reward update is outside the populated rollout")
        self.rewards[step, env_index] = reward

    def finish(
        self,
        last_values: np.ndarray[Any, Any],
        gamma: float = 0.99,
        gae_lambda: float = 0.95,
    ) -> None:
        if self.index != self.steps:
            raise ValueError("cannot finish a partially populated rollout")
        self.advantages, self.returns = compute_gae(
            self.rewards,
            self.values,
            self.dones,
            last_values,
            gamma=gamma,
            gae_lambda=gae_lambda,
        )

    def flattened(self) -> dict[str, np.ndarray[Any, Any]]:
        if self.index != self.steps:
            raise ValueError("rollout buffer is not full")
        return {
            "observations": self.observations.reshape(-1, self.observations.shape[-1]),
            "action_masks": self.action_masks.reshape(-1, self.action_masks.shape[-1]),
            "actions": self.actions.reshape(-1),
            "log_probs": self.log_probs.reshape(-1),
            "values": self.values.reshape(-1),
            "rewards": self.rewards.reshape(-1),
            "dones": self.dones.reshape(-1),
            "advantages": self.advantages.reshape(-1),
            "returns": self.returns.reshape(-1),
            "episode_ids": self.episode_ids.reshape(-1),
            "ppo_seats": self.ppo_seats.reshape(-1),
        }


if nn is not None:

    class SharedActorCritic(nn.Module):
        """Shared MLP trunk with masked categorical policy and scalar value heads."""

        def __init__(self, input_size: int, action_size: int, hidden_dims: Sequence[int]) -> None:
            super().__init__()
            layers: list[nn.Module] = []
            previous = input_size
            for width in hidden_dims:
                layers.extend((nn.Linear(previous, width), nn.ReLU()))
                previous = width
            self.trunk = nn.Sequential(*layers)
            self.policy_head = nn.Linear(previous, action_size)
            self.value_head = nn.Linear(previous, 1)

        def forward(self, observations: Any) -> tuple[Any, Any]:
            hidden = self.trunk(observations)
            return self.policy_head(hidden), self.value_head(hidden).squeeze(-1)

else:

    class SharedActorCritic:  # type: ignore[no-redef]  # pragma: no cover
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            require_torch()


def build_policy(config: PPOConfig) -> Any:
    """Construct a shared policy after validating the fixed contracts."""

    require_torch()
    config.validate()
    return SharedActorCritic(policy_input_size(), ActionCodec.action_space_size, config.hidden_dims)


def _config_from_payload(payload: dict[str, Any]) -> PPOConfig:
    values = dict(payload)
    values["hidden_dims"] = tuple(values.get("hidden_dims", (256, 256)))
    values["eval_seeds"] = tuple(values.get("eval_seeds", ()))
    return PPOConfig(**values)


def current_git_commit() -> str | None:
    """Return the current commit for checkpoint provenance, if available."""

    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def git_worktree_dirty() -> bool | None:
    """Return whether the repository had uncommitted changes, if detectable."""

    try:
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], text=True, stderr=subprocess.DEVNULL
        )
        return bool(status.strip())
    except (OSError, subprocess.CalledProcessError):
        return None


def save_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int = 0,
    ruleset_version: str = "basic-4p-v1",
    git_commit: str | None = None,
) -> Path:
    """Save model, optimizer, counters, config, and schema binding metadata."""

    t = require_torch()
    config.validate()
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ppo_schema_version": PPO_SCHEMA_VERSION,
        "model_state": model.state_dict(),
        "optimizer_state": optimizer.state_dict(),
        "global_env_steps": int(global_env_steps),
        "update_count": int(update_count),
        "episode_cursor": int(episode_cursor),
        "config": config.to_dict(),
        "seed": int(seed),
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "ruleset_version": ruleset_version,
        "git_commit": git_commit if git_commit is not None else current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    t.save(payload, output)
    return output


def load_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    ruleset_version: str = "basic-4p-v1",
) -> dict[str, Any]:
    """Load a checkpoint, rejecting schema/rules/config mismatches."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    expected = {
        "ppo_schema_version": PPO_SCHEMA_VERSION,
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "ruleset_version": ruleset_version,
    }
    for field, value in expected.items():
        if payload.get(field) != value:
            raise ValueError(f"checkpoint {field} mismatch: {payload.get(field)!r} != {value!r}")
    checkpoint_config = _config_from_payload(payload["config"])
    if checkpoint_config.to_dict() != config.to_dict():
        raise ValueError("checkpoint PPO config mismatch; resume requires an identical config")
    model.load_state_dict(payload["model_state"])
    optimizer.load_state_dict(payload["optimizer_state"])
    return dict(payload)


def seed_everything(seed: int) -> None:
    """Seed Python, NumPy, and PyTorch when available."""

    random.seed(seed)
    np.random.seed(seed)
    if torch is not None:
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)


def configure_torch_threads(num_threads: int) -> None:
    """Configure CPU inference for small masked-action batches."""

    t = require_torch()
    if num_threads <= 0:
        raise ValueError("num_threads must be positive")
    t.set_num_threads(num_threads)
    try:
        t.set_num_interop_threads(1)
    except RuntimeError:
        # PyTorch only permits changing inter-op threads before parallel work;
        # an already-running notebook/test process can safely retain its value.
        pass


class PPOUpdater:
    """Minibatch clipped PPO update over one completed rollout."""

    def __init__(self, model: Any, config: PPOConfig) -> None:
        t = require_torch()
        self.model = model
        self.config = config
        self.optimizer = t.optim.Adam(model.parameters(), lr=config.learning_rate)

    def update(self, buffer: RolloutBuffer) -> dict[str, float]:
        t = require_torch()
        self.model.train()
        batch = buffer.flattened()
        device = t.device(self.config.device)
        observations = t.as_tensor(batch["observations"], dtype=t.float32, device=device)
        masks = t.as_tensor(batch["action_masks"], dtype=t.bool, device=device)
        actions = t.as_tensor(batch["actions"], dtype=t.int64, device=device)
        old_log_probs = t.as_tensor(batch["log_probs"], dtype=t.float32, device=device)
        advantages = t.as_tensor(batch["advantages"], dtype=t.float32, device=device)
        returns = t.as_tensor(batch["returns"], dtype=t.float32, device=device)
        if not t.isfinite(advantages).all() or not t.isfinite(returns).all():
            raise FloatingPointError("rollout contains NaN or Inf advantages/returns")
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        minibatch = min(self.config.minibatch_size, sample_count)
        metrics: list[dict[str, float]] = []
        for _ in range(self.config.update_epochs):
            permutation = t.randperm(sample_count, device=device)
            for start in range(0, sample_count, minibatch):
                indices = permutation[start : start + minibatch]
                logits, values = self.model(observations[indices])
                distribution = masked_categorical(logits, masks[indices])
                new_log_probs = distribution.log_prob(actions[indices])
                entropy = distribution.entropy().mean()
                ratio = (new_log_probs - old_log_probs[indices]).exp()
                unclipped = ratio * advantages[indices]
                clipped = ratio.clamp(1.0 - self.config.clip_coef, 1.0 + self.config.clip_coef)
                policy_loss = -t.minimum(unclipped, clipped * advantages[indices]).mean()
                value_loss = 0.5 * (returns[indices] - values).pow(2).mean()
                loss = (
                    policy_loss
                    + self.config.value_coef * value_loss
                    - self.config.entropy_coef * entropy
                )
                if not t.isfinite(loss):
                    raise FloatingPointError("PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = t.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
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
                            (t.abs(ratio - 1.0) > self.config.clip_coef)
                            .float()
                            .mean()
                            .detach()
                            .cpu()
                        ),
                        "grad_norm": float(grad_norm.detach().cpu()),
                    }
                )
        if not metrics:
            raise RuntimeError("PPO produced no minibatch updates")
        return {key: float(np.mean([metric[key] for metric in metrics])) for key in metrics[0]}


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    """Write a reproducible JSON artifact with stable formatting."""

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
