"""Restore upstream decision domains outside Mayor/storage, using legal core actions."""

from __future__ import annotations

import copy

from puerto_rico.core import actions as a
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import DecisionKind
from scripts.external_native_actions import TAG_COST_WEIGHTS, NativeModel
from scripts.external_search_bridge import clone_environment


class StageModel(NativeModel):
    """Native strategy restrictions; never change authoritative rule transitions."""

    def clone(self) -> StageModel:
        result = StageModel(clone_environment(self.env), self.dialect)
        result.partial = copy.deepcopy(self.partial)
        result.completed = self.completed
        return result

    def legal_actions(self) -> list[int]:
        legal = super().legal_actions()
        if self.is_terminal() or self.partial is not None:
            return legal
        assert self.env.state is not None and self.env.state.pending_decision is not None
        kind = self.env.state.pending_decision.kind
        if kind == DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
            # Both original engines produce automatically; pass was introduced by our adapter.
            return [self.env.codec.encode(a.ProduceGoods())]
        if self.dialect == "tag" and kind in (
            DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD,
            DecisionKind.HOSPICE_OPTION,
            DecisionKind.UNIVERSITY_OPTION,
        ):
            nonpass = [
                i
                for i in legal
                if not isinstance(self.env.codec.decode(i, self.env.state), a.PassOptionalAction)
            ]
            return nonpass or legal
        if kind == DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
            result = []
            seen = set()
            for i in legal:
                action = self.env.codec.decode(i, self.env.state)
                if isinstance(action, a.ChoosePlantation) and action.market_index is not None:
                    crop = self.env.state.face_up_plantations[action.market_index]
                    if crop in seen:
                        continue
                    seen.add(crop)
                result.append(i)
            return result
        return legal

    def action_value(self, action_id: int) -> float:
        if action_id >= 4000 or self.env._micro is not None:
            return super().action_value(action_id)
        assert self.env.state is not None
        action = self.env.codec.decode(action_id, self.env.state)
        if isinstance(action, a.BuildBuilding):
            spec = BUILDING_CATALOG[action.building]
            return float(TAG_COST_WEIGHTS.get(action.building, spec.cost) + spec.vp)
        if isinstance(action, a.UseHacienda):
            player = self.env.state.players[self.current_player()]
            capacity = sum(BUILDING_CATALOG[b.kind].production_capacity for b in player.buildings)
            return 40.0 if capacity > 0 else 10.0
        return super().action_value(action_id)
