"""Lazy, read-only loading of the verified F21 r0A human-play opponent."""

import hashlib
from pathlib import Path
from threading import RLock
from typing import Any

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


class FrozenPolicyProvider:
    """Share deterministic inference weights, with no training or silent fallback."""

    def __init__(self) -> None:
        self._policy: Any = None
        self._lock = RLock()

    def identity(self) -> dict[str, Any]:
        if file_hash(CHECKPOINT) != CHECKPOINT_SHA256:
            raise ValueError("frozen r0A checkpoint hash mismatch")
        if file_hash(CONFIG) != CONFIG_SHA256:
            raise ValueError("frozen r0A config hash mismatch")
        return {
            "model_id": MODEL_ID,
            "checkpoint_sha256": CHECKPOINT_SHA256,
            "config_sha256": file_hash(CONFIG),
            "inference_mode": "deterministic",
        }

    def get(self) -> Any:
        with self._lock:
            self.identity()
            if self._policy is None:
                from puerto_rico.rl.crossplay import load_model_policies

                policy = load_model_policies(
                    [{"id": MODEL_ID, "checkpoint": str(CHECKPOINT), "config": str(CONFIG)}]
                )[MODEL_ID]
                for parameter in policy.model.parameters():
                    parameter.requires_grad_(False)
                self._policy = policy
            return self._policy
