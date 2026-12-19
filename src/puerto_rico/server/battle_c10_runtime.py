"""Register the frozen C10 ensemble and isolate its CPU runtime from the local game."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from puerto_rico.server.battle_c10_worker import MEMBERS, PROTOCOL, WEIGHTS_SHA
from puerto_rico.server.model_registry import ModelRegistry, canonical
from puerto_rico.server.windows_lpac import IsolationUnavailable, LpacProcess, container_sid

MODEL_ID = "C10"
LABEL = "C10 · 土地记牌 · 三模型融合"
RUNTIME_SHA = "71b8fee93f6137a9820015b7178b9f2e2877cc5e06d46db06280fea81fc58d76"
MODULES = Path(__file__).resolve().parent


def file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def inventory(package: Path) -> dict[str, str]:
    result = {}
    for path in package.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError("C10 package contains a filesystem link")
        relative = path.relative_to(package)
        if not path.is_file() or relative.parts[0] == "tmp" or relative.parts == ("manifest.json",):
            continue
        if path.stat().st_nlink != 1:
            raise ValueError("C10 package contains a hardlink")
        result[relative.as_posix()] = file_hash(path)
    return result


def identity() -> dict[str, Any]:
    modules = {path.name: file_hash(path) for path in sorted(MODULES.glob("battle_c10_*.py"))}
    return {
        "model_id": MODEL_ID,
        "label": LABEL,
        "checkpoint_sha256": hashlib.sha256("".join(MEMBERS).encode("ascii")).hexdigest(),
        "member_sha256": list(MEMBERS),
        "weights_sha256": WEIGHTS_SHA,
        "runtime_sha256": RUNTIME_SHA,
        "source_sha256": hashlib.sha256(canonical(modules).encode("utf-8")).hexdigest(),
        "ruleset_version": "basic-4p-v2",
        "observation_schema_version": 2,
        "action_schema_version": 3,
        "observation_contract": "sprint_public_production_v1_land_C",
        "inference_mode": "three_probability_mean_float64_greedy_min_id",
        "inference_contract": PROTOCOL,
        "architecture": "4x64_transformer_land_C",
        "study": "PR_PUBLIC_LAND_SCALE_01",
        "member_games": 10240,
    }


def _sources(root: Path) -> dict[str, tuple[Path, str]]:
    """Permit only the pinned CPython, NumPy, frozen worker and raw weights."""
    files = json.loads((root / "portable/bundle-manifest.json").read_bytes())["files"]
    selected = {
        name: h
        for name, h in files.items()
        if name.startswith(
            (
                "portable/python/runtime/",
                "portable/host/deps/numpy/",
                "portable/host/deps/numpy.libs/",
            )
        )
    }
    if hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest() != RUNTIME_SHA:
        raise ValueError("C10 runtime fingerprint differs")
    sources = {
        name.removeprefix("portable/python/").removeprefix("portable/host/deps/"): (
            root / name,
            expected,
        )
        for name, expected in selected.items()
    }
    for name, filename in (
        ("worker.py", "battle_c10_worker.py"),
        ("isolated_policy_worker.py", "isolated_policy_worker.py"),
    ):
        path = MODULES / filename
        sources[name] = (path, file_hash(path))
    sources["c10.f32"] = (root / "portable/c10.f32", WEIGHTS_SHA)
    return sources


def prepare(root: Path) -> tuple[Path, str]:
    """Assign a path-specific LPAC profile without copying a development machine's SID."""
    package = root / "runs" / "battle_c10" / "package"
    if any(p.is_symlink() or p.is_junction() for p in (package, *package.parents)):
        raise ValueError("unexpected redirect in C10 package path")
    profile = "PuertoRico.C10." + hashlib.sha256(str(package.resolve()).encode()).hexdigest()[:32]
    sources = _sources(root)
    expected = {name: h for name, (_, h) in sources.items()}
    if not package.exists():
        package.mkdir(parents=True)
        for name, (src, h) in sources.items():
            data = src.read_bytes()
            if hashlib.sha256(data).hexdigest() != h:
                raise ValueError(f"wrong C10 input: {name}")
            dest = package / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open("xb") as out:
                out.write(data)
        scratch = package / "tmp"
        scratch.mkdir(mode=0o700)
        sid = container_sid(profile, create=True)
        for path, flag, rights in (
            (package, "/grant:r", f"*{sid}:(OI)(CI)(RX)"),
            (scratch, "/grant:r", f"*{sid}:(OI)(CI)(M)"),
            (scratch, "/setintegritylevel", "(OI)(CI)L"),
        ):
            subprocess.run(
                ["icacls", str(path), flag, rights, "/T", "/Q"], check=True, capture_output=True
            )
        (package / "manifest.json").write_text(
            json.dumps({"profile": profile, "files": expected}), encoding="utf-8"
        )
    manifest = json.loads((package / "manifest.json").read_bytes())
    if manifest != {"profile": profile, "files": expected} or inventory(package) != expected:
        raise ValueError("C10 isolation package differs. Extract a clean copy to a new folder.")
    return package, profile


