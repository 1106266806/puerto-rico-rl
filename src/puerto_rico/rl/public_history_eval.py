"""Replay-verified, bounded evaluation units for the P3 matched policies."""

from __future__ import annotations

import gzip
import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any

import torch
from experiment_ops.core import checked

from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.public_history import CONTRACT
from puerto_rico.rl.public_history_runtime import Assets, HistoryLane, HistoryModel, run_identity


def _policy(
    assets: Assets, arm: str, parent: int, split: str, endpoint: dict[str, str] | None
) -> tuple[HistoryModel, str]:
    if arm not in spec.CONDITIONS or parent not in range(3):
        raise ValueError("unknown P3 evaluation condition")
    digests = assets.identity()
    with torch.random.fork_rng(devices=[]):
        model = HistoryModel(arm).cpu()
    if arm == "P" or split in ("qualification", "midterm_qualification"):
        if endpoint is not None:
            raise ValueError("P3 parent/qualification evaluation uses the original weights")
        model.load_parent(assets.load_parent(parent).state_dict())
        return model.eval().requires_grad_(False), digests[parent]

    if endpoint is None:
        raise ValueError("P3 evaluation requires a fixed endpoint reference")
    digest = endpoint["sha256"]
    path = checked(Path(endpoint["path"]), digest)
    with gzip.open(path, "rb") as stream:
        payload = pickle.load(stream)
    train = "midterm_train" if split == "midterm_dev" else "train"
    updates = spec.MIDTERM_UPDATES if split == "midterm_dev" else spec.UPDATES
    if (
        not isinstance(payload, dict)
        or payload.get("history_run") != run_identity(assets, arm, parent, train)
        or payload.get("updates") != updates
    ):
        raise ValueError("P3 evaluation endpoint identity or fixed update differs")
    model.load_state_dict(payload["model"], strict=True)
    if not all(bool(torch.isfinite(value).all()) for value in model.state_dict().values()):
        raise FloatingPointError("nonfinite P3 evaluation weights")
    if arm == "A" and bool(model.history_projection.weight.any()):
        raise ValueError("P3 control projection must remain zero")
    return model.eval().requires_grad_(False), digest


def play_game(
    assets: Assets, scene: dict[str, Any], model: HistoryModel, check: Callable[[], None]
) -> dict[str, Any]:
    """Run one CPU game with the fixed H_role action selection and verified replay."""
    check()
    lane = HistoryLane(assets.experts, assets.bind(scene))
    rng = torch.Generator(device="cpu").manual_seed(
        spec.seed("focal", scene["stream"], scene["table"], scene["episode"], scene["seat"])
    )
    with torch.inference_mode():
        while not lane.env.done:
            check()
            frame = lane.frame()
            logits, _ = model(
                torch.from_numpy(frame["entities"])[None],
                torch.from_numpy(frame["padding"])[None],
                torch.from_numpy(frame["history"])[None],
            )
            masked = logits[0].masked_fill(~torch.from_numpy(frame["mask"]), -torch.inf)
            if frame["decision"] == "choose_role":
                action = int(torch.multinomial(masked.softmax(dim=0), 1, generator=rng))
            else:
                action = int(masked.argmax())
            lane.transition(action)
    game = lane.result()
    # Emit the registered logical seats, not machine-local parent file paths.
    return {**game, "spec": scene}


def evaluate_block(
    assets: Assets,
    split: str,
    table: str,
    index: int,
    arm: str,
    parent: int,
    *,
    check: Callable[[], None],
    reserve: Callable[[tuple[str, str, int, str, int, int]], None],
    endpoint: dict[str, str] | None = None,
    holdout: tuple[str, str] | None = None,
    admit_test: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Evaluate all four seats under a caller-owned lease and physical-attempt ledger."""
    if split == "test":
        if admit_test is None:
            raise ValueError("P3 TEST requires the verified DEV and holdout admission")
        admit_test()
    check()
    scenes = [spec.evaluation_scene(split, table, index, seat, holdout) for seat in range(4)]
    model, digest = _policy(assets, arm, parent, split, endpoint)
    games = []
    for seat, scene in enumerate(scenes):
        check()
        reserve((split, table, index, arm, parent, seat))
        games.append(play_game(assets, scene, model, check))
    return {
        "status": "PASS",
        "contract": CONTRACT,
        "split": split,
        "mode": "H_role",
        "table": table,
        "index": index,
        "arm": arm,
        "parent": parent,
        "model_sha256": digest,
        "games": games,
    }
