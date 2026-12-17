"""RGG Basic Game p.9: the extra draw does not consume the normal choice."""

import pytest

from puerto_rico.core.actions import (
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    UseHacienda,
    UseHospice,
)
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import Phase, PlantationType, Role
from puerto_rico.core.errors import ConfigurationError, IllegalActionError
from puerto_rico.core.model import BuildingInstance, GameConfig, IslandTile


@pytest.mark.parametrize(
    "chooser,hut,occupied", [(0, False, 0), (1, True, 1), (1, True, 0), (1, False, 0)]
)
@pytest.mark.parametrize("use", [True, False])
@pytest.mark.parametrize("remaining", [0, 1, 2])
@pytest.mark.parametrize("supply", [0, 8])
def test_normal_quarry_after_hacienda(
    chooser: int, hut: bool, occupied: int, use: bool, remaining: int, supply: int
) -> None:
    state = new_game(seed=731, governor=0)
    player = state.players[0]
    player.plantations = [IslandTile(PlantationType.CORN) for _ in range(12 - remaining)]
    player.buildings = [BuildingInstance(B.HACIENDA, colonists=1)]
    if hut:
        player.buildings.append(BuildingInstance(B.CONSTRUCTION_HUT, colonists=occupied))
    state.phase = Phase.SETTLER
    state.current_role = Role.SETTLER
    state.current_actor = 0
    state.phase_context = {"chooser": chooser, "order": [0, 1, 2, 3], "cursor": 0}
    state.quarry_supply = supply
    state.pending_decision = DecisionRequest(
        actor=0, kind=D.HACIENDA_OPTION, round_index=1, role=Role.SETTLER
    )
    if remaining == 0:
        # An externally forged full-island request is not a legal live decision.
        state.pending_decision = DecisionRequest(
            actor=0, kind=D.CHOOSE_PLANTATION_OR_QUARRY, round_index=1, role=Role.SETTLER
        )
    else:
        apply_action(state, UseHacienda() if use else PassOptionalAction())
    allowed = remaining > int(use) and supply > 0 and (chooser == 0 or bool(occupied))
    if state.current_actor == 0:
        quarry = ChoosePlantation(take_quarry=True)
        assert (quarry in legal_actions(state, 0)) == allowed
        if allowed:
            apply_action(state, quarry)
            assert len(player.quarries) == 1
            assert player.island_spaces_used <= 12
        else:
            with pytest.raises(IllegalActionError):
                apply_action(state, quarry)
    else:
        assert not allowed


def test_old_ruleset_cannot_be_mislabeled() -> None:
    with pytest.raises(ConfigurationError, match="frozen source"):
        new_game(GameConfig(ruleset_version="basic-4p-v1"), seed=1)


@pytest.mark.parametrize("accept", [False, True])
def test_hospice_only_applies_to_normal_quarry(accept: bool) -> None:
    state = new_game(seed=738, governor=0)
    player = state.players[0]
    player.buildings.extend(
        [BuildingInstance(B.HACIENDA, colonists=1), BuildingInstance(B.HOSPICE, colonists=1)]
    )
    apply_action(state, ChooseRole(Role.SETTLER))
    apply_action(state, UseHacienda())
    assert player.plantations[-1].colonists == 0
    apply_action(state, ChoosePlantation(take_quarry=True))
    assert state.pending_decision is not None
    assert state.pending_decision.kind is D.HOSPICE_OPTION
    apply_action(state, UseHospice() if accept else PassOptionalAction())
    assert player.quarries[-1].colonists == int(accept)
    assert player.plantations[-1].colonists == 0
