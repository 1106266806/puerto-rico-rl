"""Compile a human Captain form into the existing journaled storage decision."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from puerto_rico.rl.action_codec import ActionCodec, StorageMicroState
from puerto_rico.server.battle_session import OperationRejected
from puerto_rico.server.session_journal import (
    SessionConflict,
    canonical,
    digest,
    read_verified,
    write_once,
)

if TYPE_CHECKING:
    from puerto_rico.server.battle_session import BattleSession


def _human_storage(game: BattleSession) -> StorageMicroState | None:
    micro = game.env._micro
    if isinstance(micro, StorageMicroState) and not game.env.done:
        if game.manifest["seat_sources"][game.env.agent_selection] == "HUMAN":
            return micro
    return None


def storage_form(game: BattleSession) -> dict[str, Any] | None:
    """Expose only complete plans compatible with the already recorded prefix."""
    micro = _human_storage(game)
    if micro is None:
        return None
    prefix = tuple(micro.values[: micro.index])
    return {
        "actor": game.env.agent_selection,
        "goods": [good.value for good in micro.goods],
        "current": list(micro.current),
        "values": list(micro.values),
        "index": micro.index,
        "plans": [list(plan) for plan in micro.valid_plans if plan[: micro.index] == prefix],
        "can_submit": not game.paused,
    }


def submit_storage_plan(game: BattleSession, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the whole form, then durably resume its bounded sequence on retry."""
    with game.lock:
        if game.recovery_required:
            raise RuntimeError("保存尚未核验，请重新读取对局恢复")
        request = game._envelope("HUMAN_STORAGE_FORM", payload)
        request_id = payload["request_id"]
        # Keep the immutable intent and its temporary filename within Windows path limits.
        path = game.directory / "store" / f"{digest(request_id)[:32]}.json"
        kept = tuple(payload["kept"])
        if path.exists():
            saved = read_verified(path)
            if canonical(saved["request"]) != canonical(request):
                raise SessionConflict("同一请求编号的内容不同")
            start_index = saved["start_index"]
        else:
            game._previous(request)
            try:
                game._check_cursor(payload)
                micro = _human_storage(game)
                if game.paused or micro is None or payload["actor"] != game.env.agent_selection:
                    raise SessionConflict("当前不是该真人座位的仓储行动")
                start_index = micro.index
                if kept not in micro.valid_plans or kept[:start_index] != tuple(
                    micro.values[:start_index]
                ):
                    raise ValueError("保留方案不符合仓库规则或已保存的货物选择")
            except ValueError as exc:
                game._reject(request, str(exc))
            write_once(path, {"request": request, "start_index": start_index})

        cursor = {key: payload[key] for key in ("branch_id", "revision", "actor", "submitter")}
        steps = [
            {
                **cursor,
                "request_id": "storage-" + digest([request_id, index]),
                "decision_seq": payload["decision_seq"] + index - start_index,
                "action_id": ActionCodec.storage_set_base
                + index * ActionCodec.storage_value_range
                + kept[index],
            }
            for index in range(start_index, len(kept))
        ]
        final = {
            **cursor,
            "request_id": request_id,
            "decision_seq": payload["decision_seq"] + len(steps),
            "action_id": ActionCodec.storage_confirm_id,
        }
        final_request = game._envelope("HUMAN_ACTION", final)
        previous = game._previous(final_request)
        if previous is not None:
            return previous

        try:
            for step in steps:
                if game._previous(game._envelope("HUMAN_ACTION", step)) is None:
                    game._check_cursor(step)
                    game.human_action(step)
            game._check_cursor(final)
            return game.human_action(final)
        except OperationRejected as exc:
            if exc.request_id == request_id:
                raise
            game._reject(final_request, str(exc))
        except SessionConflict as exc:
            game._reject(final_request, str(exc))
