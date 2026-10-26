"""Explicit preparation and bounded developer commands; never dispatches science."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from ctypes import wintypes as w
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from f55_posttrain import context as c


def register_self() -> None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    times = [w.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(kernel.GetCurrentProcess(), *(ctypes.byref(t) for t in times)):
        raise ctypes.WinError(ctypes.get_last_error())
    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    p = c.CONTROL / "development/native" / f"{os.getpid()}_{ticks}.json"
    if not p.exists():
        c.publish(
            p,
            dict(
                pid=os.getpid(),
                created_ticks=ticks,
                purpose="bounded_development_manager",
                at=time.time(),
            ),
        )


def candidate(label: str) -> dict[str, Any]:
    if not label.replace("_", "").isalnum():
        raise ValueError("invalid candidate label")
    parent = c.CONTROL / "development" / label
    binding = c.read(c.OLD_E / "source_binding_manifest.json")
    binding["native_registration_root"] = str(c.CONTROL / "source_bootstrap/native")
    binding["posttrain_inheritance"] = dict(original_binding_sha256=c.BINDING, protocol=c.PROTOCOL)
    c.publish(parent / "source_binding_manifest.json", binding)
    files = {
        p.relative_to(c.ROOT).as_posix(): c.sha(p) for p in (c.ROOT / "f55_posttrain").glob("*.py")
    }
    core = c.read(c.OLD_R / "source_manifest.json")
    files.update(
        {
            name: digest
            for name, digest in core["files"].items()
            if name.startswith("f55_continuation/")
        }
    )
    files["prompts/112_STAGE_F55S_POSTTRAIN_CONTINUATION_PROMPT.md"] = c.sha(
        c.ROOT / "prompts/112_STAGE_F55S_POSTTRAIN_CONTINUATION_PROMPT.md"
    )
    files["docs/stage-f55s-posttrain-continuation.md"] = c.sha(
        c.ROOT / "docs/stage-f55s-posttrain-continuation.md"
    )
    value = dict(
        protocol=c.PROTOCOL,
        root=str(c.ROOT),
        core_sha256=c.CORE,
        original_binding_sha256=c.BINDING,
        binding_sha256=c.sha(parent / "source_binding_manifest.json"),
        files=files,
        qualifications={},
        repairable_files={
            name: c.sha(c.ROOT / name)
            for name in (
                "scripts/posttrain_launch_support.py",
                "scripts/posttrain_delivery_support.py",
            )
        },
        rehearsal=False,
    )
    c.publish(parent / "source_manifest.json", value)
    return dict(
        path=str(parent / "source_manifest.json"),
        sha256=c.sha(parent / "source_manifest.json"),
        files=len(files),
    )


def run(argv: list[str], timeout: float = 110) -> int:
    # Source bootstrap writes the exact child identity before project imports.
    directory = c.CONTROL / "development/commands" / str(time.time_ns())
    environment = dict(os.environ)
    for key in list(environment):
        if key.startswith(("F55_", "VALIDATION_")) or key == "F41_PYTEST_EVIDENCE":
            environment.pop(key, None)
    environment.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join((str(c.ROOT), str(c.ROOT / "src"))),
    )
    locator = os.environ.get("POSTTRAIN_DEVELOPMENT_MANIFEST")
    if locator:
        manifest = Path(locator).resolve()
        if not manifest.is_relative_to((c.CONTROL / "development").resolve()):
            raise ValueError("developer authority outside new development scope")
        value = c.read(manifest)
        if any(c.sha(c.ROOT / name) != digest for name, digest in value["files"].items()):
            raise ValueError("developer candidate source changed")
        binding = manifest.parent / "source_binding_manifest.json"
        if c.sha(binding) != value["binding_sha256"]:
            raise ValueError("developer binding changed")
        environment.update(
            F55_POSTTRAIN_MANIFEST=str(manifest),
            F55_POSTTRAIN_SHA256=c.sha(manifest),
            VALIDATION_SOURCE_BINDING_MANIFEST=str(binding),
            VALIDATION_SOURCE_BINDING_SHA256=value["binding_sha256"],
            F55_SOURCE_ROUTING_REQUIRED="1",
            F55_CONTEXT=str(c.OLD_R / "implementation_window.json"),
            F55_FROZEN_SOURCE_SHA256=c.CORE,
        )
    from scripts.night_process import run_tree

    try:
        code = run_tree(argv, c.ROOT, directory, time.time() + timeout, environment)
        c.publish(directory / "result.json", dict(returncode=code, at=time.time()))
    except BaseException as error:
        c.publish(
            directory / "failure.json",
            dict(error_type=type(error).__name__, error=str(error), at=time.time()),
        )
        for name in ("stdout.log", "stderr.log"):
            p = directory / name
            if p.exists():
                print(p.read_text(encoding="utf8", errors="replace")[-16000:])
        raise
    for name in ("stdout.log", "stderr.log"):
        p = directory / name
        data = p.read_text(encoding="utf8", errors="replace")
        if data:
            print(data[-16000:])
    print(json.dumps(dict(directory=str(directory), returncode=code)))
    return code


def main() -> int:
    register_self()
    mode = sys.argv[1]
    if mode == "candidate":
        print(json.dumps(candidate(sys.argv[2])))
        return 0
    if mode == "run":
        return run(sys.argv[3:], float(sys.argv[2]))
    raise ValueError("unknown developer operation")


if __name__ == "__main__":
    raise SystemExit(main())
