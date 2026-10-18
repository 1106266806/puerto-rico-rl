"""Read-only F44 recovery; new receipts never rewrite historical claims."""

from __future__ import annotations

import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f45_context import F44_INPUT, RUN_ROOT, read
from scripts.f45_protocol import check, publish, sha, verify_source
from scripts.f45_statistics import compare, independent_summary, paired_summary


def load_verified(finish: float) -> tuple[Any, Any, Any, dict[str, str]]:
    from scripts.f44_evaluation import committed, directory, validate_task_set
    from scripts.f44_statistics import shared_draws

    old = F44_INPUT
    tasks = read(old / "task_manifest.json")["tasks"]
    validate_task_set(tasks)
    from scripts.f45_context import F44_WORKSPACE

    for name, digest in read(old / "source_manifest.json")["files"].items():
        check(finish)
        if sha(F44_WORKSPACE / name) != digest:
            raise ValueError(f"F44 frozen source SHA differs: {name}")
    inputs = read(old / "input_manifest.json")
    for text, digest in inputs["hashes"].items():
        check(finish)
        if sha(Path(text)) != digest:
            raise ValueError(f"F44 input SHA changed: {text}")
    for name in ("validation_g1.json", "validation_g5.json"):
        receipt = read(old / name)
        if receipt["status"] != "PASS" or len(receipt["results"]) != 12:
            raise ValueError(f"F44 {name} incomplete")
    inventory = read(old / "replication_result.json")
    if (inventory["tasks"], inventory["games"], inventory["replay_games"]) != (512, 2048, 2048):
        raise ValueError("F44 full data missing")
    seeds = read(old / "seed_manifest.json")["namespaces"]["REPLICATION"]["values"]
    oldwindow = read(old / "implementation_window.json")
    common = {
        "protocol": oldwindow["protocol"],
        "scope": oldwindow["run_scope"],
        **{
            key: sha(old / file)
            for key, file in (
                ("source_hash", "source_manifest.json"),
                ("input_hash", "input_manifest.json"),
                ("seed_hash", "seed_manifest.json"),
                ("window_hash", "implementation_window.json"),
            )
        },
    }
    rank = np.full((4, 2, 64, 4), -1, dtype=np.int64)
    first = np.full_like(rank, -1)
    last = np.full_like(rank, -1)
    bindings = {
        str(old / name): sha(old / name)
        for name in (
            "task_manifest.json",
            "input_manifest.json",
            "seed_manifest.json",
            "source_manifest.json",
            "implementation_window.json",
            "analysis_result.json",
            "bootstrap_draws_frozen.npy",
            "replication_result.json",
            "validation_g1.json",
            "validation_g5.json",
        )
    }
    models = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
    tables = ("X01", "D01")
    for spec in tasks:
        check(finish)
        expected = {
            "task_id": (
                f"REPLICATION/{spec['seed_index']:03d}/{spec['table_id']}/{spec['model_id']}"
            ),
            "kind": "REPLICATION",
            "seed": seeds[spec["seed_index"]],
            "model_binding": inputs["models"][spec["model_id"]],
            **common,
        }
        if any(spec.get(k) != v for k, v in expected.items()):
            raise ValueError(f"F44 task identity differs: {spec['task_id']}")
        if committed(old / "evaluation", spec) is None:
            raise ValueError("F44 uncommitted task")
        folder = directory(old / "evaluation", spec)
        bindings[str(folder / "shard.json")] = sha(folder / "shard.json")
        bindings[str(folder / "commit.json")] = sha(folder / "commit.json")
        for row in read(folder / "shard.json")["rows"]:
            ix = (
                models.index(spec["model_id"]),
                tables.index(spec["table_id"]),
                spec["seed_index"],
                row["focal"],
            )
            if rank[ix] != -1:
                raise ValueError("duplicate F44 seat")
            player = row["players"][row["focal"]]
            rank[ix] = player["rank"]
            first[ix] = int(player["first_place"])
            last[ix] = int(player["rank"] == max(p["rank"] for p in row["players"]))
    if any((a < 0).any() for a in (rank, first, last)):
        raise ValueError("incomplete F44 outcomes")
    draws = np.load(old / "bootstrap_draws_frozen.npy", allow_pickle=False)
    if not np.array_equal(draws, shared_draws()):
        raise ValueError("F44 frozen draws changed")
    return rank, first, last, bindings


