"""Parse historical used and reserved seed formats, then allocate disjoint ranges."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from scripts.f39_assets import ASSET_ROOT
from scripts.f43_context import ENGINEERING, PROTOCOL, RUN_ROOT, WORKSPACE, read
from scripts.f43_protocol import publish, sha


def progression(item: Any) -> tuple[int, int, int]:
    if isinstance(item, dict):
        b = item.get("base", item.get("start"))
        s = item.get("stride", 1)
        n = item.get("count")
    elif isinstance(item, (list, tuple)) and len(item) == 3:
        b, s, n = item
    else:
        raise ValueError("unknown historical seed progression")
    if any(type(x) is not int for x in (b, s, n)):
        raise ValueError("invalid bounded seed progression")
    b, s, n = cast(int, b), cast(int, s), cast(int, n)
    if b < 0 or s <= 0 or n <= 0:
        raise ValueError("invalid bounded seed progression")
    return b, s, n


def parse_manifest(value: dict[str, Any]) -> tuple[set[tuple[int, int, int]], set[int]]:
    progs: set[tuple[int, int, int]] = set()
    values: set[int] = set()
    if not value:
        return progs, values  # Empty legacy test fixture contains no seed reservation.
    recognized = False
    for key in ("namespaces", "seed_namespaces", "sets", "excluded_ranges"):
        if key in value:
            if not isinstance(value[key], dict):
                raise ValueError("unknown seed namespace format")
            progs.update(progression(v) for v in value[key].values())
            recognized = True
    for key in ("historical_progressions", "exclusions"):
        if key in value:
            progs.update(progression(v) for v in value[key])
            recognized = True
    for first, count in value.get("historical_intervals", []):
        progs.add(progression([first, 1, count]))
    for key in ("instrument_reservation",):
        if key in value:
            progs.add(progression(value[key]))
            recognized = True
    for key in ("instrument_seed", "g1_excluded_seed"):
        if key in value:
            if type(value[key]) is not int:
                raise ValueError("noninteger historical seed")
            values.add(value[key])
            recognized = True
    if "reused_seeds" in value:
        if any(type(v) is not int for v in value["reused_seeds"]):
            raise ValueError("noninteger reused seed")
        values.update(value["reused_seeds"])
        recognized = True
    for key in ("expanded_sets", "expanded_excluded_ranges"):
        for a in value.get(key, {}).values():
            if any(type(v) is not int for v in a):
                raise ValueError("invalid expanded seed set")
            values.update(a)
    # Early training formulas are included in the consolidated bounded history as well.
    if "training_seed_base" in value:
        name = value["training_seed_namespace"]
        ns = value["seed_namespaces"][name]
        progs.add(
            (int(value["training_seed_base"]), int(value["training_seed_stride"]), int(ns["count"]))
        )
    if isinstance(value.get("training_seed"), dict):
        v = value["training_seed"]
        ns = value["seed_namespaces"][v["namespace"]]
        progs.add((int(v["base"]), int(v["stride"]), int(ns["count"])))
    if not recognized:
        raise ValueError("unrecognized historical seed manifest")
    return progs, values


def allocate() -> dict[str, Any]:
    evidence_path = ASSET_ROOT / "runs/engineering_validation/stage_f21_v3/seed_history.json"
    history = read(evidence_path)
    progs = {progression(x) for x in history["progressions"]}
    values = set(history["values"])
    for v in history.get("reservations", []):
        if isinstance(v, (list, tuple)) and len(v) in (2, 3):
            progs.add(progression(v if len(v) == 3 else [v[0], 1, v[1]]))
        elif isinstance(v, dict):
            if "base" in v or "start" in v:
                progs.add(progression(v))
            else:
                raise ValueError("unknown consolidated reservation")
        else:
            raise ValueError("unknown consolidated reservation")
    roots = {ASSET_ROOT, WORKSPACE, *Path("C:/Users/Lenovo/.codex/worktrees").glob("f*/*")}
    paths = {
        p
        for root in roots
        if (root / "runs").is_dir()
        for p in (root / "runs").rglob("seed_manifest.json")
    }
    hashes = {str(evidence_path): sha(evidence_path)}
    for p in sorted(paths):
        if p.resolve() == (RUN_ROOT / "seed_manifest.json").resolve():
            continue
        a, b = parse_manifest(read(p))
        progs.update(a)
        values.update(b)
        hashes[str(p)] = sha(p)
    used = set(progs)
    allocated = {}
    specs = [("REPLICATION", 64), ("G1_PROBE", 2), ("G5_PROBE", 2), ("TARGETED_PROBE", 2)] + [
        (f"{s}_{k}", n) for s in ("G1", "G5") for k, n in (("RANDOM", 10), ("REPLAY", 2))
    ]
    for name, count in specs:
        for base in range(480000000, 481000000):
            candidates = range(base, base + count)
            if any(
                v in values
                or any(v >= b and (v - b) % s == 0 and (v - b) // s < n for b, s, n in used)
                for v in candidates
            ):
                continue
            allocated[name] = {
                "base": base,
                "stride": 1,
                "count": count,
                "values": list(candidates),
            }
            used.add((base, 1, count))
            break
        else:
            raise ValueError("seed space exhausted")
    result = {
        "protocol": PROTOCOL,
        "namespaces": allocated,
        "historical_seed_hashes": hashes,
        "progression_count": len(progs),
        "literal_count": len(values),
        "pairing": "ALL_FOUR_MODELS_AND_TWO_TABLES_SHARE_64_NEW_SEEDS",
    }
    publish(RUN_ROOT / "seed_manifest.json", result)
    publish(
        ENGINEERING / "engineering_seed_scope/seed_manifest.json",
        {
            "protocol": PROTOCOL,
            "namespaces": {k: v for k, v in allocated.items() if k != "REPLICATION"},
            "provenance": {"scientific_seed_manifest_sha256": sha(RUN_ROOT / "seed_manifest.json")},
        },
    )
    return result
