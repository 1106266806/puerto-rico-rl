"""Fixed N08 inference routing and legal-only FP64 probability averaging."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from puerto_rico.core.catalog import FOUR_PLAYER_SETUP
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.action_codec import ActionCodec

MEMBER_ORDER = ("s0M", "s1M", "s2M")
ARMS = ("A", "Y", "V")
Mask = Sequence[bool] | NDArray[np.bool_]
MemberLogits = Mapping[str, NDArray[np.float32]]


@dataclass(frozen=True, slots=True)
class SoftVote:
    action_id: int
    legal_action_ids: tuple[int, ...]
    averaged_probabilities: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class EnsembleResult:
    original_action_id: int
    actual_action_id: int
    used_ensemble: bool
    legal_action_ids: tuple[int, ...]
    averaged_probabilities: tuple[float, ...] | None

    @property
    def chosen_action_id(self) -> int:
        return self.actual_action_id

    @property
    def changed(self) -> bool:
        return self.actual_action_id != self.original_action_id


def uses_ensemble(arm: str, decision: DecisionRequest, *, focal_seat: int) -> bool:
    """Gate a focal microstep; Mayor confirmation has the same decision kind."""
    if arm not in ARMS:
        raise ValueError("unregistered N08 policy arm")
    if (
        not isinstance(decision, DecisionRequest)
        or not isinstance(decision.kind, DecisionKind)
        or type(decision.round_index) is not int
        or decision.round_index < 1
        or type(focal_seat) is not int
        or focal_seat not in range(FOUR_PLAYER_SETUP.player_count)
        or type(decision.actor) is not int
        or decision.actor != focal_seat
    ):
        raise ValueError("N08 requires a live focal decision in a four-player game")
    return arm == "V" or (arm == "Y" and decision.kind is DecisionKind.COLONIST_ALLOCATION)


def _legal_ids(action_mask: Mask) -> NDArray[np.intp]:
    mask = np.asarray(action_mask)
    if mask.shape != (ActionCodec.action_space_size,) or mask.dtype != np.bool_:
        raise ValueError("N08 requires a one-dimensional Boolean mask of the frozen action width")
    ids = np.flatnonzero(mask)
    if not ids.size:
        raise ValueError("N08 cannot vote on an empty legal mask")
    return ids


def _vote(member_logits: MemberLogits, ids: NDArray[np.intp]) -> SoftVote:
    if set(member_logits) != set(MEMBER_ORDER):
        raise ValueError("N08 requires the three registered member-logit arrays")
    probability_sum = np.zeros(ids.size, dtype=np.float64)
    for member in MEMBER_ORDER:
        raw = member_logits[member]
        if (
            not isinstance(raw, np.ndarray)
            or raw.dtype != np.float32
            or raw.shape != (ActionCodec.action_space_size,)
        ):
            raise ValueError(f"N08 member {member} must provide one CPU FP32 logit per action")
        legal = raw[ids].astype(np.float64)
        if not np.isfinite(legal).all():
            raise ValueError(f"N08 member {member} has a nonfinite legal logit")
        exponents = np.exp(legal - legal.max())
        probability_sum += exponents / exponents.sum(dtype=np.float64)
    averaged = probability_sum / len(MEMBER_ORDER)
    # flatnonzero is ascending, so argmax returns the smallest stable ID in an exact tie.
    winner = int(ids[int(np.argmax(averaged))])
    return SoftVote(winner, tuple(map(int, ids)), tuple(map(float, averaged)))


def soft_vote(member_logits: MemberLogits, action_mask: Mask) -> SoftVote:
    """Softmax each original member on legal actions in FP64, then average equally."""
    return _vote(member_logits, _legal_ids(action_mask))


def select_ensemble_action(
    arm: str,
    decision: DecisionRequest,
    action_mask: Mask,
    *,
    focal_seat: int,
    original_action_id: int,
    member_logits: MemberLogits | None = None,
) -> EnsembleResult:
    """Use the registered branch with the original s0M action as the A baseline."""
    enabled = uses_ensemble(arm, decision, focal_seat=focal_seat)
    ids = _legal_ids(action_mask)
    if type(original_action_id) is not int or original_action_id not in ids:
        raise ValueError("N08 original s0M action is outside its exact legal mask")
    if not enabled:
        return EnsembleResult(
            original_action_id, original_action_id, False, tuple(map(int, ids)), None
        )
    if member_logits is None:
        raise ValueError("N08 voting requires actual logits from all three members")
    voted = _vote(member_logits, ids)
    return EnsembleResult(
        original_action_id,
        voted.action_id,
        True,
        voted.legal_action_ids,
        voted.averaged_probabilities,
    )
