"""Provision only the copied LPAC inference package; never change source asset ACLs."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from puerto_rico.server.model_registry import ModelRegistry, file_sha256, worker_spec
from puerto_rico.server.windows_lpac import _api, container_sid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--model-id", default="F21_r0A")
    parser.add_argument("--provenance", type=Path)
    args = parser.parse_args()
    registry = ModelRegistry.from_file(args.registry) if args.registry else ModelRegistry()
    registration = registry.resolve(args.model_id).registration
    for ancestor in (registration.package, *registration.package.parents):
        if ancestor.is_symlink() or ancestor.is_junction():
            raise ValueError("package ancestors must not redirect to another tree")
    package = registration.package.resolve(strict=True)
    allowed_root = Path(__file__).resolve().parents[1] / "runs" / "battle_inference"
    if not package.is_relative_to(allowed_root.resolve()) or package == allowed_root.resolve():
        raise ValueError(
            "provisioning is restricted to dedicated battle_inference package directories"
        )
    if args.package is not None and args.package.resolve(strict=True) != package:
        raise ValueError("package must match the selected server-side registration")
    kernel, _, _ = _api()
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
        raise OSError("cannot set below-normal priority")
    affinity, available = ctypes.c_size_t(), ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(
        kernel.GetCurrentProcess(), ctypes.byref(affinity), ctypes.byref(available)
    ):
        raise OSError("cannot inspect CPU affinity")
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    if not kernel.SetProcessAffinityMask(
        kernel.GetCurrentProcess(), affinity.value & -affinity.value
    ):
        raise OSError("cannot restrict CPU affinity")
    for path in [package, *package.rglob("*")]:
        if (
            path.is_symlink()
            or path.is_junction()
            or (path.is_file() and path.stat().st_nlink != 1)
        ):
            raise ValueError("package must consist of independent copied files, never links")
    if (package / "preparation.json").exists():
        raise ValueError("provenance must remain outside the worker-readable package")
    provenance = args.provenance or package.with_suffix(".preparation.json")
    if not provenance.exists() and args.provenance is None:
        provenance = package.parent / "preparation.json"
    provenance = provenance.resolve(strict=True)
    if provenance.is_relative_to(package):
        raise ValueError("source provenance must remain outside the worker-readable package")
    preparation = json.loads(provenance.read_text(encoding="utf-8-sig"))
    identity = registration.identity()
    for key in ("model_id", "checkpoint_sha256", "config_sha256"):
        if preparation[key] != identity[key]:
            raise ValueError(f"source provenance mismatch: {key}")
    weights_sha = file_sha256(package / "assets" / "weights.pt")
    if weights_sha != preparation["weights_sha256"] or weights_sha != registration.weights_sha256:
        raise ValueError("derived weights changed")
    source = (
        Path(__file__).resolve().parents[1] / "src/puerto_rico/server/isolated_policy_worker.py"
    )
    shutil.copyfile(source, package / "worker.py")
    shutil.copyfile(
        source.with_name("isolated_windows_events.py"),
        package / "runtime/Lib/asyncio/windows_events.py",
    )
    (package / "spec.json").write_text(
        json.dumps(worker_spec(registration, weights_sha), indent=2), encoding="utf-8"
    )
    (package / "tmp").mkdir(exist_ok=True)
    profile = "PuertoRico.Inference." + hashlib.sha256(str(package).encode()).hexdigest()[:32]
    sid = container_sid(profile, create=True)
    files = {
        path.relative_to(package).as_posix(): file_sha256(path)
        for path in sorted(package.rglob("*"))
        if path.is_file()
        and path.name != "manifest.json"
        and path.relative_to(package).parts[0] != "tmp"
    }
    (package / "manifest.json").write_text(
        json.dumps(
            {
                "identity": identity,
                "profile": profile,
                "files": files,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    # The exact per-package SID receives access; no ALL APPLICATION PACKAGES grants.
    # /grant:r replaces only this SID's ACE, preserving owner/system/admin access.
    for command in (
        ["icacls", str(package), "/grant:r", f"*{sid}:(OI)(CI)(RX)", "/T", "/Q"],
        ["icacls", str(package / "tmp"), "/grant:r", f"*{sid}:(OI)(CI)(M)", "/T", "/Q"],
        ["icacls", str(package / "tmp"), "/setintegritylevel", "(OI)(CI)L", "/T", "/Q"],
    ):
        subprocess.run(command, check=True, capture_output=True, text=True)
    print(
        json.dumps(
            {
                "profile": profile,
                "sid": sid,
                "files": len(files),
                "weights_sha256": weights_sha,
                "isolation_verified": False,
            }
        )
    )


if __name__ == "__main__":
    main()
