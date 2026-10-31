"""Lossless P2 checkpoint boundary around unchanged frozen experts.

Never call the legacy JSON snapshot or Ref.set: both erase observable VBA types.
Only built-in checkpoint values cross process boundaries; no vendor class is pickled.
"""

from __future__ import annotations

import importlib
import math
import pickle
import zlib
from typing import Any

from puerto_rico.bots.expert_pool.assets import sha
from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.rl.expert_pool_p2_cells import Cells
from puerto_rico.rl.expert_pool_p2_cells import compact as compact_cells

CODEC = "p2-expert-typed-v1"
KINDS = {"integer", "long", "string", "boolean", "single", "double", "variant"}


def _runtime(bot: FrozenExpert) -> Any:
    return importlib.import_module(type(bot.policy.engine).__module__)


def compact(bot: FrozenExpert) -> None:
    if bot.entry["row"] is not None:
        compact_cells(bot, _runtime(bot), sha(bot.root / "control/expert_manifest.json"))


def _pack(value: Any, runtime: Any) -> tuple[str, Any]:
    cls = type(value)
    if cls is runtime.Single:
        if not math.isfinite(value):
            raise ValueError("nonfinite Single expert state")
        return ("Single", float(value))
    if cls in (type(None), bool, int, float, str):
        if cls is float and not math.isfinite(value):
            raise ValueError("nonfinite expert state")
        return (cls.__name__, value)
    if cls in (list, tuple, set):
        items = sorted(value) if cls is set else value
        return (cls.__name__, [_pack(v, runtime) for v in items])
    if cls is dict:
        return ("dict", [(_pack(k, runtime), _pack(v, runtime)) for k, v in value.items()])
    raise ValueError("unsupported expert value type: " + cls.__name__)


def _unpack(value: Any, runtime: Any) -> Any:
    if type(value) is not tuple or len(value) != 2:
        raise ValueError("invalid typed expert value")
    tag, raw = value
    basic = {"NoneType": type(None), "bool": bool, "int": int, "float": float, "str": str}
    if tag in basic:
        if type(raw) is not basic[tag] or (tag == "float" and not math.isfinite(raw)):
            raise ValueError("expert value tag/type mismatch")
        return raw
    if tag == "Single":
        if type(raw) is not float or not math.isfinite(raw) or runtime.Single(raw) != raw:
            raise ValueError("invalid Single representation")
        return runtime.Single(raw)
    if tag in {"list", "tuple", "set", "dict"}:
        if type(raw) is not list:
            raise ValueError("invalid expert collection")
        if tag == "dict":
            items = [(_unpack(k, runtime), _unpack(v, runtime)) for k, v in raw]
            result = dict(items)
            if len(result) != len(items):
                raise ValueError("duplicate expert key")
            return result
        items = [_unpack(v, runtime) for v in raw]
        return {"list": list, "tuple": tuple, "set": set}[tag](items)
    raise ValueError("unknown expert type tag")


def capture(bot: FrozenExpert) -> dict[str, Any]:
    """Capture raw VM storage, including unassigned numeric zero types."""
    result = {
        "codec": CODEC,
        "policy_id": bot.policy_id,
        "asset_manifest_sha256": sha(bot.root / "control/expert_manifest.json"),
        "seat": bot.seat,
        "boundary": bot.boundary,
        "queue_decision": bot.queue_decision,
        "vm": None,
    }
    if bot.entry["row"] is None:
        return result
    engine, runtime = bot.policy.engine, _runtime(bot)
    if engine.on_record is not None:
        raise ValueError("active expert callback cannot be checkpointed")
    result["vm"] = {
        "queue": _pack(bot.policy.queue, runtime),
        "calls": _pack(dict(bot.policy.calls), runtime),
        "rng": _pack(engine.rng.state, runtime),
        "engine": {
            k: _pack(getattr(engine, k), runtime)
            for k in ("tape", "draws", "trace", "traced", "iterations")
        },
        "globals": {
            name: {
                "kind": item.kind,
                "bounds": list(item.bounds) if isinstance(item, runtime.Array) else None,
                "data": [
                    (index, ref.kind, _pack(ref.value, runtime)) for index, ref in item.data.items()
                ]
                if isinstance(item, runtime.Array)
                else _pack(item.value, runtime),
            }
            for name, item in engine.globals.items()
        },
        "cells": [
            (index, ref.kind, _pack(ref.value, runtime)) for index, ref in engine.cells.items()
        ],
    }
    # Every mutable container above is newly allocated. Leaf values/indices are
    # immutable; another pickle round trip would duplicate the entire workbook
    # in memory without adding isolation. dumps() serializes these fresh values.
    return result


