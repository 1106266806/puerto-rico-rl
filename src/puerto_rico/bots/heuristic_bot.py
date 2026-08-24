"""Small, explicit deterministic baseline policy."""

from typing import Any

from puerto_rico.core.decisions import ActionMask, DecisionRequest


class HeuristicBot:
    """Choose the first legal action in a deterministic stable domain.

    The strategy is intentionally modest and lives in ``bots`` so no heuristic
    leaks into core rules.
    """

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        del observation, decision
        for index, is_legal in enumerate(legal_action_mask):
            if is_legal:
                return index
        raise ValueError("HeuristicBot received an empty legal action mask")
