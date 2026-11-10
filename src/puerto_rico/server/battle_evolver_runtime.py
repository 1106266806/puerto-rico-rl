"""Host side of the bounded Evolver protocol over the existing Windows LPAC."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from puerto_rico.server.windows_lpac import IsolationUnavailable, LpacProcess

if TYPE_CHECKING:
    from puerto_rico.server.battle_evolver_policy import EvolverFrame

EVOLVER_PROTOCOL = "battle-evolver-lpac-v1"


class EvolverRuntime:
    """One process for the copied and admitted Evolver package."""

    def __init__(
        self, package: Path, profile: str, *, verify: Callable[[], None] | None = None
    ) -> None:
        self._package = package
        self._profile = profile
        self._verify = verify
        self._worker: LpacProcess | None = None
        self._lock = RLock()
        self._generation = 0

    def _start(self) -> None:
        if self._verify is not None:
            self._verify()
        worker = LpacProcess(self._package, self._profile)
        try:
            if worker.receive() != {"ready": True, "mode": "infer", "protocol": EVOLVER_PROTOCOL}:
                raise IsolationUnavailable("Evolver LPAC worker identity differs")
        except BaseException:
            worker.close()
            raise
        self._worker = worker

    def new_state(self, ai_seats: tuple[int, ...], policy_namespace: str) -> EvolverRuntimeState:
        with self._lock:
            if self._worker is None:
                self._start()
            handle = uuid4().hex
            response = self._request(
                self._generation,
                {"op": "OPEN", "handle": handle, "seats": ai_seats, "namespace": policy_namespace},
            )
            if response != {"ok": True}:
                self.close()
                raise IsolationUnavailable("Evolver could not initialize its seat policies")
            return EvolverRuntimeState(self, self._generation, handle)

    def _request(
        self, generation: int, packet: dict[str, Any], timeout: float = 60
    ) -> dict[str, Any]:
        with self._lock:
            worker = self._worker
            if worker is None or generation != self._generation:
                raise IsolationUnavailable("Evolver state requires reconstruction")
            try:
                return worker.request(packet, timeout=timeout)
            except Exception:
                self.close()
                raise

    def _discard(self, generation: int) -> None:
        with self._lock:
            if generation == self._generation:
                self.close()

    def close(self) -> None:
        with self._lock:
            worker, self._worker = self._worker, None
            self._generation += 1
            if worker is not None:
                worker.close()


class EvolverRuntimeState:
    """An opaque seat set. Discard it whenever the candidate action is not committed."""

    def __init__(self, runtime: EvolverRuntime, generation: int, handle: str) -> None:
        self._runtime = runtime
        self._generation = generation
        self._handle = handle
        self._closed = False

    def apply(self, frame: EvolverFrame | None) -> int | None:
        if self._closed:
            raise IsolationUnavailable("Evolver state is closed")
        if frame is None:
            return None
        response = self._runtime._request(
            self._generation, {"op": "APPLY", "handle": self._handle, "frame": frame}
        )
        if response == {"expired": True}:
            raise IsolationUnavailable("Evolver state expired and requires reconstruction")
        decision = frame["decision"]
        action = response.get("action_id")
        valid = (
            action is None
            if decision is None
            else type(action) is int and action in decision["legal_action_ids"]
        )
        if set(response) != {"action_id"} or not valid:
            self._runtime._discard(self._generation)
            raise IsolationUnavailable("Evolver worker returned an invalid action")
        return action

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._runtime._request(
                    self._generation, {"op": "DROP", "handle": self._handle}, timeout=2
                )
            except Exception:
                # Cleanup must not mask a game commit or its original error.
                pass
