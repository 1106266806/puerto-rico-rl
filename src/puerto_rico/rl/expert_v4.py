"""Stage F.1 cross-round Expert Bot v4 registry.

The public labels are ``SLD_v3``, ``QB_v3`` and ``HHE_v3``.  The suffix is a
strategy-version change from the frozen Prompt 15 ``*_v2`` labels; the module
keeps the two registries separate so an old benchmark or checkpoint can never
silently load the new behavior.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from itertools import permutations
from typing import Any

from puerto_rico.bots.base import Policy
from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBotV4,
    QuarryBuildingBotV4,
    SingleLuxuryDiversifiedBotV4,
)

EXPERT_POOL_V4_VERSION = "expert_pool_v4"
EXPERT_BOT_VERSION = "v4"
EXPERT_BOT_LABELS: tuple[str, ...] = ("SLD_v3", "QB_v3", "HHE_v3")
EXPERT_POOL_SOURCE_COMMIT = "stage-f1-working-tree"


@dataclass(frozen=True, slots=True)
class ExpertBotSpec:
    """Immutable identity and explainable plan metadata for one v4 bot."""

    label: str
    strategy_id: str
    version: str
    factory: Callable[[], Policy]
    primary_plan: str
    plan_b: str
    endgame_policy: str
    abort_conditions: tuple[str, ...]

    @property
    def config_hash(self) -> str:
        payload = {
            "label": self.label,
            "strategy_id": self.strategy_id,
            "version": self.version,
            "primary_plan": self.primary_plan,
            "plan_b": self.plan_b,
            "endgame_policy": self.endgame_policy,
            "abort_conditions": list(self.abort_conditions),
        }
        return (
            sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8"))
            .hexdigest()
            .upper()
        )

    def create(self) -> Policy:
        return self.factory()

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "strategy_id": self.strategy_id,
            "version": self.version,
            "class": self.factory.__name__,
            "primary_plan": self.primary_plan,
            "plan_b": self.plan_b,
            "endgame_policy": self.endgame_policy,
            "abort_conditions": list(self.abort_conditions),
            "config_hash": self.config_hash,
        }


EXPERT_POOL_V4: dict[str, ExpertBotSpec] = {
    "SLD_v3": ExpertBotSpec(
        label="SLD_v3",
        strategy_id="SLD_v3",
        version=EXPERT_BOT_VERSION,
        factory=SingleLuxuryDiversifiedBotV4,
        primary_plan=SingleLuxuryDiversifiedBotV4.primary_plan,
        plan_b=SingleLuxuryDiversifiedBotV4.plan_b,
        endgame_policy=SingleLuxuryDiversifiedBotV4.endgame_policy,
        abort_conditions=SingleLuxuryDiversifiedBotV4.abort_conditions,
    ),
    "QB_v3": ExpertBotSpec(
        label="QB_v3",
        strategy_id="QB_v3",
        version=EXPERT_BOT_VERSION,
        factory=QuarryBuildingBotV4,
        primary_plan=QuarryBuildingBotV4.primary_plan,
        plan_b=QuarryBuildingBotV4.plan_b,
        endgame_policy=QuarryBuildingBotV4.endgame_policy,
        abort_conditions=QuarryBuildingBotV4.abort_conditions,
    ),
    "HHE_v3": ExpertBotSpec(
        label="HHE_v3",
        strategy_id="HHE_v3",
        version=EXPERT_BOT_VERSION,
        factory=HaciendaHospiceExpansionBotV4,
        primary_plan=HaciendaHospiceExpansionBotV4.primary_plan,
        plan_b=HaciendaHospiceExpansionBotV4.plan_b,
        endgame_policy=HaciendaHospiceExpansionBotV4.endgame_policy,
        abort_conditions=HaciendaHospiceExpansionBotV4.abort_conditions,
    ),
}


def expert_pool_v4_manifest(*, source_commit: str = EXPERT_POOL_SOURCE_COMMIT) -> dict[str, Any]:
    """Return a stable manifest; formal training remains disabled in F.1."""

    payload: dict[str, Any] = {
        "pool": EXPERT_POOL_V4_VERSION,
        "bot_version": EXPERT_BOT_VERSION,
        "source_commit": source_commit,
        "labels": list(EXPERT_BOT_LABELS),
        "formal_training_enabled": False,
        "track_a_opponent_pool_enabled": False,
        "bots": [EXPERT_POOL_V4[label].to_dict() for label in EXPERT_BOT_LABELS],
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    payload["registry_hash"] = sha256(encoded).hexdigest().upper()
    return payload


def validate_expert_pool_v4_registry() -> dict[str, Any]:
    """Validate version identity, class uniqueness and isolation flags."""

    errors: list[str] = []
    classes: set[str] = set()
    for label in EXPERT_BOT_LABELS:
        spec = EXPERT_POOL_V4.get(label)
        if spec is None:
            errors.append(f"missing registry entry: {label}")
            continue
        bot = spec.create()
        if getattr(bot, "strategy_id", None) != label:
            errors.append(f"{label} strategy_id mismatch")
        if getattr(bot, "version", None) != EXPERT_BOT_VERSION:
            errors.append(f"{label} version mismatch")
        if spec.factory.__name__ in classes:
            errors.append(f"duplicate factory class: {spec.factory.__name__}")
        classes.add(spec.factory.__name__)
        if len(spec.config_hash) != 64:
            errors.append(f"{label} config hash malformed")
    manifest = expert_pool_v4_manifest()
    if manifest["formal_training_enabled"] or manifest["track_a_opponent_pool_enabled"]:
        errors.append("v4 Expert Bot pool must remain isolated during F.1")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "pool": EXPERT_POOL_V4_VERSION,
        "labels": list(EXPERT_BOT_LABELS),
        "registry_hash": manifest["registry_hash"],
        "formal_training_enabled": False,
        "track_a_opponent_pool_enabled": False,
    }


def expert_bot_for_label(label: str) -> Policy:
    """Create one exact v4 bot and reject v2 aliases."""

    try:
        return EXPERT_POOL_V4[label].create()
    except KeyError as exc:
        raise ValueError(f"unknown Expert Bot v4 label {label!r}") from exc


def unique_assignments(labels: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Return deterministic unique seat assignments."""

    return tuple(sorted({tuple(item) for item in permutations(labels)}))


