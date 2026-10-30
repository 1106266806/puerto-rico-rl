"""Explicit VBA value/reference semantics used by generated Python opponents."""

from __future__ import annotations

import itertools
import math
import re
import struct
from collections.abc import Callable
from typing import Any


class Single(float):
    """IEEE binary32, as returned by VBA Rnd and its numeric expressions."""

    def __new__(cls, value: Any) -> Single:
        return super().__new__(cls, struct.unpack("<f", struct.pack("<f", value))[0])


class VBRng:
    """VB6 Rnd recurrence, seeded through the original negative-Rnd convention.

    Algorithm reference: Microsoft's MIT-licensed VBMath.vb implementation,
    https://github.com/dotnet/runtime/blob/main/src/libraries/
    Microsoft.VisualBasic.Core/src/Microsoft/VisualBasic/VBMath.vb
    """

    def __init__(self, seed: int):
        if not 0 <= seed < 2**24:
            raise ValueError("seed must be in [0, 2**24)")
        bits = struct.unpack("<I", struct.pack("<f", -seed - 1))[0]
        self.state = (bits + (bits >> 24)) & 0xFFFFFF
        self.random()  # Equivalent to the discarded Rnd(-seed-1) in the oracle.

    def random(self) -> Single:
        self.state = (self.state * 0x43FD43FD + 0xC39EC3) & 0xFFFFFF
        return Single(self.state / 16777216)


def cstr(value: Any) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def coerce(value: Any, kind: str) -> Any:
    if kind in ("integer", "long"):
        result = round(float(value)) if not isinstance(value, bool) else -int(value)
        bound = 32768 if kind == "integer" else 2147483648
        if not -bound <= result < bound:
            raise OverflowError((kind, value))
        return result
    if kind == "string":
        return cstr(value)
    if kind == "boolean":
        return bool(value)
    if kind == "single":
        return Single(value)
    if kind == "double":
        return float(value)
    return value


class Ref:
    """VBA variables and ByRef arguments retain the caller's storage."""

    def __init__(self, kind: str = "variant", value: Any = None):
        self.kind = kind
        self.value: Any = ("" if kind == "string" else 0) if value is None else value

    def set(self, value: Any) -> None:
        self.value = coerce(value, self.kind)


class Array:
    def __init__(self, kind: str, bounds: list[tuple[int, int]]):
        self.kind, self.bounds = kind, bounds
        self.data = {
            key: Ref(kind) for key in itertools.product(*(range(lo, hi + 1) for lo, hi in bounds))
        }

    def ref(self, indices: list[Any]) -> Ref:
        return self.data[tuple(coerce(i, "long") for i in indices)]


def binary(op: str, a: Any, b: Any) -> Any:
    if op == "&":
        return cstr(a) + cstr(b)
    if op in ("and", "or", "xor"):
        if isinstance(a, bool) and isinstance(b, bool):
            return {"and": a & b, "or": a | b, "xor": a ^ b}[op]
        a, b = coerce(a, "long"), coerce(b, "long")
        return {"and": a & b, "or": a | b, "xor": a ^ b}[op]
    if op == "+":
        result = a + b
        return Single(result) if single_expression(a, b) else result
    if op == "-":
        result = a - b
        return Single(result) if single_expression(a, b) else result
    if op == "*":
        result = a * b
        return Single(result) if single_expression(a, b) else result
    if op == "/":
        return a / b
    if op == "\\":
        return math.trunc(coerce(a, "long") / coerce(b, "long"))
    if op == "mod":
        a, b = coerce(a, "long"), coerce(b, "long")
        return a - math.trunc(a / b) * b
    if op == "^":
        return a**b
    return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


def single_expression(a: Any, b: Any) -> bool:
    return (isinstance(a, Single) or isinstance(b, Single)) and not (
        type(a) is float or type(b) is float
    )


def unary(op: str, value: Any) -> Any:
    if op == "not":
        return not value if isinstance(value, bool) else ~coerce(value, "long")
    return -value if op == "-" else +value


