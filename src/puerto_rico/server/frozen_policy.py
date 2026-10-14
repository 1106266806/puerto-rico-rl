"""Lazy read-only, identity-bound frozen opponents for local human play."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from threading import RLock
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


def _asset_root() -> Path:
    explicit = os.environ.get("PUERTO_RICO_ASSET_ROOT")
    if explicit:
        return Path(explicit).resolve(strict=True)
    gitfile = ROOT / ".git"
    if gitfile.is_file():
        directory = Path(gitfile.read_text(encoding="utf-8").strip().split(": ", 1)[1])
        return (
            (directory / (directory / "commondir").read_text(encoding="utf-8").strip())
            .resolve()
            .parent
        )
    return ROOT


ASSET_ROOT = _asset_root()
MODEL_ID = DEFAULT_MODEL_ID = "F21_r0A"
CHECKPOINT = (
    ASSET_ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt"
)
CHECKPOINT_SHA256 = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"
CONFIG = ASSET_ROOT / "configs/ppo_stage_c.json"
CONFIG_SHA256 = "A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437"
MODEL_SPECS = {
    "F21_r0A": (CHECKPOINT, CHECKPOINT_SHA256, CONFIG, CONFIG_SHA256, "F21 r0A"),
    "F32_s0U": (
        ASSET_ROOT
        / "runs/ppo_baseline/stage_f32_frozen_state_rehearsal/formal/s0U/milestone_000262144.pt",
        "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA",
        ASSET_ROOT / "configs/ppo_stage_f32.json",
        "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
        "F32 s0U（已独立确认）",
    ),
}


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest().upper()


class FrozenPolicyProvider:
    """Use only registered models; inference never mutates or trains weights."""

    def __init__(self, model_id: str = DEFAULT_MODEL_ID) -> None:
        if model_id not in MODEL_SPECS:
            raise ValueError("unknown frozen model")
        self.model_id = model_id
        self._policy: Any = None
        self._schema_checked = False
        self._lock = RLock()

    def identity(self) -> dict[str, Any]:
        checkpoint, digest, config, config_digest, _label = MODEL_SPECS[self.model_id]
        if self.model_id == DEFAULT_MODEL_ID:
            checkpoint, digest, config, config_digest = (
                CHECKPOINT,
                CHECKPOINT_SHA256,
                CONFIG,
                CONFIG_SHA256,
            )
        if file_hash(checkpoint) != digest or file_hash(config) != config_digest:
            raise ValueError("frozen model/config hash mismatch")
        with self._lock:
            if not self._schema_checked:
                import json

                from puerto_rico.rl.action_codec import ActionCodec
                from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
                from puerto_rico.rl.ppo import PPO_SCHEMA_VERSION, require_torch

                payload = require_torch().load(checkpoint, map_location="cpu", weights_only=False)
                expected = {
                    "ruleset_version": "basic-4p-v1",
                    "ppo_schema_version": PPO_SCHEMA_VERSION,
                    "action_schema_version": ActionCodec.schema_version,
                    "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
                }
                if any(payload.get(k) != v for k, v in expected.items()):
                    raise ValueError("frozen model schema mismatch")
                if payload.get("config") != json.loads(config.read_text(encoding="utf-8-sig")):
                    raise ValueError("checkpoint/config payload mismatch")
                self._schema_checked = True
        # Preserve the exact legacy F21 identity wire shape for saved sessions.
        return {
            "model_id": self.model_id,
            "checkpoint_sha256": digest,
            "config_sha256": config_digest,
            "inference_mode": "deterministic",
        }

    def get(self) -> Any:
        with self._lock:
            self.identity()
            if self._policy is None:
                from puerto_rico.rl.crossplay import load_model_policies

                checkpoint, _digest, config, _config_digest, _label = MODEL_SPECS[self.model_id]
                policy = load_model_policies(
                    [{"id": self.model_id, "checkpoint": str(checkpoint), "config": str(config)}]
                )[self.model_id]
                policy.model.eval()
                policy.model.requires_grad_(False)
                self._policy = policy
            return self._policy


def model_registry() -> dict[str, FrozenPolicyProvider]:
    return {key: FrozenPolicyProvider(key) for key in MODEL_SPECS}


def resolve_session_provider(manifest: dict[str, Any], registry: dict[str, Any]) -> Any:
    identity = manifest["model_identity"]
    model_id = identity["model_id"]
    if model_id not in registry:
        raise ValueError("unknown saved model")
    provider = registry[model_id]
    if provider.identity() != identity:
        raise ValueError("saved model identity mismatch")
    return provider