def restore(bot: FrozenExpert, value: dict[str, Any]) -> None:
    """Validate the complete schema, then restore raw storage without assignment coercion."""
    keys = {
        "codec",
        "policy_id",
        "asset_manifest_sha256",
        "seat",
        "boundary",
        "queue_decision",
        "vm",
    }
    if type(value) is not dict or set(value) != keys or value["codec"] != CODEC:
        raise ValueError("unsupported expert checkpoint codec/schema")
    if type(value["seat"]) is not int or not 0 <= value["seat"] < 4:
        raise ValueError("expert checkpoint seat type mismatch")
    if (value["policy_id"], value["seat"], value["asset_manifest_sha256"]) != (
        bot.policy_id,
        bot.seat,
        sha(bot.root / "control/expert_manifest.json"),
    ):
        raise ValueError("expert checkpoint identity mismatch")
    for name in ("boundary", "queue_decision"):
        if value[name] is not None and type(value[name]) is not tuple:
            raise ValueError("expert boundary type mismatch")
        if value[name] is not None:
            parts = value[name]
            expected = (int, int, int) if name == "boundary" else (int, int, str, int)
            if len(parts) != len(expected) or any(
                type(v) is not t for v, t in zip(parts, expected, strict=True)
            ):
                raise ValueError("expert boundary field type mismatch")
    vm = value["vm"]
    if bot.entry["row"] is None:
        if vm is not None:
            raise ValueError("unexpected VM for M expert")
    else:
        engine, runtime = bot.policy.engine, _runtime(bot)
        if type(vm) is not dict or set(vm) != {
            "queue",
            "calls",
            "rng",
            "engine",
            "globals",
            "cells",
        }:
            raise ValueError("incomplete expert VM state")
        if set(vm["globals"]) != set(engine.globals):
            raise ValueError("expert global set mismatch")
        for name, item in engine.globals.items():
            row = vm["globals"][name]
            bounds = list(item.bounds) if isinstance(item, runtime.Array) else None
            if (
                set(row) != {"kind", "bounds", "data"}
                or row["kind"] != item.kind
                or row["bounds"] != bounds
            ):
                raise ValueError("expert declaration mismatch")
            if bounds is not None:
                indices = [index for index, _, _ in row["data"]]
                if len(set(indices)) != len(indices) or set(indices) != set(item.data):
                    raise ValueError("expert array index mismatch")
                for index, kind, raw in row["data"]:
                    if kind != item.data[index].kind:
                        raise ValueError("expert array kind mismatch")
                    _unpack(raw, runtime)
            else:
                _unpack(row["data"], runtime)
        cell_keys = [index for index, _, _ in vm["cells"]]
        if len(set(cell_keys)) != len(cell_keys):
            raise ValueError("duplicate worksheet cell")
        for index, kind, raw in vm["cells"]:
            if (
                type(index) is not tuple
                or len(index) != 3
                or type(index[0]) is not str
                or any(type(i) is not int or i < 1 for i in index[1:])
                or kind not in KINDS
            ):
                raise ValueError("invalid worksheet cell")
            _unpack(raw, runtime)
        expected_engine = {"tape", "draws", "trace", "traced", "iterations"}
        if set(vm["engine"]) != expected_engine:
            raise ValueError("incomplete VM control state")
        control = {k: _unpack(v, runtime) for k, v in vm["engine"].items()}
        queue, calls, rng = (_unpack(vm[k], runtime) for k in ("queue", "calls", "rng"))
        if (
            type(queue) is not list
            or any(type(a) is not int or not 0 <= a < 3393 for a in queue)
            or type(calls) is not dict
            or type(rng) is not int
            or not 0 <= rng < 2**24
            or any(type(k) is not str or type(v) is not int or v < 0 for k, v in calls.items())
            or type(control["iterations"]) is not int
            or type(control["draws"]) is not list
            or type(control["trace"]) is not list
            or type(control["traced"]) is not set
            or (control["tape"] is not None and type(control["tape"]) is not list)
        ):
            raise ValueError("invalid VM control types")
        # Validation above is complete before changing any live storage.
        for name, item in engine.globals.items():
            row = vm["globals"][name]
            if row["bounds"] is None:
                item.value = _unpack(row["data"], runtime)
            else:
                for index, _, raw in row["data"]:
                    item.data[index].value = _unpack(raw, runtime)
        if isinstance(engine.cells, Cells):
            replacement = Cells(engine.cells.base, runtime)
            replacement.deleted = set(replacement.base) - set(cell_keys)
            for index, kind, raw in vm["cells"]:
                replacement.assign(index, kind, _unpack(raw, runtime))
            engine.cells = replacement
        else:
            engine.cells = {}
            for index, kind, raw in vm["cells"]:
                ref = runtime.Ref(kind)
                ref.value = _unpack(raw, runtime)
                engine.cells[index] = ref
        for name, item in control.items():
            setattr(engine, name, item)
        engine.rng.state = rng
        bot.policy.queue = queue
        bot.policy.calls.clear()
        bot.policy.calls.update(calls)
    bot.boundary, bot.queue_decision = value["boundary"], value["queue_decision"]


def dumps(bot: FrozenExpert) -> bytes:
    return zlib.compress(pickle.dumps(capture(bot), protocol=5), level=1)


def loads(value: bytes) -> dict[str, Any]:
    result = pickle.loads(zlib.decompress(value))
    if type(result) is not dict or result.get("codec") != CODEC:
        raise ValueError("legacy/lossy expert state refused")
    return result
