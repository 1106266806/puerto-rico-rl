"""F55 preserves C arithmetic and adds independent role-state KL in the same step."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, require_torch
from scripts.stage_f20 import F20PPOUpdater
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f30 import legal_log_probs, parent_kl_rows, parent_policy_kl

SAMPLES_PER_UPDATE = 2048


def validate_update_metrics(metrics: Mapping[str, Any]) -> None:
    """Only absent decision-class means may be null; all other metrics are finite."""
    optional = {
        f"parent_kl_{phase}_{group}" for phase in ("before", "after") for group in ("role", "other")
    }
    required = {
        "role_samples",
        "other_samples",
        "role_coefficient",
        "other_coefficient",
        "coefficient_sum",
        "coefficient_parent_kl_before",
        "coefficient_parent_kl_after",
        "parent_kl_before",
        "parent_kl_after",
        "anchor_kl_minibatch",
        "anchor_loss",
        "total_loss",
        "policy_loss",
        "value_loss",
        "entropy",
        "approx_kl",
        "clip_fraction",
        "grad_norm",
    } | optional
    if set(metrics) != required:
        raise ProtocolViolation("update telemetry schema differs")
    for key, value in metrics.items():
        if value is None and key in optional:
            group = "role" if key.endswith("_role") else "other"
            if metrics[f"{group}_samples"] != 0:
                raise ProtocolViolation("present decision-class telemetry is null")
        elif (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ProtocolViolation("update telemetry nonfinite or missing")
    for group in ("role", "other"):
        count = metrics[f"{group}_samples"]
        if type(count) is not int or not 0 <= count <= SAMPLES_PER_UPDATE:
            raise ProtocolViolation("invalid telemetry sample count")
        for phase in ("before", "after"):
            if (metrics[f"parent_kl_{phase}_{group}"] is None) != (count == 0):
                raise ProtocolViolation("empty decision class must be null")
    if metrics["role_samples"] + metrics["other_samples"] != SAMPLES_PER_UPDATE:
        raise ProtocolViolation("telemetry sample sum differs")
    if (
        metrics["role_coefficient"] not in (0.10, 0.20)
        or metrics["other_coefficient"] != metrics["role_coefficient"]
    ):
        raise ProtocolViolation("telemetry coefficients differ")
    expected_sum = (
        metrics["role_samples"] * metrics["role_coefficient"]
        + metrics["other_samples"] * metrics["other_coefficient"]
    )
    if abs(metrics["coefficient_sum"] - expected_sum) > 0.01:
        raise ProtocolViolation("telemetry coefficient sum differs")
    if not 0 <= metrics["clip_fraction"] <= 1 or metrics["grad_norm"] < 0:
        raise ProtocolViolation("invalid update gradient/clip telemetry")
    if any(
        value is not None and value < -1e-5
        for key, value in metrics.items()
        if key.startswith(("parent_kl_", "coefficient_parent_kl_"))
    ):
        raise ProtocolViolation("invalid negative parent KL telemetry")


class F55PPOUpdater(F20PPOUpdater):
    """Keep F20's operation order; add a frozen-reference loss before clipping."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        optimizer: Any,
        reference: Any,
        role_coefficient: float,
        other_coefficient: float = 0.10,
    ) -> None:
        super().__init__(model, config, optimizer)
        if type(role_coefficient) is not float or role_coefficient not in (0.10, 0.20):
            raise ValueError("unexpected F31 role coefficient")
        if type(other_coefficient) is not float or other_coefficient != role_coefficient:
            raise ValueError("unexpected F31 other coefficient")
        if reference.training or any(p.requires_grad for p in reference.parameters()):
            raise ValueError("reference must be frozen in evaluation mode")
        if set(map(id, reference.parameters())) & {
            id(p) for g in optimizer.param_groups for p in g["params"]
        }:
            raise ValueError("reference belongs to learner optimizer")
        self.reference = reference
        self.role_coefficient = role_coefficient
        self.other_coefficient = other_coefficient
        self.arm = "C" if role_coefficient == 0.10 else "K"

    def configure_replay(self, arm: str, replay: Any = None) -> None:
        if arm not in {"U", "R"} or (replay is None) != (arm == "U"):
            raise ValueError("invalid replay configuration")
        self.replay_arm = arm
        self.replay = replay

    def reference_log_probs(self, observations: Any, masks: Any, deadline_at: float | None) -> Any:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import check_deadline

        torch = require_torch()
        rows = []
        with torch.no_grad():
            for start in range(0, len(observations), 512):
                check_deadline(deadline_at)
                logits, _ = self.reference(observations[start : start + 512])
                rows.append(legal_log_probs(logits, masks[start : start + 512]))
        return torch.cat(rows, dim=0)

    def update(
        self,
        buffer: RolloutBuffer,
        is_role: np.ndarray[Any, Any],
        extra: float,
        deadline_at: float | None = None,
    ) -> dict[str, Any]:
        torch = require_torch()
        import time

        from puerto_rico.rl.ppo import masked_categorical
        from scripts.stage_f20 import check_deadline
        from scripts.train_stage_f20 import _digest

        if extra != 0.0:
            raise ValueError("F31 additional role entropy must be zero")
        if not hasattr(self, "replay_arm"):
            raise ValueError("replay configuration required")
        exposures_before = self.replay.exposures if self.replay is not None else 0
        reference_before = _digest(self.reference.state_dict())
        reference_seconds = 0.0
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
            raise FloatingPointError("F31 rollout contains nonfinite advantages/returns")
        if not np.isfinite(extra) or not 0 <= extra <= 0.04:
            raise ValueError("invalid F31 extra entropy coefficient")
        if is_role.shape != (observations.shape[0],) or is_role.dtype != np.bool_:
            raise ValueError("F31 role sidecar shape/dtype mismatch")
        flags = torch.as_tensor(is_role, dtype=torch.bool, device=device)
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        if sample_count != SAMPLES_PER_UPDATE:
            raise ProtocolViolation("F31 requires complete 2048-sample updates")
        coefficients = torch.full(
            flags.shape, self.other_coefficient, dtype=torch.float32, device=flags.device
        ).detach()
        minibatch = min(self.config.minibatch_size, sample_count)
        reference_logp = None
        if True:
            began = time.perf_counter()
            reference_logp = self.reference_log_probs(observations, masks, deadline_at)
            reference_seconds += time.perf_counter() - began
        assert reference_logp is not None
        cached_reference: Any = reference_logp

        def diagnose() -> Any:
            rows = []
            with torch.no_grad():
                for start in range(0, sample_count, 512):
                    check_deadline(deadline_at)
                    current, _ = self.model(observations[start : start + 512])
                    rows.append(
                        parent_kl_rows(
                            current,
                            cached_reference[start : start + 512],
                            masks[start : start + 512],
                        )
                    )
            return torch.cat(rows)

        before_rows = diagnose()
        metrics: list[dict[str, float]] = []
        replay_losses: list[float] = []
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
                anchor_kl = parent_policy_kl(logits, cached_reference[indices], masks[indices])
                anchor_loss = scale_uniform_anchor(anchor_kl, self.other_coefficient)
                loss = loss + anchor_loss
                if extra != 0.0:
                    role_entropy = (
                        distribution.entropy() * flags[indices].to(torch.float32)
                    ).mean()
                    loss = loss - extra * role_entropy
                from scripts.f55_replay import replay_loss

                replay_batch = self.replay.sample(device) if self.replay is not None else None
                base_loss = loss
                loss = replay_loss(loss, self.model, replay_batch, self.replay_arm)
                replay_losses.append(float((loss - base_loss).detach().cpu()))
                if not torch.isfinite(loss):
                    raise FloatingPointError("F31 PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F31 PPO gradient became NaN or Inf")
                self.optimizer.step()
                metrics.append(
                    {
                        "anchor_kl_minibatch": float(anchor_kl.detach().cpu()),
                        "anchor_loss": float(anchor_loss.detach().cpu()),
                        "total_loss": float(loss.detach().cpu()),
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
            raise RuntimeError("F31 PPO produced no minibatch updates")
        result: dict[str, Any] = {
            key: float(np.mean([metric[key] for metric in metrics])) for key in metrics[0]
        }
        # The C branch performs reference diagnostics only after the standard update.
        if reference_logp is None:
            began = time.perf_counter()
            reference_logp = self.reference_log_probs(observations, masks, deadline_at)
            reference_seconds += time.perf_counter() - began
        post = []
        with torch.no_grad():
            for start in range(0, sample_count, 512):
                check_deadline(deadline_at)
                logits, _ = self.model(observations[start : start + 512])
                post.append(
                    float(
                        parent_policy_kl(
                            logits, reference_logp[start : start + 512], masks[start : start + 512]
                        ).cpu()
                    )
                )
        result["parent_kl_after"] = float(np.mean(post))
        after_rows = diagnose()
        result.update(
            role_samples=int(flags.sum()),
            other_samples=int((~flags).sum()),
            role_coefficient=self.role_coefficient,
            other_coefficient=self.other_coefficient,
            coefficient_sum=float(coefficients.sum()),
            parent_kl_before=float(before_rows.mean()),
            coefficient_parent_kl_before=float((coefficients * before_rows).mean()),
            coefficient_parent_kl_after=float((coefficients * after_rows).mean()),
        )
        for phase, values in (("before", before_rows), ("after", after_rows)):
            for group, selected in (("role", flags), ("other", ~flags)):
                result[f"parent_kl_{phase}_{group}"] = (
                    float(values[selected].mean()) if selected.any() else None
                )
        validate_update_metrics(result)
        if _digest(self.reference.state_dict()) != reference_before or any(
            p.grad is not None for p in self.reference.parameters()
        ):
            raise ProtocolViolation("F31 reference policy was changed")
        result["replay_exposures"] = (
            (self.replay.exposures - exposures_before) if self.replay is not None else 0
        )
        result["replay_loss"] = float(np.mean(replay_losses))
        result["replay_coefficient"] = 0.10 if self.replay_arm == "R" else 0.0
        self.last_reference_seconds = reference_seconds
        return result


def scale_uniform_anchor(kl: Any, beta: float) -> Any:
    """Scale the full minibatch KL without decision-kind normalization."""
    if type(beta) is not float or beta not in (0.10, 0.20):
        raise ValueError("unexpected uniform H beta")
    return beta * kl
