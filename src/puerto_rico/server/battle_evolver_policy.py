"""Project battle decisions onto the original Evolver's public input contract."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypedDict

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import DecisionKind, Role
from puerto_rico.core.events import VictoryPointsEarned
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.server.battle_evolver_assets import load_evolver_policy

if TYPE_CHECKING:
    from puerto_rico.core.model import GameState
    from puerto_rico.rl.env import PuertoRicoEnv


class EvolverDecisionFrame(TypedDict):
    actor: int
    kind: str
    round_index: int
    role: str | None
    context: dict[str, Any]
    observation: dict[str, Any]
    legal_action_ids: list[int]


class EvolverFrame(TypedDict):
    actor: int
    event_count: int
    boundaries: list[list[Any]]
    decision: EvolverDecisionFrame | None


def _observation(state: GameState, viewer: int) -> dict[str, Any]:
    visible = serialize_view(state, viewer)
    # The original adapter reconstructs points from public scoring events.
    # Pass only the board fields it uses, and omit even the viewer's VP total.
    observation = {
        key: visible[key]
        for key in (
            "round",
            "governor",
            "role_availability",
            "role_doubloon_bonuses",
            "visible_plantations",
            "quarry_supply",
            "colonist_supply",
            "colonist_ship",
            "vp_supply",
            "goods_supply",
            "trading_house",
            "cargo_ships",
        )
    }
    observation["players"] = [
        {
            "seat": player["seat"],
            "doubloons": player["doubloons"],
            "secret_vp": None,
            "goods": player["goods"],
            "plantations": player["plantations"],
            "quarries": player["quarries"],
            "buildings": player["buildings"],
            "san_juan_colonists": player["san_juan_colonists"],
            "selected_role": player["selected_role"],
        }
        for player in visible["players"]
    ]
    observation["events"] = [
        {"event_type": event.event_type.value, "player": event.player, "amount": event.amount}
        for event in state.events
        if isinstance(event, VictoryPointsEarned)
    ]
    return observation


def make_frame(env: PuertoRicoEnv, ai_seats: tuple[int, ...]) -> EvolverFrame | None:
    """Build a detached JSON frame for one already-visible decision cursor."""
    state = env.state
    if state is None:
        raise ValueError("Evolver requires a reset environment")
    decision = state.pending_decision
    if decision is None:
        return None
    is_boundary = decision.kind == DecisionKind.CHOOSE_ROLE
    ai_turn = decision.actor in ai_seats
    if not (is_boundary or ai_turn):
        return None
    observation = _observation(state, decision.actor)
    frame: EvolverFrame = {
        "actor": decision.actor,
        "event_count": len(state.events),
        # Every seat sees the same boundary view because direct VP totals are omitted.
        "boundaries": [[seat, observation] for seat in ai_seats] if is_boundary else [],
        "decision": None,
    }
    if ai_turn:
        context = {}
        if decision.kind == DecisionKind.COLONIST_ALLOCATION:
            context = {
                "received": int(decision.context["received"]),
                "targets": [
                    [str(target), int(capacity)] for target, capacity in decision.context["targets"]
                ],
            }
        frame["decision"] = {
            "actor": decision.actor,
            "kind": decision.kind.value,
            "round_index": decision.round_index,
            "role": decision.role.value if decision.role else None,
            "context": context,
            "observation": observation,
            "legal_action_ids": [index for index, legal in enumerate(env.action_mask()) if legal],
        }
    return frame


class EvolverPolicyState:
    """Apply successive public frames to one native Evolver per AI seat."""

    def __init__(self, assets: Path, ai_seats: tuple[int, ...], policy_namespace: str) -> None:
        self._policies = {
            seat: load_evolver_policy(assets, _policy_seed(policy_namespace, seat), seat)
            for seat in ai_seats
        }
        self._boundaries: dict[int, tuple[int, int, int]] = {}
        self._queued_decisions: dict[int, tuple[int, int, str, int]] = {}

    def apply(self, frame: EvolverFrame | None) -> int | None:
        """Notify role boundaries and consume one legal AI action, if present."""
        if frame is None:
            return None
        actor = frame["actor"]
        event_count = frame["event_count"]
        for seat, observation in frame["boundaries"]:
            boundary = (observation["round"], actor, event_count)
            if self._boundaries.get(seat) != boundary:
                self._policies[seat].observe_role_boundary(observation, actor)
                self._boundaries[seat] = boundary
        current = frame["decision"]
        if current is None:
            return None
        if current["actor"] != actor:
            raise ValueError("Evolver decision and public cursor actors differ")
        policy = self._policies[actor]
        decision = DecisionRequest(
            actor=actor,
            kind=DecisionKind(current["kind"]),
            round_index=current["round_index"],
            role=Role(current["role"]) if current["role"] else None,
            context=current["context"],
        )
        key = (decision.round_index, actor, decision.kind.value, event_count)
        if policy.queue and self._queued_decisions.get(actor) != key:
            raise ValueError("Evolver's queued actions belong to another decision")
        legal = set(current["legal_action_ids"])
        if not legal or any(index not in range(ActionCodec.action_space_size) for index in legal):
            raise ValueError("Invalid legal action list for Evolver")
        mask = tuple(index in legal for index in range(ActionCodec.action_space_size))
        action = policy.act(current["observation"], decision, mask)
        if type(action) is not int or action not in legal:
            raise ValueError("Evolver returned an illegal action")
        if policy.queue:
            self._queued_decisions[actor] = key
        else:
            self._queued_decisions.pop(actor, None)
        return action


def _policy_seed(namespace: str, seat: int) -> int:
    digest = hashlib.sha256(f"battle-evolver:{namespace}:{seat}".encode()).digest()
    return int.from_bytes(digest[:3], "big")
