"""Compile a human Mayor form into the unchanged, bounded adapter actions."""

from copy import deepcopy
from typing import Any

from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import MayorAllocationMicroState
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.human_session import target_label


def allocation_metadata(env: PuertoRicoEnv) -> dict[str, Any]:
    """Describe original occupancy; newly received workers remain unassigned."""
    if env.state is None or env.state.pending_decision is None:
        raise ValueError("当前没有殖民者分配决策")
    decision = env.state.pending_decision
    if decision.kind is not DecisionKind.COLONIST_ALLOCATION:
        raise ValueError("当前不是市长分配阶段")
    env.action_mask(decision.actor)
    micro = env._micro
    if not isinstance(micro, MayorAllocationMicroState) or micro.index != 0:
        raise ValueError("新版真人分配必须从完整市长决策起点提交")
    player = env.state.players[decision.actor]
    targets: list[dict[str, Any]] = []
    for target_id, capacity in micro.targets:
        kind, _, suffix = target_id.partition(":")
        if kind == "plantation":
            current = player.plantations[int(suffix)].colonists
        elif kind == "quarry":
            current = player.quarries[int(suffix)].colonists
        elif kind == "building":
            current = player.buildings[int(suffix)].colonists
        elif kind == "san_juan":
            current = player.san_juan_colonists
        else:
            raise ValueError("未知殖民者分配目标")
        targets.append(
            {
                "target_id": target_id,
                "kind": kind,
                "label": target_label(target_id, env),
                "capacity": micro.expected_total if kind == "san_juan" else capacity,
                "current": current,
                "initial": current,
            }
        )
    received = int(decision.context["received"])
    return {
        "actor": decision.actor,
        "targets": targets,
        "total": micro.expected_total,
        "received": received,
        "initial_unassigned": received,
    }


def play_allocation(env: PuertoRicoEnv, action_ids: list[int]) -> dict[str, Any]:
    """Replay only a complete Mayor micro sequence and its final confirmation."""
    metadata = allocation_metadata(env)
    if len(action_ids) != len(metadata["targets"]) + 1:
        raise ValueError("市长内部动作序列长度不完整")
    result: dict[str, Any] = {}
    for index, action_id in enumerate(action_ids):
        if type(action_id) is not int:
            raise ValueError("内部动作须为整数")
        _, _, _, _, result = env.step(action_id)
        if bool(result["micro_step"]) != (index < len(action_ids) - 1):
            raise ValueError("市长内部序列只能在末尾完成一次语义动作")
    if env._last_action is None:
        raise ValueError("市长内部序列没有生成完整动作")
    return {"semantic_action": action_to_dict(env._last_action), "micro_step": False}


def compile_allocation(
    env: PuertoRicoEnv,
    placements: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[int], PuertoRicoEnv]:
    """Validate a whole form before touching live state or creating an intent.

    A single candidate copy is intentional: unlike a normal engine step, this
    form can contain an invalid plan, and the core's final San Juan check is
    performed after writing occupancy. No per-micro-step copies are made.
    """
    metadata = allocation_metadata(env)
    targets = metadata["targets"]
    if type(placements) is not list or len(placements) != len(targets):
        raise ValueError("须完整提交全部工位（含零人数）")
    counts: dict[str, int] = {}
    for placement in placements:
        if type(placement) is not dict or set(placement) != {"target_id", "amount"}:
            raise ValueError("工位字段不完整或包含未知字段")
        target_id, amount = placement["target_id"], placement["amount"]
        if type(target_id) is not str or target_id in counts:
            raise ValueError("工位编号无效或重复")
        if type(amount) is not int or amount < 0:
            raise ValueError("殖民者人数须为非负整数")
        counts[target_id] = amount
    if set(counts) != {target["target_id"] for target in targets}:
        raise ValueError("工位编号与当前棋盘不一致")
    if any(counts[t["target_id"]] > t["capacity"] for t in targets):
        raise ValueError("殖民者人数超过工位容量")
    if sum(counts.values()) != metadata["total"]:
        raise ValueError("必须完整分配全部已有和新领取的殖民者")
    if counts["san_juan"] and any(
        counts[t["target_id"]] < t["capacity"] for t in targets if t["target_id"] != "san_juan"
    ):
        raise ValueError("仍有空工位时不能把殖民者留在圣胡安")
    normalized = [{"target_id": t["target_id"], "amount": counts[t["target_id"]]} for t in targets]
    action_ids = [
        env.codec.mayor_set_base + index * env.codec.mayor_value_range + counts[t["target_id"]]
        for index, t in enumerate(targets)
    ] + [env.codec.mayor_confirm_id]
    candidate = deepcopy(env)
    play_allocation(candidate, action_ids)
    return normalized, action_ids, candidate
