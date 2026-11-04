"""Freeze required input bytes and declared paired random domains before dispatch."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, sha

from puerto_rico.bots.expert_pool.assets import verify
from puerto_rico.rl import generalist_spec as spec
from scripts import generalist_ops as ops


def prepare() -> None:
    manifest = ops.get("control/manifest.json")
    files = []
    for parent in ops.registry()["parents"].values():
        backup = Path(parent["path"])
        primary = ops.PRIMARY / "inputs" / backup.name
        files.append(dict(paths=[str(primary), str(backup)], sha256=parent["sha256"]))
    a, b = Path(manifest["experts"]), Path(manifest["expert_backup"])
    first = verify(a)
    second = verify(b)
    if first != second:
        raise ValueError("expert manifests differ")
    names = [Path(name) for name in first["files"]]
    names.append(Path("control/expert_manifest.json"))
    for relative in sorted(names):
        files.append(
            dict(paths=[str(a / relative), str(b / relative)], sha256=str(sha(a / relative)))
        )
    for row in files:
        for path in row["paths"]:
            checked(Path(path), row["sha256"])
        if os.path.samestat(Path(row["paths"][0]).stat(), Path(row["paths"][1]).stat()):
            raise ValueError("required replicas alias")
    identities = {}
    for domain in ("train", "Q-MF", "Q-MS", "Q-TF", "Q-TS", "Q-pair", "Q-dynamic"):
        for s in range(3):
            identities[f"{domain}/run/{s}"] = spec.seed(domain, "run", s)
    for table in [f"D{i}" for i in range(1, 9)] + [f"X{i}" for i in range(1, 4)]:
        for i in range(spec.scenarios(table)):
            identities[f"evaluation/game/{table}/{i}"] = spec.evaluation(table, i, 0)["seed"]
        for mode in ("H_role", "sample", "argmax"):
            for i in range(spec.scenarios(table, mode)):
                for seat in range(4):
                    identities[f"evaluation/focal/{mode}/{table}/{i}/{seat}"] = spec.seed(
                        "eval-focal", mode, table, i, seat
                    )
    for kind in ("dev", "test", "sensitivity"):
        identities[f"bootstrap/{kind}"] = spec.seed("bootstrap", kind)
    if len(set(identities.values())) != len(identities):
        raise ValueError("independent declared RNG labels collide; do not silently reseed")
    ops.put(
        "control/seeds.json",
        dict(
            identities=identities,
            paired_aliases=(
                "same scene four seats and conditions; same run seed within each four-arm replicate"
            ),
            training_recipe=dict(
                task=spec.TASK,
                base=10200000,
                algorithm="SHA256 compact JSON first4 bytes big-endian & 0x7fffffff",
                episode_bound_per_run=196612,
                group_binding="immutable upon first dispatch; full bindings in checkpoints",
            ),
        ),
    )
    ops.put(
        "control/input_inventory.json",
        dict(
            status="PASS",
            files=files,
            source_optimizer_inherited=False,
            training_test_experts=False,
        ),
    )
    print("INPUTS_AND_RANDOM_DOMAINS_FROZEN", len(files), len(identities), flush=True)


if __name__ == "__main__":
    prepare()
