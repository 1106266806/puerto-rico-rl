"""Map every original F46 G1 test to the new-tree qualification collection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, ORIGIN_ENGINEERING
from scripts.f55_protocol import publish, sha


def normalized(nodeid: str) -> str:
    text = nodeid.replace("\\", "/")
    match = re.search(r"(?:^|/)(tests/.*)", text)
    if not match:
        raise ValueError(f"unrecognized test identity: {nodeid}")
    return match.group(1)


def resolve_event(nodeid: str, candidates: set[str]) -> str:
    if not nodeid.startswith("::"):
        return normalized(nodeid)
    matches = [name for name in candidates if name[name.index("::") :] == nodeid]
    if len(matches) != 1:
        raise ValueError(
            f"abbreviated historical identity not uniquely recoverable: {nodeid}: {matches}"
        )
    return matches[0]


def original_tests(candidates: set[str]) -> set[str]:
    path = ORIGIN_ENGINEERING / "G1/pytest_events.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    calls = [r["nodeid"] for r in rows if r["when"] == "call" and r["outcome"] == "passed"]
    log = ORIGIN_ENGINEERING / "commands/G1_01/output.log"
    logged = []
    for line in log.read_text(encoding="utf-8").splitlines():
        if " PASSED [" not in line:
            continue
        identity = line.split(" PASSED [", 1)[0].replace("\\", "/")
        if " <- " in identity:
            short, source = identity.split(" <- ", 1)
            identity = source + short[short.index("::") :]
        logged.append(normalized(identity))
    if len(logged) != len(calls) or len(calls) != 1134:
        raise ValueError("original stdout/event call counts differ")
    for raw, full in zip(calls, logged, strict=True):
        if raw.startswith("::"):
            if full[full.index("::") :] != raw:
                raise ValueError("original stdout/event suffix differs")
        elif normalized(raw) != full:
            raise ValueError("original stdout/event identity differs")
        if full not in candidates:
            raise ValueError(f"original test absent from new frozen collection: {full}")
    items = set(logged)
    if len(items) != 1134:
        raise ValueError(f"original G1 mapped tests: expected=1134 actual={len(items)}")
    return items


def record_collection(nodeids: list[str]) -> dict[str, Any]:
    current = [normalized(n) for n in nodeids]
    from scripts.f55_context import INPUT_ROOT, read

    frozen = read(INPUT_ROOT / "source_manifest.json")["files"]
    original = original_tests({n for n in current if n.split("::")[0] in frozen})
    from scripts.f55_context import PREVIOUS_WORKSPACE

    previous_path = (
        PREVIOUS_WORKSPACE
        / "runs/engineering_validation/stage_f47_f46_repair_and_reaudit/qualification_test_map.json"
    )
    previous = read(previous_path)
    if len(previous["collection"]) != 1303 or not set(previous["collection"]).issubset(current):
        raise ValueError("original F47 1303-test collection missing")
    from scripts.f55_context import WORKSPACE

    old_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f48-session-path-repair")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f48_session_path_repair_and_reaudit"
        / "qualification_test_map.json"
    )
    f48 = read(old_path)
    if len(f48["collection"]) != 1371 or not set(f48["collection"]).issubset(current):
        raise ValueError("F48 1371-test collection missing")
    f49_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f49-fault-isolation-qualification")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f49_fault_isolation_qualification"
        / "qualification_test_map.json"
    )
    f49 = read(f49_path)
    if len(f49["collection"]) != 1400 or not set(f49["collection"]).issubset(current):
        raise ValueError("F49 1400-test collection missing")
    f50_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f50-seed-binding-repair-and-reaudit")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f50_seed_binding_repair_and_reaudit"
        / "qualification_test_map.json"
    )
    f50 = read(f50_path)
    if len(f50["collection"]) != 1475 or not set(f50["collection"]).issubset(current):
        raise ValueError("F50 1475-test collection missing")
    f51_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f51-context-preflight-reaudit")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit"
        / "qualification_test_map.json"
    )
    f51 = read(f51_path)
    if len(f51["collection"]) != 1558 or not set(f51["collection"]).issubset(current):
        raise ValueError("F51 1558-test collection missing")
    f52_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f52-spawn-provenance-repair")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f52_spawn_provenance_repair_and_reaudit"
        / "qualification_test_map.json"
    )
    f52 = read(f52_path)
    if len(f52["collection"]) != 1660 or not set(f52["collection"]).issubset(current):
        raise ValueError("F52 1660-test collection missing")
    f53_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f53-ready-barrier-preflight")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f53_ready_barrier_execution_preflight"
        / "qualification_test_map.json"
    )
    f53 = read(f53_path)
    if len(f53["collection"]) != 1694 or not set(f53["collection"]).issubset(current):
        raise ValueError("F53 1694-test collection missing")
    f54_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f54-existing-data-reaudit")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f54_existing_data_reaudit/qualification_test_map.json"
    )
    f54 = read(f54_path)
    if len(f54["collection"]) != 1755 or not set(f54["collection"]).issubset(current):
        raise ValueError("F54 1755-test collection missing")
    f55_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f55-role-state-replay")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f55_role_state_replay/qualification_test_map.json"
    )
    f55 = read(f55_path)
    if len(f55["collection"]) != 1792 or not set(f55["collection"]).issubset(current):
        raise ValueError("F55 1792-test collection missing")
    f55r_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f55r-admit-cli-recovery")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f55r_admit_cli_recovery/qualification_test_map.json"
    )
    f55r = read(f55r_path)
    if len(f55r["collection"]) != 1808 or not set(f55r["collection"]).issubset(current):
        raise ValueError("F55R 1808-test collection missing")
    if len(current) < 1808:
        raise ValueError("new qualification collection unexpectedly short")
    if len(current) != len(set(current)):
        raise ValueError("duplicate qualification test identities")
    missing = original - set(current)
    if missing:
        raise ValueError(f"historical coverage missing: {sorted(missing)}")
    value = dict(
        status="MAPPED",
        original_count=1134,
        previous_count=1303,
        previous_collection_sha256=sha(previous_path),
        collected_count=len(current),
        original=sorted(original),
        collection=sorted(current),
        abbreviated_identity_method="ORIGINAL_STDOUT_SOURCE_PATH_AND_ORDER_MATCHED_TO_EVENTS",
        original_stdout_sha256=sha(ORIGIN_ENGINEERING / "commands/G1_01/output.log"),
        original_events_sha256=sha(ORIGIN_ENGINEERING / "G1/pytest_events.jsonl"),
    )
    publish(ENGINEERING / "qualification_test_map.json", value)
    return value


def verify_executed(path: Path) -> dict[str, Any]:
    from scripts.f55_context import read

    mapping = read(ENGINEERING / "qualification_test_map.json")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    expected = set(mapping["collection"])
    observed: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        name = normalized(row["nodeid"])
        observed.setdefault(name, []).append(row)
    if set(observed) != expected:
        raise ValueError("executed evidence collection differs")
    for name, events in observed.items():
        if [r["when"] for r in events] != ["setup", "call", "teardown"] or any(
            r["outcome"] != "passed" for r in events
        ):
            raise ValueError(f"incomplete qualification evidence: {name}")
    return dict(
        status="PASS",
        historical_count=1134,
        previous_count=1303,
        f48_count=1371,
        f49_count=1400,
        executed_count=len(observed),
        evidence_count=len(rows),
        mapping_sha256=sha(ENGINEERING / "qualification_test_map.json"),
    )
