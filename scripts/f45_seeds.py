"""Parse historical used and reserved seed formats, then allocate disjoint ranges."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from scripts.f39_assets import ASSET_ROOT
from scripts.f45_context import ENGINEERING, PROTOCOL, RUN_ROOT, WORKSPACE, read
from scripts.f45_protocol import publish, sha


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
    allocated: dict[str, Any] = {}
    from scripts.stage_f20 import progression_intersects
    from scripts.stage_f39_f41 import SEED_STRIDE

    specs = [
        (f"{kind}_s{i}", SEED_STRIDE, 262144 if kind == "TRAIN" else 32768)
        for kind in ("PILOT", "TRAIN")
        for i in range(3)
    ]
    specs += [("CAL", 1, 6), ("DEV", 1, 32)]
    specs += [
        (f"{stage}_{kind}", 1, n)
        for stage in ("G1", "G5", "TARGETED")
        for kind, n in (("RANDOM", 10), ("REPLAY", 2))
    ]
    specs += [
        (f"{stage}_INSTRUMENT_s{i}", SEED_STRIDE, 8196)
        for stage in ("G1", "G5", "TARGETED")
        for i in range(3)
    ]
    search_start = max(490000000, max((b + n for b, s, n in used if s == 1), default=0))
    for name, stride, count in specs:
        for base in range(search_start, search_start + 1000000):
            candidate = (base, stride, count)
            if any(progression_intersects(*candidate, *old) for old in used) or any(
                v >= base and (v - base) % stride == 0 and (v - base) // stride < count
                for v in values
            ):
                continue
            allocated[name] = dict(base=base, stride=stride, count=count)
            if stride == 1:
                allocated[name]["values"] = list(range(base, base + count))
            used.add(candidate)
            break
        else:
            raise ValueError("seed space exhausted")
    result = {
        "protocol": PROTOCOL,
        "allocation_search_start": search_start,
        "allocation_method": "FIRST_NONCONFLICTING_BASE_AFTER_HISTORICAL_DENSE_RESERVATIONS",
        "namespaces": allocated,
        "historical_seed_hashes": hashes,
        "progression_count": len(progs),
        "literal_count": len(values),
        "pairing": "PAIRED_C_K_INITIAL_SEED_ONLY; CAL_DEV_SEPARATE_SHARED_EVALUATION_SEEDS",
    }
    publish(RUN_ROOT / "seed_manifest.json", result)
    publish(
        ENGINEERING / "engineering_seed_scope/seed_manifest.json",
        {
            "protocol": PROTOCOL,
            "namespaces": {
                k: v for k, v in allocated.items() if k.startswith(("G1_", "G5_", "TARGETED_"))
            },
            "provenance": {"scientific_seed_manifest_sha256": sha(RUN_ROOT / "seed_manifest.json")},
        },
    )
    return result


def allocate_instrument(root: Path, stage: str) -> dict[str, Any]:
    """Bind the inherited engine to explicitly reserved F45 engineering spaces."""
    from scripts.f45_context import guard_instrument

    guard_instrument(root, "INSTRUMENT")
    if stage not in {"G1", "G5", "TARGETED"}:
        raise ValueError("unknown F45 engineering seed stage")
    source = ENGINEERING / "engineering_seed_scope/seed_manifest.json"
    scope = read(source)
    spaces = scope["namespaces"]
    names = {f"INSTRUMENT_s{i}": spaces[f"{stage}_INSTRUMENT_s{i}"] for i in range(3)}
    extra_path = ENGINEERING / "engineering_eval_scope/seed_manifest.json"
    extra = read(extra_path)
    names["INSTRUMENT"] = extra["namespaces"][f"{stage}_EVAL"]
    claim = ENGINEERING / "engineering_seed_claims" / f"{stage}.json"
    publish(claim, dict(root=str(root.resolve()), scope_sha256=sha(source), stage=stage))
    result = dict(
        protocol=PROTOCOL,
        namespaces=names,
        provenance={
            "engineering_scope_sha256": sha(source),
            "eval_scope_sha256": sha(extra_path),
            "claim_sha256": sha(claim),
        },
        purpose="ISOLATED_ENGINEERING_INSTRUMENT",
    )
    publish(root / "seed_manifest.json", result)
    return result


def allocate_engineering_evaluation() -> dict[str, Any]:
    from scripts.stage_f20 import progression_intersects

    manifest = read(RUN_ROOT / "seed_manifest.json")
    progs, values = parse_manifest(manifest)
    for text, digest in manifest["historical_seed_hashes"].items():
        path = Path(text)
        if sha(path) != digest:
            raise ValueError("historical seed evidence changed")
        if path.name == "seed_manifest.json":
            a, b = parse_manifest(read(path))
            progs.update(a)
            values.update(b)
    result: dict[str, Any] = {}
    for stage in ("G1", "G5", "TARGETED"):
        for base in range(
            manifest["allocation_search_start"], manifest["allocation_search_start"] + 1000000
        ):
            if any(progression_intersects(base, 1, 2, *p) for p in progs) or any(
                base <= v < base + 2 for v in values
            ):
                continue
            result[f"{stage}_EVAL"] = dict(base=base, stride=1, count=2)
            progs.add((base, 1, 2))
            break
        else:
            raise ValueError("engineering evaluation seed exhaustion")
    value = dict(
        protocol=PROTOCOL,
        namespaces=result,
        source_scientific_manifest_sha256=sha(RUN_ROOT / "seed_manifest.json"),
    )
    publish(ENGINEERING / "engineering_eval_scope/seed_manifest.json", value)
    return value
