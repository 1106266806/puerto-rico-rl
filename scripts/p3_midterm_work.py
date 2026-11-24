"""Execute one P3 qualification, PPO update, or paired replay block."""

from __future__ import annotations

import pickle
import time
from collections.abc import Callable
from typing import Any, cast

import numpy as np
import numpy.typing as npt
import psutil  # type: ignore[import-untyped]
import torch
from experiment_ops.core import Deadline, Refused, publish

from puerto_rico.core.replay import state_hash
from puerto_rico.rl import generalist_spec
from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.expert_pool_credit_train import configure, transition_trace
from puerto_rico.rl.generalist_runtime import Lane
from puerto_rico.rl.public_history_eval import evaluate_block
from puerto_rico.rl.public_history_runtime import (
    Assets,
    HistoryLane,
    HistoryModel,
    HistoryTrainer,
    run_identity,
)
from scripts.p3_midterm_inputs import ROOTS, asset_references
from scripts.p3_public_history_receipts import Receipts

AY = {"stage": "qualification", "unit": "A"}
BY = {"stage": "qualification", "unit": "B"}
CQ = {"stage": "qualification", "unit": "collection"}
OQ = {"stage": "qualification", "unit": "optimization"}
WARM = {"stage": "qualification", "unit": "warm"}
Q_ORDER: tuple[dict[str, Any], ...] = (WARM, AY, BY, CQ, OQ)
TRAIN = "midterm_train"
Q = "midterm_qualification"
DEV = "midterm_dev"


class InjectedInterruption(RuntimeError):
    """A planned qualification-only failure after a coherent trainer boundary."""


def asset_set(cold: bool = False) -> Assets:
    return Assets(*asset_references(ROOTS[int(cold)] / "inputs"))


