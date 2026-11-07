"""Same policy capacity, with an explicitly versioned optional critic encoder."""

import copy
from typing import Any

import torch

from puerto_rico.rl.expert_pool_p2 import ActorCritic


class CriticModel(ActorCritic):
    def __init__(self, layout: str):
        if layout not in ("shared", "independent"):
            raise ValueError("unknown critic layout")
        super().__init__("A")
        self.critic_layout = layout
        if layout == "independent":
            self.critic_encoder = copy.deepcopy(self.encoder)

    def forward(
        self, entities: torch.Tensor, padding: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        masked = entities.masked_fill(padding.unsqueeze(-1), 0)
        hidden = self.encoder(masked)
        critic = self.critic_encoder(masked) if self.critic_layout == "independent" else hidden
        return self.policy(hidden), self.value(critic).squeeze(-1)

    def actor_parameters(self) -> tuple[torch.nn.Parameter, ...]:
        return tuple(self.encoder.parameters()) + tuple(self.policy.parameters())

    def load_parent(self, weights: dict[str, torch.Tensor]) -> None:
        weights = copy.deepcopy(weights)
        if self.critic_layout == "independent":
            weights.update(
                {
                    "critic_encoder." + k[len("encoder.") :]: v.clone()
                    for k, v in weights.copy().items()
                    if k.startswith("encoder.")
                }
            )
        self.load_state_dict(weights, strict=True)


def checked_model(reference: dict[str, Any], payload: dict[str, Any]) -> CriticModel:
    layout = reference.get("critic_layout")
    if layout not in ("shared", "independent") or payload.get("critic_layout") != layout:
        raise ValueError("critic inference layout identity mismatch")
    with torch.random.fork_rng(devices=[]):
        model = CriticModel(layout).cpu()
    model.load_state_dict(payload["model"], strict=True)
    return model.eval().requires_grad_(False)
