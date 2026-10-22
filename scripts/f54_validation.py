"""One complete qualification environment for contracts and full acceptance."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from tests.training.validation_seeds import resolve_replay_seed

from scripts.f54_context import ENGINEERING, PROTOCOL, WORKSPACE, read
from scripts.f54_protocol import env, sha


def qualification_environment(stage: str, evidence: Path, finish: float) -> dict[str, str]:
    if stage not in {"V1", "V2", "TARGETED"}:
        raise ValueError("unknown qualification stage")
    manifest = ENGINEERING / "engineering_seed_scope/seed_manifest.json"
    result = env()
    result.update(
        F54_PHASE_FINISH=str(finish),
        F42_PHASE_FINISH=str(finish),
        F54_VALIDATION_STAGE=stage,
        VALIDATION_SEED_PROTOCOL=PROTOCOL,
        VALIDATION_SEED_STAGE=stage,
        VALIDATION_REPLAY_NAMESPACE=stage + "_REPLAY",
        VALIDATION_SEED_MANIFEST=str(manifest),
        VALIDATION_SEED_MANIFEST_SHA256=sha(manifest),
        F41_PYTEST_EVIDENCE=str(evidence),
    )
    return result


def seed_consumers() -> list[dict[str, Any]]:
    result = []
    for path in sorted((WORKSPACE / "tests").rglob("*.py")):
        if path.name == "validation_seeds.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "replay_seed"
            ):
                if node.args or any(k.arg != "offset" for k in node.keywords):
                    raise ValueError(f"unsupported seed call: {path}:{node.lineno}")
                offsets = [k.value for k in node.keywords]
                if offsets and (
                    not isinstance(offsets[0], ast.Constant) or type(offsets[0].value) is not int
                ):
                    raise ValueError(f"nonconstant seed offset: {path}:{node.lineno}")
                result.append(
                    dict(
                        path=path.relative_to(WORKSPACE).as_posix(),
                        line=node.lineno,
                        offset=(
                            offsets[0].value
                            if offsets and isinstance(offsets[0], ast.Constant)
                            else 0
                        ),
                    )
                )
    if not result:
        raise ValueError("no replay seed consumers found")
    return result


def preflight_seeds(stage: str) -> dict[str, Any]:
    environment = qualification_environment(stage, ENGINEERING / stage / "pytest_events.jsonl", 0)
    consumers = seed_consumers()
    offsets = sorted({0, 1, *(r["offset"] for r in consumers)})
    resolved = {str(n): resolve_replay_seed(environment, n) for n in offsets}
    manifest = read(Path(environment["VALIDATION_SEED_MANIFEST"]))
    for name in ("RANDOM", "REPLAY", "EVAL", "INSTRUMENT_s0", "INSTRUMENT_s1", "INSTRUMENT_s2"):
        item = manifest["namespaces"].get(stage + "_" + name)
        if (
            not isinstance(item, dict)
            or any(type(item.get(k)) is not int for k in ("base", "count", "stride"))
            or item["base"] < 0
            or item["count"] <= 0
            or item["stride"] <= 0
        ):
            raise ValueError(f"invalid required engineering namespace: {stage}_{name}")
    return dict(
        status="PASS",
        stage=stage,
        manifest_sha256=environment["VALIDATION_SEED_MANIFEST_SHA256"],
        consumers=consumers,
        resolved_offsets=resolved,
    )
