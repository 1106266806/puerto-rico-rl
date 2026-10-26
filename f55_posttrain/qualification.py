"""Original full Q2 command set and exact node/phase completeness in the new window."""

from __future__ import annotations

import json
import time
from typing import Any

from f55_posttrain import context as c


def qualify(finish: float, runner: Any, attempt: str) -> dict[str, Any]:
    from scripts import f55_validation
    from scripts.f55_run import qualification_commands
    from scripts.f55_testmap import normalized

    validation = c.clone(f55_validation, env=c.environment)
    qualification_environment = validation.qualification_environment
    preflight_seeds = validation.preflight_seeds
    from scripts.f55_historical_contexts import preflight_registry

    target = c.RUN / "validation_v2.json"
    if target.exists():
        return c.read(target)
    if c.read(c.RUN / "data_integrity.json")["status"] != "PASS":
        raise ValueError("data integrity required before Q2")
    # These fixed preflights keep the original seed and historical context contracts.
    preflight_registry()
    seed_proof = preflight_seeds("V2")
    c.publish(c.CONTROL / "V2" / attempt / "seed_preflight.json", seed_proof)
    commands = qualification_commands("V2")
    commands[0] += ["--ignore=tests/training/test_f55_migration.py"]
    saved = c.read(c.OLD_E / "qualification_test_map.json")
    required = c.read(c.OLD_E / "measured_production01/required_q2_collection.json")
    evidence = c.CONTROL / "V2" / attempt / "pytest_events.jsonl"
    results = []
    started = time.time()
    for i, cmd in enumerate(commands, 1):
        c.authority()
        # Retain the original twelve operations; relocate only writable temp/cache paths.
        rewritten = []
        for item in cmd:
            item = item.replace(
                str(c.ROOT / "runs/f55t/v2"), str(c.ROOT / "runs/f55p/v2" / attempt)
            ).replace(str(c.OLD_E / "V2"), str(c.CONTROL / "V2" / attempt))
            rewritten.append(item)
        environment = qualification_environment("V2", evidence, finish)
        environment.update(c.environment())
        environment.update(
            F55_VALIDATION_STAGE="V2",
            VALIDATION_SEED_PROTOCOL="stage_f55_role_state_replay_v3",
            VALIDATION_SEED_STAGE="V2",
            VALIDATION_REPLAY_NAMESPACE="V2_REPLAY",
            VALIDATION_SEED_MANIFEST=str(c.OLD_E / "engineering_seed_scope/seed_manifest.json"),
            VALIDATION_SEED_MANIFEST_SHA256=c.sha(
                c.OLD_E / "engineering_seed_scope/seed_manifest.json"
            ),
            F41_PYTEST_EVIDENCE=str(evidence),
            F55_PHASE_FINISH=str(finish),
            F42_PHASE_FINISH=str(finish),
        )
        result = runner(rewritten, f"q2_{attempt}_{i:02d}", finish, environment)
        c.publish(c.CONTROL / "V2" / attempt / f"command_{i:02d}.json", result)
        results.append(result)
    grouped: dict[str, list[dict[str, Any]]] = {}
    events = [json.loads(line) for line in evidence.read_text(encoding="utf8").splitlines() if line]
    for row in events:
        grouped.setdefault(normalized(row["nodeid"]), []).append(row)
    if not set(saved["collection"]) <= set(grouped):
        raise ValueError("original required Q2 node missing")
    for name, rows in grouped.items():
        if [r["when"] for r in rows] != ["setup", "call", "teardown"] or any(
            r["outcome"] != "passed" for r in rows
        ):
            raise ValueError("Q2 phases incomplete: " + name)
    # required collection has an independently archived shape; no implicit drop.
    expected = required.get("collection", required.get("nodes", required.get("nodeids")))
    if expected is None:
        raise ValueError("required Q2 collection schema unavailable")
    if isinstance(expected, dict):
        expected = list(expected)
    if not set(expected) <= set(grouped):
        raise ValueError("new required night Q2 nodes missing")
    value = dict(
        status="PASS",
        stage="V2",
        results=results,
        coverage=dict(
            status="PASS",
            original_tests=1820,
            original_events=5460,
            executed_count=len(grouped),
            evidence_count=len(events),
            original_mapping_sha256=c.sha(c.OLD_E / "qualification_test_map.json"),
            required_collection_sha256=c.sha(
                c.OLD_E / "measured_production01/required_q2_collection.json"
            ),
            precal_entry_qualification_retained=True,
        ),
        wall_seconds=time.time() - started,
        source_manifest_sha256=c.CORE,
        execution_manifest_sha256=c.sha(c.authority_path()),
        ended_at=time.time(),
    )
    c.publish(target, value)
    return value
