"""Prepare the verified original Evolver 1.52 assets for the local battle service."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.server.battle_evolver_assets import (  # noqa: E402
    EVOLVER_ADAPTER_COMMIT,
    EVOLVER_ADAPTER_PATH,
    EVOLVER_ASSET_FILES,
    EVOLVER_WORKBOOK_SHA256,
    read_verified_evolver_asset,
    verify_evolver_assets,
)


def prepare(source: Path, output: Path, adapter: Path | None = None) -> str:
    """Copy only pinned files into a new package, publishing it after verification."""
    if output.exists():
        raise FileExistsError(f"Evolver package already exists: {output}")
    if output.is_relative_to(source):
        raise ValueError("Evolver package must be outside the source release")
    adapter_bytes = (
        adapter.read_bytes()
        if adapter is not None
        else subprocess.check_output(
            ["git", "cat-file", "blob", f"{EVOLVER_ADAPTER_COMMIT}:{EVOLVER_ADAPTER_PATH}"],
            cwd=ROOT,
        )
    )
    if hashlib.sha256(adapter_bytes).hexdigest() != EVOLVER_ASSET_FILES[EVOLVER_ADAPTER_PATH]:
        raise ValueError("Evolver bridge does not match the pinned shared-core adapter")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="evolver-", dir=output.parent) as temporary:
        staging = Path(temporary) / "package"
        for relative_path in EVOLVER_ASSET_FILES:
            content = (
                adapter_bytes
                if relative_path == EVOLVER_ADAPTER_PATH
                else read_verified_evolver_asset(source, relative_path)
            )
            target = staging / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        digest = verify_evolver_assets(staging)
        staging.rename(output)
    return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("D:/spark/编程练习/波多黎各/runs/external_opponents/evolver_python_v1"),
        help="original local Python port release directory",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "runs" / "battle_evolver" / "assets")
    parser.add_argument(
        "--adapter", type=Path, help="exact bridge source, if the local Git object is absent"
    )
    args = parser.parse_args()
    output = args.output.resolve()
    digest = prepare(args.source.resolve(strict=True), output, args.adapter)
    print(
        json.dumps(
            {
                "package": str(output),
                "asset_sha256": digest,
                "workbook_sha256": EVOLVER_WORKBOOK_SHA256,
                "adapter_commit": EVOLVER_ADAPTER_COMMIT,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
