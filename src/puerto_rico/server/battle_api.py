"""Strict v2 local-table endpoints; reads never dispatch policy inference."""

from __future__ import annotations

from threading import RLock
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from puerto_rico.core.errors import PuertoRicoError
from puerto_rico.server.session_journal import SessionConflict
from puerto_rico.server.session_journal import canonical as canonical_json

if TYPE_CHECKING:
    from puerto_rico.server.battle_session import BattleSession, BattleSessionStore

RequestID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
SeatName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Seat = Annotated[StrictInt, Field(ge=0, le=3)]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateBattleRequest(StrictRequest):
    request_id: RequestID
    mode: Literal["H1_A3", "H3_A1"] = "H1_A3"
    human_seats: list[Seat] = Field(default_factory=lambda: [0], min_length=1, max_length=3)
    seat_names: list[SeatName] = Field(
        default_factory=lambda: ["玩家1", "玩家2", "玩家3", "玩家4"], min_length=4, max_length=4
    )
    model_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")] = "F21_r0A"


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
        try:
            return get_store().get(identifier)
        except KeyError as exc:
            raise HTTPException(404, "对局不存在") from exc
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
            return {**target.view(), "receipt": game.receipt_value(request_id)}

    @router.get("/models")
    def models(request: Request) -> Any:
        forbid_query(request)
        try:
            return {"models": get_store().list_models()}
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.post("/human-games")
    def create(payload: CreateBattleRequest, request: Request) -> Any:
        forbid_query(request)
        try:
            game = get_store().create(payload.model_dump())
            return {
                **game.view(),
                "receipt": {"request_id": payload.request_id, "kind": "CREATE", "committed": True},
            }
        except (ValueError, OSError, RuntimeError) as exc:
            return error(exc)

    @router.get("/human-games/{identifier}")
    def get(identifier: str, request: Request) -> dict[str, Any]:
        forbid_query(request)
        return get_session(identifier).view()

    @router.get("/human-games/{identifier}/requests/{request_id}")
    def receipt(identifier: str, request_id: str, request: Request) -> Any:
        forbid_query(request)
        try:
            return get_session(identifier).receipt(request_id)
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