CALIBRATION_SUITES: tuple[str, ...] = (
    "sld_vs_rrr",
    "sld_vs_sss",
    "qb_vs_rrr",
    "qb_vs_sss",
    "hhe_vs_rrr",
    "hhe_vs_sss",
    "sld_qb_hhe_r",
    "sld_qb_hhe_s",
    "sld_qb_hhe_d0",
)


def calibration_assignments(suite: str) -> tuple[tuple[str, ...], ...]:
    """Return balanced assignments for the v4 behavior benchmark."""

    single = {
        "sld_vs_rrr": "SLD_v3",
        "sld_vs_sss": "SLD_v3",
        "qb_vs_rrr": "QB_v3",
        "qb_vs_sss": "QB_v3",
        "hhe_vs_rrr": "HHE_v3",
        "hhe_vs_sss": "HHE_v3",
    }
    if suite in single:
        opponents = ("R", "R", "R") if suite.endswith("rrr") else ("StrategicHeuristicBot",) * 3
        return unique_assignments((single[suite], *opponents))
    mixed = {
        "sld_qb_hhe_r": ("SLD_v3", "QB_v3", "HHE_v3", "R"),
        "sld_qb_hhe_s": ("SLD_v3", "QB_v3", "HHE_v3", "StrategicHeuristicBot"),
        "sld_qb_hhe_d0": ("SLD_v3", "QB_v3", "HHE_v3", "D0"),
    }
    if suite in mixed:
        return unique_assignments(mixed[suite])
    raise ValueError(f"unknown Expert Bot v4 calibration suite {suite!r}")


__all__ = [
    "CALIBRATION_SUITES",
    "EXPERT_BOT_LABELS",
    "EXPERT_BOT_VERSION",
    "EXPERT_POOL_SOURCE_COMMIT",
    "EXPERT_POOL_V4",
    "EXPERT_POOL_V4_VERSION",
    "ExpertBotSpec",
    "calibration_assignments",
    "expert_bot_for_label",
    "expert_pool_v4_manifest",
    "unique_assignments",
    "validate_expert_pool_v4_registry",
]
