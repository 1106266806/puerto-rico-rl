"""F43 immutable time, identity, source and file publication primitives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from scripts.f43_context import PROTOCOL, RUN_ROOT, SCOPE, WORKSPACE, read


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def publish(path: Path, value: Any, *, mutable: bool = False) -> None:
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
        raise TimeoutError("F43 phase deadline")


def replication_budget(
    now: float, t0: float, g1_wall: float, probe64_wall: float
) -> dict[str, Any]:
    if (
        any(
            type(v) not in (int, float) or not math.isfinite(v) or v <= 0
            for v in (now, t0, g1_wall, probe64_wall)
        )
        or now < t0
    ):
        raise ValueError("invalid timing evidence")
    evaluation = max(
        5400.0,
        1.25 * 2 * 2078.5083911418915,
        1.25 * (64 * (17.974981799998204 + 9.653128800004197) + 600),
        1.25 * 32 * probe64_wall,
    )
    g5 = max(9000.0, 1.25 * g1_wall)
    compute = evaluation + 900 + g5 + 900
    return {
        "decided_at": now,
        "evaluation_seconds": evaluation,
        "inflight_seconds": 900,
        "g5_seconds": g5,
        "statistics_seconds": 900,
        "audit_seconds": 5400,
        "delivery_seconds": 900,
        "g1_wall_seconds": g1_wall,
        "probe64_wall_seconds": probe64_wall,
        "required_seconds": compute + 6300,
        "fits": now <= min(t0 + 14400, 1792267200)
        and now + compute <= 1792287000
        and now + compute + 5400 <= 1792292400
        and now + compute + 6300 <= 1792295700,
    }


def require_agent(model: Any, effort: Any) -> None:
    if (model, effort) != ("gpt-6.1-sol", "xhigh"):
        raise ValueError("F43 requires actual GPT-6.1 Sol/xhigh")


def agent_configuration() -> dict[str, Any]:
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
    require_agent(result["model"], result["effort"])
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
            "docs/stage-f43-fresh-seed-retention-replication.md",
            "docs/architecture.md",
            "docs/test-matrix.md",
            "prompts/86_STAGE_F43_FRESH_SEED_RETENTION_REPLICATION_PROMPT.md",
        )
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


def freeze_source() -> dict[str, Any]:
    value = {
        "protocol": PROTOCOL,
        "run_scope": SCOPE,
        "files": {n: sha(WORKSPACE / n) for n in source_files()},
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
        raise ValueError("F43 protocol/runtime identity differs")
    if set(value["files"]) != set(source_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["files"].items()
    ):
        raise ValueError("F43 frozen execution source changed")
    return dict(value)


def git(*args: str, timeout: float = 30) -> str:
    return (
        subprocess.check_output(["git", *args], cwd=WORKSPACE, timeout=timeout)
        .decode("utf-8")
        .strip()
    )


def verify_local_commit() -> dict[str, Any]:
    source = verify_source()
    commit = git("rev-parse", "HEAD")
    names = sorted(source["files"])
    proc = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(f"{commit}:{n}\n" for n in names).encode(),
        capture_output=True,
        cwd=WORKSPACE,
        check=True,
        timeout=90,
    )
    import io

    stream = io.BytesIO(proc.stdout)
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
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(WORKSPACE / "src"),
        "F43_CONTEXT": str(RUN_ROOT / "implementation_window.json"),
    }
