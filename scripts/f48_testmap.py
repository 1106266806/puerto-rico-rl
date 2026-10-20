"""Map every original F46 G1 test to the new-tree qualification collection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from scripts.f48_context import ENGINEERING, ORIGIN_ENGINEERING
from scripts.f48_protocol import publish, sha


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
    from scripts.f48_context import INPUT_ROOT, read

    frozen = read(INPUT_ROOT / "source_manifest.json")["files"]
    original = original_tests({n for n in current if n.split("::")[0] in frozen})
    from scripts.f48_context import PREVIOUS_WORKSPACE

    previous_path = (
        PREVIOUS_WORKSPACE
        / "runs/engineering_validation/stage_f47_f46_repair_and_reaudit/qualification_test_map.json"
    )
    previous = read(previous_path)
    if len(previous["collection"]) != 1303 or not set(previous["collection"]).issubset(current):
        raise ValueError("original F47 1303-test collection missing")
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
    from scripts.f48_context import read

    mapping = read(ENGINEERING / "qualification_test_map.json")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    raw = [r["nodeid"] for r in rows if r["when"] == "call" and r["outcome"] == "passed"]
    explicit = {normalized(n) for n in raw if not n.startswith("::")}
    calls = [
        resolve_event(n, set(mapping["collection"]) - explicit)
        if n.startswith("::")
        else normalized(n)
        for n in raw
    ]
    if (
        len(calls) != len(set(calls))
        or set(calls) != set(mapping["collection"])
        or any(r["outcome"] == "failed" for r in rows)
    ):
        raise ValueError("qualification did not pass exact mapped collection")
    return dict(
        status="PASS",
        historical_count=1134,
        executed_count=len(calls),
        mapping_sha256=sha(ENGINEERING / "qualification_test_map.json"),
    )
