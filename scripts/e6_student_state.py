"""Lossless typed VM images with SHA-bound immutable worksheet/array baselines.

Every field remains represented. Baseline references resolve only against the
verified frozen assets; mutable leaves and all original types are stored exactly.
The original codec stays unchanged and is the full-image qualification oracle.
"""

from __future__ import annotations

import copy
import hashlib
import io
import pickle

from puerto_rico.rl import expert_pool_p2_state as original
from puerto_rico.rl.expert_pool_p2_cells import Cells, identical

CODEC = "e6-complete-delta-typed-v1"
_BASES = {}
_IDENTITIES = {}
_runtime = original._runtime
_pack = original._pack
_unpack = original._unpack


def _base(cells, runtime):
    key = id(cells.base)
    if key not in _IDENTITIES:
        rows = tuple(
            (index, kind, _pack(value, runtime)) for index, (kind, value) in cells.base.items()
        )
        stream = io.BytesIO()
        writer = pickle.Pickler(stream, protocol=5)
        writer.fast = True
        writer.dump(rows)
        digest = hashlib.sha256(stream.getvalue()).hexdigest()
        _IDENTITIES[key] = (cells.base, digest)
        _BASES[digest] = (cells.base, rows)
    base, digest = _IDENTITIES[key]
    if base is not cells.base:
        raise ValueError("immutable baseline identity reused")
    return digest


def _cells(cells, runtime):
    return dict(
        base_sha256=_base(cells, runtime),
        changed=[
            (key, kind, _pack(value, runtime)) for key, (kind, value) in cells.changed.items()
        ],
        deleted=sorted(cells.deleted),
    )


def capture(bot):
    engine, runtime = bot.policy.engine, _runtime(bot)
    if engine.on_record is not None:
        raise ValueError("active VM callback cannot cross checkpoint")
    globals_ = {}
    for name, item in engine.globals.items():
        array = isinstance(item, runtime.Array)
        globals_[name] = dict(
            kind=item.kind,
            bounds=list(item.bounds) if array else None,
            data=(
                _cells(item.data, runtime)
                if isinstance(item.data, Cells)
                else [
                    (index, ref.kind, _pack(ref.value, runtime)) for index, ref in item.data.items()
                ]
            )
            if array
            else _pack(item.value, runtime),
        )
    return dict(
        codec=CODEC,
        policy_id=bot.policy_id,
        asset_manifest_sha256=original.sha(bot.root / "control/expert_manifest.json"),
        seat=bot.seat,
        boundary=bot.boundary,
        queue_decision=bot.queue_decision,
        vm=dict(
            queue=_pack(bot.policy.queue, runtime),
            calls=_pack(dict(bot.policy.calls), runtime),
            rng=_pack(engine.rng.state, runtime),
            engine={
                k: _pack(getattr(engine, k), runtime)
                for k in ("tape", "draws", "trace", "traced", "iterations")
            },
            globals=globals_,
            cells=_cells(engine.cells, runtime),
        ),
    )


def _restore_cells(value, current, runtime, array=False):
    if type(value) is not dict or set(value) != {"base_sha256", "changed", "deleted"}:
        raise ValueError("invalid complete baseline image")
    if value["base_sha256"] != _base(current, runtime):
        raise ValueError("immutable baseline SHA mismatch")
    if type(value["changed"]) is not list or type(value["deleted"]) is not list:
        raise ValueError("invalid baseline delta types")
    deleted = set(value["deleted"])
    if (
        len(deleted) != len(value["deleted"])
        or not deleted <= set(current.base)
        or array
        and deleted
    ):
        raise ValueError("invalid deleted baseline keys")
    changed = {}
    for row in value["changed"]:
        if type(row) is not tuple or len(row) != 3:
            raise ValueError("invalid typed baseline row")
        index, kind, packed = row
        raw = _unpack(packed, runtime)
        if index in changed or index in deleted or kind not in original.KINDS:
            raise ValueError("duplicate/conflicting baseline row")
        if array:
            if index not in current.base or kind != current.base[index][0]:
                raise ValueError("array baseline key/kind mismatch")
        elif (
            type(index) is not tuple
            or len(index) != 3
            or type(index[0]) is not str
            or any(type(n) is not int or n < 1 for n in index[1:])
        ):
            raise ValueError("worksheet baseline key mismatch")
        if index in current.base:
            old_kind, old = current.base[index]
            if old_kind == kind and identical(old, raw):
                raise ValueError("noncanonical redundant baseline change")
        changed[index] = (kind, raw)
    result = Cells(current.base, runtime)
    result.changed, result.deleted = changed, deleted
    return result