def numeric(finish: float) -> dict[str, Any]:
    started = time.time()
    rank, first, last, bindings = load_verified(finish)
    draws = np.load(F44_INPUT / "bootstrap_draws_frozen.npy", allow_pickle=False)
    deltas = dict(
        rank_gain=rank[:1] - rank[1:],
        first_gain=first[1:] - first[:1],
        last_place_gain=last[:1] - last[1:],
        rank_four_gain=(rank[:1] == 4).astype(int) - (rank[1:] == 4).astype(int),
    )
    summaries = {}
    counts = 0
    max_error = 0.0
    independent_deltas = independent_outcomes(finish, bindings)
    for name, delta in deltas.items():
        check(finish)
        main = paired_summary(delta, draws)
        independent = independent_summary(independent_deltas[name], draws)
        receipt = compare(independent, main, name)
        counts += receipt["values_checked"]
        max_error = max(max_error, receipt["maximum_absolute_error"])
        summaries[name] = main
    target = summaries["last_place_gain"]["D01_minus_X01"]
    loo = target["leave_one_seed_out"][3]
    regression = dict(
        point=target["point"][3],
        flips=target["loo_sign_flips"][3],
        positive=sum(v > 0 for v in loo),
        negative=sum(v < 0 for v in loo),
        zero=sum(v == 0 for v in loo),
    )
    compare(
        dict(point=0.0, flips=0, positive=6, negative=10, zero=48),
        regression,
        "F44_exact_zero_regression",
    )
    distributions = {}
    for m, model in enumerate(("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")):
        for t, table in enumerate(("X01", "D01")):
            a = rank[m, t]
            f = first[m, t]
            last_flags = last[m, t]
            distributions[model + "|" + table] = dict(
                rank_counts={str(k): sum(int(v) == k for v in a.flat) for k in range(1, 5)},
                first_place_rate=sum(map(int, f.flat)) / 256,
                last_group_rate=sum(map(int, last_flags.flat)) / 256,
                raw_rank_four_rate=sum(int(v) == 4 for v in a.flat) / 256,
                per_seat_rank_mean=[sum(map(int, a[:, i])) / 64 for i in range(4)],
                per_seat_first_rate=[sum(map(int, f[:, i])) / 64 for i in range(4)],
                per_seat_last_rate=[sum(map(int, last_flags[:, i])) / 64 for i in range(4)],
            )
    compare(
        distributions,
        read(F44_INPUT / "analysis_result.json")["rank_distributions"],
        "rank_distributions",
    )
    result = dict(
        status="PASS",
        historical_status_unchanged=True,
        method="EXACT_INTEGER_SIGNS_AND_INDEPENDENT_FRACTION_MULTIPLICITY",
        tasks=512,
        games=2048,
        scientific_new_games=0,
        scientific_new_model_inference=0,
        values_checked=counts,
        maximum_absolute_error=max_error,
        tolerance=1e-12,
        regression=regression,
        summaries=summaries,
        rank_distributions=distributions,
        input_sha256=bindings,
        wall_seconds=time.time() - started,
        ended_at=time.time(),
    )
    publish(RUN_ROOT / "f44_supplement_analysis.json", result)
    return result


def independent_outcomes(finish: float, bindings: dict[str, str]) -> dict[str, Any]:
    """Independently extract focal integer outcomes from bound raw shards."""
    values = {
        name: np.full((4, 2, 64, 4), -1, dtype=np.int64)
        for name in ("rank", "first", "last", "four")
    }
    models = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
    tables = ("X01", "D01")
    for text, digest in bindings.items():
        path = Path(text)
        check(finish)
        if sha(path) != digest:
            raise ValueError(f"F44 bound input changed during audit: {text}")
        if path.name != "shard.json":
            continue
        raw = read(path)
        spec = raw["spec"]
        for row in raw["rows"]:
            players = {p["seat"]: p for p in row["players"]}
            focal = players[row["focal"]]
            ix = (
                models.index(spec["model_id"]),
                tables.index(spec["table_id"]),
                spec["seed_index"],
                row["focal"],
            )
            if values["rank"][ix] != -1:
                raise ValueError("independent duplicate focal result")
            rank = focal["rank"]
            values["rank"][ix] = rank
            values["first"][ix] = int(focal["first_place"])
            values["last"][ix] = int(not any(p["rank"] > rank for p in players.values()))
            values["four"][ix] = int(rank == 4)
    if any((a < 0).any() for a in values.values()):
        raise ValueError("independent outcomes incomplete")
    return {
        "rank_gain": values["rank"][:1] - values["rank"][1:],
        "first_gain": values["first"][1:] - values["first"][:1],
        "last_place_gain": values["last"][:1] - values["last"][1:],
        "rank_four_gain": values["four"][:1] - values["four"][1:],
    }


def check_old_history(finish: float) -> dict[str, Any]:
    started = time.time()
    path = F44_INPUT / "protected_inventory.json"
    inventory = read(path)
    if len(inventory["files"]) != 240615:
        raise ValueError("F44 original protection inventory count differs")
    for text, entry in inventory["files"].items():
        check(finish)
        p = Path(text)
        before = p.stat()
        if sha(p) != entry["sha256"]:
            raise ValueError(f"F44 original protected SHA differs: {text}")
        after = p.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"history changed during audit: {text}")
    return dict(
        status="PASS",
        files=240615,
        method="ORIGINAL_SHA_PER_FILE",
        original_inventory_sha256=sha(path),
        wall_seconds=time.time() - started,
        ended_at=time.time(),
    )


def audit(finish: float) -> dict[str, Any]:
    verify_source()
    # Input identity failures are fatal. Numeric disagreement does not suppress history evidence.
    load_verified(finish)
    results = {}
    for name, operation in (("numeric", numeric), ("history", check_old_history)):
        check(finish)
        verify_source()
        if name == "history":
            # A numeric failure cannot excuse an input change; revalidate before continuing.
            load_verified(finish)
        try:
            result = operation(finish)
        except Exception as error:
            result = dict(
                status="FAIL",
                error_type=type(error).__name__,
                error=str(error),
                traceback=traceback.format_exc(),
                at=time.time(),
            )
        publish(RUN_ROOT / f"f44_supplement_{name}_audit.json", result)
        results[name] = result["status"]
    value = dict(
        status="PASS" if all(v == "PASS" for v in results.values()) else "FAIL",
        checks=results,
        historical_status_unchanged=True,
        at=time.time(),
    )
    publish(RUN_ROOT / "f44_supplement_result.json", value)
    if value["status"] != "PASS":
        raise ValueError("F44 supplement failed; science prohibited")
    return value
