"""F49 immutable time, identity, source and file publication primitives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

from scripts.f49_context import PROTOCOL, RUN_ROOT, SCOPE, WORKSPACE, fs_path, read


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
    from scripts.f49_context import writable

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
        raise TimeoutError("F49 phase deadline")


def formal_budget(now: float, seconds: float = 9000) -> dict[str, Any]:
    from scripts.f49_context import DEVELOPMENT_END, R1_END

    if not math.isfinite(now) or seconds != 9000:
        raise ValueError("invalid qualification budget")
    return dict(
        decided_at=now,
        required_seconds=seconds,
        finish_at=min(R1_END, now + seconds),
        fits=now < DEVELOPMENT_END and now + seconds <= R1_END,
    )


def phase_deadline(stage: str, fixed: float) -> float:
    """The one admission budget can only shorten a predeclared phase lease."""
    budget = RUN_ROOT / "budget.json"
    if stage == "e1" and budget.exists():
        value = read(budget)
        if not value["fits"]:
            raise ValueError("E1 budget refused")
        fixed = min(fixed, value["finish_at"])
    if stage == "data" and (RUN_ROOT / "data_admission.json").exists():
        value = read(RUN_ROOT / "data_admission.json")
        if value["status"] != "ADMITTED":
            raise ValueError("data not admitted")
        fixed = min(fixed, value["finish_at"])
    return min(fixed, float(os.getenv("F49_PHASE_FINISH", "inf")))


def require_agent(model: Any, effort: Any, phase: str = "execution") -> None:
    expected = {"repair": ("gpt-6.1-sol", "xhigh"), "execution": ("gpt-6.1-sol", "xhigh")}
    if phase not in expected or (model, effort) != expected[phase]:
        raise ValueError(f"F49 actual model/effort mismatch for {phase}")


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
        raise ValueError("F49 Standard speed required")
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
            "docs/stage-f49-fault-isolation-qualification.md",
            "docs/architecture.md",
            "docs/test-matrix.md",
            "prompts/95_STAGE_F49_FAULT_ISOLATION_QUALIFICATION_PROMPT.md",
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
    from scripts.f49_context import ENGINEERING

    paths = [
        RUN_ROOT / n
        for n in (
            "implementation_window.json",
            "input_manifest.json",
            "manifest.json",
            "seed_manifest.json",
            "original_checkout_guard.json",
            "protected_inventory.json",
            "budget.json",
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
            "execution_model.json",
            "inherited_history_receipt.json",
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
    for _stage, stem in (
        (47, "stage_f47_f46_repair_and_reaudit"),
        (48, "stage_f48_session_path_repair_and_reaudit"),
    ):
        paths.append(WORKSPACE / "runs/ppo_baseline" / stem / "implementation_window.json")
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
        raise ValueError("F49 protocol/runtime identity differs")
    if set(value["files"]) != set(source_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["files"].items()
    ):
        raise ValueError("F49 frozen execution source changed")
    if set(value["artifacts"]) != set(artifact_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["artifacts"].items()
    ):
        raise ValueError("F49 frozen execution artifacts changed")
    return dict(value)


def git(*args: str, timeout: float = 30) -> str:
    from scripts.f49_native import capture_command

    code, output, error = capture_command(["git", *args], timeout, env())
    if code:
        raise RuntimeError(f"git failed {code}: {error.decode('utf-8', errors='replace')}")
    return output.decode("utf-8").strip()


def verify_local_commit() -> dict[str, Any]:
    source = verify_source()
    commit = git("rev-parse", "HEAD")
    names = sorted(source["files"])
    from scripts.f49_native import capture_command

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
                "F48_CONTEXT",
                "F47_CONTEXT",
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
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join((str(WORKSPACE / "src"), str(WORKSPACE))),
        "F49_CONTEXT": str(RUN_ROOT / "implementation_window.json"),
        "F49_TEST_OUTPUT_ROOT": str(WORKSPACE / "runs/f49t"),
    }