def restore(bot, value):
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
        raise ValueError("unsupported complete delta codec")
    if type(value["seat"]) is not int or (
        value["policy_id"],
        value["seat"],
        value["asset_manifest_sha256"],
    ) != (bot.policy_id, bot.seat, original.sha(bot.root / "control/expert_manifest.json")):
        raise ValueError("typed VM identity mismatch")
    for name, types in (("boundary", (int, int, int)), ("queue_decision", (int, int, str, int))):
        row = value[name]
        if row is not None and (
            type(row) is not tuple
            or len(row) != len(types)
            or any(type(x) is not t for x, t in zip(row, types, strict=True))
        ):
            raise ValueError("typed VM boundary mismatch")
    engine, runtime = bot.policy.engine, _runtime(bot)
    vm = value["vm"]
    if type(vm) is not dict or set(vm) != {"queue", "calls", "rng", "engine", "globals", "cells"}:
        raise ValueError("incomplete VM image")
    if set(vm["globals"]) != set(engine.globals):
        raise ValueError("VM global set mismatch")
    staged = []
    for name, item in engine.globals.items():
        row = vm["globals"][name]
        array = isinstance(item, runtime.Array)
        if (
            type(row) is not dict
            or set(row) != {"kind", "bounds", "data"}
            or row["kind"] != item.kind
            or row["bounds"] != (list(item.bounds) if array else None)
        ):
            raise ValueError("VM declaration mismatch")
        if not array:
            staged.append((item, _unpack(row["data"], runtime)))
        elif isinstance(item.data, Cells):
            staged.append((item, _restore_cells(row["data"], item.data, runtime, True)))
        else:
            if type(row["data"]) is not list or len(row["data"]) != len(item.data):
                raise ValueError("VM array shape mismatch")
            seen = set()
            for index, kind, packed in row["data"]:
                if index in seen or index not in item.data or kind != item.data[index].kind:
                    raise ValueError("VM array key/kind mismatch")
                seen.add(index)
                staged.append((item.data[index], _unpack(packed, runtime)))
    cells = _restore_cells(vm["cells"], engine.cells, runtime)
    if set(vm["engine"]) != {"tape", "draws", "trace", "traced", "iterations"}:
        raise ValueError("VM control set mismatch")
    control = {k: _unpack(v, runtime) for k, v in vm["engine"].items()}
    queue, calls, rng = (_unpack(vm[k], runtime) for k in ("queue", "calls", "rng"))
    if (
        type(queue) is not list
        or any(type(a) is not int or not 0 <= a < 3393 for a in queue)
        or type(calls) is not dict
        or any(type(k) is not str or type(v) is not int or v < 0 for k, v in calls.items())
        or type(rng) is not int
        or not 0 <= rng < 2**24
        or type(control["iterations"]) is not int
        or type(control["draws"]) is not list
        or type(control["trace"]) is not list
        or type(control["traced"]) is not set
        or control["tape"] is not None
        and type(control["tape"]) is not list
    ):
        raise ValueError("invalid VM control values")
    # All validation finishes before changing a live reference or RNG.
    for target, raw in staged:
        if isinstance(target, runtime.Array):
            target.data = raw
        else:
            target.value = raw
    engine.cells = cells
    for name, raw in control.items():
        setattr(engine, name, raw)
    engine.rng.state = rng
    bot.policy.queue = queue
    bot.policy.calls.clear()
    bot.policy.calls.update(calls)
    bot.boundary, bot.queue_decision = value["boundary"], value["queue_decision"]


def _expand(value):
    base, rows = _BASES[value["base_sha256"]]
    changed = {key: (kind, raw) for key, kind, raw in value["changed"]}
    deleted = set(value["deleted"])
    result = [
        (key, *changed.get(key, (kind, raw))) for key, kind, raw in rows if key not in deleted
    ]
    result.extend((key, kind, raw) for key, (kind, raw) in changed.items() if key not in base)
    return result


def expand(value):
    """Materialize the ORIGINAL complete typed image for independent oracle checks."""
    if value["codec"] != CODEC:
        raise ValueError("wrong delta image version")
    result = copy.deepcopy(value)
    result["codec"] = original.CODEC
    for row in result["vm"]["globals"].values():
        if row["bounds"] is not None and isinstance(row["data"], dict):
            row["data"] = _expand(row["data"])
    result["vm"]["cells"] = _expand(result["vm"]["cells"])
    return result
