"""Small immutable receipts, bounded leases and explicit experiment identity."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
import sys
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "OPS_RELIABILITY_01"
EVIDENCE = ROOT / "runs/engineering_validation/ops_reliability01"
PRIMARY = Path("D:/PuertoRicoArtifacts/OPS_RELIABILITY_01")
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/OPS_RELIABILITY_01")
PARENT_SHA = "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349"
NETWORK_END = 1793057400.0
COMPUTE_END = 1793058300.0
DELIVERY_END = 1793059200.0
WRITER_END = 1793059800.0
OBSERVER_END = 1793060400.0
HARD_END = 1793061000.0

# A new explicitly selected execution context never rewrites the OPS01 window.
if os.environ.get("OPS_EXECUTION_MANIFEST"):
    from ops_reliability.execution import load_execution

    _execution = load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"]))
    PROTOCOL = _execution["protocol"]
    EVIDENCE = Path(_execution["evidence"])
    PRIMARY = Path(_execution["primary"])
    BACKUP = Path(_execution["backup"])
    NETWORK_END, COMPUTE_END, DELIVERY_END, WRITER_END, OBSERVER_END, HARD_END = (
        _execution["window"][name]
        for name in (
            "network_end",
            "compute_end",
            "delivery_end",
            "writer_end",
            "observer_end",
            "hard_end",
        )
    )


def io_path(path: Path) -> Path:
    """Prefix Windows I/O before adding temporary suffixes, including boundary paths."""
    value = str(path.absolute())
    if os.name == "nt" and not value.startswith("\\\\?\\"):
        return Path("\\\\?\\UNC\\" + value[2:] if value.startswith("\\\\") else "\\\\?\\" + value)
    return path


def sha(path: Path) -> str:
    """Hash actual bytes, never a timestamp cache."""
    with io_path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> dict[str, Any]:
    value = json.loads(io_path(path).read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"object required: {path}")
    return value


def canonical(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def publish(path: Path, value: Any) -> None:
    """Publish once; an identical concurrent winner is accepted unchanged."""
    data = canonical(value)
    publish_bytes(path, data)


def exclusive_claim(path: Path, value: Any) -> None:
    """Even an identical second launch is refused; no partial claim is visible."""
    path = io_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".pending")
    with temporary.open("xb") as stream:
        stream.write(canonical(value))
        stream.flush()
        os.fsync(stream.fileno())
    try:
        try:
            os.link(temporary, path)
        except FileExistsError:
            raise ValueError("duplicate launch refused; old claim is immutable") from None
    finally:
        temporary.unlink()


def publish_bytes(path: Path, data: bytes) -> None:
    path = io_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".pending")
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError(f"immutable conflict: {path}") from None
    finally:
        temporary.unlink()


def latest(path: Path, value: Any) -> None:
    """Mutable progress is descriptive; committed transaction receipts are authority."""
    path = io_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".pending")
    with temporary.open("xb") as stream:
        stream.write(canonical(value))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def seed(label: str, index: int = 0, *, domain: str | None = None) -> int:
    domain = domain or os.environ.get("OPS_SEED_DOMAIN", "main")
    if domain not in {"main", "qualification"}:
        raise ValueError("unregistered seed domain")
    data = f"{PROTOCOL}/{domain}/{label}/{index}".encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:4], "big")


class Lease:
    """Elapsed time and absolute bound both apply, including before commit."""

    def __init__(self, seconds: float, cutoff: float = COMPUTE_END):
        if not math.isfinite(seconds) or not 0 < seconds <= 900:
            raise ValueError("unit lease must be finite and at most 900 seconds")
        self.cutoff = min(cutoff, time.time() + seconds)
        self.monotonic_end = time.monotonic() + min(seconds, self.cutoff - time.time())
        self.expired = False
        self.check()

    def check(self) -> None:
        if self.expired or time.time() >= self.cutoff or time.monotonic() >= self.monotonic_end:
            self.expired = True
            raise TimeoutError("unit/absolute lease reached")


def may_dispatch(unit: float, save: float, cutoff: float, now: float | None = None) -> bool:
    return (time.time() if now is None else now) + unit + save <= cutoff


def register(purpose: str, directory: Path = EVIDENCE) -> dict[str, Any]:
    from scripts import training_process_safety as native

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("native self identity unavailable")
    record = {"pid": own.pid, "created_ticks": str(own.created_ticks), "purpose": purpose}
    path = directory / "native" / f"{own.pid}_{own.created_ticks}.json"
    if path.exists():
        old = read(path)
        if old["pid"] != own.pid or old["created_ticks"] != str(own.created_ticks):
            raise ValueError("native registration conflict")
    else:
        publish(path, record)
    return record


def verify_manifest(path: Path, expected: str, *, committed: bool = False) -> dict[str, Any]:
    if sha(path) != expected:
        raise ValueError("manifest literal SHA differs")
    value = read(path)
    if value["protocol"] != PROTOCOL:
        raise ValueError("protocol differs")
    if os.environ.get("OPS_EXECUTION_MANIFEST") and value.get("execution_sha256"):
        if sha(Path(os.environ["OPS_EXECUTION_MANIFEST"])) != value["execution_sha256"]:
            raise ValueError("execution context changed after freeze")
    if "runtime" in value and value["runtime"] != runtime_identity():
        raise ValueError("Python/Torch/NumPy runtime identity differs")
    for name, fingerprint in value["source_hashes"].items():
        if sha(ROOT / name) != fingerprint:
            raise ValueError(f"frozen source changed: {name}")
    if committed and value.get("qualification_status") != "PASS":
        raise ValueError("production qualification absent")
    if committed:
        official = path.resolve() == (EVIDENCE / "source_manifest.json").resolve()
        versioned = (
            path.name == "source_manifest.json"
            and path.parent.parent.resolve() == EVIDENCE.resolve()
            and path.parent.name.startswith("freeze_")
            and path.parent.name[7:].isdigit()
        )
        if not official and not versioned:
            raise ValueError("official production manifest path required")
        qualification = Path(value["qualification_receipt"])
        if sha(qualification) != value["qualification_sha256"]:
            raise ValueError("qualification receipt changed")
        row = read(qualification)
        if (
            row["status"] != "PASS"
            or row["source_hashes"] != value["source_hashes"]
            or set(row["checks"]) != {"format", "ruff", "mypy", "tests"}
        ):
            raise ValueError("complete same-source qualification required")
        for check in row["checks"].values():
            if check["exit_code"] != 0:
                raise ValueError("qualification check failed")
            batches = check.get("batches", [check])
            if not batches:
                raise ValueError("qualification batches missing")
            for batch in batches:
                directory = Path(batch["directory"])
                if (
                    batch["exit_code"] != 0
                    or sha(directory / "closed.json") != batch["closed_sha256"]
                ):
                    raise ValueError("qualification command exit/closure differs")
                if not read(directory / "closed.json")["all_job_processes_exited"]:
                    raise ValueError("qualification process tree did not exit")
                for stream in ("stdout", "stderr"):
                    if sha(directory / (stream + ".log")) != batch[stream + "_sha256"]:
                        raise ValueError("qualification raw output changed")
                if (
                    batch.get("junit_sha256")
                    and sha(directory / "results.xml") != batch["junit_sha256"]
                ):
                    raise ValueError("qualification individual case evidence changed")
    return value


def runtime_identity() -> dict[str, str]:
    return {
        "python": sys.version,
        "executable": sys.executable,
        "torch": importlib.metadata.version("torch"),
        "numpy": importlib.metadata.version("numpy"),
    }


def bound_environment() -> Mapping[str, str]:
    """Keep historical experiment injection variables out of this new namespace."""
    return {
        **(
            {"OPS_EXECUTION_MANIFEST": os.environ["OPS_EXECUTION_MANIFEST"]}
            if os.environ.get("OPS_EXECUTION_MANIFEST")
            else {}
        ),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join(
            [str(ROOT / "ops_reliability/bootstrap"), str(ROOT / "src"), str(ROOT)]
        ),
        "OPS_REGISTER_ROOT": str(EVIDENCE),
        "OPS_SEED_DOMAIN": os.environ.get("OPS_SEED_DOMAIN", "main"),
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }
