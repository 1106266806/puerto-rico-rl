"""Fixed-endpoint paired comparisons and independent raw terminal reconstruction."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import encoded

from scripts import role_learn_ops as ops
from scripts.role_economy_analysis import block_summary, metrics
from scripts.role_economy_delivery import KEYS, outcome
from scripts.role_learn_work import setup


def read_evaluation(condition: str, mode: str, table: str, index: int) -> Any:
    row = ops.get(f"receipts/evaluation/{condition}/{mode}/{table}/{index:02}.pkl.gz.json")
    value = ops.load_bundle(row["payload"], row["sha256"])
    if tuple(value[k] for k in ("condition", "mode", "table", "index")) != (
        condition,
        mode,
        table,
        index,
    ):
        raise ValueError("evaluation identity mismatch")
    if encoded(value["game"]["spec"]) != encoded(ops.evaluation_spec(table, index)):
        raise ValueError("evaluation seed, seat or opponents differ")
    actual = metrics(value["game"])
    independent = outcome(value)
    if any(actual[k] != independent[k] for k in KEYS):
        raise ValueError("independent raw score ranking differs")
    seat = value["game"]["spec"]["seat"]
    economic = value["trajectory"]["boundaries"]["terminal"]["players"][seat]["metrics"]
    records = [r for r in value["records"] if not r["forced"]]
    return dict(
        metrics=actual,
        economy=economic,
        rounds=value["trajectory"]["boundaries"]["terminal"]["completed_round"],
        nonforced=len(records),
        teacher_agreement=sum(r["action"] == r["teacher"] for r in records),
        entropy_sum=sum(r["entropy"] for r in records),
        by_kind={
            kind: dict(
                count=sum(r["decision"] == kind for r in records),
                agreement=sum(
                    r["decision"] == kind and r["action"] == r["teacher"] for r in records
                ),
                entropy=sum(r["entropy"] for r in records if r["decision"] == kind),
            )
            for kind in {r["decision"] for r in records}
        },
    )


def analyze() -> None:
    lease, _ = setup(900)
    m = ops.manifest()
    raw = {}
    for condition in m["conditions"] + ["Strategic"]:
        for mode in ops.MODES if condition != "Strategic" else ("argmax",):
            for table in ops.parent.TABLES:
                for index in range(32):
                    lease.check()
                    raw[condition, mode, table, index] = read_evaluation(
                        condition, mode, table, index
                    )
    if len(raw) != m["evaluation_games"]:
        raise ValueError("incomplete fixed endpoint matrix")
    groups = dict(
        main=("T1", "T2", "T3", "T4", "T6"),
        without_T6=("T1", "T2", "T3", "T4"),
        six=ops.parent.TABLES,
        **{t: (t,) for t in ops.parent.TABLES},
    )
    draws = np.random.default_rng(ops.seed("bootstrap")).integers(0, 32, (10000, 32))
    absolute: dict[str, Any] = {}
    for condition in m["conditions"] + ["Strategic"]:
        absolute[condition] = {}
        for mode in ops.MODES if condition != "Strategic" else ("argmax",):
            absolute[condition][mode] = {}
            for name, tables in groups.items():
                values = [raw[condition, mode, t, i] for t in tables for i in range(32)]
                decisions = sum(v["nonforced"] for v in values)
                absolute[condition][mode][name] = dict(
                    games=len(values),
                    metrics={
                        k: float(sum(v["metrics"][k] for v in values) / len(values)) for k in KEYS
                    },
                    teacher_agreement=sum(v["teacher_agreement"] for v in values) / decisions
                    if decisions
                    else None,
                    policy_entropy=sum(v["entropy_sum"] for v in values) / decisions
                    if decisions
                    else None,
                    nonforced=decisions,
                    remaining_rounds=sum(v["rounds"] for v in values) / len(values),
                    economy={
                        k: sum(v["economy"][k] for v in values) / len(values)
                        for k in values[0]["economy"]
                    },
                    by_kind={
                        kind: dict(
                            count=sum(v["by_kind"].get(kind, {}).get("count", 0) for v in values),
                            agreements=sum(
                                v["by_kind"].get(kind, {}).get("agreement", 0) for v in values
                            ),
                            entropy_sum=sum(
                                v["by_kind"].get(kind, {}).get("entropy", 0) for v in values
                            ),
                        )
                        for kind in {kind for v in values for kind in v["by_kind"]}
                    },
                )
    comparisons: dict[str, Any] = {}
    pairs: dict[str, list[tuple[str, str]]] = {}
    for arm in m["arms"]:
        if arm != "P":
            pairs[f"{arm}_BC_vs_mother"] = [(f"{arm}_s{s}_bc", "mother") for s in range(3)]
            pairs[f"{arm}_PPO_vs_P"] = [(f"{arm}_s{s}_ppo", f"P_s{s}_ppo") for s in range(3)]
        pairs[f"{arm}_PPO_vs_initial"] = [
            (f"{arm}_s{s}_ppo", "mother" if arm == "P" else f"{arm}_s{s}_bc") for s in range(3)
        ]
    if "R" in m["arms"] and "J" in m["arms"]:
        pairs["J_PPO_vs_R"] = [(f"J_s{s}_ppo", f"R_s{s}_ppo") for s in range(3)]
    for label, paired in pairs.items():
        comparisons[label] = {}
        for mode in ops.MODES:
            comparisons[label][mode] = {}
            for name, tables in groups.items():
                reported = {}
                for key in KEYS:
                    sign = -1 if key == "rank" else 1
                    per_seed = [
                        [
                            sum(
                                (
                                    raw[a, mode, t, i]["metrics"][key]
                                    - raw[b, mode, t, i]["metrics"][key]
                                )
                                * sign
                                for t in tables
                            )
                            / len(tables)
                            for i in range(32)
                        ]
                        for a, b in paired
                    ]
                    blocks = [
                        sum(seed_blocks[i] for seed_blocks in per_seed) / 3 for i in range(32)
                    ]
                    # Independent sum order and exact arithmetic check the pairing algebra.
                    alternate = [
                        sum(
                            (
                                raw[a, mode, t, i]["metrics"][key]
                                - raw[b, mode, t, i]["metrics"][key]
                            )
                            * sign
                            for a, b in paired
                            for t in tables
                        )
                        / (3 * len(tables))
                        for i in range(32)
                    ]
                    if blocks != alternate:
                        raise ValueError("independent exact paired statistic differs")
                    reported[key] = dict(
                        **block_summary(blocks, draws),
                        per_seed=[
                            dict(mean=float(sum(v) / 32), exact_blocks=[str(x) for x in v])
                            for v in per_seed
                        ],
                    )
                comparisons[label][mode][name] = reported
    recommendation = {}
    for arm in m["arms"]:
        if arm == "P":
            continue
        c = comparisons[f"{arm}_PPO_vs_P"]
        rank = c["H_role"]["main"]["rank"]
        recommendation[arm] = bool(
            rank["mean"] >= 0.10
            and rank["ci95"][0] > 0
            and all(s["mean"] > 0 for s in rank["per_seed"])
            and c["H_role"]["without_T6"]["rank"]["ci95"][0] > 0
            and all(c[mode]["main"]["rank"]["mean"] >= -0.10 for mode in ("argmax", "sample"))
        )
    ops.put(
        "analysis/summary.json",
        dict(
            status="COMPLETE",
            task=ops.ID,
            games=len(raw),
            absolute=absolute,
            comparisons=comparisons,
            further_confirmation_screen=recommendation,
            promotion=False,
            descriptive_intervals=True,
            shared_mother_and_demonstrations=True,
            independent_raw_terminal_metrics="PASS",
            independent_exact_pairing="PASS",
        ),
    )
    print("LEARNING ANALYSIS COMPLETE", len(raw), recommendation, flush=True)


if __name__ == "__main__":
    analyze()