def _admit(root: Path, save_root: Path, package: Path, profile: str) -> None:
    """Check OS denials with real existing files and only grant a private scratch directory."""
    canaries = [p / f"probe-{uuid4().hex}.txt" for p in (package.parent, save_root)]
    probe = None
    try:
        for path in canaries:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("Synthetic C10 isolation check", encoding="ascii")
        probe = LpacProcess(package, profile, mode="probe")
        if probe.receive() != {"ready": True, "mode": "probe"}:
            raise IsolationUnavailable("invalid C10 isolation probe")
        result = probe.request(
            {
                "forbidden_files": [str(p) for p in (*canaries, root / "README.md")],
                "readonly_file": str(package / "c10.f32"),
                "scratch": str(package / "tmp" / f"probe-{uuid4().hex}.txt"),
            }
        )
        if (
            not result["package_readonly"]
            or not result["scratch_writable"]
            or len(result["file_checks"]) != 3
            or len(result["network_checks"]) != 2
            or not all(
                c["denied"] is True for c in [*result["file_checks"], *result["network_checks"]]
            )
        ):
            raise IsolationUnavailable("C10 file or network isolation check failed")
        print("C10 isolation: 3 file and 2 network denials, read-only weights.", flush=True)
    finally:
        if probe is not None:
            probe.close()
        for path in canaries:
            path.unlink(missing_ok=True)


class C10Provider:
    """Only validated public tensors and the full legal set cross this boundary."""

    def __init__(self, root: Path, save_root: Path) -> None:
        self.root, self.save_root = root, save_root
        self.lock = RLock()
        self.worker: LpacProcess | None = None
        self.frozen = identity()
        self.start()

    def identity(self) -> dict[str, Any]:
        return self.frozen

    def start(self) -> None:
        if self.frozen != identity():
            raise ValueError("C10 model adapter changed during play")
        package, profile = prepare(self.root)
        _admit(self.root, self.save_root, package, profile)
        worker = LpacProcess(package, profile)
        try:
            if worker.receive() != {
                "mode": "infer",
                "ready": True,
                "protocol": PROTOCOL,
                "weights": WEIGHTS_SHA,
            }:
                raise IsolationUnavailable("bad C10 handshake")
        except BaseException:
            worker.close()
            raise
        self.worker = worker

    def act(self, packet: dict[str, Any], legal_action_mask: Sequence[bool]) -> int:
        ids = [i for i, allowed in enumerate(legal_action_mask) if allowed]
        if packet.get("ids") != ids or not ids:
            raise ValueError("C10 mask and candidate IDs differ")
        if len(ids) == 1 and set(packet) == {"ids"}:
            return ids[0]
        if set(packet) != {"ids", "x", "memory", "keys", "extra"}:
            raise ValueError("C10 packet contains unexpected data")
        with self.lock:
            try:
                if self.worker is None:
                    self.start()
                assert self.worker is not None
                reply = self.worker.request(packet, timeout=10)
                action = reply.get("action_id")
                if set(reply) != {"action_id"} or type(action) is not int or action not in ids:
                    raise IsolationUnavailable("invalid C10 response")
                return action
            except Exception:
                self.close()
                raise

    def close(self) -> None:
        with self.lock:
            if self.worker is not None:
                self.worker.close()
                self.worker = None


class C10Registry:
    def __init__(self, base: ModelRegistry, root: Path, save_root: Path) -> None:
        self.base = base
        if any(r.model_id == MODEL_ID for r in base.registrations):
            raise ValueError("C10 is a reserved model identity")
        self.provider = C10Provider(root, save_root)

    def list_models(self) -> list[dict[str, Any]]:
        return [
            *self.base.list_models(),
            {
                "id": MODEL_ID,
                "model_id": MODEL_ID,
                "label": LABEL,
                "identity": self.provider.identity(),
                "available": True,
                "default": not self.base.registrations,
                "status": "READY",
                "blocker": None,
            },
        ]

    def resolve(self, model_id: str, frozen_identity: Mapping[str, Any] | None = None) -> Any:
        if model_id != MODEL_ID:
            return self.base.resolve(model_id, frozen_identity=frozen_identity)
        if frozen_identity is not None and canonical(dict(frozen_identity)) != canonical(
            self.provider.identity()
        ):
            raise ValueError("C10 frozen identity differs")
        return self.provider

    def close(self) -> None:
        self.provider.close()
        self.base.close()
