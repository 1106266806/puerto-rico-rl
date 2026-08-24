"""Versioned observation adapters."""

from typing import Any

from puerto_rico.core.enums import InformationMode
from puerto_rico.core.model import GameState
from puerto_rico.core.visibility import serialize_view

OBSERVATION_SCHEMA_VERSION = 1


def observe(state: GameState, player_id: int) -> dict[str, Any]:
    """Return the default rules-visible observation for one player."""

    result = serialize_view(state, player_id, InformationMode.RULES_VISIBLE)
    result["observation_schema_version"] = OBSERVATION_SCHEMA_VERSION
    return result
