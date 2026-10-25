"""Literal-bound migration bootstrap; reject old roots before registration/import."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 5:
        raise ValueError("explicit root/source/binding/module required")
    root = Path(sys.argv[1]).resolve()
    source_sha, binding_sha, module = sys.argv[2:5]
    if root != Path(__file__).resolve().parent:
        raise ValueError("migration executable root differs")
    run = root / "runs/ppo_baseline/stage_f55s_lease_recovery"
    eng = root / "runs/engineering_validation/stage_f55s_lease_recovery"
    manifest_path = run / "source_manifest.json"
    binding_path = eng / "source_binding_manifest.json"

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest().upper()

    if sha(manifest_path) != source_sha or sha(binding_path) != binding_sha:
        raise ValueError("migration bootstrap literal differs")
    manifest = json.loads(manifest_path.read_bytes())
    binding = json.loads(binding_path.read_bytes())
    if manifest.get("migration_protocol") != "F55S_INDEPENDENT_MIGRATION01":
        raise ValueError("migration protocol required")
    if (
        Path(binding["current_root"]).resolve() != root
        or Path(binding["native_registration_root"]).resolve() != eng / "source_bootstrap/native"
    ):
        raise ValueError("old absolute source route refused before registration")
    if manifest["artifacts"][binding_path.relative_to(root).as_posix()] != binding_sha:
        raise ValueError("migration binding artifact differs")
    if module not in {"scripts.f55_migration", "scripts.f55_migration_rehearsal", "pytest"}:
        raise ValueError("unreviewed migration dispatch module")
    for name, expected in manifest["files"].items():
        if sha(root / name) != expected:
            raise ValueError("migration bootstrap source changed: " + name)
    for key in (
        "F55_DEV_SOURCE_BINDING",
        "VALIDATION_SOURCE_BINDING_MANIFEST",
        "VALIDATION_SOURCE_BINDING_SHA256",
        "F55_SOURCE_ROUTING_REQUIRED",
    ):
        os.environ.pop(key, None)
    sys.path[:0] = [str(root), str(root / "src")]
    from validation.source_provenance import bootstrap_register, install

    install(binding_path, binding_sha)
    os.environ.update(
        VALIDATION_SOURCE_BINDING_MANIFEST=str(binding_path),
        VALIDATION_SOURCE_BINDING_SHA256=binding_sha,
        F55_SOURCE_ROUTING_REQUIRED="1",
        F55_CONTEXT=str(run / "implementation_window.json"),
        F55_FROZEN_SOURCE_SHA256=source_sha,
        PYTHONPATH=os.pathsep.join(
            [str(root), str(root / "src"), str(root / "validation/process_bootstrap")]
        ),
    )
    bootstrap_register(binding)
    sys.argv = [module, *sys.argv[5:]]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
