"""Lazy, read-only loading of a pinned human-play opponent."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[3]
MODEL_ID = "F21_r0A"
CHECKPOINT = (
    ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt"
)
CHECKPOINT_SHA256 = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"
CONFIG = ROOT / "configs/ppo_stage_c.json"
CONFIG_SHA256 = "A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437"


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest().upper()


@dataclass(frozen=True, slots=True)
class FrozenPolicySpec:
    """An explicit model identity bound to the input bytes."""

    model_id: str
    checkpoint: Path
    checkpoint_sha256: str
    config: Path
    config_sha256: str
    checkpoint_format: Literal["ppo_training_checkpoint", "expert_pool_model"] = (
        "ppo_training_checkpoint"
    )
    evaluation_scope: str | None = None

    def __post_init__(self) -> None:
        if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.model_id) is None:
            raise ValueError("invalid frozen model ID")
        for fingerprint in (self.checkpoint_sha256, self.config_sha256):
            if re.fullmatch(r"[A-Fa-f0-9]{64}", fingerprint) is None:
                raise ValueError("frozen model fingerprints must be SHA-256")
        if self.checkpoint_format not in {"ppo_training_checkpoint", "expert_pool_model"}:
            raise ValueError("unsupported frozen model format")


class FrozenPolicyProvider:
    """Share deterministic inference weights, with no training or silent fallback."""

    def __init__(self, spec: FrozenPolicySpec | None = None) -> None:
        if spec is not None and spec.model_id == MODEL_ID:
            if (spec.checkpoint_sha256.upper(), spec.config_sha256.upper()) != (
                CHECKPOINT_SHA256,
                CONFIG_SHA256,
            ) or spec.checkpoint_format != "ppo_training_checkpoint":
                raise ValueError("the default model ID is reserved for the frozen r0A source")
        self._spec = spec
        self._policy: Any = None
        self._lock = RLock()

    @property
    def requires_separate_save_path(self) -> bool:
        return self._spec is not None and self._spec.model_id != MODEL_ID

    def _source(self) -> FrozenPolicySpec:
        return self._spec or FrozenPolicySpec(
            MODEL_ID, CHECKPOINT, CHECKPOINT_SHA256, CONFIG, CONFIG_SHA256
        )

    @staticmethod
    def _verify(spec: FrozenPolicySpec) -> dict[str, str]:
        checkpoint_hash = file_hash(spec.checkpoint)
        config_hash = file_hash(spec.config)
        if checkpoint_hash != spec.checkpoint_sha256.upper():
            raise ValueError(f"frozen {spec.model_id} checkpoint hash mismatch")
        if config_hash != spec.config_sha256.upper():
            raise ValueError(f"frozen {spec.model_id} config hash mismatch")
        identity = {
            "model_id": spec.model_id,
            "checkpoint_sha256": checkpoint_hash,
            "config_sha256": config_hash,
            "inference_mode": "deterministic",
        }
        if spec.model_id != MODEL_ID:
            identity.update(
                {
                    "checkpoint_format": spec.checkpoint_format,
                    "device": "cpu",
                    "action_selection": "masked_argmax",
                }
            )
            if spec.evaluation_scope is not None:
                identity["evaluation_scope"] = spec.evaluation_scope
        return identity

    def identity(self) -> dict[str, str]:
        return self._verify(self._source())

    def get(self) -> Any:
        with self._lock:
            spec = self._source()
            self._verify(spec)
            if self._policy is None:
                self._policy = self._load_policy(spec)
            return self._policy

    @staticmethod
    def _load_policy(spec: FrozenPolicySpec) -> Any:
        from puerto_rico.rl.crossplay import PPOModelPolicy, load_model_policies, load_ppo_config

        config = load_ppo_config(spec.config)
        if config.device != "cpu":
            raise ValueError("frozen human play requires a CPU configuration")
        if spec.checkpoint_format == "expert_pool_model":
            from puerto_rico.rl.ppo import build_policy, configure_torch_threads, require_torch

            # Use the expert-pool screen's strict model-only format and CPU forward policy.
            torch = require_torch()
            configure_torch_threads(1)
            model = build_policy(config).to("cpu")
            payload = torch.load(spec.checkpoint, map_location="cpu", weights_only=False)
            if not isinstance(payload, dict) or "model" not in payload:
                raise ValueError("expert-pool checkpoint lacks model weights")
            model.load_state_dict(payload["model"], strict=True)
            if not all(torch.isfinite(parameter).all() for parameter in model.parameters()):
                raise ValueError("nonfinite frozen weights")
            model.requires_grad_(False)
            return PPOModelPolicy(model, "cpu")

        policy = load_model_policies(
            [
                {
                    "id": spec.model_id,
                    "checkpoint": str(spec.checkpoint),
                    "config": str(spec.config),
                }
            ]
        )[spec.model_id]
        if policy.device != "cpu":
            raise ValueError("frozen human play requires CPU inference")
        for parameter in policy.model.parameters():
            parameter.requires_grad_(False)
        return policy
