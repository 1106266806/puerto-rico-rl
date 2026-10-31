"""Per-process immutable worksheet values with independent, VBA-compatible references."""

from __future__ import annotations

import struct
from collections.abc import Iterator, MutableMapping
from types import MappingProxyType
from typing import Any

_BASES: dict[str, Any] = {}
_REFS: dict[type, type] = {}


def identical(a: Any, b: Any) -> bool:
    return type(a) is type(b) and (
        struct.pack("<d", a) == struct.pack("<d", b) if isinstance(a, float) else a == b
    )


def proxy_type(runtime: Any) -> type:
    if runtime.Ref not in _REFS:

        class CellRef(runtime.Ref):
            # The original Ref.set() remains the sole assignment/coercion method.
            def __init__(self, owner: Cells, key: tuple[Any, ...]) -> None:
                self.owner, self.key = owner, key

            @property
            def kind(self) -> str:
                return self.owner.raw(self.key)[0]

            @kind.setter
            def kind(self, value: str) -> None:
                self.owner.assign(self.key, value, self.value)

            @property
            def value(self) -> Any:
                return self.owner.raw(self.key)[1]

            @value.setter
            def value(self, value: Any) -> None:
                self.owner.assign(self.key, self.kind, value)

        _REFS[runtime.Ref] = CellRef
    return _REFS[runtime.Ref]


class Cells(MutableMapping):
    """Immutable base, per-instance writes/deletions; aliases observe the same local cell."""

    def __init__(self, base: Any, runtime: Any) -> None:
        self.base, self.runtime = base, runtime
        self.changed: dict[Any, tuple[str, Any]] = {}
        self.deleted: set[Any] = set()
        self.ref = proxy_type(runtime)

    def raw(self, key: Any) -> tuple[str, Any]:
        if key in self.deleted:
            raise KeyError(key)
        return self.changed[key] if key in self.changed else self.base[key]

    def assign(self, key: Any, kind: str, value: Any) -> None:
        self.deleted.discard(key)
        old = self.base.get(key)
        if old is not None and kind == old[0] and identical(value, old[1]):
            self.changed.pop(key, None)
        else:
            self.changed[key] = (kind, value)

    def __getitem__(self, key: Any) -> Any:
        self.raw(key)
        return self.ref(self, key)

    def __setitem__(self, key: Any, value: Any) -> None:
        self.assign(key, value.kind, value.value)

    def __delitem__(self, key: Any) -> None:
        self.raw(key)
        self.changed.pop(key, None)
        self.deleted.add(key)

    def __iter__(self) -> Iterator[Any]:
        yield from (key for key in self.base if key not in self.deleted)
        yield from (key for key in self.changed if key not in self.base)

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def setdefault(self, key: Any, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            self[key] = default
            return self[key]


def compact(bot: Any, runtime: Any, identity: str) -> None:
    """Verify every baseline value before sharing only immutable worksheet contents."""
    if isinstance(bot.policy.engine.cells, Cells):
        return
    original = bot.policy.engine.cells
    if identity not in _BASES:
        baseline = {}
        for key, ref in original.items():
            if type(ref.value) not in (str, int, float, bool, type(None), runtime.Single):
                raise ValueError("mutable worksheet baseline cannot be shared")
            baseline[key] = (ref.kind, ref.value)
        _BASES[identity] = MappingProxyType(baseline)
    baseline = _BASES[identity]
    if len(original) != len(baseline) or set(original) != set(baseline):
        raise ValueError("initial worksheet shapes differ")
    for key, ref in original.items():
        kind, value = baseline[key]
        if ref.kind != kind or not identical(ref.value, value):
            raise ValueError("initial worksheet contents differ")
    bot.policy.engine.cells = Cells(baseline, runtime)
    del original
    # Large VBA buffers (e.g. possible-results) start with identical scalar
    # values. Share only that immutable baseline; every write stays local.
    for name, array in bot.policy.engine.globals.items():
        if not isinstance(array, runtime.Array) or len(array.data) < 10000:
            continue
        if isinstance(array.data, Cells):
            continue
        identity_key = identity + ":array:" + name + ":" + repr(array.bounds)
        data = array.data
        if identity_key not in _BASES:
            base = {}
            for index, ref in data.items():
                if type(ref.value) not in (str, int, float, bool, type(None), runtime.Single):
                    raise ValueError("mutable array baseline cannot be shared")
                base[index] = (ref.kind, ref.value)
            _BASES[identity_key] = MappingProxyType(base)
        replacement = Cells(_BASES[identity_key], runtime)
        if set(data) != set(replacement.base):
            raise ValueError("array baseline shape mismatch")
        for index, ref in data.items():
            replacement.assign(index, ref.kind, ref.value)
        array.data = replacement
