"""Package only approved C10 UI and runtime inputs. No installer or post-extraction download."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.server.battle_c10_worker import WEIGHTS_SHA  # noqa: E402
from scripts.package_portable_battle import (  # noqa: E402
    ARCHIVE_MANIFEST,
    CORE,
    RL,
    SERVER,
    SUPPORT,
    _BuiltAssets,
    _json,
    _read,
    _sha,
    _validate_zip,
)

BASE_SHA = "2f55af67c229912717b13533603dd2a2cae3290fcf13a3e0f53855a2a6602c1b"
NEW_MODULES = (
    "battle_c10_encode",
    "battle_c10_features",
    "battle_c10_frame",
    "battle_c10_runtime",
    "battle_c10_worker",
)


def build(base: Path, weights: Path, output: Path, *, complete: bool = False) -> int:
    """Reuse only the immutable offline runtimes and community assets from Report171."""
    if output.exists():
        raise FileExistsError(output)
    if _sha(base.read_bytes()) != BASE_SHA:
        raise ValueError("expected the Report171 Hacienda v2 offline release")
    with ZipFile(base) as previous:
        directory = json.loads(previous.read(ARCHIVE_MANIFEST))["files"]
        _validate_zip(base, directory)
        files = {
            name: previous.read(name)
            for name in directory
            if name.startswith(("portable/host/", "portable/python/"))
            or (complete and name.startswith("portable/evolver/"))
        }
    if _sha(_read(ROOT, "portable/requirements.txt")) != directory["portable/requirements.txt"]:
        raise ValueError("offline requirements no longer match")
    for name in (*SUPPORT, "src/puerto_rico/__init__.py"):
        if not complete and "evolver" in name:
            continue
        files[name] = _read(ROOT, name)
    for folder, modules in (("core", CORE), ("rl", RL), ("server", SERVER + NEW_MODULES)):
        for module in modules:
            if not complete and module.startswith("battle_evolver_"):
                continue
            name = f"src/puerto_rico/{folder}/{module}.py"
            files[name] = _read(ROOT, name)
            if folder in {"core", "rl"} and _sha(files[name]) != directory[name]:
                raise ValueError(f"Hacienda v2 parity failed: {name}")
    assets = _BuiltAssets()
    html = _read(ROOT, "web/dist/index.html")
    assets.feed(html.decode("utf-8"))
    assets.close()
    if not any(asset.endswith(".js") for asset in assets.references):
        raise ValueError("frontend is missing")
    files["web/dist/index.html"] = html
    for item in sorted(assets.references):
        name = f"web/dist/{item}"
        files[name] = _read(ROOT, name)
    files["portable/c10.f32"] = weights.read_bytes()
    if _sha(files["portable/c10.f32"]) != WEIGHTS_SHA:
        raise ValueError("C10 export differs")
    edition = "complete" if complete else "friends"
    files["portable/edition.json"] = _json({"edition": edition})
    if not complete and any("evolver" in name.lower() for name in files):
        raise ValueError("friends archive may not contain Evolver files")
    readme = _read(ROOT, "docs/c10-complete.md" if complete else "docs/c10-friends.md")
    files["README.md"] = readme
    files["先读我.txt"] = b"\xef\xbb\xbf" + readme
    expected = {name: _sha(data) for name, data in files.items()}
    files[ARCHIVE_MANIFEST] = _json({"format": 1, "files": expected})
    output.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as stream:
        pending = Path(stream.name)
    try:
        with ZipFile(pending, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for name, data in sorted(files.items()):
                archive.writestr(name, data)
        _validate_zip(pending, expected)
        os.link(pending, output)
    finally:
        pending.unlink(missing_ok=True)
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--complete", action="store_true", help="Also include Evolver 1.52")
    args = parser.parse_args()
    count = build(args.base, args.weights, args.output, complete=args.complete)
    print(count, "files", args.output.stat().st_size, "bytes", _sha(args.output.read_bytes()))
