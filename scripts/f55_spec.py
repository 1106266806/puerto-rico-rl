"""Frozen F55 single-factor scientific identities; C defaults remain unchanged."""

from __future__ import annotations

from typing import Any

from scripts import stage_f39_f41 as prior

RUN_IDS = tuple(f"s{i}{arm}" for i in range(3) for arm in ("U", "R"))
RUN_SPEC: dict[str, dict[str, Any]] = {
    r: dict(
        replicate=int(r[1]),
        arm=r[2],
        anchor_beta=0.10,
        replay_beta=0.10 if r.endswith("R") else 0.0,
    )
    for r in RUN_IDS
}
WAVES = (RUN_IDS[:4], RUN_IDS[4:])
CONDITIONS = ("H", *RUN_IDS)
PILOT_SAMPLES = 32768
TARGET_SAMPLES = 262144
SEGMENT_SAMPLES = 65536
SAMPLES_PER_UPDATE = 2048


def objective(arm: str) -> dict[str, Any]:
    if arm not in {"U", "R"}:
        raise ValueError("unknown F55 arm")
    return dict(
        prior.objective("C"),
        replay_beta=0.10 if arm == "R" else 0.0,
        replay_scope="INDEPENDENT_H_CHOOSE_ROLE_BANK",
        replay_batch=512,
        replay_sampling="UNIFORM_TABLE_GAME_STATE_WITH_REPLACEMENT",
    )


def curriculum(arm: str) -> Any:
    objective(arm)
    return prior.curriculum("C")


def curriculum_identity(arm: str) -> Any:
    objective(arm)
    return prior.curriculum_identity("C")


def config_for_model(model_id: str, parent: Any) -> Any:
    if model_id not in RUN_SPEC:
        raise ValueError("unknown F55 run")
    return prior.config_for_model(f"s{RUN_SPEC[model_id]['replicate']}C", parent)
