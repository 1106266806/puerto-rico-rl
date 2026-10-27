"""One-controller engineering revision, with real chat responses and original gates."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, checked, publish, read, sha, within
from experiment_ops.native import register, run


def actual_context() -> dict[str, Any]:
    thread = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if not thread:
        raise Refused("actual chat identity unavailable")
    paths = list((Path.home() / ".codex/sessions").rglob(f"*{thread}*.jsonl"))
    if not paths:
        raise Refused("actual rollout unavailable")
    path = max(paths, key=lambda p: p.stat().st_mtime_ns)
    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        offset = max(0, size - 16 * 1024 * 1024)
        stream.seek(offset)
        tail = stream.read()
    contexts = []
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        if row.get("type") == "turn_context":
            contexts.append(row)
    if not contexts:
        raise Refused("actual turn_context absent from complete bounded tail")
    row, payload = contexts[-1], contexts[-1]["payload"]
    effort = payload.get("effort") or payload.get("collaboration_mode", {}).get("settings", {}).get(
        "reasoning_effort"
    )
    tier = payload.get("service_tier")
    if (
        payload.get("model") != "gpt-6.1-sol"
        or effort != "xhigh"
        or tier not in (None, "default", "standard")
    ):
        raise Refused("actual Sol/xhigh/default Standard required; preservation only")
    return {
        "thread_id": thread,
        "turn_id": payload.get("turn_id"),
        "timestamp": row["timestamp"],
        "model": payload["model"],
        "effort": effort,
        "service_tier": tier,
        "tier_interpretation": "default only" if tier is None else tier,
        "rollout": str(path),
        "offset": offset,
        "read_bytes": len(tail),
        "tail_sha256": hashlib.sha256(tail).hexdigest(),
    }


def inventory(roots: list[str]) -> dict[str, str]:
    result = {}
    for name in roots:
        root = Path(name)
        if not root.is_dir():
            raise Refused(f"missing scientific state root: {root}")
        for path in root.rglob("*"):
            if path.is_file():
                if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                    raise Refused("scientific state symlink escape")
                result[str(path.resolve())] = sha(path)
    if not result:
        raise Refused("empty state inventory cannot prove recovery")
    return result


def validate_spec(spec: dict[str, Any]) -> None:
    if spec.get("impact") != "ENGINEERING" or spec.get("isolation_reviewed") is not True:
        raise Refused("NEEDS_ASTRA: major/unknown impact or unreviewed isolation")
    if not spec.get("isolation_reason") or not spec.get("issue_definition"):
        raise Refused("explicit root cause and dependency isolation required")
    evidence = spec["isolation_evidence"]
    checked(Path(evidence["path"]), evidence["sha256"])
    if read(Path(evidence["path"])).get("status") != "PASS":
        raise Refused("dependency isolation evidence did not pass")
    repo = Path(spec["repository"])
    allowed = {str(within(repo, n).resolve()) for n in spec["allowed_files"]}
    if not allowed or not spec["protected_files"] or not spec["scientific_parameters"]:
        raise Refused("complete allowed/protected/parameter identity required")
    for item in spec["protected_files"]:
        path = checked(Path(item["path"]), item["sha256"])
        if str(path.resolve()) in allowed:
            raise Refused("scientific/validator dependency cannot be repairable")
    if not spec.get("resume") or not spec.get("committed_units"):
        raise Refused("explicit complete resume and committed-unit identities required")
    for group in (spec["resume"], spec["committed_units"]):
        for item in group:
            checked(Path(item["path"]), item["sha256"])
    for name in ("gate", "validate", "continue"):
        argv = spec["commands"][name]
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise Refused("registered argv vectors required")


def events(root: Path) -> list[dict[str, Any]]:
    rows = []
    previous: str | None = None
    for index, path in enumerate(sorted((root / "events").glob("*.json"))):
        row = read(path)
        if row["index"] != index or row["previous"] != previous:
            raise Refused("revision event chain corrupted")
        rows.append(row)
        previous = sha(path)
    return rows


def event(root: Path, kind: str, **fields: Any) -> dict[str, Any]:
    rows = events(root)
    value = {
        "index": len(rows),
        "previous": sha(root / "events" / f"{len(rows) - 1:04}.json") if rows else None,
        "kind": kind,
        "at": time.time(),
        **fields,
    }
    publish(root / "events" / f"{len(rows):04}.json", value)
    return value


def history(spec: dict[str, Any], root: Path) -> dict[str, Any]:
    """Explicit inherited stable roots and non-overlapping wall intervals, no reset."""
    item = spec["inherited_history"]
    checked(Path(item["path"]), item["sha256"])
    prior = read(Path(item["path"]))
    counts = dict(prior["attempts_by_issue"])
    if any(type(n) is not int or not 0 <= n <= 10 for n in counts.values()):
        raise Refused("invalid inherited per-issue counts")
    definitions = dict(prior["definitions"])
    issue, definition = spec["issue_id"], spec["issue_definition"]
    if issue in definitions and definitions[issue] != definition:
        raise Refused("stable issue definition changed")
    if definition in definitions.values() and definitions.get(issue) != definition:
        raise Refused("same root cause renamed")
    definitions[issue] = definition
    intervals = list(prior["repair_intervals"])
    for row in events(root):
        if row["kind"] == "ATTEMPT_STARTED":
            counts[issue] = counts.get(issue, 0) + 1
        if row["kind"] == "ATTEMPT_FINISHED":
            intervals.append([row["started_at"], row["at"]])
    merged: list[list[float]] = []
    for start, end in sorted(intervals):
        if end < start:
            raise Refused("invalid historical repair interval")
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    seconds = sum(b - a for a, b in merged)
    return {
        "attempts_by_issue": counts,
        "definitions": definitions,
        "repair_intervals": merged,
        "repair_seconds": seconds,
        "time_risk_90min": seconds >= 5400,
    }


def invariants(spec: dict[str, Any], root: Path) -> None:
    validate_spec(spec)
    start = read(root / "initial_state.json")
    if inventory(spec["state_roots"]) != start["inventory"]:
        raise Refused("NEEDS_ASTRA: complete scientific state changed")
    if spec["scientific_parameters"] != start["scientific_parameters"]:
        raise Refused("NEEDS_ASTRA: scientific parameters changed")


def pending(root: Path) -> list[Path]:
    rows = events(root)
    if rows and rows[-1]["kind"] in {"COMPLETE", "NEEDS_ASTRA", "BLOCKED", "NO_REVISION_REQUIRED"}:
        return []
    return sorted(
        p
        for p in (root / "requests").glob("*/request.json")
        if not (p.parent / "response.json").exists()
    )


def request(spec: dict[str, Any], root: Path, role: str, failure: dict[str, Any]) -> Path:
    invariants(spec, root)
    if pending(root):
        raise Refused("unconsumed request already pending")
    number = len(list((root / "requests").glob("*/request.json")))
    before = {n: sha(within(Path(spec["repository"]), n)) for n in spec["allowed_files"]}
    value = {
        "spec_sha256": sha(root / "spec.json"),
        "role": role,
        "issue_id": spec["issue_id"],
        "failure": failure,
        "before_sha256": before,
        "initial_state_sha256": sha(root / "initial_state.json"),
    }
    path = root / "requests" / f"{number:04}_{role}" / "request.json"
    publish(path, value)
    event(root, "REQUESTED", request=str(path), request_sha256=sha(path), role=role)
    return path


def command(spec: dict[str, Any], root: Path, role: str) -> dict[str, Any]:
    invariants(spec, root)
    result = run(
        spec["commands"][role],
        Path(spec["repository"]),
        root / "commands",
        float(spec["window"]["compute_end"]),
    )
    invariants(spec, root)
    return result


def start(spec: dict[str, Any], root: Path) -> dict[str, Any]:
    validate_spec(spec)
    Deadline(float(spec["window"]["network_end"]))
    if (root / "spec.json").exists() or (root / "events").exists():
        raise Refused("duplicate revision controller/old terminal refused")
    root.mkdir(parents=True, exist_ok=True)
    register(root)
    publish(root / "spec.json", spec)
    publish(
        root / "initial_state.json",
        {
            "inventory": inventory(spec["state_roots"]),
            "scientific_parameters": spec["scientific_parameters"],
        },
    )
    history(spec, root)
    result = command(spec, root, "gate")
    if result["exit_code"] == 0:
        event(root, "NO_REVISION_REQUIRED", gate=result)
        return {"status": "NO_REVISION_REQUIRED"}
    event(root, "ENTRY_FAILED", gate=result)
    path = request(spec, root, "diagnose", result)
    return {"status": "PENDING_AGENT", "request": str(path)}


def respond(root: Path, path: Path, reason: str) -> dict[str, Any]:
    """The main chat claims then responds after actual independent diagnosis/editing."""
    context = actual_context()
    spec = read(root / "spec.json")
    invariants(spec, root)
    if path not in pending(root) or len(reason.strip()) < 12:
        raise Refused("genuine pending request and diagnostic reason required")
    row = read(path)
    if row["spec_sha256"] != sha(root / "spec.json"):
        raise Refused("request spec binding changed")
    verify_failure(row["failure"])
    if (
        read(Path(row["failure"]["directory"]) / "closed.json")["all_job_processes_exited"]
        is not True
    ):
        raise Refused("failed Job not closed")
    claim = path.parent / "claim.json"
    if claim.exists():
        owner = read(claim)
        if owner["context"]["thread_id"] != context["thread_id"]:
            raise Refused("foreign chat claim")
    else:
        raise Refused("claim before diagnosis/editing required")
    changes = {n: sha(within(Path(spec["repository"]), n)) for n in spec["allowed_files"]}
    if row["role"] == "diagnose" and changes != row["before_sha256"]:
        raise Refused("diagnosis edited allowed files")
    if row["role"] == "repair" and changes == row["before_sha256"]:
        raise Refused("repair has no actual candidate edit")
    response = {
        "request_sha256": sha(path),
        "claim_sha256": sha(claim),
        "context": context,
        "reason": reason,
        "after_sha256": changes,
    }
    publish(path.parent / "response.json", response)
    return {"status": "READY_FOR_ORIGINAL_GATE", "request": str(path)}


def claim(root: Path, path: Path) -> dict[str, Any]:
    context = actual_context()
    spec = read(root / "spec.json")
    invariants(spec, root)
    if path not in pending(root):
        raise Refused("request consumed or absent")
    if (path.parent / "claim.json").exists():
        raise Refused("request already claimed")
    row = read(path)
    verify_failure(row["failure"])
    if row["spec_sha256"] != sha(root / "spec.json"):
        raise Refused("request spec binding changed")
    before = {n: sha(within(Path(spec["repository"]), n)) for n in spec["allowed_files"]}
    if before != row["before_sha256"]:
        raise Refused("candidate changed before claim")
    if row["role"] == "repair":
        current = history(spec, root)
        if current["attempts_by_issue"].get(spec["issue_id"], 0) >= 10:
            raise Refused("NEEDS_ASTRA: same root cause exhausted ten attempts")
        event(root, "ATTEMPT_STARTED", issue_id=spec["issue_id"])
    publish(path.parent / "claim.json", {"context": context, "request_sha256": sha(path)})
    return {
        "status": "CLAIMED",
        "role": row["role"],
        "before_sha256": before,
        "failure": row["failure"],
        "history": history(spec, root),
    }


def verify_failure(failure: dict[str, Any]) -> None:
    directory = Path(failure["directory"])
    for name, key in (
        ("closed.json", "closed_sha256"),
        ("stdout.log", "stdout_sha256"),
        ("stderr.log", "stderr_sha256"),
    ):
        checked(directory / name, failure[key])
    if read(directory / "closed.json")["all_job_processes_exited"] is not True:
        raise Refused("failed Job closure not proven")


def advance(root: Path) -> dict[str, Any]:
    """Only this controller validates/commits/freezes/continues, never the agent reply."""
    spec = read(root / "spec.json")
    invariants(spec, root)
    rows = events(root)
    if rows[-1]["kind"] in {"COMPLETE", "NEEDS_ASTRA", "BLOCKED", "NO_REVISION_REQUIRED"}:
        raise Refused("old revision terminal cannot restart")
    if pending(root):
        return {"status": "PENDING_AGENT", "requests": [str(p) for p in pending(root)]}
    paths = sorted((root / "requests").glob("*/request.json"))
    path = paths[-1]
    row, response = read(path), read(path.parent / "response.json")
    if response["request_sha256"] != sha(path) or response["claim_sha256"] != sha(
        path.parent / "claim.json"
    ):
        raise Refused("agent response binding mismatch")
    current = {n: sha(within(Path(spec["repository"]), n)) for n in spec["allowed_files"]}
    if current != response["after_sha256"]:
        raise Refused("candidate changed after agent response")
    if row["role"] == "diagnose":
        target = request(spec, root, "repair", row["failure"])
        return {"status": "PENDING_AGENT", "request": str(target)}
    attempts = [r for r in rows if r["kind"] == "ATTEMPT_STARTED"]
    result = command(spec, root, "validate")
    event(
        root,
        "ATTEMPT_FINISHED",
        started_at=attempts[-1]["at"],
        passed=result["exit_code"] == 0,
        original_validation=result,
    )
    if result["exit_code"] != 0:
        if history(spec, root)["attempts_by_issue"][spec["issue_id"]] >= 10:
            event(root, "NEEDS_ASTRA", reason="same root cause ten failed attempts")
            return {"status": "NEEDS_ASTRA"}
        target = request(spec, root, "repair", result)
        return {"status": "PENDING_AGENT", "request": str(target), "candidate_rejected": True}
    gate = command(spec, root, "gate")
    if gate["exit_code"] != 0:
        event(root, "NEEDS_ASTRA", reason="original entry still fails after candidate validation")
        return {"status": "NEEDS_ASTRA"}
    return commit_and_continue(spec, root)


def commit_and_continue(spec: dict[str, Any], root: Path) -> dict[str, Any]:
    repo = Path(spec["repository"])
    cutoff = float(spec["window"]["compute_end"])

    def git(args: list[str]) -> str:
        result = run(["git", *args], repo, root / "git", cutoff, 30)
        if result["exit_code"] != 0:
            raise Refused(f"Git command failed: {result['directory']}")
        return (Path(result["directory"]) / "stdout.log").read_text(encoding="utf8").strip()

    branch = git(["branch", "--show-current"])
    if not branch or branch in {"main", "master"}:
        raise Refused("development branch required")
    if git(["diff", "--cached", "--name-only"]):
        raise Refused("preexisting staged work must remain untouched")
    allowed = set(spec["allowed_files"])
    changed = set(git(["diff", "--name-only"]).splitlines())
    if not changed or not changed <= allowed:
        raise Refused("candidate changed files outside reviewed scope")
    invariants(spec, root)
    git(["add", "--", *sorted(changed)])
    if set(git(["diff", "--cached", "--name-only"]).splitlines()) != changed:
        raise Refused("staged scope differs")
    git(["commit", "-m", f"fix: repair engineering {spec['issue_id']}"])
    commit = git(["rev-parse", "HEAD"])
    for name in sorted(changed):
        result = run(["git", "show", f"HEAD:{name}"], repo, root / "git", cutoff, 30)
        if result["exit_code"] != 0 or sha(Path(result["directory"]) / "stdout.log") != sha(
            within(repo, name)
        ):
            raise Refused("committed source blob differs from actual bytes")
    invariants(spec, root)
    frozen = {n: sha(within(repo, n)) for n in spec["allowed_files"]}
    manifest = {
        "parent_spec_sha256": sha(root / "spec.json"),
        "local_commit": commit,
        "source_hashes": frozen,
        "history": history(spec, root),
        "resume": spec["resume"],
        "committed_units": spec["committed_units"],
        "scientific_parameters": spec["scientific_parameters"],
        "old_terminal_preserved": True,
    }
    publish(root / "execution_revision.json", manifest)
    result = command(spec, root, "continue")
    if result["exit_code"] != 0:
        event(root, "BLOCKED", continuation=result)
        return {"status": "BLOCKED", "local_commit": commit}
    if frozen != {n: sha(within(repo, n)) for n in spec["allowed_files"]}:
        raise Refused("candidate drifted after continuation")
    event(root, "COMPLETE", continuation=result, commit=commit)
    return {"status": "COMPLETE", "local_commit": commit, "history": history(spec, root)}
