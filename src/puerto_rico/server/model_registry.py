"""Frozen model registry and the observation-only LPAC inference boundary."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import POLICY_OBSERVATION_SPEC, validate_policy_observation
from puerto_rico.server.windows_lpac import IsolationUnavailable, LpacProcess

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_ID = "F21_r0A"
F21_CHECKPOINT_SHA256 = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"
F21_WEIGHTS_SHA256 = "32A4F59E1D1C8A3B4F0D6C0EDD00D13CAA3F350EBB77654B04B5D3900BC19976"
F21_CONFIG_SHA256 = "A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437"
ENCODER_FIELDS = (
    "global_features",
    "players",
    "player_goods",
    "island",
    "buildings",
    "roles",
    "ships",
    "visible_plantations",
    "trading_house",
    "final_scores",
    "rank_by_player",
)
FIELD_SCALES = dict(
    zip(
        ENCODER_FIELDS,
        (100.0, 100.0, 12.0, 12.0, 12.0, 12.0, 12.0, 6.0, 6.0, 100.0, 4.0),
        strict=True,
    )
)


def file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest().upper()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class ModelRegistration:
    """Server-owned registration; never accepted from an action/create HTTP payload."""

    model_id: str
    checkpoint_sha256: str
    config_sha256: str
    package: Path
    hidden_dims: tuple[int, ...] = (128, 128)
    weights_sha256: str = F21_WEIGHTS_SHA256

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.model_id):
            raise ValueError("invalid registered model id")
        for value in (self.checkpoint_sha256, self.config_sha256, self.weights_sha256):
            if not re.fullmatch(r"[A-F0-9]{64}", value):
                raise ValueError("registered SHA256 must be uppercase hex")
        if not self.hidden_dims or any(type(n) is not int or n <= 0 for n in self.hidden_dims):
            raise ValueError("invalid model architecture")

    def identity(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "weights_sha256": self.weights_sha256,
            "checkpoint_sha256": self.checkpoint_sha256,
            "config_sha256": self.config_sha256,
            "observation_schema_version": 2,
            "action_schema_version": 3,
            "inference_mode": "deterministic",
            "architecture": "shared_actor_critic_relu_v1",
            "hidden_dims": list(self.hidden_dims),
            "ruleset_version": "basic-4p-v1",
            "inference_contract_version": 1,
        }


def inference_packet(
    observation: Mapping[str, Any], legal_action_mask: Sequence[bool]
) -> dict[str, Any]:
    """Validate and copy only the exact F21 schema; no debug/seed/path passthrough."""
    if set(observation) != set(POLICY_OBSERVATION_SPEC.shapes):
        raise ValueError("inference accepts only the fixed rules-visible observation fields")
    for value in observation.values():
        if type(value) is not np.ndarray:
            raise ValueError("inference observation must contain plain NumPy arrays")
    validate_policy_observation(observation)
    if len(legal_action_mask) != ActionCodec.action_space_size:
        raise ValueError("legal action mask size mismatch")
    if any(type(value) not in (bool, np.bool_) for value in legal_action_mask):
        raise ValueError("legal action mask must be boolean")
    mask = np.asarray(legal_action_mask, dtype=np.bool_)
    if not mask.any() or not np.array_equal(mask, observation["action_mask"]):
        raise ValueError("empty or inconsistent legal action mask")
    players = observation["players"]
    if not np.all(players[1:, 2] == -1) or not np.all(players[1:, 3] == 1) or players[0, 3] != 0:
        raise ValueError("AI observation contains public-table opponent VP")
    return {
        "observation": {key: value.tolist() for key, value in observation.items()},
        "legal_action_mask": mask.tolist(),
    }


def validate_package(registration: ModelRegistration) -> dict[str, Any]:
    """Hash every executable/dependency and reject linked or unmanifested files."""
    root = registration.package.resolve(strict=True)
    manifest: dict[str, Any] = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    if canonical(manifest.get("identity")) != canonical(registration.identity()):
        raise IsolationUnavailable("isolated package belongs to another frozen identity")
    files = manifest.get("files")
    if type(files) is not dict or not files:
        raise IsolationUnavailable("isolated package has no complete file inventory")
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise IsolationUnavailable("isolated package contains a filesystem link")
        if path.is_file() and "tmp" not in path.relative_to(root).parts[:1]:
            relative = path.relative_to(root).as_posix()
            if relative == "manifest.json":
                continue
            if path.stat().st_nlink != 1:
                raise IsolationUnavailable("isolated package contains a hardlink")
            actual.add(relative)
            if files.get(relative) != file_sha256(path):
                raise IsolationUnavailable(f"isolated package integrity mismatch: {relative}")
    if actual != set(files):
        raise IsolationUnavailable("isolated package inventory changed")
    if files.get("worker.py") != file_sha256(Path(__file__).with_name("isolated_policy_worker.py")):
        raise IsolationUnavailable("isolated worker differs from reviewed source")
    if files.get("runtime/Lib/asyncio/windows_events.py") != file_sha256(
        Path(__file__).with_name("isolated_windows_events.py")
    ):
        raise IsolationUnavailable("isolated asynchronous-I/O guard differs from reviewed source")
    spec = json.loads((root / "spec.json").read_text(encoding="utf-8-sig"))
    if files.get("assets/weights.pt") != registration.weights_sha256:
        raise IsolationUnavailable("derived weights do not match the frozen F21 export")
    expected = worker_spec(registration, registration.weights_sha256)
    if canonical(spec) != canonical(expected):
        raise IsolationUnavailable("isolated inference schema differs")
    profile = manifest.get("profile")
    if not isinstance(profile, str) or not re.fullmatch(
        r"PuertoRico\.Inference\.[a-f0-9]{32}", profile
    ):
        raise IsolationUnavailable("dedicated AppContainer profile missing")
    return manifest


def worker_spec(registration: ModelRegistration, weights_sha256: str) -> dict[str, Any]:
    return {
        "identity": registration.identity(),
        "weights_sha256": weights_sha256,
        "shapes": {key: list(value) for key, value in POLICY_OBSERVATION_SPEC.shapes.items()},
        "dtypes": dict(POLICY_OBSERVATION_SPEC.dtypes),
        "encoder_fields": list(ENCODER_FIELDS),
        "field_scales": FIELD_SCALES,
        "hidden_dims": list(registration.hidden_dims),
        "action_size": ActionCodec.action_space_size,
    }


class IsolatedPolicyProvider:
    """No inference is possible until native token, package, file and network checks pass."""

    def __init__(self, registration: ModelRegistration) -> None:
        self.registration = registration
        self._worker: LpacProcess | None = None
        self._lock = threading.RLock()
        self.isolation_evidence: dict[str, Any] | None = None

    def identity(self) -> dict[str, Any]:
        """Return expected frozen identity, not a claim that runtime admission passed."""
        return self.registration.identity()

    def _start(self) -> None:
        manifest = validate_package(self.registration)
        package = self.registration.package.resolve(strict=True)
        # Real, existing canaries outside the granted tree prove access denial, not ENOENT.
        probe_root = package.parent / "isolation-probes"
        probe_root.mkdir(exist_ok=True)
        canary = probe_root / f"{uuid4().hex}.txt"
        canary.write_text("Synthetic hidden-state canary; no game data", encoding="utf-8")
        save_root = ROOT / "runs" / "local_battle_ux"
        save_root.mkdir(parents=True, exist_ok=True)
        save_canary = save_root / f"isolation-probe-{uuid4().hex}.txt"
        save_canary.write_text("Synthetic save canary; no game data", encoding="utf-8")
        probe: LpacProcess | None = None
        try:
            probe = LpacProcess(package, manifest["profile"], mode="probe")
            if probe.receive() != {"ready": True, "mode": "probe"}:
                raise IsolationUnavailable("unexpected LPAC probe handshake")
            result = probe.request(
                {
                    "forbidden_files": [str(canary), str(save_canary), str(ROOT / "AGENTS.md")],
                    "readonly_file": str(package / "assets" / "weights.pt"),
                    "scratch": str(package / "tmp" / f"{uuid4().hex}.txt"),
                }
            )
            if (
                not result.get("package_readonly")
                or not result.get("scratch_writable")
                or len(result.get("file_checks", [])) != 3
                or len(result.get("network_checks", [])) != 2
                or not all(item.get("denied") is True for item in result["file_checks"])
                or not all(item.get("denied") is True for item in result["network_checks"])
            ):
                raise IsolationUnavailable(f"LPAC access-denial checks failed: {result}")
            self.isolation_evidence = result
        finally:
            if probe:
                probe.close()
            canary.unlink(missing_ok=True)
            save_canary.unlink(missing_ok=True)
        worker = LpacProcess(package, manifest["profile"])
        try:
            ready = worker.receive()
            if ready != {
                "ready": True,
                "mode": "infer",
                "weights_sha256": manifest["files"]["assets/weights.pt"],
                "torch_threads": 1,
                "torch_interop_threads": 1,
            }:
                raise IsolationUnavailable("isolated inference handshake differs")
        except BaseException:
            worker.close()
            raise
        self._worker = worker

    def act(self, observation: Mapping[str, Any], legal_action_mask: Sequence[bool]) -> int:
        packet = inference_packet(observation, legal_action_mask)
        with self._lock:
            try:
                if self._worker is None:
                    self._start()
                assert self._worker is not None
                response = self._worker.request(packet)
                action = response.get("action_id")
                if (
                    set(response) != {"action_id"}
                    or type(action) is not int
                    or not 0 <= action < len(legal_action_mask)
                    or not legal_action_mask[action]
                ):
                    raise IsolationUnavailable("isolated worker returned an invalid action")
                return action
            except BaseException:
                self.close()
                raise

    def close(self) -> None:
        with self._lock:
            if self._worker:
                self._worker.close()
                self._worker = None


class ModelRegistry:
    """Resolve complete frozen identities; changing a default never changes an old game."""

    def __init__(self, registrations: Sequence[ModelRegistration] | None = None) -> None:
        self.registrations = tuple(
            registrations
            if registrations is not None
            else [
                ModelRegistration(
                    DEFAULT_MODEL_ID,
                    F21_CHECKPOINT_SHA256,
                    F21_CONFIG_SHA256,
                    ROOT / "runs" / "battle_inference" / "package",
                )
            ]
        )
        self._providers: dict[str, IsolatedPolicyProvider] = {}
        self._lock = threading.RLock()
        keys = [canonical(item.identity()) for item in self.registrations]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate frozen model registration")

    @classmethod
    def from_file(cls, path: str | Path) -> ModelRegistry:
        """Load server-admin registrations; HTTP clients cannot supply package paths.

        Each model ID's final entry is its new-game default. Keep earlier complete
        identities registered while their games still need restoration.
        """
        source = Path(path).resolve(strict=True)
        payload = json.loads(source.read_text(encoding="utf-8-sig"))
        if type(payload) is not dict or set(payload) != {"models"}:
            raise ValueError("registry must contain exactly a models list")
        entries = payload["models"]
        if type(entries) is not list or not entries:
            raise ValueError("registry models must be a nonempty list")
        required = {
            "model_id",
            "checkpoint_sha256",
            "config_sha256",
            "weights_sha256",
            "package",
            "hidden_dims",
        }
        registrations = []
        for entry in entries:
            if type(entry) is not dict or set(entry) != required:
                raise ValueError("invalid registry entry fields")
            if any(type(entry[key]) is not str for key in required - {"hidden_dims"}):
                raise ValueError("registry identities and package paths must be strings")
            if type(entry["hidden_dims"]) is not list:
                raise ValueError("registered hidden_dims must be a list")
            package = Path(entry["package"])
            if not package.is_absolute():
                package = source.parent / package
            registrations.append(
                ModelRegistration(
                    model_id=entry["model_id"],
                    checkpoint_sha256=entry["checkpoint_sha256"],
                    config_sha256=entry["config_sha256"],
                    weights_sha256=entry["weights_sha256"],
                    package=package.resolve(),
                    hidden_dims=tuple(entry["hidden_dims"]),
                )
            )
        return cls(registrations)

    def list_models(self) -> list[dict[str, Any]]:
        result = []
        # One selected revision per model ID; retained registrations serve old identities.
        defaults = {item.model_id: item for item in self.registrations}
        for item in defaults.values():
            provisioned = (item.package / "manifest.json").is_file()
            result.append(
                {
                    "id": item.model_id,
                    "model_id": item.model_id,
                    "identity": item.identity(),
                    "available": provisioned,
                    "status": "REQUIRES_OS_PREFLIGHT" if provisioned else "MISSING_PACKAGE",
                    "blocker": None if provisioned else "独立隔离推理包尚未准备完成",
                    "default": item.model_id == DEFAULT_MODEL_ID,
                }
            )
        return result

    def resolve(
        self, model_id: str = DEFAULT_MODEL_ID, frozen_identity: Mapping[str, Any] | None = None
    ) -> IsolatedPolicyProvider:
        matches = [item for item in self.registrations if item.model_id == model_id]
        if frozen_identity is not None:
            frozen = canonical(dict(frozen_identity))
            matches = [item for item in matches if canonical(item.identity()) == frozen]
        if not matches:
            raise ValueError("model or complete frozen model identity is not registered")
        registration = matches[-1]
        key = canonical(registration.identity())
        with self._lock:
            if key not in self._providers:
                self._providers[key] = IsolatedPolicyProvider(registration)
            return self._providers[key]

    def close(self) -> None:
        for provider in self._providers.values():
            provider.close()
