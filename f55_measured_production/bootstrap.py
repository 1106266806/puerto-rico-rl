"""Authenticate the additive control entry before importing any F55 implementation."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
import sys
from pathlib import Path


def main() -> None:
    manifest_path, literal, mode, *args = sys.argv[1:]
    path = Path(manifest_path).resolve()
    value = json.loads(path.read_bytes())
    root = Path(__file__).resolve().parents[1]

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest().upper()

    if sha(path) != literal or value["protocol"] != "F55S_MEASURED_PRODUCTION01":
        raise ValueError("additive control authority differs")
    if Path(value["root"]).resolve() != root:
        raise ValueError("additive control root differs")
    for name, expected in value["files"].items():
        if sha(root / name) != expected:
            raise ValueError("additive control source differs: " + name)
    run = root / "runs/ppo_baseline/stage_f55s_lease_recovery"
    eng = root / "runs/engineering_validation/stage_f55s_lease_recovery"
    binding = eng / "source_binding_manifest.json"
    if (
        sha(run / "source_manifest.json") != value["core_sha256"]
        or sha(binding) != value["binding_sha256"]
    ):
        raise ValueError("qualified core identity differs")
    if mode not in ("launch", "driver", "observer", "guardian", "stage"):
        raise ValueError("unqualified dispatch mode")
    for key in (
        "F55_DEV_SOURCE_BINDING",
        "VALIDATION_SOURCE_BINDING_MANIFEST",
        "VALIDATION_SOURCE_BINDING_SHA256",
        "F55_SOURCE_ROUTING_REQUIRED",
    ):
        os.environ.pop(key, None)
    sys.path[:0] = [str(root), str(root / "src")]
    from validation.source_provenance import bootstrap_register, install

    install(binding, value["binding_sha256"])
    os.environ.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(
            [str(root), str(root / "src"), str(root / "validation/process_bootstrap")]
        ),
        VALIDATION_SOURCE_BINDING_MANIFEST=str(binding),
        VALIDATION_SOURCE_BINDING_SHA256=value["binding_sha256"],
        F55_SOURCE_ROUTING_REQUIRED="1",
        F55_CONTEXT=str(run / "implementation_window.json"),
        F55_FROZEN_SOURCE_SHA256=value["core_sha256"],
        F55_PRODUCTION_MANIFEST=str(path),
        F55_PRODUCTION_SHA256=literal,
    )
    bootstrap_register(json.loads(binding.read_bytes()))
    sys.argv = ["f55_measured_production.entry", mode, *args]
    runpy.run_module("f55_measured_production.entry", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
