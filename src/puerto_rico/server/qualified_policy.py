"""Opt-in CPU policies for qualified local human-play packages."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from copy import deepcopy
from fractions import Fraction
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from threading import RLock
from types import ModuleType
from typing import Any

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.server.frozen_policy import (
    CONFIG_SHA256,
    FrozenPolicyProvider,
    FrozenPolicySpec,
    file_hash,
)
from puerto_rico.server.session_journal import digest

MEMBER_SHA256 = {
    "s0M": "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
    "s1M": "7f386ef58341033cbbcd2a08719cb7d22334092ba8d84ddb253a986f5b4ad3d5",
    "s2M": "69ea691e43e0da612f0c3cd603b4343fc0649ac97b96c978b93becc7dc5f9e4c",
}
N07_FILES = (
    "scripts/n07_public_policy.py",
    "scripts/n03_builder_gate.py",
    "scripts/n05_role_economy_policy.py",
)
N08_FILES = ("scripts/n08_ensemble_policy.py",)
N09_FILES = ("scripts/n09_settler_policy.py", "experiment_ops/core.py")
FIELDS = {
    "schema",
    "candidate",
    "weights",
    "config",
    "theta",
    "policy_sources",
    "selection_sha256",
    "source_commit",
    "qualification_scope",
}

PublicView = Callable[[], Mapping[str, Any]]


def _fingerprint(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[a-fA-F0-9]{64}", value) is None:
        raise ValueError("qualified runtime requires explicit SHA-256 fingerprints")
    return value.upper()


def _asset(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or ":" in relative or "\\" in relative:
        raise ValueError("qualified runtime requires package-relative asset paths")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != relative:
        raise ValueError("qualified runtime requires normalized package-relative asset paths")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError(f"qualified runtime asset is missing or outside the package: {relative}")
    return resolved


def _input(root: Path, asset: Any, expected: str) -> Path:
    if not isinstance(asset, dict) or set(asset) != {"path", "sha256"}:
        raise ValueError("qualified runtime asset record requires path and sha256")
    if _fingerprint(asset["sha256"]) != expected.upper():
        raise ValueError("qualified runtime input has the wrong registered fingerprint")
    return _asset(root, asset["path"])


def _theta(values: Any) -> tuple[float, ...] | None:
    if values is None:
        return None
    if (
        not isinstance(values, list)
        or len(values) != 8
        or any(type(value) is not str for value in values)
    ):
        raise ValueError("N07 requires eight frozen rational coefficients")
    try:
        exact = tuple(Fraction(value) for value in values)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("invalid qualified N07 coefficient") from exc
    if any(abs(part) > 8 or str(part) != raw for part, raw in zip(exact, values, strict=True)):
        raise ValueError("N07 coefficients must be canonical and bounded by eight")
    return tuple(map(float, exact))


class QualifiedPolicy:
    """Run the identical frozen kernel with the current seat's legal mask."""

    def __init__(
        self,
        candidate: str,
        models: dict[str, Any],
        kernel: ModuleType | None,
        theta: tuple[float, ...] | None,
        *,
        base_policy: str | None = None,
        settler_kernel: ModuleType | None = None,
    ) -> None:
        self.base_arm = candidate[-1] if base_policy is None else base_policy
        self.models = models
        self.kernel = kernel
        self.theta = theta
        self.settler_kernel = settler_kernel

    def _forward(
        self,
        observation: dict[str, Any],
        mask: tuple[bool, ...],
        members: tuple[str, ...] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        from puerto_rico.rl.ppo import (
            encode_policy_observation,
            require_torch,
            select_masked_action,
        )

        torch = require_torch()
        tensor = torch.as_tensor(
            encode_policy_observation(observation), dtype=torch.float32, device="cpu"
        ).unsqueeze(0)
        legal = torch.as_tensor(mask, dtype=torch.bool, device="cpu").unsqueeze(0)
        with torch.inference_mode():
            names = tuple(self.models) if members is None else members
            logits = {name: self.models[name].model(tensor)[0] for name in names}
            if any(
                item.device.type != "cpu"
                or item.dtype != torch.float32
                or item.shape != legal.shape
                for item in logits.values()
            ):
                raise ValueError("qualified runtime model violated the CPU FP32 logit contract")
            original, _, _ = select_masked_action(logits["s0M"], legal, deterministic=True)
        return int(original[0].item()), {name: result[0].numpy() for name, result in logits.items()}

    def _ensemble_choice(
        self,
        decision: DecisionRequest,
        mask: tuple[bool, ...],
        original: int,
        logits: dict[str, Any],
    ) -> int:
        assert self.kernel is not None
        return self.kernel.select_ensemble_action(
            self.base_arm,
            decision,
            mask,
            focal_seat=decision.actor,
            original_action_id=original,
            member_logits=logits,
        ).actual_action_id

    def _settler_choice(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        mask: tuple[bool, ...],
        public_view: PublicView,
    ) -> int:
        assert self.settler_kernel is not None
        # Only V votes on ordinary Settler; the selector always ranks via raw s0M.
        if self.base_arm == "V":
            original, logits = self._forward(observation, mask)
            baseline = self._ensemble_choice(decision, mask, original, logits)
        else:
            baseline, logits = self._forward(observation, mask, ("s0M",))
        return self.settler_kernel.select_settler_action(
            public_view(), decision, mask, logits["s0M"], original_action_id=baseline
        ).actual_action_id

    def act_with_public_view(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        mask: tuple[bool, ...],
        public_view: PublicView,
    ) -> int:
        """Lazily request the rules-visible board only in registered phases."""
        if (
            self.settler_kernel is not None
            and decision.kind is self.settler_kernel.SETTLER_DECISION
        ):
            return self._settler_choice(observation, decision, mask, public_view)
        base = self.models["s0M"]
        if self.base_arm == "A":
            return base.act(observation, decision, mask)
        assert self.kernel is not None
        if self.theta is not None:
            if decision.kind not in self.kernel.INTERVENTION_DECISIONS:
                return base.act(observation, decision, mask)
            original, logits = self._forward(observation, mask)
            return self.kernel.select_public_action(
                public_view(),
                decision,
                mask,
                logits["s0M"].tolist(),
                self.theta,
                original_action_id=original,
            ).actual_action_id

        if not self.kernel.uses_ensemble(self.base_arm, decision, focal_seat=decision.actor):
            return base.act(observation, decision, mask)
        original, logits = self._forward(observation, mask)
        return self._ensemble_choice(decision, mask, original, logits)


class QualifiedPolicyProvider:
    """Verify packaged evidence identities before loading frozen expert weights."""

    requires_separate_save_path = True

    def __init__(self, root: Path, descriptor: dict[str, Any]) -> None:
        descriptor = deepcopy(descriptor)
        if not isinstance(descriptor, dict):
            raise ValueError("unsupported qualified runtime descriptor")
        n09 = descriptor.get("candidate") == "N09_P"
        if (
            set(descriptor) != (FIELDS | {"base_policy"} if n09 else FIELDS)
            or type(descriptor["schema"]) is not int
            or descriptor["schema"] != 1
        ):
            raise ValueError("unsupported qualified runtime descriptor")
        candidate = descriptor["candidate"]
        if candidate not in ("N07_M", "N08_Y", "N08_V", "N09_P", "N10_M"):
            raise ValueError("unknown qualified playable candidate")
        self._base_arm = descriptor["base_policy"] if n09 else candidate[-1]
        if self._base_arm not in ("A", "M", "Y", "V"):
            raise ValueError("unknown qualified N09 base policy")
        self._theta = _theta(descriptor["theta"])
        if (self._base_arm == "M") != (self._theta is not None):
            raise ValueError("the qualified descriptor has coefficients for the wrong candidate")

        root = root.resolve()
        config = _input(root, descriptor["config"], CONFIG_SHA256)
        sources = descriptor["policy_sources"]
        ensemble = self._base_arm in ("Y", "V")
        base_sources = N08_FILES if ensemble else N07_FILES if self._base_arm == "M" else ()
        required_sources = base_sources
        if n09:
            required_sources = N09_FILES + N07_FILES + (N08_FILES if ensemble else ())
        if not isinstance(sources, dict) or set(sources) != set(required_sources):
            raise ValueError("qualified runtime policy source inventory differs")
        self._sources = {
            relative: (_asset(root, relative), _fingerprint(sources[relative]))
            for relative in required_sources
        }
        self._kernel = base_sources[0] if base_sources else None
        self._settler_kernel = N09_FILES[0] if n09 else None

        weights = descriptor["weights"]
        members = tuple(MEMBER_SHA256) if ensemble else ("s0M",)
        if not isinstance(weights, dict) or set(weights) != set(members):
            raise ValueError("qualified runtime checkpoint inventory differs")
        self._providers = {
            name: FrozenPolicyProvider(
                FrozenPolicySpec(
                    model_id=name,
                    checkpoint=_input(root, weights[name], MEMBER_SHA256[name]),
                    checkpoint_sha256=MEMBER_SHA256[name],
                    config=config,
                    config_sha256=CONFIG_SHA256,
                    checkpoint_format="expert_pool_model",
                )
            )
            for name in members
        }
        scope = descriptor["qualification_scope"]
        source_commit = descriptor["source_commit"]
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("qualified runtime requires the selected evaluation scope")
        if (
            not isinstance(source_commit, str)
            or re.fullmatch("[a-f0-9]{40}", source_commit) is None
        ):
            raise ValueError("qualified runtime requires the selection source commit")
        self._identity = {
            "model_id": candidate,
            "checkpoint_sha256": MEMBER_SHA256["s0M"].upper(),
            "member_checkpoint_sha256": {name: MEMBER_SHA256[name].upper() for name in members},
            "config_sha256": CONFIG_SHA256,
            "device": "cpu",
            "inference_mode": "deterministic",
            "action_selection": "masked_fp64_soft_vote"
            if ensemble
            else "public_theta_masked_argmax",
            "runtime_descriptor_sha256": digest(descriptor).upper(),
            "selection_sha256": _fingerprint(descriptor["selection_sha256"]),
            "source_commit": source_commit,
            "evaluation_scope": scope,
        }
        if n09:
            self._identity.update(
                base_policy=self._base_arm, action_selection="settler_capacity_masked_argmax"
            )
        self._policy: QualifiedPolicy | None = None
        self._lock = RLock()

    def identity(self) -> dict[str, Any]:
        """Return public provenance after verifying all bound asset bytes."""
        for path, expected in self._sources.values():
            if file_hash(path) != expected:
                raise ValueError(f"qualified runtime policy source hash mismatch: {path.name}")
        for provider in self._providers.values():
            provider.identity()
        return deepcopy(self._identity)

    @staticmethod
    def _module_name(filename: str) -> str:
        return filename.removesuffix(".py").replace("/", ".")

    def _load_kernels(self) -> tuple[ModuleType | None, ModuleType | None]:
        try:
            for relative, (path, _) in self._sources.items():
                module = self._module_name(relative)
                spec = find_spec(module)
                if spec is None or spec.origin is None or Path(spec.origin).resolve() != path:
                    raise ValueError(f"qualified runtime cannot import the pinned module: {module}")
            base = import_module(self._module_name(self._kernel)) if self._kernel else None
            settler = (
                import_module(self._module_name(self._settler_kernel))
                if self._settler_kernel
                else None
            )
            return base, settler
        except ImportError as exc:
            raise ValueError("qualified runtime cannot import its pinned policy sources") from exc

    def get(self) -> QualifiedPolicy:
        with self._lock:
            self.identity()
            if self._policy is None:
                kernel, settler = self._load_kernels()
                models = {name: provider.get() for name, provider in self._providers.items()}
                self._policy = QualifiedPolicy(
                    self._identity["model_id"],
                    models,
                    kernel,
                    self._theta,
                    base_policy=self._base_arm,
                    settler_kernel=settler,
                )
            return self._policy


def build_qualified_provider(root: Path, descriptor: dict[str, Any]) -> QualifiedPolicyProvider:
    """Build an explicitly requested local candidate without modifying global defaults."""
    return QualifiedPolicyProvider(root, descriptor)
