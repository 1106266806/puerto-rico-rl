"""Isolated report formatting; no model, rules, RNG or evaluation dependency."""

import json


def render(summary: dict[str, object]) -> str:
    fence = chr(96) * 3
    return (
        "# F55S post-training continuation outcome\n\n"
        "H remains recommended; F21 default; no promotion.\n\n"
        + fence
        + "json\n"
        + json.dumps(summary, ensure_ascii=False, indent=2)
        + "\n"
        + fence
        + "\n"
    )
