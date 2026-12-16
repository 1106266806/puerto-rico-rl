"""Verified CPU inference for the three-member N policy. No simulator installation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

from full_evolver_policy import legal_ids
from sprint_inference import SprintPolicy

HASHES = (
    "a43297b3903e3c78bbaab08153090f8d10e9d5604b6dffeb2152d32d7dc6ea4b",
    "6fe29d45149435b68e5bb9f3e7d33af517ae15f220921f24f8f228732611528f",
    "b41f637616119b0960749f088bc036077cbe0906f21db89ab247dc9399f8339d",
)


class NightEnsemble:
    """Frozen N. All members use the same visible features and legal action IDs."""

    def __init__(self, folder: Path) -> None:
        self.members = [
            SprintPolicy(Path(folder) / f"L{i}.pt", digest) for i, digest in enumerate(HASHES, 1)
        ]
        if not all(m.enhanced for m in self.members):
            raise ValueError("unexpected features")

    def eval(self) -> NightEnsemble:
        return self

    @torch.inference_mode()
    def __call__(self, *args: Any) -> tuple:
        outputs = [member.net(*args) for member in self.members]
        probs = torch.stack([s.double().softmax(1) for s, _ in outputs]).mean(0)
        values = torch.stack([v for _, v in outputs]).mean(0)
        if not torch.isfinite(probs).all() or not torch.isfinite(values).all():
            raise ValueError("nonfinite inference")
        return probs, values

    @torch.inference_mode()
    def act_env(self, env: Any) -> int:
        if env.done or (
            env.ruleset_version,
            env.action_schema_version,
            env.observation_schema_version,
        ) != ("basic-4p-v2", 3, 2):
            raise ValueError("expected live v2 game with action 3 and observation 2")
        mask = env.action_mask(env.agent_selection)
        ids = legal_ids(mask)
        if len(ids) == 1:
            return ids[0]
        data = self.members[0].inputs(env.state, env._micro, mask)
        probs, _ = self(*[torch.from_numpy(t[None]) for t in data])
        return ids[int(probs[0, : len(ids)].argmax().item())]
