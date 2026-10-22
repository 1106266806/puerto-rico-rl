"""F47 immutable time, identity, source and file publication primitives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

from scripts.f47_context import PROTOCOL, RUN_ROOT, SCOPE, WORKSPACE, fs_path, read


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with fs_path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def publish(path: Path, value: Any, *, mutable: bool = False) -> None:
    from scripts.f47_context import writable

    path = writable(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical(value)
    if not mutable:
        temporary = path.with_name(path.name + f".{os.getpid()}.{time.time_ns()}.tmp")
        try:
            with temporary.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    else:
        temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
        with temporary.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)


def check(finish: float) -> None:
    if time.time() >= finish:
        raise TimeoutError("F47 phase deadline")


def formal_budget(now: float, q1_wall: float) -> dict[str, Any]:
    from scripts.f47_context import DELIVERY_END, Q1_END

    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (now, q1_wall)):
        raise ValueError("invalid timing evidence")
    q2 = max(9000, 1.25 * q1_wall)
    required = q2 + 9000 + 1800 + 9000 + 1800 + 1800
    from scripts.f47_context import AUDIT_END, DATA_END, Q2_END, STATS_END, WRITER_END

    data_at = min(DATA_END, now + 9000)
    q2_at = min(Q2_END, data_at + q2)
    stats_at = min(STATS_END, q2_at + 1800)
    audit_at = min(AUDIT_END, stats_at + 9000)
    delivery_at = min(DELIVERY_END, audit_at + 1800)
    return dict(
        leases=dict(
            data=data_at,
            replay=data_at,
            q2=q2_at,
            statistics=stats_at,
            audit=audit_at,
            release=audit_at,
            deliver=delivery_at,
            safety=min(WRITER_END, delivery_at + 1800),
        ),
        decided_at=now,
        q2_seconds=q2,
        data_seconds=9000,
        statistics_seconds=1800,
        audit_seconds=9000,
        delivery_seconds=1800,
        safety_seconds=1800,
        required_seconds=required,
        fits=now <= Q1_END and now + required <= DELIVERY_END,
    )


def phase_deadline(stage: str, fixed: float) -> float:
    """The one admission budget can only shorten a predeclared phase lease."""
    budget = RUN_ROOT / "budget.json"
    if (
        stage in {"data", "replay", "q2", "statistics", "audit", "release", "deliver", "safety"}
        and budget.exists()
    ):
        value = read(budget)
        if not value.get("fits"):
            if stage not in {"deliver", "safety"}:
                raise ValueError("budget refused computation")
        else:
            fixed = min(fixed, float(value["leases"][stage]))
    return min(fixed, float(os.getenv("F47_PHASE_FINISH", "inf")))


def require_agent(model: Any, effort: Any, phase: str = "execution") -> None:
    expected = {"repair": ("gpt-6-astra", "high"), "execution": ("gpt-6.1-sol", "xhigh")}
    if phase not in expected or (model, effort) != expected[phase]:
        raise ValueError(f"F47 actual model/effort mismatch for {phase}")


def agent_configuration(phase: str = "execution") -> dict[str, Any]:
    thread = os.environ.get("CODEX_THREAD_ID")
    if not thread:
        raise ValueError("actual thread identity missing")
    paths = sorted(
        Path("C:/Users/Lenovo/.codex/sessions").glob(f"*/*/*/*{thread}*.jsonl"),
        key=lambda p: p.stat().st_mtime,
    )
    if not paths:
        raise ValueError("actual turn_context missing")
    context = None
    with paths[-1].open(encoding="utf-8") as stream:
        for line in stream:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("type") == "turn_context":
                context = item
    if context is None:
        raise ValueError("actual turn_context missing")
    p = context["payload"]
    result = {
        "model": p.get("model"),
        "effort": p.get("effort"),
        "turn_id": p.get("turn_id"),
        "timestamp": context["timestamp"],
        "source": str(paths[-1]),
    }
    result["service_tier"] = p.get("service_tier")
    if result["service_tier"] not in (None, "standard", "default"):
        raise ValueError("F47 Standard speed required")
    require_agent(result["model"], result["effort"], phase)
    return result


def source_files() -> list[str]:
    names = set()
    for folder in ("src", "scripts", "tests", "validation", "configs", "web/src"):
        for path in (WORKSPACE / folder).rglob("*"):
            if path.is_file() and (path.suffix in {".py", ".json", ".ts", ".tsx", ".css"}):
                names.add(path.relative_to(WORKSPACE).as_posix())
    names.update(
        (
            "pyproject.toml",
            "web/package.json",
            "web/package-lock.json",
            "docs/stage-f47-f46-repair-and-reaudit.md",
            "docs/architecture.md",
            "docs/test-matrix.md",
            "prompts/91_STAGE_F47_F46_REPAIR_AND_REAUDIT_PROMPT.md",
        )
    )
    names.update(
        p.relative_to(WORKSPACE).as_posix()
        for p in (WORKSPACE / "web").iterdir()
        if p.is_file() and p.suffix in {".ts", ".json", ".html"}
    )
    return sorted(names)


def runtime_identity() -> dict[str, str]:
    import importlib.metadata
    import sys

    return {
        "python": sys.version,
        "numpy": importlib.metadata.version("numpy"),
        "torch": importlib.metadata.version("torch"),
    }


def artifact_files() -> list[str]:
    from scripts.f47_context import ENGINEERING

    paths = [
        RUN_ROOT / n
        for n in (
            "implementation_window.json",
            "input_manifest.json",
            "manifest.json",
            "seed_manifest.json",
            "original_checkout_guard.json",
            "protected_inventory.json",
        )
    ]
    paths += [
        ENGINEERING / n
        for n in (
            "engineering_seed_scope/seed_manifest.json",
            "engineering_eval_scope/seed_manifest.json",
            "qualification_test_map.json",
            "handoff_acceptance.json",
            "safety_policy.json",
            "legacy_f46_fixture_index.json",
        )
    ]
    paths += [
        WORKSPACE / "runs/ppo_baseline/stage_f46_bidirectional_role_swap" / n
        for n in (
            "input_manifest.json",
            "seed_manifest.json",
            "source_manifest.json",
            "implementation_window.json",
        )
    ]
    return [p.relative_to(WORKSPACE).as_posix() for p in paths]


def freeze_source() -> dict[str, Any]:
    value = {
        "protocol": PROTOCOL,
        "run_scope": SCOPE,
        "files": {n: sha(WORKSPACE / n) for n in source_files()},
        "artifacts": {n: sha(WORKSPACE / n) for n in artifact_files()},
        "runtime": runtime_identity(),
    }
    publish(RUN_ROOT / "source_manifest.json", value)
    return value


def verify_source() -> dict[str, Any]:
    value = read(RUN_ROOT / "source_manifest.json")
    if (
        value["protocol"] != PROTOCOL
        or value["run_scope"] != SCOPE
        or value["runtime"] != runtime_identity()
    ):
        raise ValueError("F47 protocol/runtime identity differs")
    if set(value["files"]) != set(source_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["files"].items()
    ):
        raise ValueError("F47 frozen execution source changed")
    if set(value["artifacts"]) != set(artifact_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["artifacts"].items()
    ):
        raise ValueError("F47 frozen execution artifacts changed")
    return dict(value)


def git(*args: str, timeout: float = 30) -> str:
    from scripts.f47_native import capture_command

    code, output, error = capture_command(["git", *args], timeout, env())
    if code:
        raise RuntimeError(f"git failed {code}: {error.decode('utf-8', errors='replace')}")
    return output.decode("utf-8").strip()


def verify_local_commit() -> dict[str, Any]:
    source = verify_source()
    commit = git("rev-parse", "HEAD")
    names = sorted(source["files"])
    from scripts.f47_native import capture_command

    code, output, error = capture_command(
        ["git", "-c", "safe.directory=" + str(WORKSPACE), "cat-file", "--batch"],
        90,
        env(),
        input_bytes="".join(f"{commit}:{n}\n" for n in names).encode(),
    )
    if code:
        raise RuntimeError(f"Git blob verification failed: {code}: {error!r}")
    import io

    stream = io.BytesIO(output)
    blobs = {}
    for name in names:
        header = stream.readline().decode().strip().split()
        if len(header) != 3 or header[1] != "blob":
            raise ValueError("missing committed dependency")
        content = stream.read(int(header[2]))
        if stream.read(1) != b"\n" or content.replace(b"\r\n", b"\n") != (
            WORKSPACE / name
        ).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("Git blob differs")
        blobs[name] = header[0]
    return {
        "status": "VERIFIED",
        "local_commit": commit,
        "file_git_blobs": blobs,
        "source_manifest_sha256": sha(RUN_ROOT / "source_manifest.json"),
    }


def state(phase: str, **extra: Any) -> None:
    publish(
        RUN_ROOT / "status.json",
        {"protocol": PROTOCOL, "phase": phase, "at": time.time(), **extra},
        mutable=True,
    )


def env() -> dict[str, str]:
    return {
        **{
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "F54_CONTEXT",
                "F54_VALIDATION_STAGE",
                "F53_CONTEXT",
                "F53_VALIDATION_STAGE",
                "F52_CONTEXT",
                "F52_VALIDATION_STAGE",
                "F51_VALIDATION_STAGE",
                "F50_VALIDATION_STAGE",
                "F49_CONTEXT",
                "F46_CONTEXT",
                "F45_CONTEXT",
                "F44_CONTEXT",
                "F43_CONTEXT",
                "F51_CONTEXT",
                "F50_CONTEXT",
                "F42_CONTEXT",
            }
            and not any(
                secret in k.upper()
                for secret in ("TOKEN", "API_KEY", "PASSWORD", "SECRET", "COOKIE", "CREDENTIAL")
            )
        },
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join((str(WORKSPACE / "src"), str(WORKSPACE))),
        "F47_CONTEXT": str(RUN_ROOT / "implementation_window.json"),
        "F47_TEST_OUTPUT_ROOT": str(
            WORKSPACE / "runs/engineering_validation/stage_f47_f46_repair_and_reaudit"
        ),
    }
