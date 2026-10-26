"""Authenticate the additive package and immutable inherited module router first."""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any


def main() -> None:
    path = Path(sys.argv[1]).resolve()
    literal = sys.argv[2]
    mode = sys.argv[3]
    args = sys.argv[4:]
    raw = path.read_bytes()
    root = Path(__file__).resolve().parents[1]

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest().upper()

    if hashlib.sha256(raw).hexdigest().upper() != literal:
        raise ValueError("posttrain manifest literal differs")
    value = json.loads(raw)
    if (
        value["protocol"] != "F55S_POSTTRAIN_CONTINUATION01"
        or Path(value["root"]).resolve() != root
    ):
        raise ValueError("posttrain authority root/protocol differs")
    for name, digest in value["files"].items():
        if sha(root / name) != digest:
            raise ValueError("posttrain source differs: " + name)
    allowed = {
        "launch",
        "driver",
        "observer",
        "guardian",
        "worker",
        "hook",
        "inherit",
        "check",
        "fixture",
        "external",
        "freeze",
        "request_quota",
        "inputs",
    }
    if mode not in allowed:
        raise ValueError("unknown dispatch mode")
    for key in list(os.environ):
        if "FIXTURE" in key or key == "F55_DEV_SOURCE_BINDING":
            os.environ.pop(key, None)
    sys.path[:0] = [str(root), str(root / "src")]
    binding = path.parent / "source_binding_manifest.json"
    if sha(binding) != value["binding_sha256"]:
        raise ValueError("posttrain binding differs")
    from validation.source_provenance import bootstrap_register, install

    existing = [
        f
        for f in sys.meta_path
        if getattr(f, "marker", None) == "f52_authenticated_source_router_v1"
    ]
    if existing and any(
        getattr(f, "manifest_sha256", None) != value["binding_sha256"] for f in existing
    ):
        raise ValueError("conflicting inherited/new bootstrap route")
    install(binding, value["binding_sha256"])
    os.environ.update(
        F55_POSTTRAIN_MANIFEST=str(path),
        F55_POSTTRAIN_SHA256=literal,
        VALIDATION_SOURCE_BINDING_MANIFEST=str(binding),
        VALIDATION_SOURCE_BINDING_SHA256=value["binding_sha256"],
        F55_SOURCE_ROUTING_REQUIRED="1",
        F55_CONTEXT=str(
            root / "runs/ppo_baseline/stage_f55s_lease_recovery/implementation_window.json"
        ),
        F55_FROZEN_SOURCE_SHA256=value["core_sha256"],
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    bootstrap_register(json.loads(binding.read_bytes()))

    # The original router manages four historical prefixes. This independent
    # package is authenticated explicitly, including every later imported file.
    class Loader(importlib.abc.Loader):
        def create_module(self, spec: Any) -> Any:
            return None

        def exec_module(self, module: Any) -> None:
            name = module.__name__
            relative = name.replace(".", "/") + ".py"
            if name == "f55_posttrain":
                relative = "f55_posttrain/__init__.py"
            p = root / relative
            expected = value["files"].get(relative)
            if expected is None or sha(p) != expected:
                raise ImportError("unregistered additive source: " + name)
            module.__file__ = str(p)
            if name == "f55_posttrain":
                module.__path__ = [str(p.parent)]
            exec(compile(p.read_bytes(), str(p), "exec", dont_inherit=True), module.__dict__)

    class Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
            if fullname == "f55_posttrain" or fullname.startswith("f55_posttrain."):
                return importlib.util.spec_from_loader(
                    fullname, Loader(), is_package=fullname == "f55_posttrain"
                )
            return None

    sys.meta_path.insert(0, Finder())
    sys.argv = ["f55_posttrain.entry", mode, *args]
    from importlib import import_module

    raise SystemExit(import_module("f55_posttrain.entry").main())


if __name__ == "__main__":
    main()
