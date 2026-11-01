"""Independent finite-set accounting and backup cold loads; never calls an optimizer."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import math
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, encoded, io, read, sha

from scripts.credit_ops import check_freeze, get, manifest, put

GROUPS = ("C0S", "C1M", "C1S", "C0M")
TABLES = tuple(f"T{i}" for i in range(1, 7)) + ("R", "Bridge")
CONDITIONS = (
    ("init_argmax", "init_sample")
    + tuple(f"{g}_{mode}" for g in GROUPS for mode in ("argmax", "sample"))
    + ("Random", "E6")
)


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def competition_result(groups: list[list[int]], seat: int) -> tuple[int, float]:
    if sorted(s for group in groups for s in group) != [0, 1, 2, 3]:
        raise ValueError("ranking groups do not partition four seats")
    index = next(i for i, group in enumerate(groups) if seat in group)
    return 1 + sum(len(group) for group in groups[:index]), 1 / len(
        groups[0]
    ) if index == 0 else 0.0


def close(left: float, right: float) -> None:
    if not math.isfinite(left) or not math.isfinite(right) or abs(left - right) > 1e-12:
        raise ValueError(f"independent statistic differs: {left} versus {right}")


def checked_pair(relative: str, expected: str | None = None) -> Path:
    m = manifest()
    a, b = [Path(m[k]) / relative for k in ("primary", "backup")]
    digest = sha(a) if expected is None else expected
    checked(a, digest)
    checked(b, digest)
    if os.path.samestat(io(a).stat(), io(b).stat()):
        raise ValueError("artifact copies alias")
    return a


def audit() -> None:
    from puerto_rico.rl.expert_pool_credit import seed

    check_freeze()
    result = get("analysis/export01/final.json")
    cube: dict[str, dict[tuple[str, int, int], tuple[float, float, float]]] = {}
    summaries: dict[str, Any] = {}
    schedule = get("schedule/evaluation.json")
    expected = {(r["table"], r["episode"], r["seat"]): r for r in schedule["rows"]}
    if len(expected) != 128:
        raise ValueError("finite evaluation schedule differs")
    transition_count = 0
    for condition in CONDITIONS:
        values: dict[tuple[str, int, int], tuple[float, float, float]] = {}
        for table in TABLES:
            for index in range(4):
                relative = f"eval/{condition}/{table}/{index:02}.json"
                row = read(checked_pair(relative))
                payload = read(checked_pair(row["payload"], row["sha256"]))
                if (
                    payload["condition"],
                    payload["table"],
                    payload["index"],
                    len(payload["games"]),
                ) != (condition, table, index, 4):
                    raise ValueError("block identity differs")
                for seat, game in enumerate(payload["games"]):
                    if (
                        game["spec"] != expected[(table, index, seat)]
                        or not game["replay_verified"]
                    ):
                        raise ValueError("scene or recorded replay identity differs")
                    rank, win = competition_result(game["ranking_groups"], seat)
                    if rank != game["rank"] or win != game["win"]:
                        raise ValueError("competition rank or tied win differs")
                    records = game["diagnostics"]["records"]
                    decision = 0
                    for record in records:
                        legal = record["legal"]
                        if legal != sorted(set(legal)) or record["action"] not in legal:
                            raise ValueError("illegal action or ambiguous mask")
                        if record["decision_uid"] != [index, seat, decision]:
                            raise ValueError("micro decision ownership differs")
                        decision += int(record["semantic_commit"])
                        b = int(record["semantic_commit"]) if condition.startswith("C1") else 1
                        close(record["gamma_t"], 0.99**b)
                        close(record["lambda_t"], 0.95**b)
                    if game["micro_actions"] != len(records) + game["expert_actions"]:
                        raise ValueError("focal and expert micro counts differ")
                    transition_count += len(records)
                    values[(table, index, seat)] = (
                        float(rank),
                        win,
                        float(game["scores"][str(seat)]),
                    )
        cube[condition] = values
        main = [v for (table, _, _), v in values.items() if table.startswith("T")]
        table_rows = {
            table: dict(
                rank=statistics.mean(v[0] for (t, _, _), v in values.items() if t == table),
                win=statistics.mean(v[1] for (t, _, _), v in values.items() if t == table),
                score=statistics.mean(v[2] for (t, _, _), v in values.items() if t == table),
            )
            for table in TABLES
        }
        summaries[condition] = dict(
            main_games=96,
            main_rank=statistics.mean(v[0] for v in main),
            main_win=statistics.mean(v[1] for v in main),
            main_score=statistics.mean(v[2] for v in main),
            tables=table_rows,
            all_games=128,
        )
        close(summaries[condition]["main_rank"], result["summaries"][condition]["expert_rank"])
        for i, table in enumerate(TABLES):
            close(table_rows[table]["rank"], result["summaries"][condition]["table_ranks"][i])
    effects = {}
    pairs = {
        "D_S": ("C0S_sample", "C1S_sample"),
        "D_M": ("C0M_sample", "C1M_sample"),
        "E_0": ("C0S_sample", "C0M_sample"),
        "E_1": ("C1S_sample", "C1M_sample"),
    }
    vectors: dict[str, list[float]] = {}
    for name, (left, right) in pairs.items():
        vectors[name] = [
            statistics.mean(
                cube[left][(t, i, s)][0] - cube[right][(t, i, s)][0]
                for t in TABLES[:6]
                for s in range(4)
            )
            for i in range(4)
        ]
    vectors["interaction"] = [a - b for a, b in zip(vectors["D_M"], vectors["D_S"], strict=True)]
    resamples = np.random.default_rng(seed("statistics", "paired-bootstrap")).integers(
        0, 4, (10000, 4)
    )
    for name, vector in vectors.items():
        samples = [sum(vector[int(i)] for i in indices) / 4 for indices in resamples]
        estimate: dict[str, Any] = dict(
            mean=statistics.mean(vector),
            seed_blocks=vector,
            ci95=[percentile(samples, 0.025), percentile(samples, 0.975)],
        )
        close(estimate["mean"], result["effects"][name]["mean"])
        for actual, reported in zip(estimate["ci95"], result["effects"][name]["ci95"], strict=True):
            close(actual, reported)
        effects[name] = estimate
    recommendations = {}
    for name, first, second, pairs_to_compare in (
        ("credit", "D_S", "D_M", (("C0S", "C1S"), ("C0M", "C1M"))),
        ("mixture", "E_0", "E_1", (("C0S", "C0M"), ("C1S", "C1M"))),
    ):
        averaged = [(a + b) / 2 for a, b in zip(vectors[first], vectors[second], strict=True)]
        argmax = statistics.mean(
            summaries[a + "_argmax"]["main_rank"] - summaries[b + "_argmax"]["main_rank"]
            for a, b in pairs_to_compare
        )
        checks = dict(
            mean_at_least_010=statistics.mean(averaged) >= 0.10,
            both_nonnegative=effects[first]["mean"] >= 0 and effects[second]["mean"] >= 0,
            three_positive_blocks=sum(v > 0 for v in averaged) >= 3,
            argmax_not_degraded=argmax >= -0.10,
            candidate_beats_both=any(
                summaries["init_sample"]["main_rank"] - summaries[b + "_sample"]["main_rank"]
                >= 0.10
                and summaries["Random"]["main_rank"] - summaries[b + "_sample"]["main_rank"] >= 0.10
                for _, b in pairs_to_compare
            ),
        )
        if (
            checks != result["followup"][name]["checks"]
            or all(checks.values()) != result["followup"][name]["supported"]
        ):
            raise ValueError("recommendation predicates differ")
        recommendations[name] = dict(
            checks=checks,
            mean=statistics.mean(averaged),
            scenario_blocks=averaged,
            positive_blocks=sum(v > 0 for v in averaged),
            argmax_effect=argmax,
            supported=all(checks.values()),
        )
    training: dict[str, Any] = {}
    for group in GROUPS:
        previous = None
        completed: dict[int, Any] = {}
        by_table: Counter[str] = Counter()
        nonforced = semantic = optimizer_steps = 0
        gradients = {}
        for update in range(65):
            relative = f"runs/{group}/receipts/{update:04}.json"
            path = checked_pair(relative)
            row = read(path)
            if (
                row["run"],
                row["group"],
                row["updates"],
                row["samples"],
                row["previous_sha256"],
            ) != (group, group, update, update * 2048, previous):
                raise ValueError("training transaction chain differs")
            previous = sha(path)
            checked_pair(row["checkpoint"], row["checkpoint_sha256"])
            if not update:
                continue
            metric = row["metrics"]
            if (
                metric["updates"],
                metric["samples"],
                metric["policy_version"],
                metric["optimizer_steps"],
            ) != (update, update * 2048, update - 1, 32):
                raise ValueError("policy or optimization accounting differs")
            nonforced += metric["nonforced"]
            semantic += metric["semantic_commits"]
            optimizer_steps += metric["optimizer_steps"]
            for game in metric["games"]:
                identity = game["spec"]["episode"]
                if identity in completed:
                    raise ValueError("completed episode counted twice")
                completed[identity] = game["spec"]
                by_table[game["spec"]["table"]] += 1
            if update in (1, 32, 64):
                if not metric["credit_gradients"]:
                    raise ValueError("preregistered gradient record missing")
                gradients[str(update)] = metric["credit_gradients"]
                for label, g in metric["credit_gradients"].items():
                    if (
                        label.endswith("forced=True")
                        and g["weighted_component_norms"]["actor"] != 0
                    ):
                        raise ValueError("forced actor gradient is nonzero")
        training[group] = dict(
            updates=64,
            samples=131072,
            optimizer_steps=optimizer_steps,
            nonforced=nonforced,
            semantic_commits=semantic,
            completed_games=len(completed),
            completed_by_table=dict(by_table),
            completed_specs=list(completed.values()),
            gradient_measurements=gradients,
        )
    put(
        "analysis/export01/independent_audit.json",
        dict(
            status="PASS",
            games=1536,
            blocks=384,
            transitions_checked=transition_count,
            training_updates=256,
            learner_transitions=524288,
            conditions=summaries,
            effects=effects,
            recommendation_checks=recommendations,
            training=training,
            numeric_comparison_atol=1e-12,
            full_semantic_replay_evidence=(
                "export01/receipt: unchanged frozen analysis performed every replay"
            ),
            at=time.time(),
        ),
    )
    print("INDEPENDENT_AUDIT_PASS 256 updates /384 blocks /1536 games")


def restore(group: str) -> None:
    from puerto_rico.rl.expert_pool_credit import training_episode
    from scripts.credit_work import Trainer, configure, load, receipt
    from scripts.qualify_expert_pool_p2 import equal

    m = manifest()
    if time.time() + 720 >= m["window"]["compute_end"]:
        raise TimeoutError("restore qualification cannot fit")
    check_freeze()
    configure()
    row = receipt(group, 64)
    state = load(row, backup=True)
    trainer = Trainer("A", state["run_seed"], Path(m["expert_backup"]), saved=state, group=group)
    try:
        actual = trainer.snapshot()
        equal(state, actual)
        lanes = [lane for worker in actual["workers"] for lane in worker["lanes"]]
        inflight = [lane["spec"] for lane in lanes]
        if len(inflight) != 4 or actual["updates"] != 64 or actual["partial"]:
            raise ValueError("final training state differs")
        completed = get("analysis/export01/independent_audit.json")["training"][group][
            "completed_specs"
        ]
        specs = completed + inflight
        if sorted(s["episode"] for s in specs) != list(range(actual["next_episode"])):
            raise ValueError("global dispatched prefix has a gap or duplicate")
        for spec in specs:
            expected = training_episode(spec["episode"], actual["run_seed"], group[-1])
            if encoded(spec) != encoded(expected):
                raise ValueError("restored schedule differs")
        resources = trainer.resources.check()
    finally:
        trainer.close()
    put(
        f"control/final_restore_{group}.json",
        dict(
            status="PASS",
            group=group,
            source_checkpoint_sha256=row["checkpoint_sha256"],
            source="independent backup checkpoint and backup expert inputs",
            full_state_comparison=True,
            model_adam_rng_cuda_workers_experts_micro_schedule=True,
            floating_atol=1e-5,
            floating_rtol=1e-5,
            new_optimizer_steps=0,
            new_learner_transitions=0,
            dispatched=actual["next_episode"],
            inflight=inflight,
            resources=resources,
            at=time.time(),
        ),
    )
    print("FINAL_BACKUP_COLD_LOAD_PASS", group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["audit", "restore"])
    parser.add_argument("group", nargs="?", choices=GROUPS)
    args = parser.parse_args()
    if args.mode == "restore":
        if args.group is None:
            parser.error("restore requires an explicit group")
        restore(args.group)
    else:
        audit()
