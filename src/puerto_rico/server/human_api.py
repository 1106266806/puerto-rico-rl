"""Fixed-view local human play routes, isolated from legacy debug game routes."""

from __future__ import annotations

import logging
from threading import RLock
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from puerto_rico.core.errors import PuertoRicoError
from puerto_rico.server.session_journal import SessionConflict

logger = logging.getLogger(__name__)


def log_failure(operation: str, exc: BaseException) -> None:
    """Keep the original exception chain in local logs, never in HTTP detail."""
    logger.exception(
        "human_session operation=%s correlation=%s error_type=%s",
        operation,
        uuid4().hex,
        type(exc).__name__,
    )


if TYPE_CHECKING:
    from puerto_rico.server.human_session import HumanSessionStore


class ActionRequest(BaseModel):
    """A request targets one exact durable decision, including micro-decisions."""

    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    decision_seq: StrictInt = Field(ge=0)
    action_id: StrictInt = Field(ge=0)


class AnnotationRequest(BaseModel):
    """User comments reference an already committed human action."""

    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    decision_seq: StrictInt = Field(ge=0)
    text: str = Field(min_length=1, max_length=4000)


def human_router(store: HumanSessionStore | None = None) -> APIRouter:
    """Expose no viewer/debug/seed override in this fixed human perspective."""
    router = APIRouter(prefix="/api/human-games")
    initialization_lock = RLock()

    def get_store() -> HumanSessionStore:
        nonlocal store
        with initialization_lock:
            if store is None:
                try:
                    from puerto_rico.server.human_session import HumanSessionStore

                    store = HumanSessionStore()
                except ImportError as exc:
                    raise HTTPException(503, "人机模式需要安装server和rl依赖") from exc
            return store

    def forbid_query(request: Request) -> None:
        if request.query_params:
            raise HTTPException(400, "人机对局不支持调试或换座参数")

    def session(identifier: str) -> Any:
        try:
            return get_store().get(identifier)
        except KeyError as exc:
            raise HTTPException(404, "对局不存在") from exc
        except (ValueError, OSError) as exc:
            log_failure("restore", exc)
            raise HTTPException(409, "对局文件核验失败，已停止推进；请保留文件") from exc

    @router.get("/models")
    def models(request: Request) -> dict[str, Any]:
        forbid_query(request)
        return {"models": get_store().available_models()}

    @router.post("")
    def create(request: Request, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        forbid_query(request)
        if payload is not None and (
            set(payload) - {"model_id"}
            or (
                "model_id" in payload
                and (
                    not isinstance(payload["model_id"], str)
                    or payload["model_id"] not in {"F21_r0A", "F32_s0U"}
                )
            )
        ):
            raise HTTPException(400, "请选择已登记的冻结模型")
        try:
            game = (
                get_store().create(model_id=payload["model_id"])
                if payload and "model_id" in payload
                else get_store().create()
            )
            with game.lock:
                return dict(game.view())
        except (ValueError, OSError, RuntimeError) as exc:
            log_failure("create", exc)
            raise HTTPException(503, "所选冻结模型加载或对局保存失败；请保留会话文件") from exc

    @router.get("/{identifier}")
    def get(identifier: str, request: Request) -> dict[str, Any]:
        forbid_query(request)
        game = session(identifier)
        with game.lock:
            try:
                game.pump()
                return dict(game.view())
            except (ValueError, OSError, RuntimeError) as exc:
                log_failure("pump", exc)
                raise HTTPException(409, "对局推进失败，请重新加载以核验恢复") from exc

    @router.post("/{identifier}/actions")
    def act(identifier: str, payload: ActionRequest, request: Request) -> dict[str, Any]:
        forbid_query(request)
        game = session(identifier)
        with game.lock:
            try:
                game.apply(payload.action_id, "HUMAN", payload.request_id, payload.decision_seq)
                game.pump()
                return dict(game.view())
            except SessionConflict as exc:
                raise HTTPException(409, str(exc)) from exc
            except (ValueError, PuertoRicoError) as exc:
                raise HTTPException(400, "动作不合法或保存记录冲突") from exc
            except (OSError, RuntimeError) as exc:
                log_failure("action_save", exc)
                raise HTTPException(503, "保存失败，已停止推进；请重新加载对局") from exc

    @router.post("/{identifier}/annotations")
    def annotate(identifier: str, payload: AnnotationRequest, request: Request) -> dict[str, Any]:
        forbid_query(request)
        game = session(identifier)
        with game.lock:
            try:
                game.annotate(payload.request_id, payload.decision_seq, payload.text)
                return {"annotations": game.annotations()}
            except (ValueError, OSError) as exc:
                log_failure("annotation", exc)
                raise HTTPException(400, "批注未保存，请核对动作编号和批注内容") from exc

    @router.get("/{identifier}/replay")
    def replay(identifier: str, request: Request) -> dict[str, Any]:
        forbid_query(request)
        try:
            return dict(session(identifier).replay())
        except SessionConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except (ValueError, OSError) as exc:
            log_failure("replay", exc)
            raise HTTPException(409, "回放完整性核验失败，已停止导出") from exc

    return router
