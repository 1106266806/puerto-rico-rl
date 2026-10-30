"""Strict, source-mapped translation of the audited Evolver VBA subset to Python.

This is deliberately not a general VBA interpreter. Unknown syntax fails the build.
Generated code preserves branches and ByRef storage; no strategy substitutions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .runtime import BUILTINS

TOKEN = re.compile(
    r'\s*("(?:[^"]|"")*"|&H[0-9A-F]+&?|\d+(?:\.\d*)?|[A-Za-z_][\w]*|<>|<=|>=|.)', re.I
)
PRECEDENCE = {
    "or": 1,
    "xor": 1,
    "and": 2,
    "=": 4,
    "<>": 4,
    "<": 4,
    ">": 4,
    "<=": 4,
    ">=": 4,
    "&": 5,
    "+": 6,
    "-": 6,
    "mod": 7,
    "\\": 8,
    "*": 9,
    "/": 9,
    "^": 11,
}


def logical_lines(text: str) -> list[tuple[int, str]]:
    """Remove comments only outside strings and join explicit continuations."""
    result, pending, start = [], "", 0
    for line_no, raw in enumerate(text.splitlines(), 1):
        string = False
        cleaned = ""
        for char in raw:
            if char == '"':
                string = not string
            if char == "'" and not string:
                break
            cleaned += char
        cleaned = cleaned.strip()
        if not pending:
            start = line_no
        if cleaned.endswith(" _"):
            pending += cleaned[:-1]
            continue
        cleaned = pending + cleaned
        pending = ""
        if cleaned:
            result.append((start, cleaned))
    if pending:
        raise ValueError("Unterminated line continuation")
    return result


def split_args(text: str) -> list[str]:
    tokens = TOKEN.findall(text)
    result: list[str] = []
    group: list[str] = []
    depth = 0
    for token in tokens:
        if token == "," and depth == 0:
            result.append(" ".join(group))
            group = []
            continue
        depth += (token == "(") - (token == ")")
        group.append(token)
    if group:
        result.append(" ".join(group))
    return result


@dataclass
class Declaration:
    name: str
    kind: str
    bounds: list[tuple[int, int]]


def declaration(text: str) -> Declaration:
    match = re.fullmatch(r"(\w+)\s*(?:\((.*?)\))?\s*(?:As\s+(\w+))?", text.strip(), re.I)
    if not match:
        raise ValueError(f"Unsupported declaration: {text}")
    name, dimensions, kind = match.groups()
    bounds = []
    if dimensions:
        for dimension in dimensions.split(","):
            ends = re.split(r"\s+To\s+", dimension.strip(), flags=re.I)
            bounds.append((0, int(ends[0])) if len(ends) == 1 else (int(ends[0]), int(ends[1])))
    return Declaration(name.lower(), (kind or "variant").lower(), bounds)


@dataclass
class Procedure:
    name: str
    kind: str
    args: list[Declaration]
    lines: list[tuple[int, str]]
    module: str


def parse_modules(sources: dict[str, str]) -> tuple[list[Declaration], list[Procedure]]:
    globals_, procedures, current = [], [], None
    for module, source in sources.items():
        for number, line in logical_lines(source):
            match = re.fullmatch(
                r"(?:Public |Private )?(Sub|Function) (\w+)\((.*?)\)(?: As (\w+))?", line, re.I
            )
            if match:
                if current:
                    raise ValueError("Nested procedure")
                typ, name, args, kind = match.groups()
                current = Procedure(
                    name.lower(),
                    (kind or "variant").lower() if typ.lower() == "function" else "sub",
                    [declaration(a) for a in split_args(args)],
                    [],
                    module,
                )
            elif re.fullmatch(r"End (Sub|Function)", line, re.I):
                if current is None:
                    raise ValueError("Unexpected procedure end")
                procedures.append(current)
                current = None
            elif current:
                current.lines.append((number, line))
            elif line.lower().startswith(("public ", "dim ")):
                globals_.append(declaration(line.split(" ", 1)[1]))
            elif not line.lower().startswith(("attribute ", "option ")):
                raise ValueError(f"Unsupported module statement {module}:{number}: {line}")
        if current:
            raise ValueError(f"Unterminated procedure in {module}")
    return globals_, procedures


class Expression:
    def __init__(self, text: str, variables: set[str], functions: set[str], with_: str | None):
        self.tokens: list[str] = TOKEN.findall(text)
        self.pos = 0
        self.variables, self.functions, self.with_ = variables, functions, with_

    def peek(self) -> str:
        return self.tokens[self.pos].lower() if self.pos < len(self.tokens) else ""

    def take(self, expected: str | None = None) -> str:
        token = self.tokens[self.pos]
        self.pos += 1
        if expected is not None and token.lower() != expected:
            raise ValueError(f"Expected {expected}, got {token}")
        return token

    def args(self) -> list[tuple[str, str | None]]:
        self.take("(")
        result = []
        while self.peek() != ")":
            result.append(self.parse())
            if self.peek() != ",":
                break
            self.take(",")
        self.take(")")
        return result

    def parse(self, minimum: int = 0) -> tuple[str, str | None]:
        token = self.take()
        name = token.lower()
        ref = None
        if name in ("not", "+", "-"):
            value, _ = self.parse(3 if name == "not" else 10)
            value = f"unary({name!r}, {value})"
        elif token == "(":
            value, _ = self.parse()
            self.take(")")
        elif token.startswith('"'):
            value = repr(token[1:-1].replace('""', '"'))
        elif name.startswith("&h"):
            number = int(name[2:].rstrip("&"), 16)
            value = str(number - 2**32 if number >= 2**31 else number)
        elif token[0].isdigit():
            value = token
        elif name in ("true", "false", "vbtextcompare", "vbyesno", "vbyes"):
            value = {
                "true": "True",
                "false": "False",
                "vbtextcompare": "1",
                "vbyesno": "4",
                "vbyes": "6",
            }[name]
        elif name in ("worksheets", "."):
            if name == "worksheets":
                sheet = self.args()[0][0]
                self.take(".")
            elif self.with_:
                sheet = self.with_
            else:
                raise ValueError("Member outside With")
            self.take("cells")
            cells = self.args()
            ref = f"e.cell({sheet}, {cells[0][0]}, {cells[1][0]})"
            value = ref + ".value"
            if self.peek() == ".":
                self.take(".")
                self.take("value")
        else:
            args = self.args() if self.peek() == "(" else None
            if name in self.variables:
                indices = "" if args is None else ", [" + ", ".join(a[0] for a in args) + "]"
                ref = f"e.ref({name!r}{indices})"
                value = ref + ".value"
            elif name in self.functions | BUILTINS | {"rnd", "msgbox", "inputbox"}:
                values = ", ".join(a[1] or f"Ref(value={a[0]})" for a in args or [])
                value = f"e.call({name!r}, [{values}])"
            else:
                raise ValueError(f"Unknown identifier: {name}")
        while self.peek() in PRECEDENCE and PRECEDENCE[self.peek()] >= minimum:
            op = self.take().lower()
            rhs, _ = self.parse(PRECEDENCE[op] + 1)
            value, ref = f"binary({op!r}, {value}, {rhs})", None
        return value, ref

    def complete(self) -> tuple[str, str | None]:
        result = self.parse()
        if self.pos != len(self.tokens):
            raise ValueError(f"Unparsed tokens: {self.tokens[self.pos :]}")
        return result


# UI-only and superseded interactive procedures are explicit unsupported entrypoints.
EXCLUDED = {
    "reallocate_colonists_old",
    "player_positions_colonists_old",
    "display_buildings_available",
    "display_scores",
    "strget_input",
}


class Compiler:
    def __init__(self, globals_: list[Declaration], procedures: list[Procedure]):
        self.globals, self.procedures = globals_, procedures
        self.functions = {p.name for p in procedures}
        self.output: list[str] = []
        self.mapping: dict[int, tuple[str, int]] = {}
        self.indent = 0
        self.serial = 0
        self.withs: list[str] = []
        self.blocks: list[dict[str, Any]] = []

    def emit(self, line: str) -> None:
        self.output.append("    " * self.indent + line)

    def exp(self, text: str) -> str:
        return Expression(
            text, self.variables, self.functions, self.withs[-1] if self.withs else None
        ).complete()[0]

    def ref(self, text: str) -> str:
        result = Expression(
            text, self.variables, self.functions, self.withs[-1] if self.withs else None
        ).complete()[1]
        if result is None:
            raise ValueError(f"Not an assignable reference: {text}")
        return result

    def finish(self) -> None:
        result = "None" if self.procedure.kind == "sub" else f"e.val({self.procedure.name!r})"
        self.emit(f"self.record({self.procedure.name!r}, args, {result})")
        self.emit(f"return {result}")

    def statement(self, line: str) -> None:
        low = line.lower()
        if low.startswith("dim "):
            return
        if low.startswith("if ") or low.startswith("elseif "):
            match = re.fullmatch(r"(?:If|ElseIf) (.*?) Then(?: (.*))?", line, re.I)
            if not match:
                raise ValueError(f"Unsupported If: {line}")
            condition, inline = match.groups()
            elseif = low.startswith("elseif")
            if elseif:
                self.indent -= 1
            self.emit(f"{'elif' if elseif else 'if'} {self.exp(condition)}:")
            self.indent += 1
            self.emit("pass")
            if inline:
                self.statement(inline)
                self.indent -= 1
            elif not elseif:
                self.blocks.append({"type": "if"})
        elif low == "else":
            self.indent -= 1
            self.emit("else:")
            self.indent += 1
            self.emit("pass")
        elif low == "end if":
            assert self.blocks.pop()["type"] == "if"
            self.indent -= 1
        elif low.startswith("for "):
            match = re.fullmatch(r"For (\w+) = (.*?) To (.*?)(?: Step (.*))?", line, re.I)
            if not match:
                raise ValueError(line)
            var, start, end, step = match.groups()
            self.serial += 1
            limit, delta = f"limit_{self.serial}", f"step_{self.serial}"
            self.emit(f"{self.ref(var)}.set({self.exp(start)})")
            self.emit(f"{limit}, {delta} = {self.exp(end)}, {self.exp(step or '1')}")
            value = self.exp(var)
            self.emit(f"while ({value} <= {limit} if {delta} >= 0 else {value} >= {limit}):")
            self.indent += 1
            self.emit("self.tick()")
            self.blocks.append({"type": "for", "var": var, "step": delta})
        elif low.startswith("next"):
            block = self.blocks.pop()
            assert block["type"] == "for"
            self.emit(f"{self.ref(block['var'])}.set({self.exp(block['var'])} + {block['step']})")
            self.indent -= 1
        elif low == "do" or low.startswith(("do until ", "do while ")):
            condition = "True" if low == "do" else self.exp(line.split(" ", 2)[2])
            if low.startswith("do until"):
                condition = "not (" + condition + ")"
            self.emit(f"while {condition}:")
            self.indent += 1
            self.emit("self.tick()")
            self.blocks.append({"type": "do"})
        elif low == "loop":
            assert self.blocks.pop()["type"] == "do"
            self.indent -= 1
        elif low.startswith("select case "):
            self.serial += 1
            var = f"case_{self.serial}"
            self.emit(f"{var} = {self.exp(line[12:])}")
            self.blocks.append({"type": "select", "var": var, "active": False})
        elif low.startswith("case "):
            block = self.blocks[-1]
            assert block["type"] == "select"
            first = not block["active"]
            if not first:
                self.indent -= 1
            case, var = line[5:], block["var"]
            if case.lower() == "else":
                self.emit("else:")
            else:
                conditions = []
                for item in split_args(case):
                    if item.lower().startswith("is "):
                        tokens = item.split(" ", 2)
                        conditions.append(f"binary({tokens[1]!r}, {var}, {self.exp(tokens[2])})")
                    elif re.search(r"\sTo\s", item, re.I):
                        a, b = re.split(r"\sTo\s", item, flags=re.I)
                        conditions.append(f"({self.exp(a)} <= {var} <= {self.exp(b)})")
                    else:
                        conditions.append(f"({var} == {self.exp(item)})")
                self.emit(f"{'if' if first else 'elif'} {' or '.join(conditions)}:")
            block["active"] = True
            self.indent += 1
            self.emit("pass")
        elif low == "end select":
            block = self.blocks.pop()
            assert block["type"] == "select"
            if block["active"]:
                self.indent -= 1
        elif low.startswith("with "):
            match = re.fullmatch(r"With Worksheets\((.*)\)", line, re.I)
            if not match:
                raise ValueError(line)
            self.serial += 1
            name = f"sheet_{self.serial}"
            self.emit(f"{name} = {self.exp(match[1])}")
            self.withs.append(name)
        elif low == "end with":
            self.withs.pop()
        elif low in ("exit function", "exit sub"):
            self.finish()
        elif low == "end":
            self.emit("raise RuntimeError('Upstream VBA End terminated execution')")
        elif low == "frmmanning.show":
            self.emit("raise NotImplementedError('Human manning form is not a headless decision')")
        elif low.startswith("call "):
            call = line[5:]
            if call.lower() == "frmgoods.display_goods":
                self.emit("pass  # Audited read-only form rendering; no game-state writes.")
            elif "." in call.split("(")[0]:
                self.emit(f"raise NotImplementedError({call!r})")
            else:
                self.emit(self.exp(call))
        elif low.startswith("msgbox "):
            self.emit(f"raise RuntimeError({self.exp(line[7:])})")
        elif "=" in line:
            # Assignment's first top-level equals, never an equals inside a string/call.
            tokens, depth, index = TOKEN.findall(line), 0, None
            for i, token in enumerate(tokens):
                if token == "=" and depth == 0:
                    index = i
                    break
                depth += (token == "(") - (token == ")")
            if index is None:
                raise ValueError(line)
            lhs, rhs = " ".join(tokens[:index]), " ".join(tokens[index + 1 :])
            self.emit(f"{self.ref(lhs)}.set({self.exp(rhs)})")
        else:
            raise ValueError(f"Unsupported statement: {line}")

    def compile(self) -> tuple[str, dict[int, tuple[str, int]]]:
        self.emit("# Generated locally from Tony Mitton's Evolver 1.52; do not redistribute.")
        self.emit("from scripts.evolver_port.runtime import Array, Frame, Ref, binary, unary")
        self.emit("GLOBALS = " + repr([(d.name, d.kind, d.bounds) for d in self.globals]))
        for procedure in self.procedures:
            self.procedure = procedure
            self.emit(f"\ndef {procedure.name}(self, args):")
            self.indent = 1
            if procedure.name in EXCLUDED:
                self.emit(f"raise NotImplementedError('UI/obsolete entry: {procedure.name}')")
                self.indent = 0
                continue
            locals_ = [
                declaration(line[4:])
                for _, line in procedure.lines
                if line.lower().startswith("dim ")
            ]
            self.variables = {d.name for d in self.globals + locals_ + procedure.args}
            if procedure.kind != "sub":
                locals_.append(Declaration(procedure.name, procedure.kind, []))
                self.variables.add(procedure.name)
            self.emit("local = {}")
            for i, arg in enumerate(procedure.args):
                self.emit(f"local[{arg.name!r}] = args[{i}]")
            for d in locals_:
                init = f"Array({d.kind!r}, {d.bounds!r})" if d.bounds else f"Ref({d.kind!r})"
                self.emit(f"local[{d.name!r}] = {init}")
            self.emit("e = Frame(self, local)")
            for number, line in procedure.lines:
                self.mapping[len(self.output) + 1] = (procedure.module, number)
                try:
                    self.statement(line)
                except Exception as exc:
                    raise ValueError(f"{procedure.module}:{number} {line}: {exc}") from exc
            if self.blocks or self.withs or self.indent != 1:
                raise ValueError(f"Unclosed blocks in {procedure.name}")
            self.finish()
            self.indent = 0
        self.emit(
            "\nFUNCTIONS = {" + ", ".join(f"{p.name!r}: {p.name}" for p in self.procedures) + "}"
        )
        source = "\n".join(self.output) + "\n"
        compile(source, "evolver_generated.py", "exec")
        return source, self.mapping
