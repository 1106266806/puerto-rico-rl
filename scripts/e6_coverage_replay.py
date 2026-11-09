"""Prove the action-history prefix of a frozen root without policy inference."""

from __future__ import annotations

import pickle
from typing import Any

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash


def root_prefix(value: dict[str, Any]) -> dict[str, Any]:
    """Locate the exact saved root and verify its original student transition."""
    lane = value["joint"]["lane"]
    before = pickle.loads(lane["env"]).state
    expected = state_hash(before)
    replay = new_game(seed=lane["spec"]["seed"])
    for i, action in enumerate(lane["actions"]):
        if replay.event_sequence > before.event_sequence or replay.game_over:
            break
        if replay.event_sequence == before.event_sequence and state_hash(replay) == expected:
            if action != value["P"]:
                raise ValueError("Root prefix does not lead to the original student action")
            apply_action(replay, action_from_dict(action))
            after = state_hash(replay)
            if after != value["original_post_hash"]:
                raise ValueError("Root prefix original student transition differs")
            return dict(
                prefix_actions=i,
                archived_actions=len(lane["actions"]),
                root_hash=expected,
                original_post_hash=after,
            )
        apply_action(replay, action_from_dict(action))
    raise ValueError("Archived history does not reconstruct the root")


def repair_history(value: dict[str, Any], proof: dict[str, Any]) -> dict[str, Any]:
    """Trim only the separately stored replay list; keep snapshot bytes intact."""
    lane = value["joint"]["lane"]
    if len(lane["actions"]) != proof["archived_actions"]:
        raise ValueError("Archived action count differs from verified history")
    if state_hash(pickle.loads(lane["env"]).state) != proof["root_hash"]:
        raise ValueError("Frozen root differs from verified history")
    if value["original_post_hash"] != proof["original_post_hash"]:
        raise ValueError("Frozen student transition differs from verified history")
    prefix = proof["prefix_actions"]
    if type(prefix) is not int or not 0 <= prefix < len(lane["actions"]):
        raise ValueError("Verified action prefix has an invalid cursor")
    if lane["actions"][prefix] != value["P"]:
        raise ValueError("Verified action prefix leads to another action")
    lane["actions"] = lane["actions"][:prefix]
    return value
