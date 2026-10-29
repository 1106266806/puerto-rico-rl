"""Disabled Windows I/O event loops for the dedicated synchronous inference runtime.

CPython 3.14's normal windows_events imports _overlapped, whose initialization
creates a Winsock socket before any loop is requested. LPAC must reject that.
PyTorch imports asyncio indirectly for type/debug helpers, but this worker never
runs asynchronous I/O. Preserve that import surface and explicitly reject every
Windows loop construction; this is dependency trimming, NOT a security boundary.
The native LPAC token independently denies network and external file access.
"""

from typing import Any

__all__ = (
    "SelectorEventLoop",
    "ProactorEventLoop",
    "IocpProactor",
    "_DefaultEventLoopPolicy",
    "_WindowsSelectorEventLoopPolicy",
    "_WindowsProactorEventLoopPolicy",
    "EventLoop",
)


class UnavailableWindowsEventLoop:
    """Any asynchronous-I/O request is outside this worker's supported contract."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("Windows asynchronous I/O is disabled in the synchronous LPAC worker")


SelectorEventLoop = UnavailableWindowsEventLoop
ProactorEventLoop = UnavailableWindowsEventLoop
IocpProactor = UnavailableWindowsEventLoop
_DefaultEventLoopPolicy = UnavailableWindowsEventLoop
_WindowsSelectorEventLoopPolicy = UnavailableWindowsEventLoop
_WindowsProactorEventLoopPolicy = UnavailableWindowsEventLoop
EventLoop = UnavailableWindowsEventLoop
