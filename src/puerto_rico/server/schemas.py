"""Transport schema seam reserved for the authoritative API."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CreateGameRequest:
    seed: int | None = None
