"""One-shot pause fault injection; production scheduling is unchanged."""

from dataclasses import dataclass


@dataclass
class PauseOnce:
    threshold: int = 4
    injected: bool = False
    requested: bool = False

    def after_commit(self, completed: int, total: int) -> None:
        if not 0 <= completed <= total:
            raise ValueError("invalid completion count")
        if not self.injected and self.threshold <= completed < total:
            self.injected = True
            self.requested = True

    def resume(self) -> None:
        if not self.injected or not self.requested:
            raise AssertionError("resume requires an injected pause")
        self.requested = False

    def wave_done(self, completed: int, total: int, in_flight: set[str]) -> bool:
        return (completed == total and not in_flight) or (self.requested and not in_flight)
