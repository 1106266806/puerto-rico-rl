"""Strict v2 local-table endpoints; reads never dispatch policy inference."""

from __future__ import annotations

from threading import RLock
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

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
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.errors import PuertoRicoError
from puerto_rico.core.model import GameConfig
from puerto_rico.server.session_journal import SessionConflict
from puerto_rico.server.session_journal import canonical as canonical_json

if TYPE_CHECKING:
    from puerto_rico.server.battle_session import BattleSession, BattleSessionStore

RequestID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
SeatName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Seat = Annotated[StrictInt, Field(ge=0, le=3)]
PREFERRED_MODEL = "evolver-1.52"

_PASS_AREAS = {
    DecisionKind.HACIENDA_OPTION: "plantations",
    DecisionKind.CHOOSE_PLANTATION_OR_QUARRY: "plantations",
    DecisionKind.HOSPICE_OPTION: "plantations",
    DecisionKind.CHOOSE_BUILDING_OR_PASS: "buildings",
    DecisionKind.UNIVERSITY_OPTION: "buildings",
    DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION: "goods",
    DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD: "goods",
    DecisionKind.CHOOSE_GOOD_OR_PASS: "trade",
    DecisionKind.CHOOSE_SHIPMENT: "shipping",
    DecisionKind.WHARF_OPTION: "shipping",
    DecisionKind.WHARF_SHIPMENT: "shipping",
}


def _action_target(action: Action, decision: DecisionKind | None) -> dict[str, str] | None:
    """Locate an already-legal action in the public tabletop presentation."""
    match action:
        case ChooseRole(role=role):
            return {"area": "roles", "key": role.value}
        case BuildBuilding(building=building):
            return {"area": "buildings", "key": building.value}
        case UseUniversity():
            return {"area": "buildings", "key": "use_university"}
        case ChoosePlantation(take_quarry=True):
            return {"area": "plantations", "key": "quarry"}
        case ChoosePlantation(market_index=index) if index is not None:
            return {"area": "plantations", "key": str(index)}
        case UseHacienda():
            return {"area": "plantations", "key": "use_hacienda"}
        case UseHospice():
            return {"area": "plantations", "key": "use_hospice"}
        case SellGood(good=good):
            return {"area": "trade", "key": good.value}
        case ShipGoods(ship_id=ship_id):
            return {"area": "shipping", "key": str(ship_id)}
        case UseWharf():
            return {"area": "shipping", "key": "wharf"}
        case ChooseCraftsmanBonusGood(good=good):
            return {"area": "goods", "key": good.value}
        case ProduceGoods():
            return {"area": "goods", "key": "produce"}
        case PassOptionalAction() if decision is not None and decision in _PASS_AREAS:
            return {"area": _PASS_AREAS[decision], "key": "pass"}
        case _:
            return None


def _table_view(game: BattleSession) -> dict[str, Any]:
    """Attach board targets without adding actions to the public legal list."""
    from puerto_rico.server.battle_storage_form import storage_form

    with game.lock:
        snapshot = game.view()
        snapshot["storage"] = storage_form(game)
        if game.env.done:
            from puerto_rico.server.battle_match_report import save_match_report

            snapshot["match_report"] = save_match_report(game)
        if not snapshot["actions"] or snapshot["micro"] is not None:
            return snapshot

        from puerto_rico.rl.action_codec import ActionCodec

        state = game.env.state
        decision = state.pending_decision.kind if state and state.pending_decision else None
        for item in snapshot["actions"]:
            target = _action_target(ActionCodec.decode(item["action_id"], state), decision)
            if target is not None:
                item["target"] = target
        return snapshot


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateBattleRequest(StrictRequest):
    request_id: RequestID
    mode: Literal["H1_A3", "H3_A1"] = "H1_A3"
    human_seats: list[Seat] = Field(default_factory=lambda: [0], min_length=1, max_length=3)
    seat_names: list[SeatName] = Field(
        default_factory=lambda: ["玩家1", "玩家2", "玩家3", "玩家4"], min_length=4, max_length=4
    )
    model_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")] | None = None


class CursorRequest(StrictRequest):
    request_id: RequestID
    branch_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    revision: StrictInt = Field(ge=0)
    decision_seq: StrictInt = Field(ge=0)


class HumanActionRequest(CursorRequest):
    actor: Seat
    action_id: StrictInt = Field(ge=0)
    submitter: Literal["HUMAN", "REFEREE"] = "HUMAN"


class AllocationPlacement(StrictRequest):
    target_id: Annotated[
        str, StringConstraints(pattern=r"^(?:(?:plantation|quarry|building):[0-9]{1,2}|san_juan)$")
    ]
    amount: StrictInt = Field(ge=0, le=127)


