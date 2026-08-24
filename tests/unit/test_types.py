from puerto_rico.core.actions import BuildBuilding, ChooseRole
from puerto_rico.core.enums import ActionType, BuildingKind, EventType, Role
from puerto_rico.core.events import RoleChosen, event_to_dict


def test_semantic_actions_are_typed() -> None:
    action = ChooseRole(Role.SETTLER)
    assert action.action_type is ActionType.CHOOSE_ROLE
    assert BuildBuilding(BuildingKind.HARBOR).building is BuildingKind.HARBOR


def test_events_are_structured() -> None:
    event = RoleChosen(sequence=1, round_index=1, actor=0, role=Role.SETTLER, bonus_collected=0)
    payload = event_to_dict(event)
    assert event.event_type is EventType.ROLE_CHOSEN
    assert payload["event_type"] == "role_chosen"
    assert payload["role"] == Role.SETTLER
