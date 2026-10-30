"""Create an independently hash-checked local bundle, without Excel dependencies."""

from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path

from .build import digest, load


def package(build: Path, output: Path, validation: Path) -> None:
    load(build)  # Verify generated identities before packaging.
    result = json.loads(validation.read_text(encoding="utf-8"))
    if result["status"] != "PASS" or result["total_strategies"] != 10000:
        raise ValueError("A passing complete-roster audit is required")
    output.mkdir(parents=True, exist_ok=False)
    shutil.copytree(build, output / "model", ignore=shutil.ignore_patterns("__pycache__"))
    target = output / "scripts/evolver_port"
    target.mkdir(parents=True)
    (target.parent / "__init__.py").write_text("", encoding="utf-8")
    for source in Path(__file__).parent.glob("*.py"):
        shutil.copy2(source, target / source.name)
    shutil.copy2(Path(__file__).with_name("README.md"), output / "README.md")
    shutil.copy2(validation, output / "validation.json")
    files = {
        str(p.relative_to(output)).replace("\\", "/"): digest(p)
        for p in sorted(output.rglob("*"))
        if p.is_file()
    }
    (output / "bundle_manifest.json").write_text(json.dumps(files, indent=2), encoding="utf-8")
    backup = output.with_suffix(".zip")
    with zipfile.ZipFile(backup, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for p in output.rglob("*"):
            if p.is_file():
                archive.write(p, p.relative_to(output))
    import hashlib

    with zipfile.ZipFile(backup) as archive:
        for name, expected in files.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Backup mismatch: {name}")
    print(
        json.dumps(
            {
                "bundle": str(output),
                "backup": str(backup),
                "backup_sha256": digest(backup),
                "files_verified": len(files),
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("validation", type=Path)
    args = parser.parse_args()
    package(args.build.resolve(), args.output.resolve(), args.validation.resolve())


if __name__ == "__main__":
    main()
