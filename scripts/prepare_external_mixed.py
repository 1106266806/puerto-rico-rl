"""Freeze persistent input copies and source hashes for the authorized screen."""

from __future__ import annotations

import argparse
import subprocess
import zipfile
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, copy_verified, publish, read, sha


def prepare(config_path: Path, primary: Path, backup: Path) -> dict[str, Any]:
    """Copy exact existing inputs; never download, train or substitute a policy."""
    original = read(config_path)
    repo = Path(original["repository"])
    config = dict(original)
    assets: dict[str, str] = {}
    rows: list[dict[str, Any]] = []

    def preserve(source: Path, relative: Path) -> Path:
        first, second = primary / relative, backup / relative
        digest = (
            copy_verified(source, first) if source.resolve() != first.resolve() else sha(source)
        )
        copy_verified(first, second)
        checked(first, digest)
        checked(second, digest)
        assets[str(first)] = digest
        assets[str(second)] = digest
        rows.append(
            {
                "source": str(source),
                "primary": str(first),
                "backup": str(second),
                "sha256": digest,
                "bytes": first.stat().st_size,
            }
        )
        return first

    config["checkpoint"] = str(
        preserve(Path(original["checkpoint"]), Path("inputs/f21m_s0_u64.pt"))
    )
    if sha(Path(config["checkpoint"])) != original["checkpoint_sha256"]:
        raise ValueError("checkpoint changed")
    for name, relative in (
        ("evolver_build", "inputs/evolver"),
        ("classes", "runtime/tag_classes"),
        ("jpype_path", "runtime/jpype"),
    ):
        source = Path(original[name])
        for path in sorted(source.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name != ".lock":
                preserve(path, Path(relative) / path.relative_to(source))
        config[name] = str(primary / relative)
    source = Path(original["competition_source"])
    archive = source.parents[1] / "downloads/competition.zip"
    checked(archive, "8af02c2753a038ce6c68cbb6263066f689bc14c7fa2f94c24f70f6ce95382014")
    with zipfile.ZipFile(archive) as packed:
        for name in ("base.py", "mcts_agent.py"):
            member = next(n for n in packed.namelist() if n.endswith(f"/agents/{name}"))
            if packed.read(member) != (source / "agents" / name).read_bytes():
                raise ValueError("competition source differs from pinned archive")
    for name in ("base.py", "mcts_agent.py"):
        preserve(source / "agents" / name, Path("inputs/competition/agents") / name)
    preserve(source / "LICENSE", Path("inputs/competition/LICENSE"))
    config["competition_source"] = str(primary / "inputs/competition")
    checked(
        Path(original["jar"]), "5e3ddd8023d4ba76de03cec7fd684f520d11cb09c78ab972fe5e2180f6b9c48f"
    )
    config["jar"] = str(preserve(Path(original["jar"]), Path("runtime/TAG-pytag-v4.0.jar")))
    jdk = Path(original["jvm"]).parents[2]
    for path in sorted(jdk.rglob("*")):
        if path.is_file():
            preserve(path, Path("runtime/jdk") / path.relative_to(jdk))
    config["jvm"] = str(primary / "runtime/jdk/bin/server/jvm.dll")
    sources = [
        *repo.glob("src/**/*.py"),
        *repo.glob("scripts/evolver_port/*.py"),
        *repo.glob("experiment_ops/*.py"),
        *repo.glob("scripts/external_*bridge.py"),
        repo / "scripts/external_mixed_eval.py",
        repo / "scripts/external_mixed_batch.py",
        repo / "scripts/prepare_external_mixed.py",
        repo / "scripts/training_process_safety.py",
        repo / "scripts/external_tag/SharedCoreBridge.java",
        repo / "docs/external-mixed-evaluation.md",
    ]
    config["source_files"] = {p.relative_to(repo).as_posix(): sha(p) for p in sorted(set(sources))}
    config["commit"] = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    ).stdout.strip()
    config["assets"] = assets
    config["protocol_id"] = "external_shared_core_100_01"
    config["population"] = 100
    config["independent_seed_blocks"] = 25
    config["training_pool_admitted"] = False
    publish(primary / "asset_inventory.json", {"files": rows})
    publish(backup / "asset_inventory.json", {"files": rows})
    publish(primary / "frozen_config.json", config)
    publish(backup / "frozen_config.json", config)
    # Actual independent restore, including the loader's generated manifest.
    restore = primary / "restore_probe"
    for restore_relative in (
        Path("inputs/f21m_s0_u64.pt"),
        *[
            Path("inputs/evolver") / p.name
            for p in (backup / "inputs/evolver").glob("*")
            if p.is_file()
        ],
    ):
        copy_verified(backup / restore_relative, restore / restore_relative)
    return config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("primary", type=Path)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    result = prepare(args.config.resolve(), args.primary.resolve(), args.backup.resolve())
    print(
        {
            "assets": len(result["assets"]),
            "source_files": len(result["source_files"]),
            "commit": result["commit"],
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
