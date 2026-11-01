"""Replay-backed paired diagnostic and learning-curve accounting, no model imports."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, publish, read, sha

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import final_scores, ranking_groups
from scripts.followup_ops import CONTROL, get, manifest, put


def inspect_condition(stage: str, condition: str, parent: bool = False) -> dict[str, Any]:
    m = manifest()
    old = read(Path(m["parent"]) / "manifest.json")
    ranks = np.zeros((8, 4, 4))
    wins = np.zeros_like(ranks)
    scores = np.zeros_like(ranks)
    diagnostics: dict[str, Any] = {}
    payloads = {}
    seconds = []
    schedule = get("control/evaluation_schedule.json")
    if schedule is None:
        raise ValueError("frozen evaluation schedule missing")
    expected_specs = {
        (r["stage"], r["spec"]["table"], r["spec"]["episode"], r["spec"]["seat"]): r["spec"]
        for r in schedule["rows"]
    }
    tables = [f"T{i}" for i in range(1, 7)] + ["R", "Bridge"]
    for t, table in enumerate(tables):
        for index in range(4):
            if parent:
                row = read(Path(old["primary"]) / f"eval/{condition}/{table}/{index:02}.json")
                roots = [Path(old[k]) for k in ("primary", "backup")]
            else:
                row = get(f"eval/{stage}/{condition}/{table}/{index:02}.json")
                roots = [Path(m[k]) for k in ("primary", "backup")]
            if row is None:
                raise ValueError("missing finite evaluation block")
            for root in roots:
                checked(root / row["payload"], row["sha256"])
            data = read(roots[0] / row["payload"])
            payloads[row["payload"]] = row["sha256"]
            if len(data["games"]) != 4 or row["seconds_with_save"] > 300:
                raise ValueError("block/time count")
            seconds.append(row["seconds_with_save"])
            for seat, game in enumerate(data["games"]):
                expected = expected_specs[("F1" if parent else stage, table, index, seat)]
                if game["spec"] != expected:
                    raise ValueError("scene differs from frozen schedule")
                if (
                    game["spec"]["seat"] != seat
                    or game["spec"]["table"] != table
                    or game["spec"]["episode"] != index
                ):
                    raise ValueError("evaluation identity")
                replay = new_game(seed=game["spec"]["seed"])
                for action in game["actions"]:
                    apply_action(replay, action_from_dict(action))
                if state_hash(replay) != game["state_hash"]:
                    raise ValueError("full semantic replay")
                score = final_scores(replay.players)
                groups = ranking_groups(replay.players, score)
                if (
                    groups != game["ranking_groups"]
                    or {str(k): v for k, v in score.items()} != game["scores"]
                ):
                    raise ValueError("replayed score/rank")
                position = next(i for i, g in enumerate(groups) if seat in g)
                rank = 1 + sum(len(g) for g in groups[:position])
                win = 1 / len(groups[0]) if position == 0 else 0
                if (rank, win) != (game["rank"], game["win"]):
                    raise ValueError("tie accounting")
                ranks[t, index, seat] = rank
                wins[t, index, seat] = win
                scores[t, index, seat] = score[seat]
                for r in game["diagnostics"]["records"]:
                    if r["action"] not in r["legal"]:
                        raise ValueError("illegal recorded action")
                    d = diagnostics.setdefault(
                        r["decision"],
                        dict(
                            count=0,
                            forced=0,
                            pmax_sum=0.0,
                            nonforced=0,
                            gap_sum=0.0,
                            near=0,
                            tied=0,
                        ),
                    )
                    d["count"] += 1
                    forced = len(r["legal"]) == 1
                    d["forced"] += forced
                    if "pmax" in r:
                        d["pmax_sum"] += r["pmax"]
                        if not forced:
                            d["nonforced"] += 1
                            d["gap_sum"] += r["top2_gap"]
                            d["near"] += r["near_tie"]
                            d["tied"] += r["exact_tie"]
    return dict(
        ranks=ranks,
        rank=float(ranks[:6].mean()),
        win=float(wins[:6].mean()),
        score=float(scores[:6].mean()),
        tables={
            table: dict(
                rank=float(ranks[i].mean()),
                win=float(wins[i].mean()),
                score=float(scores[i].mean()),
            )
            for i, table in enumerate(tables)
        },
        diagnostics=diagnostics,
        payloads=payloads,
        blocks=32,
        games=128,
        max_block_seconds=max(seconds),
    )


def estimate(data: np.ndarray, labels: str) -> dict[str, Any]:
    blocks = data[:6].mean(axis=(0, 2))
    seed = int.from_bytes(
        hashlib.sha256(
            json.dumps(["EXPERT_POOL_CREDIT_FOLLOWUP_01", 9500000, "statistics", labels]).encode()
        ).digest()[:8],
        "big",
    )
    samples = np.random.default_rng(seed).integers(0, 4, (10000, 4))
    return dict(
        mean=float(blocks.mean()),
        blocks=blocks.tolist(),
        positive_blocks=int((blocks > 0).sum()),
        ci95=np.quantile(blocks[samples].mean(axis=1), [0.025, 0.975]).tolist(),
        tables=data.mean(axis=(1, 2)).tolist(),
    )


def analyze(stage: str) -> None:
    m = manifest()
    started = time.perf_counter()
    conditions = {}
    effects = {}
    if stage == "F1":
        conditions["argmax"] = inspect_condition("", "C1M_argmax", True)
        conditions["sample"] = inspect_condition("", "C1M_sample", True)
        for mode in ("H_role", "H_other"):
            conditions[mode] = inspect_condition(stage, "C1M_64_" + mode)
            e = estimate(conditions["argmax"]["ranks"] - conditions[mode]["ranks"], mode)
            e["localization_screen"] = bool(e["mean"] >= 0.1 and e["positive_blocks"] >= 3)
            effects[mode] = e
    else:
        for update in (64, 128):
            for group in ("C0M", "C1M"):
                for mode in ("argmax", "sample"):
                    c = f"{group}_{update}_{mode}"
                    conditions[c] = inspect_condition(stage, c)
        for group in ("C0M", "C1M"):
            for mode in ("argmax", "sample"):
                effects[f"G_{group}_{mode}"] = estimate(
                    conditions[f"{group}_64_{mode}"]["ranks"]
                    - conditions[f"{group}_128_{mode}"]["ranks"],
                    f"G_{group}_{mode}",
                )
        for update in (64, 128):
            effects[f"credit_{update}"] = estimate(
                conditions[f"C0M_{update}_sample"]["ranks"]
                - conditions[f"C1M_{update}_sample"]["ranks"],
                f"credit_{update}",
            )
        effects["interaction"] = estimate(
            (conditions["C0M_128_sample"]["ranks"] - conditions["C1M_128_sample"]["ranks"])
            - (conditions["C0M_64_sample"]["ranks"] - conditions["C1M_64_sample"]["ranks"]),
            "interaction",
        )
        from scripts.followup_ops import EXPECTED

        for group in EXPECTED:
            rows = [get(f"runs/{group}/receipts/{i:04}.json") for i in range(64, 129)]
            previous = None
            for index, row in enumerate(rows, 64):
                if row is None or row["updates"] != index or row["previous_sha256"] != previous:
                    raise ValueError("training chain incomplete")
                for key in ("primary", "backup"):
                    checked(Path(m[key]) / row["checkpoint"], row["checkpoint_sha256"])
                previous = sha(Path(m["primary"]) / f"runs/{group}/receipts/{index:04}.json")
    for value in conditions.values():
        del value["ranks"]
    result = dict(
        status="PASS",
        stage=stage,
        new_games=256 if stage == "F1" else 1024,
        conditions=conditions,
        effects=effects,
        training_seed_count=1,
        scenario_blocks=4,
        bootstrap_repetitions=10000,
        at=time.time(),
        seconds=time.perf_counter() - started,
    )
    if stage == "F3":
        g = effects["G_C1M_sample"]
        result["further_investment_screen"] = bool(
            g["mean"] >= 0.1
            and g["positive_blocks"] >= 3
            and effects["G_C1M_argmax"]["mean"] >= -0.1
        )
        result["new_training_updates"] = 128
        result["new_training_transitions"] = 262144
    digest = put(f"analysis/{stage}.json", result)
    publish(CONTROL / f"analysis_{stage}.json", dict(status="PASS", sha256=digest, at=time.time()))
    if stage == "F1":
        from scripts.followup_ready import budget

        budget()
    print(
        dict(status="PASS", stage=stage, new_games=result["new_games"], effects=effects), flush=True
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["F1", "F3"])
    analyze(p.parse_args().stage)
