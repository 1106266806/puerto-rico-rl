"""New-window authority and narrow I/O routing over immutable scientific inputs."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OLD_R = ROOT / "runs/ppo_baseline/stage_f55s_lease_recovery"
OLD_E = ROOT / "runs/engineering_validation/stage_f55s_lease_recovery"
RUN = ROOT / "runs/ppo_baseline/stage_f55s_posttrain_continuation01"
CONTROL = ROOT / "runs/engineering_validation/stage_f55s_posttrain_continuation01"
PROTOCOL = "F55S_POSTTRAIN_CONTINUATION01"
CORE = "0F83FA16161B87B9A22482056979749E6BE23A240384EC999B08983280E8368B"
BINDING = "06D84FE80171EE3825182C2D29C6261C0A1ECA3C3C268029EC7AFB0A35C04981"
PREVIOUS_CONTROL = "1B262742F77CD6A6D736E3E1EA6EA797BBE78D273E51AA7C537A88DFF73A13A4"
FORMAL = "43EDB17D3F2ED9ACCBAB206CBC47DD2B9DB7C26D531C263F276407CE5D7FFD12"
HARD_END = 1793061000.0
COMPUTE_END = HARD_END - 2700
NETWORK_END = HARD_END - 3600
DELIVERY_END = HARD_END - 1800
WRITER_END = HARD_END - 1200
OBSERVER_END = HARD_END - 600
STAGES = ("dev", "v2", "replay", "statistics", "audit")
DURATIONS = dict(
    dev=5217.4261021614075, v2=8656.065043449402, replay=3600.0, statistics=1800.0, audit=10800.0
)
OUTPUTS = frozenset(
    (
        "dev",
        "dev_task_manifest.json",
        "dev_result.json",
        "data_integrity.json",
        "validation_v2.json",
        "fixed_replay.json",
        "sealed",
        "independent_numeric_audit.json",
        "history_audit.json",
        "analysis_result.json",
    )
)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object: " + str(path))
    return value


def publish(path: Path, value: Any, *, mutable: bool = False) -> None:
    resolved = path.resolve()
    if not any(resolved.is_relative_to(p.resolve()) for p in (CONTROL, RUN)):
        raise ValueError("posttrain write outside new output roots")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    temp = path.with_name(path.name + f".{os.getpid()}.{time.time_ns()}.pending")
    with temp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if mutable:
        os.replace(temp, path)
    else:
        try:
            os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def route(path: Path) -> Path:
    p = path.resolve()
    if p.is_relative_to(OLD_R.resolve()):
        rel = p.relative_to(OLD_R.resolve())
        if rel.parts and rel.parts[0] in OUTPUTS:
            return RUN / rel
    return path


def scientific_read(path: Path) -> Any:
    return read(route(path))


def scientific_sha(path: Path) -> str:
    return sha(route(path))


def scientific_publish(path: Path, value: Any, *, mutable: bool = False) -> None:
    target = route(path)
    if target.resolve() == path.resolve() or mutable:
        raise ValueError("scientific adapter refuses inherited or mutable output")
    publish(target, value)


def clone(module: ModuleType, **overrides: Any) -> ModuleType:
    """Reuse exact authenticated code objects with an explicit isolated global table.

    Originals in sys.modules are never changed. Imported functions retain their
    original globals; only functions defined by the selected module are rebound.
    """
    result = ModuleType("f55_posttrain.bound_" + module.__name__.replace(".", "_"))
    result.__dict__.update(vars(module))
    for name, value in vars(module).items():
        if isinstance(value, FunctionType) and value.__module__ == module.__name__:
            bound = FunctionType(
                value.__code__,
                result.__dict__,
                value.__name__,
                value.__defaults__,
                value.__closure__,
            )
            bound.__kwdefaults__ = value.__kwdefaults__
            bound.__annotations__ = value.__annotations__
            result.__dict__[name] = bound
    result.__dict__.update(overrides)
    return result


def environment() -> dict[str, str]:
    result = dict(os.environ)
    for key in list(result):
        if (
            (
                key.startswith("F")
                and (key.endswith("_CONTEXT") or key.endswith("_VALIDATION_STAGE"))
            )
            or key.startswith("VALIDATION_")
            or "FIXTURE" in key
            or key
            in {
                "F55_DEV_SOURCE_BINDING",
                "F55_SOURCE_ROUTING_REQUIRED",
                "F55_PRODUCTION_MANIFEST",
                "F55_PRODUCTION_SHA256",
                "F55_CONT_ENTRY_SHA256",
                "F55_FROZEN_SOURCE_SHA256",
            }
        ):
            result.pop(key, None)
    result.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join(
            (str(ROOT), str(ROOT / "src"), str(ROOT / "validation/process_bootstrap"))
        ),
        VALIDATION_SOURCE_BINDING_MANIFEST=str(
            authority_path().parent / "source_binding_manifest.json"
        ),
        VALIDATION_SOURCE_BINDING_SHA256=sha(
            authority_path().parent / "source_binding_manifest.json"
        ),
        F55_SOURCE_ROUTING_REQUIRED="1",
        F55_CONTEXT=str(OLD_R / "implementation_window.json"),
        F55_FROZEN_SOURCE_SHA256=CORE,
        F55_TEST_OUTPUT_ROOT=str(ROOT / "runs/f55p"),
        npm_config_cache=str(CONTROL / "npm_cache"),
        npm_config_update_notifier="false",
    )
    return result


def authority_path() -> Path:
    return Path(os.environ.get("F55_POSTTRAIN_MANIFEST", str(CONTROL / "source_manifest.json")))


def authority() -> dict[str, Any]:
    path = authority_path()
    value = read(path)
    if (
        sha(path) != os.environ.get("F55_POSTTRAIN_SHA256")
        or value["protocol"] != PROTOCOL
        or Path(value["root"]).resolve() != ROOT
    ):
        raise ValueError("new execution authority differs")
    for name, digest in value["files"].items():
        if sha(ROOT / name) != digest:
            raise ValueError("posttrain frozen source differs: " + name)
    for name, digest in value.get("qualifications", {}).items():
        if sha(ROOT / name) != digest:
            raise ValueError("posttrain qualification differs: " + name)
    if sha(authority_path().parent / "source_binding_manifest.json") != value["binding_sha256"]:
        raise ValueError("new binding differs")
    return value


def remaining_gate(stage: str, now: float) -> dict[str, Any]:
    if stage not in STAGES:
        raise ValueError("unknown scientific stage")
    if now >= COMPUTE_END:
        raise TimeoutError("hard compute cutoff")
    estimate = sum(DURATIONS[s] for s in STAGES[STAGES.index(stage) :])
    return dict(
        stage=stage,
        forecast_finish=now + estimate,
        forecast_fits=now + estimate <= COMPUTE_END,
        forecast_is_advisory=True,
        compute_finish_at=COMPUTE_END,
    )


def require_admission() -> dict[str, Any]:
    if authority_path().resolve() != (CONTROL / "source_manifest.json").resolve():
        raise ValueError("engineering candidate cannot enter production")
    authority()
    admission = read(CONTROL / "admission.json")
    local = read(CONTROL / "local_source_receipt.json")
    if (
        admission.get("status") != "ACCEPTED"
        or admission.get("execution_manifest_sha256") != sha(authority_path())
        or admission.get("inherited_formal_sha256") != FORMAL
        or admission.get("budget_sha256") != sha(CONTROL / "budget.json")
        or local.get("source_manifest_sha256") != sha(authority_path())
        or local.get("night_plan_sha256") != sha(CONTROL / "night_plan.json")
    ):
        raise ValueError("production admission/source/budget binding differs")
    if time.time() >= DELIVERY_END:
        raise TimeoutError("content delivery cutoff reached")
    return admission