def builtin(name: str, args: list[Any]) -> Any:
    if name == "string":
        count, char = args
        return (chr(char) if isinstance(char, int) else char[:1]) * coerce(count, "long")
    if name == "cstr":
        return cstr(args[0])
    if name in ("cint", "clng"):
        return coerce(args[0], "integer" if name == "cint" else "long")
    if name in ("int", "fix", "abs", "len", "asc", "chr", "ucase", "lcase"):
        functions: dict[str, Callable[..., Any]] = {
            "int": math.floor,
            "fix": math.trunc,
            "abs": abs,
            "len": len,
            "asc": lambda x: ord(x[0]),
            "chr": lambda x: chr(coerce(x, "long")),
            "ucase": str.upper,
            "lcase": str.lower,
        }
        return functions[name](*args)
    if name == "val":
        match = re.match(r"^[\s]*([+-]?(?:\d+(?:\.\d*)?|\.\d+))", str(args[0]))
        return float(match[1]) if match else 0
    if name in ("left", "right"):
        value, length = args
        length = coerce(length, "long")
        if length < 0:
            raise ValueError("negative string length")
        return value[:length] if name == "left" else (value[-length:] if length else "")
    if name == "mid":
        value, start, *length = args
        start = coerce(start, "long")
        if start < 1:
            raise ValueError("Mid starts at 1")
        return (
            value[start - 1 : start - 1 + coerce(length[0], "long")]
            if length
            else value[start - 1 :]
        )
    if name == "instr":
        start, value, needle, *mode = args
        if mode and mode[0] == 1:
            value, needle = value.casefold(), needle.casefold()
        return value.find(needle, coerce(start, "long") - 1) + 1
    raise NotImplementedError(f"Unsupported builtin: {name}")


BUILTINS = set(
    "cstr cint clng int fix abs len asc chr ucase lcase val left right mid instr string".split()
)


class Frame:
    def __init__(self, engine: Engine, locals_: dict[str, Any]):
        self.engine, self.locals = engine, locals_

    def ref(self, name: str, indices: list[Any] | None = None) -> Ref:
        value = self.locals[name] if name in self.locals else self.engine.globals[name]
        if indices is not None:
            if not isinstance(value, Array):
                raise TypeError(f"{name} is not an array")
            return value.ref(indices)
        if not isinstance(value, Ref):
            raise TypeError(f"{name} requires array indices")
        return value

    def val(self, name: str, indices: list[Any] | None = None) -> Any:
        return self.ref(name, indices).value

    def cell(self, sheet: str, row: Any, col: Any) -> Ref:
        key = (sheet, coerce(row, "long"), coerce(col, "long"))
        return self.engine.cells.setdefault(key, Ref())

    def call(self, name: str, args: list[Ref]) -> Any:
        if name in BUILTINS:
            return builtin(name, [a.value for a in args])
        if name == "rnd":
            return self.engine.rnd()
        if name not in self.engine.functions:
            raise NotImplementedError(f"Unsupported UI/external call: {name}")
        return self.engine.functions[name](self.engine, args)


class Engine:
    """Independent headless legacy model; never used as our authoritative core."""

    def __init__(
        self,
        module: Any,
        sheets: dict[str, list[list[Any]]],
        seed: int = 0,
        tape: list[float] | None = None,
    ):
        # VBA declarations govern these heterogeneous scalar/array values.
        self.globals: dict[str, Any] = {
            name: Array(kind, bounds) if bounds else Ref(kind)
            for name, kind, bounds in module.GLOBALS
        }
        self.functions = module.FUNCTIONS
        self.cells = {
            (name, r + 1, c + 1): Ref(value=value)
            for name, rows in sheets.items()
            for r, row in enumerate(rows)
            for c, value in enumerate(row)
            if value != ""
        }
        self.rng, self.tape = VBRng(seed), tape
        self.draws: list[float] = []
        self.trace: list[dict[str, Any]] = []
        self.traced: set[str] = set()
        self.iterations = 0
        self.on_record: Callable[[str], None] | None = None

    def tick(self) -> None:
        self.iterations += 1
        if self.iterations > 1_000_000:
            raise RuntimeError("Legacy loop budget exhausted; no fallback action is substituted")

    def rnd(self) -> float:
        value = self.rng.random() if self.tape is None else Single(self.tape[len(self.draws)])
        self.draws.append(value)
        return value

    def call(self, name: str, *args: Any) -> Any:
        return self.functions[name.lower()](self, [Ref(value=a) for a in args])

    def snapshot(self) -> list[Any]:
        result: list[Any] = []
        for name, value in sorted(self.globals.items()):
            if name in ("intpossible_results", "lngplantation_colours"):
                continue
            if isinstance(value, Array):
                result.extend(ref.value for ref in value.data.values())
            else:
                result.append(value.value)
        return result

    def record(self, name: str, args: list[Ref], result: Any) -> None:
        if self.on_record is not None:
            self.on_record(name)
        if name in self.traced:
            self.trace.append(
                {
                    "name": name,
                    "args": [r.value for r in args],
                    "result": result,
                    "state": self.snapshot(),
                }
            )
