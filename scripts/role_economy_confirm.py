"""Read-only confirmation specification tooling; no policy or game execution."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/expert_pool_role_economy_confirm_01.json"
ID = "EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01"
TABLES = tuple(f"T{i}" for i in range(1, 7))
ARMS = ("B", "S", "R", "E", "J")
GROUPS = {"main": ("T1", "T2", "T3", "T4", "T6"), "without_T6": TABLES[:4], "T5": ("T5",)}
SOURCE_SHA = "daf4a65e0ee20095045dd8ac44d5e830cbe8c1f25cb0c1aa1188102b047d2460"


def digest(path: Path) -> str:
    """Hash raw bytes, without loading model assets."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encoded(value: Any) -> bytes:
    """Match the existing compact JSON seed encoding."""
    return json.dumps(value, separators=(",", ":")).encode()


def dev_combinations() -> dict[str, list[list[str]]]:
    """Snapshot the six existing DEV tables without importing Torch or an engine."""
    m = ("s0M", "s1M", "s2M")
    e = ("E6", "E1973", "E1996", "E1910")
    pools = {
        "T1": [m],
        "T2": list(itertools.combinations(e, 3)),
        "T3": [(*a, b) for a in itertools.combinations(m, 2) for b in e],
        "T4": [(a, *b) for a in m for b in itertools.combinations(e, 2)],
        "T5": [("E59", "E59", "E469"), ("E59", "E469", "E469")],
        "T6": [("Strategic",) * 3],
    }
    return {table: [list(v) for v in sorted(pool)] for table, pool in pools.items()}


def load_spec(path: Path = CONFIG) -> dict[str, Any]:
    """Reject accidental scope, size, domain or training changes before planning."""
    spec: dict[str, Any] = json.loads(path.read_text(encoding="utf8"))
    expected = {
        "schema_version": 1,
        "task": ID,
        "scope": "specification_only",
        "runtime_enabled": False,
        "window": None,
        "samples_per_table": 32,
        "arms": list(ARMS),
        "seed_base": 10000000,
        "bootstrap_repetitions": 10000,
        "dev_combinations": dev_combinations(),
        "supervised_updates": 0,
        "ppo_updates": 0,
        "training_admitted": False,
        "qualification": {
            "roots": 6,
            "five_arm_continuations": 30,
            "extra_J": 6,
            "extra_B_equivalence": 6,
            "status": "NOT_RUN",
        },
    }
    for key, value in expected.items():
        # JSON comparison also distinguishes false from 0 and true from 1.
        if key not in spec or json.dumps(spec[key], sort_keys=True) != json.dumps(
            value, sort_keys=True
        ):
            raise ValueError("unapproved specification: " + key)
    if spec["baseline"]["source_sha256"] != SOURCE_SHA:
        raise ValueError("mother identity changed")
    if spec["baseline"]["task"] != "EXPERT_POOL_ROLE_ECONOMY_PROBE_01":
        raise ValueError("wrong baseline task")
    for name, path_value in spec["assets"].items():
        expected_parent = {
            "primary": "D:/PuertoRicoArtifacts",
            "backup": "C:/Users/Lenovo/PuertoRicoArtifactBackup",
        }.get(name)
        if expected_parent is None or path_value != expected_parent + "/" + ID:
            raise ValueError("invalid planned asset identity")
    if set(spec["assets"]) != {"primary", "backup"}:
        raise ValueError("missing replica identity")
    return spec


def seed(spec: Mapping[str, Any], *labels: Any) -> int:
    """Use the new task domain, preserving the existing 31-bit SHA256 semantics."""
    return (
        int.from_bytes(
            hashlib.sha256(encoded([spec["task"], spec["seed_base"], *labels])).digest()[:4], "big"
        )
        & 0x7FFFFFFF
    )


def opponent_seed(stream: str, table: str, index: int, seat: int) -> int:
    """Preserve credit.seed('opponent', stream, table, index, seat)."""
    return (
        int.from_bytes(
            hashlib.sha256(
                encoded(
                    [
                        "EXPERT_POOL_CREDIT_01",
                        9400000,
                        "opponent",
                        stream,
                        table,
                        index,
                        seat,
                    ]
                )
            ).digest()[:4],
            "big",
        )
        & 0x7FFFFFFF
    )


def schedule(spec: Mapping[str, Any]) -> list[tuple[str, int]]:
    """Round-robin tables within each scenario block; never depend on outcomes."""
    return [(TABLES[(j + i) % 6], i) for i in range(spec["samples_per_table"]) for j in range(6)]


