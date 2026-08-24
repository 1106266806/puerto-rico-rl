from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import DecisionKind, Phase, Role
from puerto_rico.core.errors import IllegalActionError


def test_initial_role_actions_are_stable_and_typed() -> None:
    state = new_game(seed=1, governor=0)
    actions = legal_actions(state, 0)
    assert [action.role for action in actions] == list(Role)
    assert all(isinstance(action, ChooseRole) for action in actions)


def test_choose_role_emits_event_and_opens_role_decision() -> None:
    state = new_game(seed=1, governor=0)
    transition = apply_action(state, ChooseRole(Role.SETTLER))
    assert transition.events[0].event_type.value == "role_chosen"
    assert state.phase is Phase.SETTLER
    assert state.pending_decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY
    assert state.available_roles == set(Role) - {Role.SETTLER}


def test_illegal_role_is_rejected() -> None:
    state = new_game(seed=1, governor=0)
    apply_action(state, ChooseRole(Role.SETTLER))
    try:
        apply_action(state, ChooseRole(Role.MAYOR))
    except IllegalActionError:
        pass
    else:
        raise AssertionError("expected unsupported role-phase action to be rejected")
