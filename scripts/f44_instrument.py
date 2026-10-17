"""Representative frozen-model runs and strict inherited-adapter parity."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from scripts.f44_context import ENGINEERING, INPUT_ROOT, RUN_ROOT, read
from scripts.f44_evaluation import (
    directory,
    load_policies,
    make_tasks,
    run_batch,
)
from scripts.f44_protocol import canonical, check, publish, sha


def run(stage: str) -> dict[str, Any]:
    from scripts.evaluate_stage_f41 import execute_shard
    from scripts.f39_trace import play_recorded_game

    finish = float(__import__("os").environ.get("F44_PHASE_FINISH", time.time() + 1800))
    finish = min(finish, time.time() + 1800)
    ns = read(RUN_ROOT / "seed_manifest.json")["namespaces"][stage + "_PROBE"]
    tasks = make_tasks(ns["values"], stage + "_PROBE")
    output = ENGINEERING / f"probe_{stage.lower()}"
    started = time.time()
    result = run_batch(tasks, output, finish, finish, output / "progress.json")
    result["wall_seconds"] = time.time() - started
    publish(output / "probe_result.json", result)
    policies = load_policies()
    old = read(INPUT_ROOT / "diagnostic_task_manifest.json")["tasks"]
    compared = 0
    for spec in tasks:
        check(finish)
        reference = dict(
            next(
                x
                for x in old
                if x["model_id"] == spec["model_id"]
                and x["table_id"] == spec["table_id"]
                and x["seed_index"] == spec["seed_index"]
            )
        )
        reference["seed"] = spec["seed"]
        rows = execute_shard(reference, policies[spec["model_id"]], finish)
        ours = read(directory(output, spec) / "shard.json")["rows"]
        for a, b in zip(ours, rows, strict=True):
            for key in (
                "players",
                "terminal_digest",
                "action_digest",
                "rng_state_digest",
                "trace",
                "public_opportunities",
                "role_counts",
                "rounds",
                "decisions",
            ):
                if canonical(a[key]) != canonical(b[key]):
                    raise ValueError("F44 differs from original adapter: " + key)
            compared += 1
    spec = tasks[0]
    row = read(directory(output, spec) / "shard.json")["rows"][0]
    off = play_recorded_game(
        seed=spec["seed"],
        focal=0,
        labels=tuple(row["labels"]),
        policies=policies[spec["model_id"]],
        deadline_at=finish,
        trace_enabled=True,
        record_trace=False,
    )
    for key in ("action_digest", "terminal_digest", "rng_state_digest", "players"):
        if off[key] != row[key]:
            raise ValueError("recording changed actual policy behavior")
    value = {
        "status": "PASS",
        "engineering_only": True,
        "probe_games": 64,
        "reference_parity_games": compared,
        "recording_disabled_games": 1,
        "probe_wall_seconds": result["wall_seconds"],
        "model_inference_calls": result["model_inference_calls"],
        "dual_replay_games": 64,
        "f44_execution_source_hashes": {
            p.name: sha(p) for p in Path(__file__).parent.glob("f44_*.py")
        },
        "at": time.time(),
    }
    publish(output / "instrument_result.json", value)
    return value
