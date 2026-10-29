"""FastAPI authoritative API for the headless core."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from puerto_rico.server.battle_session import BattleSessionStore
    from puerto_rico.server.human_session import HumanSessionStore

from puerto_rico.core.actions import (
    Action,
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
from puerto_rico.core.enums import (
    ActionType,
    BuildingKind,
    Good,
    InformationMode,
    PlantationType,
    Role,
)
from puerto_rico.core.errors import PuertoRicoError
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.replay import Replay, action_to_dict
from puerto_rico.core.visibility import serialize_view
from puerto_rico.server.api import GameRecord, GameStore


def _decision_to_dict(decision: Any) -> dict[str, Any] | None:
    if decision is None:
        return None
    context = _jsonable(decision.context)
    return {
        "actor": decision.actor,
        "kind": decision.kind.value,
        "round_index": decision.round_index,
        "role": decision.role.value if decision.role else None,
        "context": context,
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, (ActionType, BuildingKind, Good, PlantationType, Role)):
        return value.value
    if isinstance(value, dict):
        return {str(_jsonable(key)): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    return value


def _action_from_payload(payload: dict[str, Any]) -> Action:
    try:
        action_type = ActionType(payload["action_type"])
    except (KeyError, ValueError) as exc:
        raise ValueError("payload must contain a known action_type") from exc
    if action_type is ActionType.CHOOSE_ROLE:
        return ChooseRole(Role(payload["role"]))
    if action_type is ActionType.CHOOSE_PLANTATION:
        plantation = payload.get("plantation")
        return ChoosePlantation(
            plantation=PlantationType(plantation) if plantation else None,
            take_quarry=bool(payload.get("take_quarry", False)),
            market_index=payload.get("market_index"),
        )
    if action_type is ActionType.USE_HACIENDA:
        return UseHacienda()
    if action_type is ActionType.USE_HOSPICE:
        return UseHospice()
    if action_type is ActionType.USE_UNIVERSITY:
        return UseUniversity()
    if action_type is ActionType.SUBMIT_COLONIST_ALLOCATION:
        return SubmitColonistAllocation(
            placements=tuple((str(target), int(amount)) for target, amount in payload["placements"])
        )
    if action_type is ActionType.BUILD_BUILDING:
        return BuildBuilding(BuildingKind(payload["building"]))
    if action_type is ActionType.PASS_OPTIONAL_ACTION:
        return PassOptionalAction()
    if action_type is ActionType.PRODUCE_GOODS:
        return ProduceGoods()
    if action_type is ActionType.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        return ChooseCraftsmanBonusGood(Good(payload["good"]))
    if action_type is ActionType.SELL_GOOD:
        return SellGood(Good(payload["good"]))
    if action_type is ActionType.SHIP_GOODS:
        return ShipGoods(Good(payload["good"]), int(payload["ship_id"]))
    if action_type is ActionType.USE_WHARF:
        return UseWharf(Good(payload["good"]))
    if action_type is ActionType.SUBMIT_STORAGE_PLAN:
        return SubmitStoragePlan(
            goods_by_type=tuple(
                (Good(good), int(amount)) for good, amount in payload["goods_by_type"]
            )
        )
    raise ValueError(f"unsupported action type {action_type.value}")


def create_app(
    store: GameStore | None = None,
    human_store: HumanSessionStore | None = None,
    battle_store: BattleSessionStore | None = None,
) -> Any:
    """Create the API application when the optional server dependency exists."""

    try:
        from fastapi import FastAPI
    except ImportError as exc:
        raise RuntimeError("The server extra is required: install `puerto-rico[server]`") from exc

    from fastapi import HTTPException, Query

    app = FastAPI(title="Puerto Rico 4P Simulator", version="0.1.0")
    store = store if store is not None else GameStore()

    from puerto_rico.server.human_api import human_router

    app.include_router(human_router(human_store))

    from puerto_rico.server.battle_api import battle_router

    app.include_router(battle_router(battle_store))

    def record_or_404(game_id: str) -> GameRecord:
        try:
            return store.get(game_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/games")
    def create_game(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        try:
            record = store.create(
                seed=payload.get("seed"),
                governor=payload.get("governor"),
                human_seat=int(payload.get("human_seat", 0)),
                bot_seats=frozenset(payload.get("bot_seats", [1, 2, 3])),
            )
        except (ValueError, PuertoRicoError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "game_id": record.game_id,
            "view": serialize_view(record.state, record.human_seat),
            "decision": _decision_to_dict(record.state.pending_decision),
        }

    @app.get("/api/games/{game_id}")
    def get_game(
        game_id: str,
        viewer: int = Query(default=0, ge=0, le=3),
        debug: bool = False,
    ) -> dict[str, Any]:
        record = record_or_404(game_id)
        mode = InformationMode.OMNISCIENT_DEBUG if debug else InformationMode.RULES_VISIBLE
        return {
            "game_id": game_id,
            "view": serialize_view(record.state, viewer, mode),
            "decision": _decision_to_dict(record.state.pending_decision),
        }

    @app.get("/api/games/{game_id}/decision")
    def get_decision(game_id: str) -> dict[str, Any]:
        record = record_or_404(game_id)
        return {"decision": _decision_to_dict(record.state.pending_decision)}

    @app.get("/api/games/{game_id}/legal-actions")
    def get_legal_actions(
        game_id: str, viewer: int = Query(default=0, ge=0, le=3)
    ) -> dict[str, Any]:
        record = record_or_404(game_id)
        from puerto_rico.core.engine import legal_actions

        actions = legal_actions(record.state, viewer)
        return {"actions": [action_to_dict(action) for action in actions]}

    @app.post("/api/games/{game_id}/actions")
    def submit_action(game_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        record = record_or_404(game_id)
        try:
            action = _action_from_payload(payload)
            if (
                record.state.pending_decision is None
                or record.state.pending_decision.actor != record.human_seat
            ):
                raise ValueError("it is not the human seat's turn")
            store.apply(record, action)
        except (ValueError, PuertoRicoError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "game_id": game_id,
            "view": serialize_view(record.state, record.human_seat),
            "decision": _decision_to_dict(record.state.pending_decision),
        }

    @app.get("/api/games/{game_id}/events")
    def get_events(game_id: str) -> dict[str, Any]:
        record = record_or_404(game_id)
        return {"events": [event_to_dict(event) for event in record.state.events]}

    @app.get("/api/games/{game_id}/replay")
    def get_replay(game_id: str, debug: bool = False) -> dict[str, Any]:
        record = record_or_404(game_id)
        replay = Replay.from_state(record.state, record.actions)
        return replay.to_dict() if debug else replay.to_public_dict()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
