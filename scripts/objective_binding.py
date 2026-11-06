"""Bind existing functions to an isolated experiment namespace, never edit old sources."""

import ast
import inspect
import textwrap
import types
from typing import Any


def bind(module: Any, **overrides: Any) -> Any:
    result = types.ModuleType(module.__name__ + "_objective")
    result.__dict__.update(vars(module))
    for key, value in vars(module).items():
        if isinstance(value, types.FunctionType) and value.__module__ == module.__name__:
            fn = types.FunctionType(
                value.__code__,
                result.__dict__,
                value.__name__,
                value.__defaults__,
                value.__closure__,
            )
            fn.__kwdefaults__ = value.__kwdefaults__
            fn.__annotations__ = value.__annotations__
            result.__dict__[key] = fn
    result.__dict__.update(overrides)
    return result


def adapted(function: Any, namespace: dict[str, Any], changes: list[tuple[str, str]]) -> Any:
    source = textwrap.dedent(inspect.getsource(function))
    for before, after in changes:
        if source.count(before) != 1:
            raise ValueError("frozen source adapter anchor changed: " + before[:80])
        source = source.replace(before, after, 1)
    ast.parse(source)
    local: dict[str, Any] = {}
    exec(
        compile(source, inspect.getsourcefile(function) + "[objective adapter]", "exec"),
        namespace,
        local,
    )
    return local[function.__name__]
