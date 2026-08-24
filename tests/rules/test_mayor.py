import pytest

from puerto_rico.core.actions import SubmitColonistAllocation
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Phase, Role
from puerto_rico.core.errors import IllegalActionError
from puerto_rico.core.model import BuildingInstance


def _mayor_state():
    state = new_game(seed=12, governor=0)
    state.current_role = Role.MAYOR
    state.phase = Phase.MAYOR
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "mayor_received": {0: 1, 1: 0, 2: 0, 3: 0},
    }
    state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.COLONIST_ALLOCATION, round_index=1, role=Role.MAYOR
    )
    return state


def test_mayor_cannot_leave_san_juan_colonist_while_a_circle_is_empty() -> None:
    state = _mayor_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.SMALL_MARKET))
    with pytest.raises(IllegalActionError):
        apply_action(
            state,
            SubmitColonistAllocation(
                placements=(("plantation:0", 1), ("san_juan", 1)),
            ),
        )


def test_mayor_can_place_all_received_colonists_when_no_empty_circle_exists() -> None:
    state = _mayor_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.SMALL_MARKET, colonists=1))
    apply_action(
        state,
        SubmitColonistAllocation(placements=(("plantation:0", 1), ("building:0", 1))),
    )
    assert state.players[0].plantations[0].colonists == 1
