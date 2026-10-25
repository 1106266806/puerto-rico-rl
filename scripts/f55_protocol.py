"""F55 immutable time, identity, source and file publication primitives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

from scripts.f55_context import PROTOCOL, RUN_ROOT, SCOPE, WORKSPACE, fs_path, read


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
    from scripts.f55_context import writable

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
        raise TimeoutError("F55 phase deadline")


def formal_budget(
    now: float, pilot_wall: float, cal_wall: float, projection: float, v1_wall: float
) -> dict[str, Any]:
    from scripts.f55_context import COMPUTE_END, DATA_END, DELIVERY_END, OBSERVER_END

    values = (now, pilot_wall, cal_wall, projection, v1_wall)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("invalid measured timing evidence")
    train = max(8 * pilot_wall, 9570.715)
    evaluation = max(10 * cal_wall, projection + 1200, 25445.181)
    durations = (
        ("train", 1.25 * train),
        ("dev", 1.25 * evaluation),
        ("v2", max(9000, 1.25 * v1_wall)),
        ("replay", 3600),
        ("statistics", 1800),
        ("audit", 10800),
        ("deliver", 1800),
        ("safety", 1800),
    )
    leases = {}
    cursor = now
    for name, seconds in durations:
        cursor += seconds
        leases[name] = cursor
    fits = (
        now <= DATA_END
        and leases["audit"] <= COMPUTE_END
        and leases["deliver"] <= DELIVERY_END
        and leases["safety"] <= OBSERVER_END
    )
    return dict(
        decided_at=now,
        required_seconds=cursor - now,
        fits=fits,
        leases=leases,
        measured=dict(pilot=pilot_wall, cal=cal_wall, projection=projection, v1=v1_wall),
        train_seconds=train,
        dev_seconds=evaluation,
        effects_status="SEALED",
    )


def phase_deadline(stage: str, fixed: float) -> float:
    """The one admission budget can only shorten a predeclared phase lease."""
    admission = RUN_ROOT / "v1_admission.json"
    if stage == "v1" and admission.exists():
        value = read(admission)
        if not value["fits"]:
            raise ValueError("V1 admission refused")
        fixed = min(fixed, value["finish_at"])
    preliminary = RUN_ROOT / "pilot_cal_schedule.json"
    if stage in {"bank", "pilot", "cal"} and preliminary.exists():
        fixed = min(fixed, float(read(preliminary)[stage + "_finish_at"]))
    budget = RUN_ROOT / "budget.json"
    if (
        stage in {"train", "dev", "replay", "v2", "statistics", "audit", "deliver", "safety"}
        and budget.exists()
    ):
        value = read(budget)
        if not value.get("fits"):
            if stage not in {"deliver", "safety"}:
                raise ValueError("budget refused computation")
        else:
            fixed = min(fixed, float(value["leases"][stage]))
    return min(fixed, float(os.getenv("F55_PHASE_FINISH", "inf")))


def require_agent(model: Any, effort: Any, phase: str = "execution") -> None:
    expected = {"repair": ("gpt-6.1-sol", "xhigh"), "execution": ("gpt-6.1-sol", "xhigh")}
    if phase not in expected or (model, effort) != expected[phase]:
        raise ValueError(f"F55 actual model/effort mismatch for {phase}")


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
    with paths[-1].open("rb") as stream:
        stream.seek(0, 2)
        size = stream.tell()
        stream.seek(max(0, size - 16 * 1024 * 1024))
        for line in stream.read().splitlines():
            try:
                item = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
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
        raise ValueError("F55 Standard speed required")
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
            "sitecustomize.py",
            "pyproject.toml",
            "web/package.json",
            "web/package-lock.json",
            "docs/stage-f55r-admit-cli-recovery.md",
            "docs/stage-f55s-lease-clock-recovery.md",
            "docs/architecture.md",
            "docs/test-matrix.md",
            "prompts/96_STAGE_F50_SEED_BINDING_REPAIR_AND_REAUDIT_PROMPT.md",
            "prompts/103_STAGE_F55_ROLE_STATE_REPLAY_PROMPT.md",
            "prompts/104_STAGE_F55R_ADMIT_CLI_RECOVERY_PROMPT.md",
            "prompts/105_STAGE_F55S_LEASE_CLOCK_RECOVERY_PROMPT.md",
            "prompts/100_STAGE_F53_READY_BARRIER_EXECUTION_PREFLIGHT_PROMPT.md",
            "prompts/101_STAGE_F53_COMPLETION_BARRIER_AMENDMENT_PROMPT.md",
            "prompts/99_STAGE_F52_SPAWN_PROVENANCE_REPAIR_AND_REAUDIT_PROMPT.md",
            "prompts/97_STAGE_F50_SOL_HANDOFF_QUOTA_OVERRIDE_PROMPT.md",
            "prompts/98_STAGE_F51_HISTORICAL_CONTEXT_PREFLIGHT_AND_REAUDIT_PROMPT.md",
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
    from scripts.f55_context import ENGINEERING

    paths = [
        RUN_ROOT / n
        for n in (
            "implementation_window.json",
            "input_manifest.json",
            "manifest.json",
            "runtime_context.json",
            "bootstrap_draws.npz",
            "pilot_spec.json",
            "frozen_plan.json",
            "seed_manifest.json",
            "original_checkout_guard.json",
            "protected_inventory.json",
            "v1_admission.json",
        )
    ]
    paths += [
        ENGINEERING / n
        for n in (
            "engineering_seed_scope/seed_manifest.json",
            "engineering_eval_scope/seed_manifest.json",
            "qualification_test_map.json",
            "handoff_acceptance.json",
            "quota_policy_override.json",
            "safety_policy.json",
            "repair_model.json",
            "execution_model.json",
            "planning_origin.json",
            "inherited_history_receipt.json",
            "source_binding_manifest.json",
            "spawn_entry_inventory.json",
            "spawn_preflight.json",
            "execution_preflight_inventory.json",
            "execution_preflight_result.json",
            "historical_context_registry.json",
            "historical_authority_registry.json",
            "historical_context_preflight.json",
            "final_preflight_contracts.json",
        )
    ]
    registry = read(ENGINEERING / "historical_context_registry.json")
    paths += [WORKSPACE / n for n in registry["files"]]
    return sorted({p.relative_to(WORKSPACE).as_posix() for p in paths})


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
    from scripts.f55_context import ENGINEERING, ExecutionContext

    ExecutionContext().validate()

    frozen_sha = sha(RUN_ROOT / "source_manifest.json")
    literal = os.environ.get("F55_FROZEN_SOURCE_SHA256")
    if literal is not None and literal != frozen_sha:
        raise ValueError("F55 frozen source literal differs")
    receipt = ENGINEERING / "local_source_receipt.json"
    if receipt.exists() and read(receipt).get("source_manifest_sha256") != frozen_sha:
        raise ValueError("F55 local source receipt differs")
    value = read(RUN_ROOT / "source_manifest.json")
    if (
        value["protocol"] != PROTOCOL
        or value["run_scope"] != SCOPE
        or value["runtime"] != runtime_identity()
    ):
        raise ValueError("F55 protocol/runtime identity differs")
    if value.get("migration_protocol"):
        from scripts.f55_migration import verify_migrated_source

        return verify_migrated_source(value, frozen_sha)
    if set(value["files"]) != set(source_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["files"].items()
    ):
        raise ValueError("F55 frozen execution source changed")
    if set(value["artifacts"]) != set(artifact_files()) or any(
        sha(WORKSPACE / n) != h for n, h in value["artifacts"].items()
    ):
        raise ValueError("F55 frozen execution artifacts changed")
    from validation.source_provenance import read_manifest

    path = ENGINEERING / "source_binding_manifest.json"
    read_manifest(path, sha(path), verify_files=True)
    return dict(value)


def git(*args: str, timeout: float = 30) -> str:
    from scripts.f55_native import capture_command

    code, output, error = capture_command(["git", *args], timeout, env())
    if code:
        raise RuntimeError(f"git failed {code}: {error.decode('utf-8', errors='replace')}")
    return output.decode("utf-8").strip()


def verify_local_commit() -> dict[str, Any]:
    source = verify_source()
    commit = git("rev-parse", "HEAD")
    names = sorted(source["files"])
    from scripts.f55_native import capture_command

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
    result = {
        **{
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "F53_CONTEXT",
                "F53_VALIDATION_STAGE",
                "F53_TEST_OUTPUT_ROOT",
                "F52_TEST_OUTPUT_ROOT",
                "F51_TEST_OUTPUT_ROOT",
                "F50_TEST_OUTPUT_ROOT",
                "F49_TEST_OUTPUT_ROOT",
                "F48_TEST_OUTPUT_ROOT",
                "F47_TEST_OUTPUT_ROOT",
                "F52_CONTEXT",
                "F52_VALIDATION_STAGE",
                "F51_CONTEXT",
                "F55_VALIDATION_STAGE",
                "F51_VALIDATION_STAGE",
                "F50_CONTEXT",
                "F50_VALIDATION_STAGE",
                "F49_CONTEXT",
                "F48_CONTEXT",
                "F47_CONTEXT",
                "F46_CONTEXT",
                "F45_CONTEXT",
                "F44_CONTEXT",
                "F43_CONTEXT",
                "F42_CONTEXT",
                "F42_VALIDATION_STAGE",
                "VALIDATION_SEED_PROTOCOL",
                "VALIDATION_SEED_STAGE",
                "VALIDATION_REPLAY_NAMESPACE",
                "VALIDATION_SEED_MANIFEST",
                "VALIDATION_SEED_MANIFEST_SHA256",
                "F41_PYTEST_EVIDENCE",
            }
            and not any(
                secret in k.upper()
                for secret in ("TOKEN", "API_KEY", "PASSWORD", "SECRET", "COOKIE", "CREDENTIAL")
            )
        },
        "npm_config_cache": str(
            WORKSPACE / "runs/engineering_validation/stage_f55s_lease_recovery/npm_cache"
        ),
        "npm_config_update_notifier": "false",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join((str(WORKSPACE / "src"), str(WORKSPACE))),
        "F55_CONTEXT": str(RUN_ROOT / "implementation_window.json"),
        "F55_TEST_OUTPUT_ROOT": str(WORKSPACE / "runs/f55t"),
    }

    from scripts.f55_provenance import binding_environment

    for version in range(42, 55):
        result.pop(f"F{version}_CONTEXT", None)
        result.pop(f"F{version}_VALIDATION_STAGE", None)
    source = RUN_ROOT / "source_manifest.json"
    if source.exists():
        digest = sha(source)
        inherited = os.environ.get("F55_FROZEN_SOURCE_SHA256")
        if inherited is not None and inherited != digest:
            raise ValueError("source literal changed")
        receipt = (
            WORKSPACE
            / "runs/engineering_validation/stage_f55s_lease_recovery/local_source_receipt.json"
        )
        if receipt.exists() and read(receipt).get("source_manifest_sha256") != digest:
            raise ValueError("source receipt changed")
        result["F55_FROZEN_SOURCE_SHA256"] = inherited or digest
    return binding_environment(result)
