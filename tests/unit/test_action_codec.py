from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    SubmitColonistAllocation,
    SubmitStoragePlan,
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES
from puerto_rico.core.enums import Good
from puerto_rico.rl.action_codec import ActionCodec


def test_fixed_action_ids_are_unique_and_in_range() -> None:
    assert ActionCodec.schema_version == 2
    actions = [*(ChooseRole(role) for role in FOUR_PLAYER_ROLES)]
    actions.extend(
        [
            ChoosePlantation(take_quarry=True),
            *(ChoosePlantation(market_index=index) for index in range(5)),
        ]
    )
    actions.extend(BuildBuilding(building) for building in BUILDING_CATALOG)
    actions.extend(ChooseCraftsmanBonusGood(good) for good in Good)
    actions.extend(SellGood(good) for good in Good)
    actions.extend(ShipGoods(good, ship_id) for good in Good for ship_id in range(3))
    actions.extend(
        [
            PassOptionalAction(),
            ProduceGoods(),
            UseHacienda(),
            UseHospice(),
            UseUniversity(),
            *(UseWharf(good) for good in Good),
            SubmitStoragePlan(goods_by_type=()),
            SubmitColonistAllocation(placements=()),
        ]
    )

    ids = [ActionCodec.encode(action) for action in actions]
    assert len(ids) == len(set(ids))
    assert all(0 <= action_id < ActionCodec.action_space_size for action_id in ids)
