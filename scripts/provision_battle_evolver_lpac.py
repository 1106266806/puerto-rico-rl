"""Copy the standalone Evolver into a dedicated Windows AppContainer package."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    from puerto_rico.server.battle_evolver_assets import (
        EVOLVER_ASSET_FILES,
        read_verified_evolver_asset,
    )
    from puerto_rico.server.battle_evolver_package import (
        DEFAULT_PACKAGE,
        file_hash,
        inventory,
        package_sources,
        profile_name,
        verify_package,
    )
    from puerto_rico.server.windows_lpac import container_sid

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=ROOT / "runs/battle_evolver/assets")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument(
        "--python-package", type=Path, default=ROOT / "runs/battle_inference/package"
    )
    args = parser.parse_args()
    package = args.package.absolute()
    allowed = ROOT / "runs/battle_evolver"
    if not package.resolve().is_relative_to(allowed.resolve()) or package.resolve() in {
        allowed.resolve(),
        args.assets.resolve(),
    }:
        parser.error("--package must be a new directory within runs/battle_evolver")
    if any(path.is_symlink() or path.is_junction() for path in (package, *package.parents)):
        parser.error("--package must use an independent path")

    # Reuse the copy of CPython already provisioned for F21. Exclude Torch, NumPy
    # and the remainder of site-packages; Evolver only needs the standard library.
    source = args.python_package
    runtime = json.loads((source / "manifest.json").read_text(encoding="utf-8"))["files"]
    runtime = {
        name: checksum
        for name, checksum in runtime.items()
        if Path(name).parts[0] == "runtime"
        and "site-packages" not in Path(name).parts
        and "__pycache__" not in Path(name).parts
        and Path(name).suffix != ".pyc"
    }
    if "runtime/python.exe" not in runtime:
        raise ValueError("provisioned CPython runtime is missing")
    assets = {name: read_verified_evolver_asset(args.assets, name) for name in EVOLVER_ASSET_FILES}
    package.mkdir(parents=True, exist_ok=False)
    for name, checksum in runtime.items():
        target = package / name
        if not target.resolve().is_relative_to(package.resolve()):
            raise ValueError("CPython manifest path escapes the Evolver package")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
        if file_hash(target).upper() != checksum.upper():
            raise ValueError(f"CPython runtime checksum differs: {name}")
    for name, content in assets.items():
        target = package / "assets" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    for name, source_path in package_sources().items():
        target = package / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, target)
    (package / "puerto_rico/rl/__init__.py").write_bytes(b"")
    scratch = package / "tmp"
    # On Windows data drives the inherited ACL may allow writes but not setting
    # the low-integrity label. Create private scratch, then grant only this LPAC.
    scratch.mkdir(mode=0o700)
    profile = profile_name(package)
    sid = container_sid(profile, create=True)
    for command in (
        ["icacls", str(package), "/grant:r", f"*{sid}:(OI)(CI)(RX)", "/T", "/Q"],
        ["icacls", str(scratch), "/grant:r", f"*{sid}:(OI)(CI)(M)", "/T", "/Q"],
        ["icacls", str(scratch), "/setintegritylevel", "(OI)(CI)L", "/T", "/Q"],
    ):
        subprocess.run(command, check=True, capture_output=True, text=True)
    (package / "manifest.json").write_text(
        json.dumps({"profile": profile, "files": inventory(package)}, indent=2), encoding="utf-8"
    )
    verify_package(package)
    print(f"Prepared Evolver AppContainer package: {package}")


if __name__ == "__main__":
    main()