class AllocationRequest(CursorRequest):
    actor: Seat
    submitter: Literal["HUMAN", "REFEREE"] = "HUMAN"
    placements: list[AllocationPlacement] = Field(min_length=1, max_length=25)


class StoragePlanRequest(CursorRequest):
    actor: Seat
    submitter: Literal["HUMAN", "REFEREE"] = "HUMAN"
    kept: list[Annotated[StrictInt, Field(ge=0)]] = Field(min_length=5, max_length=5)


class AdvanceRequest(CursorRequest):
    submitter: Literal["SYSTEM"] = "SYSTEM"


class ControlRequest(CursorRequest):
    submitter: Literal["HUMAN", "REFEREE"] = "REFEREE"


class AnnotationRequest(ControlRequest):
    target_seq: StrictInt = Field(ge=0)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class CorrectionRequest(CursorRequest):
    checkpoint_seq: StrictInt = Field(ge=0)
    patch: dict[str, Any] = Field(default_factory=dict)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    submitter: Literal["REFEREE"] = "REFEREE"


def battle_router(store: BattleSessionStore | None = None) -> APIRouter:
    """Keep v1 routes and manifests untouched while exposing the v2 contract."""
    router = APIRouter(prefix="/api/v2")
    initialization_lock = RLock()

    def get_store() -> BattleSessionStore:
        nonlocal store
        with initialization_lock:
            if store is None:
                from puerto_rico.server.battle_session import BattleSessionStore

                store = BattleSessionStore()
            return store

    def forbid_query(request: Request, allowed: set[str] | None = None) -> None:
        if set(request.query_params) - (allowed or set()):
            raise HTTPException(400, "本地对局不支持调试、换视角或种子参数")

    def get_session(identifier: str) -> BattleSession:
        from puerto_rico.server.battle_session import SessionRulesetMismatch

        try:
            return get_store().get(identifier)
        except KeyError as exc:
            raise HTTPException(404, "对局不存在") from exc
        except SessionRulesetMismatch as exc:
            raise HTTPException(409, str(exc)) from exc
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(409, "对局身份或持久记录核验失败，已停止推进") from exc

    def error(exc: Exception) -> JSONResponse:
        from puerto_rico.server.battle_session import OperationRejected

        if isinstance(exc, OperationRejected):
            return JSONResponse(
                status_code=409,
                content={
                    "detail": str(exc),
                    "request_id": exc.request_id,
                    "request_status": "REJECTED",
                    "terminal": True,
                },
            )
        if isinstance(exc, SessionConflict):
            return JSONResponse(
                status_code=409, content={"detail": str(exc), "request_status": "CONFLICT"}
            )
        if isinstance(exc, (ValueError, PuertoRicoError)):
            return JSONResponse(status_code=400, content={"detail": str(exc)})
        return JSONResponse(
            status_code=503,
            content={"detail": "冻结AI或持久保存失败；未切换其他Bot，请核验请求状态后重试"},
        )

    def successful(game: BattleSession, request_id: str, result: dict[str, Any]) -> dict[str, Any]:
        target = get_store().get(result["child_game_id"]) if "child_game_id" in result else game
        with target.lock:
            return {**_table_view(target), "receipt": game.receipt_value(request_id)}

    @router.get("/models")
    def models(request: Request) -> Any:
        forbid_query(request)
        try:
            catalog = get_store().list_models()
            if any(model["model_id"] == PREFERRED_MODEL for model in catalog):
                catalog = [
                    {**model, "default": model["model_id"] == PREFERRED_MODEL} for model in catalog
                ]
            return {"models": catalog, "ruleset_version": GameConfig().ruleset_version}
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games")
    def create(payload: CreateBattleRequest, request: Request) -> Any:
        forbid_query(request)
        try:
            table = get_store()
            spec = payload.model_dump()
            if payload.model_id is None:
                catalog = table.list_models()
                ids = [model["model_id"] for model in catalog]
                spec["model_id"] = (
                    PREFERRED_MODEL
                    if PREFERRED_MODEL in ids
                    else next(
                        (model["model_id"] for model in catalog if model.get("default")),
                        ids[0] if ids else "F21_r0A",
                    )
                )
            game = table.create(spec)
            return {
                **_table_view(game),
                "receipt": {"request_id": payload.request_id, "kind": "CREATE", "committed": True},
            }
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.get("/human-games/{identifier}")
    def get(identifier: str, request: Request) -> dict[str, Any]:
        forbid_query(request)
        return _table_view(get_session(identifier))

    @router.get("/human-games/{identifier}/requests/{request_id}")
    def receipt(identifier: str, request_id: str, request: Request) -> Any:
        forbid_query(request)
        try:
            game = get_session(identifier)
            with game.lock:
                result = game.receipt(request_id)
                if result["status"] == "COMMITTED":
                    child = result["receipt"].get("child_game_id")
                    result["snapshot"] = _table_view(get_store().get(child) if child else game)
                return result
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/actions")
    def action(identifier: str, payload: HumanActionRequest, request: Request) -> Any:
        forbid_query(request)
        game = get_session(identifier)
        try:
            result = game.human_action(payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError, PuertoRicoError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/advance")
    def advance(identifier: str, payload: AdvanceRequest, request: Request) -> Any:
        forbid_query(request)
        game = get_session(identifier)
        try:
            result = game.advance(payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError, PuertoRicoError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/colonist-allocation")
    def allocation(identifier: str, payload: AllocationRequest, request: Request) -> Any:
        forbid_query(request)
        game = get_session(identifier)
        try:
            result = game.human_allocation(payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError, PuertoRicoError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/storage-plan")
    def storage(identifier: str, payload: StoragePlanRequest, request: Request) -> Any:
        from puerto_rico.server.battle_storage_form import submit_storage_plan

        forbid_query(request)
        game = get_session(identifier)
        try:
            result = submit_storage_plan(game, payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError, PuertoRicoError) as exc:
            return error(exc)

    def control(identifier: str, payload: ControlRequest, kind: str) -> Any:
        game = get_session(identifier)
        try:
            result = game.mutate(kind, payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/pause")
    def pause(identifier: str, payload: ControlRequest, request: Request) -> Any:
        forbid_query(request)
        return control(identifier, payload, "PAUSE")

    @router.post("/human-games/{identifier}/resume")
    def resume(identifier: str, payload: ControlRequest, request: Request) -> Any:
        forbid_query(request)
        return control(identifier, payload, "RESUME")

    @router.post("/human-games/{identifier}/annotations")
    def annotate(identifier: str, payload: AnnotationRequest, request: Request) -> Any:
        forbid_query(request)
        return control(identifier, payload, "ANNOTATION")

    @router.get("/human-games/{identifier}/history")
    def history(identifier: str, request: Request) -> dict[str, Any]:
        forbid_query(request)
        return get_session(identifier).history()

    @router.get("/human-games/{identifier}/correction-board")
    def correction_board(
        identifier: str, request: Request, checkpoint_seq: int | None = Query(default=None, ge=0)
    ) -> Any:
        forbid_query(request, {"checkpoint_seq"})
        try:
            return get_session(identifier).correction_board(checkpoint_seq)
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/corrections/preview")
    def preview(identifier: str, payload: CorrectionRequest, request: Request) -> Any:
        forbid_query(request)
        try:
            return get_session(identifier).preview(payload.model_dump())
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games/{identifier}/fork")
    def fork(identifier: str, payload: CorrectionRequest, request: Request) -> Any:
        forbid_query(request)
        game = get_session(identifier)
        try:
            result = game.fork(payload.model_dump())
            return successful(game, payload.request_id, result)
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.get("/human-games/{identifier}/replay")
    def replay(identifier: str, request: Request) -> Any:
        forbid_query(request)
        try:
            return get_session(identifier).export()
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.get("/human-games/{identifier}/events")
    def events(
        identifier: str,
        request: Request,
        after_seq: int = Query(default=-1, ge=-1),
        limit: int = Query(default=500, ge=1, le=1000),
    ) -> dict[str, Any]:
        forbid_query(request, {"after_seq", "limit"})
        return get_session(identifier).events(after_seq, limit)

    @router.get("/human-games/{identifier}/replay.jsonl")
    def jsonl(identifier: str, request: Request) -> Any:
        forbid_query(request)
        try:
            exported = get_session(identifier).export()
            terminal = exported["terminal"]
            if terminal is not None:
                # JSON object keys are strings; keep strict journal validation unchanged.
                terminal = {
                    **terminal,
                    "final_scores": {
                        str(seat): score for seat, score in terminal["final_scores"].items()
                    },
                }
            lines = [
                {"record_type": "manifest", "manifest": exported["manifest"]},
                *({"record_type": "origin", "step": step} for step in exported["origin_steps"]),
                *({"record_type": "decision", "record": record} for record in exported["records"]),
                {
                    "record_type": "terminal",
                    "terminal": terminal,
                    "state_fingerprint": exported["state_fingerprint"],
                    "training_consumed": False,
                    "evaluation_eligible": False,
                },
            ]
            content = b"\n".join(canonical_json(line) for line in lines) + b"\n"
            return Response(
                content,
                media_type="application/x-ndjson",
                headers={"Content-Disposition": f'attachment; filename="{identifier}.jsonl"'},
            )
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    return router
