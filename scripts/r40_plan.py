"""Frozen R40 scenario domains and opponent identity."""

import hashlib
import json
import random
from pathlib import Path
from typing import Any

from n09_random_evolver import UX, require

RUN = "PR_EVOLVER_R40_01"
WINDOW = "W20261216_2230_20261217_0830_CN"
ROOTS = [Path("D:/PuertoRicoArtifacts"), Path("F:/PuertoRicoArtifactBackup")]
ELITE = "28ced970248ab2b39c8e0572d3ff34bb0a023fed05791b7be707eb1b18656f8c"
BASE = "FULL_POLICY_20261215_2310/candidate/inference.pt"
ASSETS = UX / "runs/battle_evolver/package/assets"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def domain(*args: Any) -> str:
    return sha("/".join(map(str, (RUN, *args))).encode())


def profiles() -> dict:
    raw = (ASSETS / "model/sheets.json").read_bytes()
    source = ROOTS[0] / "EXPERT_POOL_P0P1_01"
    manifest = json.loads((source / "control/expert_manifest.json").read_bytes())
    require(
        raw == (source / "inputs/evolver_model/sheets.json").read_bytes()
        and sha(raw) == manifest["files"][r"inputs\evolver_model\sheets.json"],
        "table",
    )
    sheets = json.loads(raw)
    keys = {}
    for row in range(6, 2006):
        values = [
            str(sheets[f"P{s}"][row - 1][c]) for s in range(1, 5) for c in [0, *range(2, 25, 2)]
        ]
        keys[row] = sha(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode())
    require(len(set(keys.values())) == 2000, "duplicate")
    order = [6, *sorted(range(7, 2006), key=keys.__getitem__)]
    parts = dict(train=order[:1200], dev=order[1200:1600], test=order[1600:])
    old = [p for p in manifest["profiles"] if p["row"]]
    require(
        len(old) == 8
        and all(p["row"] in parts[p["split"]] and keys[p["row"]] == p["family_id"] for p in old),
        "historical split",
    )
    return dict(**parts, hashes=keys)


def schedule() -> dict:
    parts = profiles()

    def trio(label: str, i: int, split: str = "train") -> list:
        return [random.Random(domain(label, i, j, "row")).choice(parts[split]) for j in (1, 2, 3)]

    def case(label: str, i: int, rows: Any = None) -> dict:
        return dict(
            index=i,
            seat=i % 4,
            seed=int(domain(label, i, i % 4, "game")[:15], 16),
            namespace=domain(label, i, i % 4, "pool"),
            sampling_seed=int(domain(label, i, i % 4, "policy")[:15], 16),
            lineup=rows,
        )

    plans = {
        "screen": [case("screen", i, trio("screen", i // 4)) for i in range(2048)],
        "repeat": [case("repeat", i, trio("control", i // 8)) for i in range(1024)],
        "dev": [case("dev", i, trio("dev", i, "dev")) for i in range(512)],
        "E6": [case("E6", i, [6] * 3) for i in range(128)],
        "Strategic": [dict(case("Strategic", i), opponents=["Strategic"] * 3) for i in range(128)],
    }
    for s in range(1, 4):
        label = f"train{s}"
        plans[label] = [case(label, i, trio(label, i)) for i in range(2048)]
    for c in "ABCD":
        label = "confirm-" + c
        plans[label] = [case(label, i) for i in range(512)]
    for label, n in [("probe", 8), ("mock", 8), ("warm", 32), ("bonus", 32)]:
        plans[label] = [
            case(
                label,
                i,
                None if label == "mock" or (label == "probe" and i < 4) else trio(label, i),
            )
            for i in range(n)
        ]
    for field in ["seed", "namespace"]:
        values = [p[field] for group in plans.values() for p in group]
        require(len(values) == len(set(values)), field)
    return dict(
        parts=parts,
        plans=plans,
        shuffle={
            str(s): [int(domain("shuffle", s, i)[:15], 16) for i in range(128)] for s in range(1, 6)
        },
    )