def scenario(spec: Mapping[str, Any], domain: str, table: str, index: int) -> dict[str, Any]:
    """Construct one preregistered common root identity; no environment is created."""
    if domain not in ("Q", "P") or table not in TABLES or type(index) is not int:
        raise ValueError("unregistered scenario")
    count = spec["samples_per_table"] if domain == "P" else 1
    if not 0 <= index < count:
        raise ValueError("unregistered scenario")
    pool = spec["dev_combinations"][table]
    combination = (2 * index + 1) * len(pool) // (2 * count)
    seat = index % 4 if domain == "P" else (int(table[1:]) - 1) % 4
    stream = f"{ID}/{domain}"
    return dict(
        domain=domain,
        table=table,
        index=index,
        episode=index,
        seat=seat,
        combination=combination,
        permutation=index % 6,
        opponents=list(list(itertools.permutations(pool[combination]))[index % 6]),
        stream=stream,
        seed=seed(spec, domain, "game", table, index),
        focal_seed=seed(spec, domain, "focal", table, index, seat),
        opponent_seeds={
            str(s): opponent_seed(stream, table, index, s) for s in range(4) if s != seat
        },
    )


def build_plan(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Build the full Q/P schedule in memory, including all independent RNG seeds."""
    rows = [scenario(spec, "Q", t, 0) for t in TABLES]
    rows += [scenario(spec, "P", t, i) for t, i in schedule(spec)]
    seeds = [seed(spec, "bootstrap")]
    for row in rows:
        seeds += [row["seed"], row["focal_seed"], *row["opponent_seeds"].values()]
    if len(seeds) != len(set(seeds)):
        raise ValueError("RNG domain collision; do not change seeds automatically")
    return dict(
        task=ID,
        status="SPECIFICATION_ONLY",
        execution_ready=False,
        window=None,
        target_roots=len(schedule(spec)),
        target_continuations=len(schedule(spec)) * len(ARMS),
        arms=list(ARMS),
        qualification=spec["qualification"],
        scenarios=rows,
        seeds=seeds,
        bootstrap_seed=seeds[0],
        bootstrap_repetitions=spec["bootstrap_repetitions"],
        planned_assets=spec["assets"],
        actual_continuations=0,
        supervised_updates=0,
        ppo_updates=0,
        training_admitted=False,
        model_load="NOT_RUN",
        real_qualification="NOT_RUN",
        production_freeze="NOT_RUN",
    )


def verify_baseline(spec: Mapping[str, Any], root: Path = ROOT) -> dict[str, Any]:
    """Check inheritance anchors and disjoint seeds; do not reopen any writer."""
    baseline = spec["baseline"]
    freeze_path = Path(baseline["freeze_path"])
    scenarios_path = Path(baseline["scenarios_path"])
    for path, expected in (
        (freeze_path, baseline["freeze_sha256"]),
        (scenarios_path, baseline["scenarios_sha256"]),
    ):
        if digest(path) != expected:
            raise ValueError("baseline evidence SHA mismatch: " + str(path))
    freeze = json.loads(freeze_path.read_text(encoding="utf8"))
    if freeze["commit"] != baseline["source_commit"]:
        raise ValueError("baseline commit mismatch")
    if not baseline["source_files"]:
        raise ValueError("missing baseline source anchors")
    for name, expected in baseline["source_files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("source path escapes repository")
        if freeze["files"].get(name) != expected or digest(path) != expected:
            raise ValueError("baseline source SHA mismatch: " + name)
    old = json.loads(scenarios_path.read_text(encoding="utf8"))
    overlap = set(old["seeds"]) & set(build_plan(spec)["seeds"])
    if overlap:
        raise ValueError("old/new seed collision; do not replace samples")
    return dict(
        status="PASS",
        source_anchors=len(baseline["source_files"]),
        seed_overlap=0,
        runtime_input_inventory="NOT_RUN",
        backup_model_load="NOT_RUN",
    )


def validate_rank_records(spec: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> None:
    """Require all 192 new roots and all five arms before confirmation statistics."""
    expected = set(schedule(spec))
    seen = set()
    for row in rows:
        if row.get("task") != ID or row.get("domain") != "P":
            raise ValueError("old or qualification data cannot enter confirmation")
        table, index = row["table"], row["index"]
        if type(index) is not int or (table, index) not in expected or (table, index) in seen:
            raise ValueError("duplicate or unregistered root")
        if type(row["seat"]) is not int or row["seat"] != index % 4:
            raise ValueError("incorrect focal seat")
        ranks = row["ranks"]
        if set(ranks) != set(ARMS):
            raise ValueError("missing or additional arm")
        if any(type(v) is not int or not 1 <= v <= 4 for v in ranks.values()):
            raise ValueError("invalid competition rank")
        seen.add((table, index))
    if seen != expected:
        raise ValueError("incomplete 192-root set; no complete confirmation conclusion")


def paired_blocks(
    spec: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    tables: Sequence[str],
) -> dict[str, list[Fraction]]:
    """Compute scene-paired primary effects; ranks must later be independently audited."""
    validate_rank_records(spec, rows)
    if not tables or len(set(tables)) != len(tables) or not set(tables) <= set(TABLES):
        raise ValueError("invalid summary tables")
    data = {(r["table"], r["index"]): r["ranks"] for r in rows}
    blocks: dict[str, list[Fraction]] = {k: [] for k in ("R_vs_S", "interaction", "J_vs_B")}
    for i in range(spec["samples_per_table"]):
        ranks = [data[t, i] for t in tables]
        blocks["R_vs_S"].append(Fraction(sum(r["S"] - r["R"] for r in ranks), len(tables)))
        blocks["interaction"].append(
            Fraction(
                sum(r["R"] + r["E"] - r["J"] - r["B"] for r in ranks),
                len(tables),
            )
        )
        blocks["J_vs_B"].append(Fraction(sum(r["B"] - r["J"] for r in ranks), len(tables)))
    return blocks


def classify_interval(bounds: Sequence[float]) -> str:
    """A zero endpoint is insufficient evidence, exactly as preregistered."""
    if len(bounds) != 2 or not all(math.isfinite(v) for v in bounds) or bounds[0] > bounds[1]:
        raise ValueError("invalid interval")
    return "POSITIVE" if bounds[0] > 0 else "REVERSE" if bounds[1] < 0 else "INSUFFICIENT"


def summarize_ranks(
    spec: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Prequalify 32-block statistics; input ranks alone are not a production audit."""
    import numpy as np

    validate_rank_records(spec, rows)
    draws = np.random.default_rng(seed(spec, "bootstrap")).integers(
        0,
        spec["samples_per_table"],
        (spec["bootstrap_repetitions"], spec["samples_per_table"]),
    )
    summaries = {}
    for name, tables in {**GROUPS, **{t: (t,) for t in TABLES}}.items():
        summary: dict[str, Any] = {}
        for metric, blocks in paired_blocks(spec, rows, tables).items():
            values = np.asarray([float(v) for v in blocks])
            interval = np.quantile(values[draws].mean(axis=1), [0.025, 0.975]).tolist()
            summary[metric] = dict(
                mean=float(sum(blocks) / len(blocks)),
                ci95=interval,
                blocks=[str(v) for v in blocks],
                positive_blocks=sum(v > 0 for v in blocks),
                signal=classify_interval(interval),
            )
        summary["joint_replication"] = all(
            summary[key]["signal"] == "POSITIVE" for key in ("interaction", "J_vs_B")
        )
        summaries[name] = summary
    return dict(
        groups=summaries,
        training_admitted=False,
        runtime_audit="NOT_RUN",
        interpretation="DESCRIPTIVE_ONLY",
        bootstrap_repetitions=spec["bootstrap_repetitions"],
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Print a checked plan or refuse runtime; no filesystem writes or model imports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "plan", "run"))
    args = parser.parse_args(argv)
    if args.command == "run":
        parser.exit(
            2,
            "Execution disabled: specification only; a new authorized window and "
            "qualified runtime are required.\n",
        )
    spec = load_spec()
    baseline = verify_baseline(spec)
    plan = build_plan(spec)
    if args.command == "check":
        result = {
            k: plan[k]
            for k in (
                "task",
                "status",
                "execution_ready",
                "target_roots",
                "target_continuations",
                "actual_continuations",
                "real_qualification",
                "production_freeze",
            )
        }
        result.update(seed_count=len(plan["seeds"]), baseline=baseline)
    else:
        result = {**plan, "baseline": baseline}
    result.update(
        config_sha256=digest(CONFIG), plan_sha256=hashlib.sha256(encoded(plan)).hexdigest()
    )
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
