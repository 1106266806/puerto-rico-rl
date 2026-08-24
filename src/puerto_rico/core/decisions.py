"""Decision requests exposed by the state machine."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from puerto_rico.core.enums import DecisionKind, Role


class DecisionOptionality(StrEnum):
    """Whether a decision may be declined or must be completed."""

    REQUIRED = "required"
    OPTIONAL = "optional"
    REQUIRED_IF_POSSIBLE = "required_if_possible"


DECISION_OPTIONALITY: dict[DecisionKind, DecisionOptionality] = {
    DecisionKind.CHOOSE_ROLE: DecisionOptionality.REQUIRED,
    DecisionKind.HACIENDA_OPTION: DecisionOptionality.OPTIONAL,
    DecisionKind.CHOOSE_PLANTATION_OR_QUARRY: DecisionOptionality.OPTIONAL,
    DecisionKind.HOSPICE_OPTION: DecisionOptionality.OPTIONAL,
    DecisionKind.COLONIST_ALLOCATION: DecisionOptionality.REQUIRED,
    DecisionKind.CHOOSE_BUILDING_OR_PASS: DecisionOptionality.OPTIONAL,
    DecisionKind.UNIVERSITY_OPTION: DecisionOptionality.OPTIONAL,
    DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION: DecisionOptionality.OPTIONAL,
    DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD: DecisionOptionality.OPTIONAL,
    DecisionKind.CHOOSE_GOOD_OR_PASS: DecisionOptionality.OPTIONAL,
    DecisionKind.CHOOSE_SHIPMENT: DecisionOptionality.REQUIRED_IF_POSSIBLE,
    DecisionKind.WHARF_OPTION: DecisionOptionality.OPTIONAL,
    DecisionKind.WHARF_SHIPMENT: DecisionOptionality.REQUIRED_IF_POSSIBLE,
    DecisionKind.STORAGE_PLAN: DecisionOptionality.REQUIRED,
}


@dataclass(frozen=True, slots=True)
class DecisionRequest:
    """A request for one player to submit a semantic action."""

    actor: int
    kind: DecisionKind
    round_index: int
    role: Role | None = None
    context: Mapping[str, Any] = field(default_factory=dict)


type ActionMask = tuple[bool, ...]
