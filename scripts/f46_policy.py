"""Strict frozen H/C routing with per-condition invocation provenance."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.crossplay import PPOModelPolicy


@dataclass(frozen=True)
class FrozenSource:
    model_id: str
    checkpoint_sha256: str
    policy: PPOModelPolicy


class RoleSplitPolicy:
    def __init__(self, role_source: FrozenSource, other_source: FrozenSource) -> None:
        self.role_source = role_source
        self.other_source = other_source
        self.calls = 0
        self.source_calls: Counter[str] = Counter()
        self.route_calls: Counter[str] = Counter()
        for s in (role_source, other_source):
            if len(s.checkpoint_sha256) != 64 or any(
                c not in "0123456789abcdefABCDEF" for c in s.checkpoint_sha256
            ):
                raise ValueError("invalid source SHA")
            if (
                s.policy.device != "cpu"
                or s.policy.model.training
                or any(p.requires_grad for p in s.policy.model.parameters())
            ):
                raise ValueError("source is not frozen CPU evaluation")

    def act(
        self, observation: dict[str, Any], decision: DecisionRequest, legal_action_mask: ActionMask
    ) -> int:
        if not isinstance(decision.kind, DecisionKind) or not any(legal_action_mask):
            raise ValueError("unknown decision or empty mask")
        is_role = decision.kind is DecisionKind.CHOOSE_ROLE
        s = self.role_source if is_role else self.other_source
        action = s.policy.act(observation, decision, legal_action_mask)
        self.calls += 1
        self.source_calls[s.model_id] += 1
        self.route_calls["role" if is_role else "other"] += 1
        if (
            type(action) is not int
            or not 0 <= action < len(legal_action_mask)
            or not legal_action_mask[action]
        ):
            raise ValueError("illegal routed action")
        return action

    def counters(self) -> dict[str, Any]:
        return dict(
            calls=self.calls, sources=dict(self.source_calls), routes=dict(self.route_calls)
        )


def source_pair(condition: str) -> tuple[str, str]:
    if condition == "H":
        return "H", "H"
    for s in range(3):
        c = f"s{s}C"
        if condition == f"C{s}":
            return c, c
        if condition == f"HC{s}":
            return "H", c
        if condition == f"CH{s}":
            return c, "H"
    raise ValueError("unknown condition; no fallback")


def make_conditions(sources: dict[str, FrozenSource]) -> dict[str, RoleSplitPolicy]:
    from scripts.f46_context import CONDITIONS

    if set(sources) != {"H", "s0C", "s1C", "s2C"}:
        raise ValueError("source set differs")
    return {
        c: RoleSplitPolicy(sources[source_pair(c)[0]], sources[source_pair(c)[1]])
        for c in CONDITIONS
    }
