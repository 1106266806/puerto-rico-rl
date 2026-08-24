"""Domain errors raised by the core engine."""


class PuertoRicoError(Exception):
    """Base class for expected domain failures."""


class ConfigurationError(PuertoRicoError):
    """Raised when a game configuration is not supported."""


class InvalidStateError(PuertoRicoError):
    """Raised when a state violates a core invariant."""


class IllegalActionError(PuertoRicoError):
    """Raised when an action is not legal for the current decision."""


class GameOverError(IllegalActionError):
    """Raised when a normal action is submitted after the game ended."""
