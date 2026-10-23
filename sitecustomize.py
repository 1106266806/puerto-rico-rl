"""Per-command authenticated import bootstrap; inactive outside explicit F52 runs."""

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path


def _activate() -> None:
    locator = os.environ.get("VALIDATION_SOURCE_BINDING_MANIFEST")
    expected = os.environ.get("VALIDATION_SOURCE_BINDING_SHA256")
    if locator is None and expected is None:
        if any(
            os.environ.get(key) == "1"
            for key in (
                "F52_SOURCE_ROUTING_REQUIRED",
                "F53_SOURCE_ROUTING_REQUIRED",
                "F54_SOURCE_ROUTING_REQUIRED",
                "F55_SOURCE_ROUTING_REQUIRED",
            )
        ):
            raise ValueError("required source bootstrap binding missing")
        return
    if not locator or not expected:
        raise ValueError("incomplete source bootstrap binding")
    raw = Path(locator).read_bytes()
    if hashlib.sha256(raw).hexdigest().upper() != expected:
        raise ValueError("source bootstrap manifest SHA differs")
    manifest = json.loads(raw)
    runtime = manifest["bootstrap_runtime"]
    path = Path(runtime["path"])
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != runtime["sha256"]:
        raise ValueError("source bootstrap runtime SHA differs")
    name = "_f52_authenticated_bootstrap_runtime"
    spec = importlib.util.spec_from_loader(name, loader=None, origin=str(path))
    if spec is None:
        raise RuntimeError("bootstrap runtime spec unavailable")
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(data, str(path), "exec", dont_inherit=True), module.__dict__)
    module.install(Path(locator), expected)
    module.bootstrap_register(manifest)


try:
    _activate()
except BaseException as error:
    # site.py normally swallows sitecustomize errors; a bound worker must fail closed.
    try:
        sys.stderr.write(
            "SOURCE_BOOTSTRAP_REJECTED: " + type(error).__name__ + ": " + str(error) + "\n"
        )
        sys.stderr.flush()
    finally:
        os._exit(78)
