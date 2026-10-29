"""Presentation facts derived from committed public transitions, never rules."""

from typing import Any, cast

from puerto_rico.server.session_journal import json_value


def trading_house_effects(
    before: list[str],
    after: list[str],
    public_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Retain the fourth sold barrel even when that transition clears the house."""
    effects: list[dict[str, Any]] = []
    for event in public_events:
        if event["event_type"] != "good_sold":
            continue
        sold_good = event["good"]
        full_contents = [*before, sold_good]
        cleared = len(full_contents) == 4 and after == []
        if not cleared and after != full_contents:
            # A presentation mismatch must never strand an otherwise valid saved action.
            effects.append(
                {
                    "kind": "DISPLAY_WARNING",
                    "code": "TRADING_TRANSITION_UNVERIFIED",
                    "message": "交易提示无法从已提交前后状态核验",
                    "before": before[:],
                    "after": after[:],
                    "sold_good": sold_good,
                }
            )
            continue
        effects.append(
            {
                "kind": "TRADING_HOUSE",
                "before": before[:],
                "after": after[:],
                "sold_good": sold_good,
                "filled_then_cleared": cleared,
                "cleared": cleared,
                "full_contents": full_contents,
                "actor": event["actor"],
                "doubloons": event["doubloons"],
            }
        )
    if not effects and len(before) == 4 and after == []:
        effects.append(
            {
                "kind": "TRADING_HOUSE",
                "before": before[:],
                "after": [],
                "sold_good": None,
                "filled_then_cleared": False,
                "cleared": True,
                "full_contents": before[:],
            }
        )
    return cast(list[dict[str, Any]], json_value(effects))
