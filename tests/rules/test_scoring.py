from puerto_rico.core.enums import BuildingKind
from puerto_rico.core.model import BuildingInstance, PlayerState
from puerto_rico.core.scoring import large_building_bonus, score_player


def test_unoccupied_large_building_scores_base_vp_only() -> None:
    player = PlayerState(seat=0, name="P0")
    player.buildings.append(BuildingInstance(BuildingKind.CITY_HALL))
    assert score_player(player) == 4


def test_occupied_fortress_scores_one_point_per_three_colonists() -> None:
    player = PlayerState(seat=0, name="P0")
    player.buildings.append(BuildingInstance(BuildingKind.FORTRESS, colonists=1))
    player.san_juan_colonists = 5
    assert large_building_bonus(player) == 2
