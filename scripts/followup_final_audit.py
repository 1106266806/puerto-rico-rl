"""Independent final statistics/role accounting and zero-update backup cold loads."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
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

from scripts.credit_final_audit import close, competition_result, percentile
from scripts.followup_op04 import check_operation
from scripts.followup_ops import get, manifest, put

TABLES = tuple(f"T{i}" for i in range(1, 7)) + ("R", "Bridge")


def paired(data: list[list[float]], label: str) -> dict[str, Any]:
    blocks = [statistics.mean(data[t][i] for t in range(6)) for i in range(4)]
    seed = int.from_bytes(
        hashlib.sha256(
            json.dumps(["EXPERT_POOL_CREDIT_FOLLOWUP_01", 9500000, "statistics", label]).encode()
        ).digest()[:8],
        "big",
    )
    draws = np.random.default_rng(seed).integers(0, 4, (10000, 4))
    values = [statistics.mean(blocks[int(i)] for i in row) for row in draws]
    return dict(
        mean=statistics.mean(blocks),
        blocks=blocks,
        ci95=[percentile(values, 0.025), percentile(values, 0.975)],
        positive_blocks=sum(v > 0 for v in blocks),
    )


def audit() -> None:
    check_operation()
    m = manifest()
    official = get("analysis/F3.json")
    schedule = get("control/evaluation_schedule.json")
    expected = {
        (r["spec"]["table"], r["spec"]["episode"], r["spec"]["seat"]): r["spec"]
        for r in schedule["rows"]
        if r["stage"] == "F3"
    }
    summaries = {}
    cubes = {}
    transitions = 0
    for condition in official["conditions"]:
        values = {}
        roles = {}
        for table in TABLES:
            table_roles = []
            for index in range(4):
                receipt = get(f"eval/F3/{condition}/{table}/{index:02}.json")
                for k in ("primary", "backup"):
                    checked(Path(m[k]) / receipt["payload"], receipt["sha256"])
                payload = read(Path(m["primary"]) / receipt["payload"])
                for seat, game in enumerate(payload["games"]):
                    if game["spec"] != expected[(table, index, seat)]:
                        raise ValueError("finite scene mismatch")
                    rank, win = competition_result(game["ranking_groups"], seat)
                    if (rank, win) != (game["rank"], game["win"]):
                        raise ValueError("rank/tie mismatch")
                    values[(table, index, seat)] = (rank, win, game["scores"][str(seat)])
                    sequence = 0
                    for record in game["diagnostics"]["records"]:
                        if (
                            record["action"] not in record["legal"]
                            or record["greedy_action"] not in record["legal"]
                        ):
                            raise ValueError("illegal recorded action")
                        if record["decision_uid"] != [index, seat, sequence]:
                            raise ValueError("decision owner/cursor mismatch")
                        sequence += int(record["semantic_commit"])
                        transitions += 1
                        if record["decision"] == "choose_role":
                            table_roles.append(record)
            roles[table] = role_summary(table_roles)
        rows = [v for (table, _, _), v in values.items() if table in TABLES[:6]]
        summary = dict(
            rank=statistics.mean(v[0] for v in rows),
            win=statistics.mean(v[1] for v in rows),
            score=statistics.mean(v[2] for v in rows),
            main_roles=role_summary([r for t in TABLES[:6] for r in roles[t]["records"]]),
            role_tables={
                t: {k: v for k, v in d.items() if k != "records"} for t, d in roles.items()
            },
        )
        summary["main_roles"].pop("records")
        for field in ("rank", "win", "score"):
            close(summary[field], official["conditions"][condition][field])
        summaries[condition] = summary
        cubes[condition] = [
            [statistics.mean(values[(t, i, s)][0] for s in range(4)) for i in range(4)]
            for t in TABLES
        ]
    effects = {}
    pairs = {
        f"G_{g}_{mode}": (f"{g}_64_{mode}", f"{g}_128_{mode}")
        for g in ("C0M", "C1M")
        for mode in ("argmax", "sample")
    }
    pairs.update({f"credit_{u}": (f"C0M_{u}_sample", f"C1M_{u}_sample") for u in (64, 128)})
    for label, (a, b) in pairs.items():
        effects[label] = paired(
            [
                [x - y for x, y in zip(left, right, strict=True)]
                for left, right in zip(cubes[a], cubes[b], strict=True)
            ],
            label,
        )
    difference = [
        [
            cubes["C0M_128_sample"][t][i]
            - cubes["C1M_128_sample"][t][i]
            - cubes["C0M_64_sample"][t][i]
            + cubes["C1M_64_sample"][t][i]
            for i in range(4)
        ]
        for t in range(8)
    ]
    effects["interaction"] = paired(difference, "interaction")
    for label, v in effects.items():
        close(v["mean"], official["effects"][label]["mean"])
        for x, y in zip(v["ci95"], official["effects"][label]["ci95"], strict=True):
            close(x, y)
    training = {}
    for group in ("C0M", "C1M"):
        previous = None
        completed: list[dict[str, Any]] = []
        gradients = {}
        optimizer_steps = 0
        nonforced = semantic = 0
        for update in range(64, 129):
            rel = f"runs/{group}/receipts/{update:04}.json"
            r = get(rel)
            if (
                r["updates"] != update
                or r["previous_sha256"] != previous
                or r["new_samples"] != (update - 64) * 2048
            ):
                raise ValueError("training chain gap")
            paths = [io(Path(m[k]) / r["checkpoint"]) for k in ("primary", "backup")]
            for p in paths:
                checked(p, r["checkpoint_sha256"])
            if os.path.samestat(paths[0].stat(), paths[1].stat()):
                raise ValueError("aliased checkpoint")
            previous = sha(Path(m["primary"]) / rel)
            if update == 64:
                continue
            metrics = r["metrics"]
            optimizer_steps += metrics["optimizer_steps"]
            nonforced += metrics["nonforced"]
            semantic += metrics["semantic_commits"]
            completed.extend(g["spec"] for g in metrics["games"])
            if metrics["optimizer_steps"] != 32 or not all(
                math.isfinite(x) for x in metrics["metrics_mean"]
            ):
                raise ValueError("optimizer count/numeric mismatch")
            if update in (96, 128):
                if not metrics["credit_gradients"]:
                    raise ValueError("gradient observer missing")
                gradients[str(update)] = metrics["credit_gradients"]
                for label, d in metrics["credit_gradients"].items():
                    if (
                        label.endswith("forced=True")
                        and d["weighted_component_norms"]["actor"] != 0
                    ):
                        raise ValueError("forced actor gradient nonzero")
        if len({s["episode"] for s in completed}) != len(completed):
            raise ValueError("duplicate completed episode")
        training[group] = dict(
            new_updates=64,
            new_samples=131072,
            optimizer_steps=optimizer_steps,
            nonforced=nonforced,
            semantic_commits=semantic,
            completed_specs=completed,
            completed_by_table=dict(Counter(s["table"] for s in completed)),
            gradient_records=gradients,
        )
    result = dict(
        status="PASS",
        games=1024,
        blocks=256,
        transitions_checked=transitions,
        conditions=summaries,
        effects=effects,
        training=training,
        official_sha256=sha(Path(m["primary"]) / "analysis/F3.json"),
        floating_statistic_tolerance=1e-12,
        full_semantic_replay="frozen domain analysis/F3.json verified all1024; no new games",
        at=time.time(),
    )
    put("analysis/final_audit01.json", result)
    print(dict(status="INDEPENDENT_AUDIT_PASS", games=1024, transitions=transitions))


def role_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    chosen: Counter[str] = Counter()
    available: Counter[str] = Counter()
    greedy: Counter[str] = Counter()
    nonforced = []
    for r in rows:
        chosen[str(r["action"])] += 1
        available.update(str(a) for a in r["legal"])
        greedy[str(r["greedy_action"])] += 1
        if len(r["legal"]) > 1:
            nonforced.append(r)
    return dict(
        count=len(rows),
        chosen=dict(chosen),
        available=dict(available),
        greedy=dict(greedy),
        pmax_mean=statistics.mean(r["pmax"] for r in rows) if rows else None,
        normalized_entropy_mean=statistics.mean(r["normalized_entropy"] for r in nonforced)
        if nonforced
        else None,
        near_ties=sum(r["near_tie"] for r in nonforced),
        exact_ties=sum(r["exact_tie"] for r in nonforced),
        records=rows,
    )


def restore(group: str) -> None:
    check_operation()
    m = manifest()
    if time.time() + 720 >= m["window"]["compute_end"]:
        raise TimeoutError("cold restore cannot fit")
    from puerto_rico.rl.expert_pool_credit import training_episode
    from scripts.followup_work import Trainer, load, original
    from scripts.qualify_expert_pool_p2 import equal

    original.configure()
    row = get(f"runs/{group}/receipts/0128.json")
    state = load(row, backup=True)
    trainer = Trainer("A", state["run_seed"], Path(m["expert_backup"]), saved=state, group=group)
    try:
        actual = trainer.snapshot()
        equal(state, actual)
        if actual["updates"] != 128 or actual["partial"]:
            raise ValueError("final cursor")
        inflight = [lane["spec"] for worker in actual["workers"] for lane in worker["lanes"]]
        old = read(Path(m["parent"]) / "manifest.json")
        completed: list[dict[str, Any]] = []
        for u in range(1, 65):
            completed.extend(
                g["spec"]
                for g in read(Path(old["primary"]) / f"runs/{group}/receipts/{u:04}.json")[
                    "metrics"
                ]["games"]
            )
        completed += get("analysis/final_audit01.json")["training"][group]["completed_specs"]
        all_specs = completed + inflight
        if sorted(s["episode"] for s in all_specs) != list(range(actual["next_episode"])):
            raise ValueError("dispatched prefix gap/duplicate")
        for spec in all_specs:
            if encoded(spec) != encoded(training_episode(spec["episode"], actual["run_seed"], "M")):
                raise ValueError("schedule differs")
        resources = trainer.resources.check()
    finally:
        trainer.close()
    put(
        f"control/final_restore_{group}.json",
        dict(
            status="PASS",
            checkpoint_sha256=row["checkpoint_sha256"],
            backup_full_state_equal=True,
            model_adam_rng_cuda_env_experts_micro_schedule=True,
            atol=1e-5,
            rtol=1e-5,
            new_optimizer_steps=0,
            new_samples=0,
            resources=resources,
            dispatched=actual["next_episode"],
            inflight=inflight,
            at=time.time(),
        ),
    )
    print("FINAL_BACKUP_COLD_RESTORE_PASS", group)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["audit", "restore"])
    p.add_argument("group", nargs="?", choices=["C0M", "C1M"])
    a = p.parse_args()
    if a.mode == "audit":
        audit()
    else:
        if not a.group:
            p.error("restore requires group")
        restore(a.group)