def resource_guard() -> None:
    if psutil.virtual_memory().available < 6 * 2**30:
        raise MemoryError("P3 system RAM reserve")
    for drive, gib in (("C:/", 15), ("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free < gib * 2**30:
            raise OSError(f"P3 disk reserve: {drive}")


def unit_key(row: dict[str, Any]) -> str:
    stage = row["stage"]
    if stage == "qualification":
        return f"q/{row['unit']}"
    if stage in ("train", "endpoint"):
        return f"{stage}/{row['parent']}/{row['arm']}/{row['update']:04}"
    if stage in ("dev", "q_eval"):
        return f"{stage}/{row['table']}/{row['index']:02}/{row['parent']}/{row['arm']}"
    raise Refused("unregistered P3 unit")


def dual_json(name: str, value: dict[str, Any]) -> None:
    publish(ROOTS[1] / name, value)
    publish(ROOTS[0] / name, value)


def _close_state(resumed: dict[str, Any], expected: dict[str, Any]) -> None:
    observed = resumed["state"]
    for key in ("model", "optimizer"):
        torch.testing.assert_close(observed[key], expected["state"][key], atol=1e-5, rtol=1e-5)
    state = expected["state"]
    for key in ("torch", "cuda"):
        torch.testing.assert_close(observed[key], state[key], atol=0, rtol=0)
    np.testing.assert_equal(observed["numpy"], state["numpy"])
    for key in ("updates", "next_episode", "random", "phase", "history_run", "partial"):
        if observed[key] != state[key]:
            raise Refused(f"P3 cold restored trainer field mismatch: {key}")
    if resumed["frame_sha256"] != expected["frame_sha256"]:
        raise Refused("P3 cold restored next observations differ")
    for left_worker, right_worker in zip(observed["workers"], state["workers"], strict=True):
        for left, right in zip(left_worker["lanes"], right_worker["lanes"], strict=True):
            for key in ("history", "actions", "history_identity"):
                if left[key] != right[key]:
                    raise Refused(f"P3 cold restored lane mismatch: {key}")
            if state_hash(pickle.loads(left["env"]).state) != state_hash(
                pickle.loads(right["env"]).state
            ):
                raise Refused("P3 cold restored native game state differs")


def qualify_parent_parity(lease: Deadline) -> dict[str, Any]:
    """Exercise each original parent loader and the seven real opponents on both disks."""
    rows = []
    for cold in (False, True):
        assets = asset_set(cold)
        for parent, name in enumerate(spec.PARENTS):
            lease.check()
            scene = assets.bind(spec.training_scene(8 + parent, parent, Q))
            history_lane = HistoryLane(assets.experts, scene)
            original = assets.load_parent(parent)
            frame = history_lane.frame()
            original_frame = Lane.frame(history_lane)
            np.testing.assert_array_equal(frame["mask"], original_frame["mask"])
            entities = torch.from_numpy(original_frame["entities"])[None]
            padding = torch.from_numpy(original_frame["padding"])[None]
            history = torch.from_numpy(frame["history"])[None]
            mask = torch.from_numpy(frame["mask"])[None]
            receipt = {"parent": name, "cold": cold, "warm_start_arms": []}
            with torch.inference_mode():
                old_logits, old_value = original(entities, padding)
                for arm in spec.ARMS:
                    new = HistoryModel(arm)
                    new.load_parent(original.state_dict())
                    new_logits, new_value = new(entities, padding, history)
                    torch.testing.assert_close(new_logits, old_logits, atol=1e-5, rtol=1e-5)
                    torch.testing.assert_close(new_value, old_value, atol=1e-5, rtol=1e-5)
                    torch.testing.assert_close(
                        new_logits.masked_fill(~mask, -torch.inf).argmax(),
                        old_logits.masked_fill(~mask, -torch.inf).argmax(),
                    )
                    receipt["warm_start_arms"].append(arm)
            rows.append(receipt)
    # Instantiate the complete original train roster even when a fixed warm-up scene
    # covers only a subset, then run action selection through both expert backends.
    for cold in (False, True):
        assets = asset_set(cold)
        for name in (*generalist_spec.E, *generalist_spec.M):
            lease.check()
            scene = spec.evaluation_scene(Q, "D1", 0, 3)
            scene["opponents"] = [name] * 3
            HistoryLane(assets.experts, scene)
    return {"status": "PASS", "checks": rows, "timing": _profile_decisions(lease)}


def _profile_decisions(lease: Deadline) -> dict[str, Any]:
    """Time old and history decision paths at identical real, replay-verified positions."""
    assets = asset_set()
    scene = assets.bind(spec.evaluation_scene(Q, "D1", 0, 0))
    lane = HistoryLane(assets.experts, scene)
    original = assets.load_parent(0)
    candidate = HistoryModel("B")
    candidate.load_parent(original.state_dict())
    old_timing, new_timing = [], []
    with torch.inference_mode():
        while not lane.env.done:
            lease.check()
            start = time.perf_counter()
            old = Lane.frame(lane)
            states = torch.from_numpy(old["entities"])[None], torch.from_numpy(old["padding"])[None]
            old_logits, _ = original(*states)
            old_action = (
                old_logits[0].masked_fill(~torch.from_numpy(old["mask"]), -torch.inf).argmax()
            )
            old_timing.append(time.perf_counter() - start)
            start = time.perf_counter()
            new = lane.frame()
            state = tuple(
                torch.from_numpy(new[key])[None] for key in ("entities", "padding", "history")
            )
            new_logits, _ = candidate(*state)
            new_action = (
                new_logits[0].masked_fill(~torch.from_numpy(new["mask"]), -torch.inf).argmax()
            )
            new_timing.append(time.perf_counter() - start)
            if old_action.item() != new_action.item():
                raise Refused("P3 paired timing trajectories have divergent initial actions")
            lane.transition(int(old_action))
    game = lane.result()
    median, p95 = (50, 95)
    old_ms: npt.NDArray[np.float64] = np.percentile(
        np.asarray(old_timing[4:]) * 1000, (median, p95)
    )
    new_ms: npt.NDArray[np.float64] = np.percentile(
        np.asarray(new_timing[4:]) * 1000, (median, p95)
    )
    return {
        "state_hash": game["state_hash"],
        "decisions": len(old_timing) - 4,
        "old_p50_p95_ms": old_ms.tolist(),
        "history_p50_p95_ms": new_ms.tolist(),
        "p95_relative_increase": float(new_ms[1] / old_ms[1] - 1),
    }


def _ppo_update(
    store: Receipts,
    row: dict[str, Any],
    domain: str,
    attempt: str,
    lease: Deadline,
    save: Deadline,
    *,
    cold: bool = False,
    saved: dict[str, Any] | None = None,
    interrupt: Callable[[str, int, HistoryTrainer], None] | None = None,
) -> dict[str, Any]:
    stage = "train" if domain == TRAIN else "qualification"
    key = unit_key(row)
    checkpoint = f"attempt_snapshots/{attempt}"
    arm, parent = row.get("arm", "B"), row.get("parent", 0)

    expected = (*run_identity(asset_set(cold), arm, parent, domain), row.get("update", 1))
    dual_json(f"physical/{stage}/{attempt}.json", {"unit": key, "identity": list(expected[:5])})

    def reserve(identity: tuple[Any, ...]) -> None:
        lease.check()
        if identity != expected:
            raise Refused("P3 checkpoint update differs from reserved unit")

    def progress(state: dict[str, Any], tag: str) -> None:
        if tag == "INTERRUPTED":
            store.publish(checkpoint, row, state, save.check)

    trainer = HistoryTrainer(
        asset_set(cold), arm, parent, domain=domain, device="cuda", saved=saved
    )

    def interrupt_at(stage: str, index: int) -> None:
        if interrupt is not None:
            interrupt(stage, index, trainer)

    try:
        result = trainer.training_update(
            lease, reserve=reserve, progress=progress, interrupt=interrupt_at
        )
        state = trainer.snapshot()
        if result["optimizer_steps"] != 32 or result["samples"] != state["updates"] * 2048:
            raise Refused("P3 learner rows or physical optimizer count differ")
        if arm == "A" and bool(trainer.model.history_projection.weight.any()):
            raise Refused("P3 zero-history control projection changed")
        return {
            "state": state,
            "result": result,
            "frame_sha256": transition_trace(trainer.frames),
            "duration_seconds": result["seconds"],
            "endpoint": trainer.endpoint()
            if domain == TRAIN and state["updates"] == spec.MIDTERM_UPDATES
            else None,
        }
    finally:
        try:
            dual_json(
                f"physical_metrics/{stage}/{attempt}.json",
                {
                    "optimizer_step_calls": getattr(trainer, "optimizer_step_calls", 0),
                    "optimizer_steps_completed": getattr(trainer, "optimizer_steps_completed", 0),
                    "next_episode_cursor": trainer.next_episode,
                },
            )
        finally:
            trainer.close()


def qualify(
    store: Receipts, row: dict[str, Any], attempt: str, lease: Deadline, save: Deadline
) -> dict[str, Any]:
    unit = row["unit"]
    if unit == "warm":
        return qualify_parent_parity(lease)
    if unit in spec.ARMS:
        result = _ppo_update(store, {**row, "arm": unit}, Q, attempt, lease, save)
        report = result["result"]
        if unit == "B" and not (
            report["parameter_gradient_max"]["history_projection.weight"] > 0
            and bool(result["state"]["model"]["history_projection.weight"].any())
        ):
            raise Refused("P3 real history has no gradient or parameter movement")
        return {"status": "PASS", **result}
    raise Refused("cold comparison requires separate interrupt and resume processes")


def _interrupt_unit(
    store: Receipts, row: dict[str, Any], attempt: str, lease: Deadline, save: Deadline
) -> dict[str, Any]:
    unit = row["unit"]

    def interrupt(stage: str, index: int, trainer: HistoryTrainer) -> None:
        if stage != unit:
            return
        if (unit == "collection" and any(frame["micro_index"] > 0 for frame in trainer.frames)) or (
            unit == "optimization" and index == 1
        ):
            raise InjectedInterruption(f"P3 qualification interruption: {unit}")

    try:
        _ppo_update(store, row, Q, attempt, lease, save, interrupt=interrupt)
    except InjectedInterruption:
        reference = store.reference(f"attempt_snapshots/{attempt}", row)
        return {
            "status": "INTERRUPTED_AS_PLANNED",
            "attempt": attempt,
            "sha256": reference["sha256"],
        }
    raise Refused("registered P3 fault never fired")


def _resume_unit(
    store: Receipts, row: dict[str, Any], attempt: str, lease: Deadline, save: Deadline
) -> dict[str, Any]:
    failed = store.load(f"{unit_key(row)}/fault", row, cold=True)
    key = f"attempt_snapshots/{failed['attempt']}"
    if store.reference(key, row, cold=True)["sha256"] != failed["sha256"]:
        raise Refused("P3 cold fault checkpoint identity changed")
    saved = store.load(key, row, cold=True)
    resumed = _ppo_update(store, row, Q, attempt, lease, save, cold=True, saved=saved)
    expected = store.load(unit_key(BY), BY, cold=True)
    if resumed["result"]["trace_sha256"] != expected["result"]["trace_sha256"]:
        raise Refused("P3 cold restored actions, history, masks or replay differ")
    _close_state(resumed, expected)
    return {
        "status": "PASS",
        "fault_sha256": failed["sha256"],
        "result_trace_sha256": resumed["result"]["trace_sha256"],
        "next_frame_sha256": resumed["frame_sha256"],
        "duration_seconds": resumed["duration_seconds"],
    }


def _training(
    store: Receipts, row: dict[str, Any], attempt: str, lease: Deadline, save: Deadline
) -> dict[str, Any]:
    prior_row = {**row, "update": row["update"] - 1}
    previous = store.load(unit_key(prior_row), prior_row)["state"] if row["update"] > 1 else None
    return _ppo_update(store, row, TRAIN, attempt, lease, save, saved=previous)


def _endpoint(store: Receipts, row: dict[str, Any]) -> dict[str, Any]:
    training = {**row, "stage": "train"}
    result = store.load(unit_key(training), training)["endpoint"]
    if not result or result["updates"] != spec.MIDTERM_UPDATES:
        raise Refused("P3 final update lacks its fixed endpoint")
    return cast(dict[str, Any], result)


def _evaluation(
    store: Receipts, row: dict[str, Any], attempt: str, lease: Deadline
) -> dict[str, Any]:
    stage, table, index, arm, parent = (
        row["stage"],
        row["table"],
        row["index"],
        row["arm"],
        row["parent"],
    )
    split = DEV if stage == "dev" else Q
    endpoint = None
    if stage == "dev" and arm != "P":
        ref = {"stage": "endpoint", "arm": arm, "parent": parent, "update": spec.MIDTERM_UPDATES}
        endpoint = store.reference(unit_key(ref), ref)

    def reserve(identity: tuple[Any, ...]) -> None:
        lease.check()
        dual_json(f"physical/{stage}/{attempt}_{identity[-1]}.json", {"identity": list(identity)})

    start = time.perf_counter()
    result = evaluate_block(
        asset_set(cold=stage == "q_eval"),
        split,
        table,
        index,
        arm,
        parent,
        check=lease.check,
        reserve=reserve,
        endpoint=endpoint,
    )
    return {**result, "duration_seconds": time.perf_counter() - start}


def execute(
    store: Receipts,
    row: dict[str, Any],
    attempt: str,
    lease: Deadline,
    save: Deadline,
    *,
    mode: str,
) -> dict[str, Any]:
    lease.check()
    resource_guard()
    configure()
    key, stage = unit_key(row), row["stage"]
    if mode == "fault":
        result = _interrupt_unit(store, row, attempt, lease, save)
        key += "/fault"
    elif mode == "resume":
        result = _resume_unit(store, row, attempt, lease, save)
    elif stage == "qualification":
        result = qualify(store, row, attempt, lease, save)
    elif stage == "train":
        result = _training(store, row, attempt, lease, save)
    elif stage == "endpoint":
        result = _endpoint(store, row)
    else:
        result = _evaluation(store, row, attempt, lease)
    return cast(dict[str, Any], store.publish(key, row, result, save.check))
