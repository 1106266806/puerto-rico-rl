"""Evolver sessions layered over the existing battle journal and F21 store."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Any, Protocol
from uuid import uuid4

from puerto_rico.core.model import GameConfig
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.battle_allocation import play_allocation
from puerto_rico.server.battle_evolver_assets import (
    EVOLVER_ADAPTER_COMMIT,
    EVOLVER_ASSET_SHA256,
    EVOLVER_WORKBOOK_SHA256,
    verify_evolver_assets,
)
from puerto_rico.server.battle_evolver_policy import EvolverFrame, EvolverPolicyState, make_frame
from puerto_rico.server.battle_session import (
    ACTION_KINDS,
    GAME_PATTERN,
    PROTOCOL,
    BattleSession,
    BattleSessionStore,
    _apply_correction,
    action_label,
)
from puerto_rico.server.session_journal import SessionConflict, canonical, digest, read_verified

EVOLVER_MODEL_ID = "evolver-1.52"
_LABEL = "Evolver 1.52 · 社区 VBA 完整 Python 移植"


class PolicyState(Protocol):
    def apply(self, frame: EvolverFrame) -> int | None: ...

    def close(self) -> None: ...


StateFactory = Callable[[tuple[int, ...], str], PolicyState]
HistoryFrame = tuple[EvolverFrame, int | None]


def _evolver_identity(base: dict[str, Any]) -> dict[str, Any]:
    modules = dict(base.get("modules", {}))
    for path in sorted(Path(__file__).parent.glob("battle_evolver_*.py")):
        modules[f"server/{path.name}"] = sha256(path.read_bytes()).hexdigest()
    return {
        "contract": "local_battle_evolver_execution_v1",
        "source_sha256": digest({"base": base, "evolver": modules}),
        "modules": modules,
    }


class _LocalPolicy(EvolverPolicyState):
    """In-process reference for isolated, labelled test data only."""

    def close(self) -> None:
        pass


class _EvolverRegistration:
    def __init__(self, assets: Path, factory: StateFactory | None) -> None:
        self.assets = assets
        self.factory = factory

    def identity(self) -> dict[str, Any]:
        return {
            "model_id": EVOLVER_MODEL_ID,
            "label": _LABEL,
            "checkpoint_sha256": EVOLVER_ASSET_SHA256,
            "source_workbook_sha256": EVOLVER_WORKBOOK_SHA256,
            "adapter_commit": EVOLVER_ADAPTER_COMMIT,
            "action_schema_version": 3,
            "observation_contract": "evolver_public_board_v1",
            "inference_mode": "original_per_seat_dna_pool",
        }

    def list_models(self) -> list[dict[str, Any]]:
        try:
            self.resolve(EVOLVER_MODEL_ID)
        except (OSError, ValueError, RuntimeError):
            available = False
        else:
            available = True
        return [
            {
                "id": EVOLVER_MODEL_ID,
                "model_id": EVOLVER_MODEL_ID,
                "label": _LABEL,
                "identity": self.identity(),
                "available": available,
                "default": False,
                "status": "READY" if available else "MISSING_OR_INVALID_PACKAGE",
                "blocker": None if available else "Evolver 推理包缺失或核验失败",
            }
        ]

    def resolve(
        self, model_id: str, *, frozen_identity: dict[str, Any] | None = None
    ) -> _EvolverRegistration:
        if model_id != EVOLVER_MODEL_ID or (
            frozen_identity is not None and canonical(frozen_identity) != canonical(self.identity())
        ):
            raise ValueError("Evolver 冻结版本与对局记录不符")
        if self.factory is None:
            raise ValueError("Evolver 隔离推理包尚未准备完成")
        verify_evolver_assets(self.assets)
        return self


class _EvolverSession(BattleSession):
    def __init__(
        self,
        store: BattleSessionStore,
        directory: Path,
        manifest: dict[str, Any],
        provider: _EvolverRegistration,
        lock: Any,
    ) -> None:
        super().__init__(store, directory, manifest, provider, lock)
        self._ai_seats = tuple(
            i for i, source in enumerate(manifest["seat_sources"]) if source == "MODEL"
        )
        # The root game ID is a random UUID independent of the engine seed.
        self._policy_namespace = manifest.get("policy_namespace", self.identifier[7:])
        self._history: list[HistoryFrame] = []
        self._policy: tuple[int, PolicyState] | None = None
        if manifest["origin_steps"]:
            self._restore_origin()

    def _restore_origin(self) -> None:
        env = PuertoRicoEnv(GameConfig(player_names=tuple(self.manifest["seat_names"])))
        env.reset(seed=self.manifest["seed"])
        for step in self.manifest["origin_steps"]:
            kind = step["kind"]
            if kind == "CORRECTION":
                env = _apply_correction(env, step["patch"])
                continue
            action_id = step.get("action_id")
            self._remember(env, action_id)
            if kind == "ALLOCATION":
                play_allocation(env, step["internal_action_ids"])
            else:
                env.step(action_id)

    def _remember(self, env: PuertoRicoEnv, action_id: int | None) -> None:
        frame = make_frame(env, self._ai_seats)
        if frame is not None:
            self._history.append((frame, action_id if frame["decision"] is not None else None))

    def execute(self, record: dict[str, Any]) -> dict[str, Any]:
        request = record["request"]
        if request["kind"] in ACTION_KINDS:
            self._remember(self.env, request["payload"].get("action_id"))
        return super().execute(record)

    def _commit(self, envelope: dict[str, Any]) -> dict[str, Any]:
        if envelope["kind"] == "FORK":
            # Preserve the same seat DNA draws on every descendant branch.
            envelope["payload"]["child_spec"]["manifest"]["policy_namespace"] = (
                self._policy_namespace
            )
        return super()._commit(envelope)

    def discard_policy(self) -> None:
        if self._policy is not None:
            _, policy = self._policy
            self._policy = None
            policy.close()

    def advance(self, payload: dict[str, Any]) -> dict[str, Any]:
        envelope = self._envelope("ADVANCE", payload)
        with self.lock:
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            if self.inflight is not None:
                raise SessionConflict("该分支已有AI推理请求，请稍后核验回执")
            try:
                self._check_cursor(payload)
                if self.paused or self.env.done:
                    raise SessionConflict("对局暂停或已经终局")
                if self.env.agent_selection not in self._ai_seats:
                    raise SessionConflict("当前应由真人行动")
                frame = make_frame(self.env, self._ai_seats)
                assert frame is not None and frame["decision"] is not None
                decision = frame["decision"]
                offset, policy = self._policy if self._policy is not None else (0, None)
                pending = self._history[offset:]
                self._policy = None
                token = self.inflight = uuid4().hex
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
        try:
            if policy is None:
                assert self.provider.factory is not None
                policy = self.provider.factory(self._ai_seats, self._policy_namespace)
            for prior_frame, committed_action in pending:
                if policy.apply(prior_frame) != committed_action:
                    raise RuntimeError("Evolver 历史策略重建与已保存动作不符")
            action_id = policy.apply(frame)
            with self.lock:
                try:
                    self._check_cursor(payload)
                    if self.inflight != token or self.paused:
                        raise SessionConflict("推理期间局面已变化，结果已作废")
                    action = {
                        **payload,
                        "actor": decision["actor"],
                        "action_id": action_id,
                        "source": "MODEL",
                        "submitter": "SYSTEM",
                        "observation": decision["observation"],
                        "legal_action_ids": decision["legal_action_ids"],
                        "model_identity": self.manifest["model_identity"],
                        "decision_kind": decision["kind"],
                        "network_request": envelope,
                    }
                    self._check_action(action, human=False)
                    action["label"] = action_label(self.env, action_id)
                except (ValueError, SessionConflict) as exc:
                    self._reject(envelope, str(exc))
                result = self._commit(self._envelope("ACTION", action))
                if not self.env.done:
                    self._policy = (len(self._history), policy)
                    policy = None
                return result
        finally:
            with self.lock:
                if self.inflight == token:
                    self.inflight = None
            if policy is not None:
                policy.close()


class _EvolverStore(BattleSessionStore):
    def get(self, identifier: str) -> _EvolverSession:
        if GAME_PATTERN.fullmatch(identifier) is None:
            raise KeyError("unknown local game")
        with self.lock:
            lock = self.locks.setdefault(identifier, RLock())
        with lock:
            cached = self.sessions.get(identifier)
            if isinstance(cached, _EvolverSession):
                if not cached.recovery_required:
                    cached.verify_head()
                    return cached
                cached.discard_policy()
            directory = self.root / identifier
            path = directory / "manifest.json"
            if not path.is_file():
                raise KeyError("unknown local game")
            manifest = read_verified(path)
            if manifest.get("protocol") != PROTOCOL or manifest.get("session_id") != identifier:
                raise ValueError("unsupported local session manifest")
            if canonical(manifest.get("execution_identity")) != canonical(self.execution_identity):
                raise ValueError("Evolver session execution source identity differs")
            provider = self.get_registry().resolve(
                manifest["model_identity"]["model_id"], frozen_identity=manifest["model_identity"]
            )
            session = _EvolverSession(self, directory, manifest, provider, lock)
            session.recover()
            self.sessions[identifier] = session
            return session


class BattleEvolverStore(BattleSessionStore):
    """Advertise both policies while preserving F21's existing execution fingerprint."""

    def __init__(
        self,
        root: Path,
        registry: Any,
        *,
        assets: Path,
        test_mode: bool = False,
        execution_identity: dict[str, Any] | None = None,
        evolver_factory: StateFactory | None = None,
        allow_test_reference: bool = True,
    ) -> None:
        super().__init__(root, registry, test_mode=test_mode, execution_identity=execution_identity)
        if test_mode and allow_test_reference and evolver_factory is None:

            def local_state(seats: tuple[int, ...], namespace: str) -> PolicyState:
                return _LocalPolicy(assets, seats, namespace)

            evolver_factory = local_state
        self._evolver = _EvolverStore(
            root,
            _EvolverRegistration(assets, evolver_factory),
            test_mode=test_mode,
            execution_identity=_evolver_identity(self.execution_identity),
        )
        self._evolver.creation_lock = self.creation_lock

    def list_models(self) -> list[dict[str, Any]]:
        return super().list_models() + self._evolver.list_models()

    def create(self, payload: dict[str, Any], seed: int | None = None) -> BattleSession:
        if payload["model_id"] == EVOLVER_MODEL_ID:
            return self._evolver.create(payload, seed)
        return super().create(payload, seed)

    def get(self, identifier: str) -> BattleSession:
        if GAME_PATTERN.fullmatch(identifier) is None:
            raise KeyError("unknown local game")
        path = self.root / identifier / "manifest.json"
        if identifier in self._evolver.sessions or (
            identifier not in self.sessions
            and path.is_file()
            and read_verified(path)["model_identity"]["model_id"] == EVOLVER_MODEL_ID
        ):
            return self._evolver.get(identifier)
        return super().get(identifier)
