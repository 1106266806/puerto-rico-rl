"""Bot policy contracts, kept outside the core engine."""

from collections.abc import Sequence
from typing import Any, Protocol

from puerto_rico.core.actions import Action
from puerto_rico.core.decisions import ActionMask, DecisionRequest


class Policy(Protocol):
    """A policy chooses from a stable adapter action domain."""

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        """Return a fixed action id selected from the legal mask."""


class SemanticPolicy(Protocol):
    """Optional pre-RL policy contract for direct semantic actions."""

    def choose(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_actions: Sequence[Action],
    ) -> Action:
        """Return one of the supplied legal semantic actions."""
