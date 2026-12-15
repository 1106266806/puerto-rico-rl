"""Read-only inference for the selected four-layer candidate. No trainer or UI required."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import torch

import full_evolver_policy as features
import sprint_features

FORMAT = "pr-four-layer-visible-v1"
SCHEMA = ("basic-4p-v2", 3, 2)


class SprintPolicy:
    """Load only an explicitly identified artifact and act for the current actor."""

    def __init__(self, path: Path, sha256: str) -> None:
        raw = Path(path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha256:
            raise ValueError("candidate checksum mismatch")
        obj = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
        if obj["format"] != FORMAT or tuple(obj["schema"]) != SCHEMA:
            raise ValueError("unsupported policy format")
        if obj["features"] not in ("original", sprint_features.VERSION):
            raise ValueError("unsupported features")
        self.enhanced = obj["features"] == sprint_features.VERSION
        self.source = obj["source"]
        self.net = features.Policy().eval().requires_grad_(False)
        self.net.load_state_dict(obj["model"], strict=True)
        if not all(torch.isfinite(p).all() for p in self.net.parameters()):
            raise ValueError("invalid weights")

    def inputs(self, state: Any, micro: Any, mask: tuple) -> tuple:
        ids = features.legal_ids(mask)
        data = features.encode(state, micro, mask, ids)
        return sprint_features.augment(state, micro, mask, ids, data) if self.enhanced else data

    @torch.inference_mode()
    def probabilities(self, state: Any, micro: Any, mask: tuple) -> dict[int, float]:
        """Softmax for legal actions. These scores do not estimate game outcomes."""
        ids = features.legal_ids(mask)
        if len(ids) == 1:
            return {ids[0]: 1.0}
        arrays = self.inputs(state, micro, mask)
        scores, _ = self.net(*[torch.from_numpy(x[None]) for x in arrays])
        if not torch.isfinite(scores).all():
            raise ValueError("nonfinite prediction")
        weights = scores[0, : len(ids)].double().softmax(0).tolist()
        return dict(zip(ids, weights, strict=True))

    def act_env(self, env: Any) -> int:
        """Return a stable codec ID without taking a step or modifying game state."""
        if env.done or env.state is None:
            raise ValueError("no live actor")
        if (
            env.ruleset_version,
            env.action_schema_version,
            env.observation_schema_version,
        ) != SCHEMA:
            raise ValueError("environment schema mismatch")
        mask = env.action_mask(env.agent_selection)
        probabilities = self.probabilities(env.state, env._micro, mask)
        return max(probabilities, key=probabilities.__getitem__)
