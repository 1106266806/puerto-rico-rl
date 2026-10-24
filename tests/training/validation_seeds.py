"""SHA-bound replay seeds with explicit new-protocol namespace bindings."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

BINDING_KEYS = (
    "VALIDATION_SEED_PROTOCOL",
    "VALIDATION_SEED_STAGE",
    "VALIDATION_REPLAY_NAMESPACE",
)
F50_PROTOCOL = "stage_f50_seed_binding_repair_and_reaudit_v1"
F55_PROTOCOL = "stage_f55_role_state_replay_v2"
F54_PROTOCOL = "stage_f54_existing_data_reaudit_v1"
F53_PROTOCOL = "stage_f53_ready_barrier_execution_preflight_v1"
F52_PROTOCOL = "stage_f52_spawn_provenance_repair_and_reaudit_v1"
F51_PROTOCOL = "stage_f51_historical_context_preflight_and_reaudit_v1"
STAGES = {"TARGETED", "V1", "V2"}
MAX_REPLAY_SEED = 2**32 - 1


def resolve_replay_seed(environment: Mapping[str, str], offset: int = 0) -> int:
    """Resolve a registered index; new bindings are all-or-nothing and fail closed."""
    if type(offset) is not int or offset < 0:
        raise ValueError("invalid replay seed offset")
    explicit = any(key in environment for key in BINDING_KEYS)
    if (
        any(
            environment.get(k) is not None
            for k in (
                "F50_CONTEXT",
                "F51_CONTEXT",
                "F52_CONTEXT",
                "F53_CONTEXT",
                "F54_CONTEXT",
                "F55_CONTEXT",
            )
        )
        and not explicit
    ):
        raise ValueError("F50 requires explicit validation seed binding")
    locator = environment.get("VALIDATION_SEED_MANIFEST")
    if explicit:
        required = (*BINDING_KEYS, "VALIDATION_SEED_MANIFEST", "VALIDATION_SEED_MANIFEST_SHA256")
        if any(not environment.get(key) for key in required):
            raise ValueError("incomplete explicit validation seed binding")
        protocol = environment[BINDING_KEYS[0]]
        stage = environment[BINDING_KEYS[1]]
        namespace = environment[BINDING_KEYS[2]]
        if (
            protocol
            not in {
                F50_PROTOCOL,
                F51_PROTOCOL,
                F52_PROTOCOL,
                F53_PROTOCOL,
                F54_PROTOCOL,
                F55_PROTOCOL,
            }
            or stage not in STAGES
            or namespace != stage + "_REPLAY"
        ):
            raise ValueError("validation protocol/stage/namespace mismatch")
        if environment.get("F55_CONTEXT") is not None and protocol != F55_PROTOCOL:
            raise ValueError("F55 requires its own protocol binding")
        if environment.get("F54_CONTEXT") is not None and protocol != F54_PROTOCOL:
            raise ValueError("F54 requires its own protocol binding")
        if environment.get("F53_CONTEXT") is not None and protocol != F53_PROTOCOL:
            raise ValueError("F53 requires its own protocol binding")
        if environment.get("F52_CONTEXT") is not None and protocol != F52_PROTOCOL:
            raise ValueError("F52 requires its own protocol binding")
        if environment.get("F51_CONTEXT") is not None and protocol != F51_PROTOCOL:
            raise ValueError("F51 requires its own protocol binding")
        if environment.get("F50_CONTEXT") is not None and protocol != F50_PROTOCOL:
            raise ValueError("F50 requires its own protocol binding")
        if "F42_VALIDATION_STAGE" in environment:
            raise ValueError("legacy validation stage conflicts with explicit binding")
        if any(
            environment.get(key, stage) != stage
            for key in (
                "F50_VALIDATION_STAGE",
                "F51_VALIDATION_STAGE",
                "F52_VALIDATION_STAGE",
                "F53_VALIDATION_STAGE",
                "F54_VALIDATION_STAGE",
                "F55_VALIDATION_STAGE",
            )
        ):
            raise ValueError("execution stage conflicts with explicit binding")
    else:
        stage = environment.get("F42_VALIDATION_STAGE", "G1")
        if stage not in {"G1", "G5", "TARGETED"}:
            raise ValueError("invalid validation stage")
        namespace = stage + "_REPLAY"
    if locator is None:
        from scripts.f42_context import ENGINEERING

        path = ENGINEERING / "engineering_seed_scope/seed_manifest.json"
        payload = path.read_bytes()
    else:
        expected = environment["VALIDATION_SEED_MANIFEST_SHA256"]
        payload = Path(locator).read_bytes()
        if hashlib.sha256(payload).hexdigest().upper() != expected:
            raise ValueError("validation seed manifest changed")
    value: Any = json.loads(payload.decode("utf-8-sig"))
    if explicit and value.get("protocol") != protocol:
        raise ValueError("manifest protocol differs from explicit binding")
    spaces = value.get("namespaces")
    if not isinstance(spaces, dict) or namespace not in spaces:
        raise ValueError(f"validation namespace missing: {namespace}")
    item = spaces[namespace]
    if not isinstance(item, dict):
        raise ValueError("invalid replay seed namespace")
    base = item.get("base")
    if type(base) is not int or base < 0 or (explicit and base > MAX_REPLAY_SEED):
        raise ValueError("invalid replay seed")
    if explicit or offset:
        stride, count = item.get("stride"), item.get("count")
        if type(stride) is not int or stride <= 0 or type(count) is not int or count <= offset:
            raise ValueError("replay seed offset outside registered progression")
        result = base + offset * stride
        if result > MAX_REPLAY_SEED or base + (count - 1) * stride > MAX_REPLAY_SEED:
            raise ValueError("registered replay seed exceeds uint32 range")
        return result
    return base


def replay_seed(offset: int = 0) -> int:
    return resolve_replay_seed(os.environ, offset)
