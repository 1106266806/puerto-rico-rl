"""Deterministic random baseline for the future RL action adapter."""

import random
from typing import Any

from puerto_rico.core.decisions import ActionMask, DecisionRequest


class RandomBot:
    """Choose uniformly among true entries in a legal action mask."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        del observation, decision
        legal_ids = [index for index, is_legal in enumerate(legal_action_mask) if is_legal]
        if not legal_ids:
            raise ValueError("RandomBot received an empty legal action mask")
        return self._rng.choice(legal_ids)
