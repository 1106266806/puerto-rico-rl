"""Frozen-policy F44 tasks, transactional four-seat runs and bounded workers."""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f39_trace import play_recorded_game, verify_replay
from scripts.f44_context import (
    ENGINEERING,
    MODELS,
    PROTOCOL,
    RUN_ROOT,
    SCOPE,
    TABLES,
    read,
    require_stage,
)
from scripts.f44_native import register
from scripts.f44_protocol import check, publish, sha, verify_source
from scripts.stage_f20 import balanced_assignments
from scripts.stage_f39_f41 import TABLE_TEMPLATES


class OperationDeadline:
    """Cancellation-aware watchdog with an authenticated held self-process handle."""

    def __init__(self, finish: float):
        self.finish = finish
        self.stop = threading.Event()
        self.kernel = native._kernel()
        own = native.identity(os.getpid())
        if own is None:
            raise RuntimeError("worker native identity missing")
        self.handle = self.kernel.OpenProcess(0x0001 | 0x1000, False, own.pid)
        if not self.handle or native._ticks(self.kernel, self.handle) != own.created_ticks:
            raise RuntimeError("worker deadline handle differs")

    def __enter__(self) -> OperationDeadline:
        def reap() -> None:
            if not self.stop.wait(max(0, self.finish - time.time())):
                self.kernel.TerminateProcess(self.handle, 124)

        self.thread = threading.Thread(target=reap, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.stop.set()
        self.thread.join(timeout=1)
        self.kernel.CloseHandle(self.handle)


class CountedPolicy:
    """Count real model calls without sampling, extra inference or RNG access."""

    def __init__(self, policy: Any):
        self.policy = policy
        self.calls = 0

    def act(self, *args: Any) -> int:
        self.calls += 1
        return int(self.policy.act(*args))


def load_policies() -> dict[str, Any]:
    from puerto_rico.rl.crossplay import PPOModelPolicy, load_model_policies
    from puerto_rico.rl.ppo import configure_torch_threads
    from scripts.f39_assets import ASSET_ROOT, F21_ROOT, pool_source
    from scripts.train_stage_f11 import _load_frozen_policies

    configure_torch_threads(1)
    manifest = read(RUN_ROOT / "input_manifest.json")
    for text, digest in manifest["hashes"].items():
        if sha(Path(text)) != digest:
            raise ValueError("frozen input changed")
    frozen, *_ = _load_frozen_policies(ASSET_ROOT, pool_source())
    endpoints = read(F21_ROOT / "endpoint_models.json")
    payloads = [
        {"id": m, "checkpoint": b["checkpoint_path"], "config": b["config_path"]}
        for m, b in manifest["models"].items()
    ]
    payloads += [
        {
            "id": f"P{i}",
            "checkpoint": endpoints[f"r{i}A"]["path"],
            "config": str(ASSET_ROOT / "configs/ppo_stage_c.json"),
        }
        for i in range(3)
    ]
    models = load_model_policies(payloads)
    import torch

    if torch.get_num_threads() != 1 or any(p.device != "cpu" for p in models.values()):
        raise RuntimeError("F44 worker resource basis differs")
    cache: dict[int, Any] = {}

    def wrap(p: Any) -> Any:
        if not isinstance(p, PPOModelPolicy):
            return p
        if id(p) not in cache:
            cache[id(p)] = CountedPolicy(p)
        return cache[id(p)]

    common = {k: wrap(v) for k, v in frozen.items()}
    common.update({f"P{i}": wrap(models[f"P{i}"]) for i in range(3)})
    return {m: {**common, "E": wrap(models[m])} for m in MODELS}


def make_tasks(seeds: list[int], kind: str = "REPLICATION") -> list[dict[str, Any]]:
    count = 64 if kind == "REPLICATION" else 2
    if (
        len(seeds) != count
        or len(set(seeds)) != count
        or any(type(s) is not int or s < 0 for s in seeds)
    ):
        raise ValueError("invalid seed identities")
    if kind not in {"REPLICATION", "G1_PROBE", "G5_PROBE", "TARGETED_PROBE"}:
        raise ValueError("outside evaluation scope")
    inputs = read(RUN_ROOT / "input_manifest.json")
    binding = {
        "source_hash": sha(RUN_ROOT / "source_manifest.json"),
        "input_hash": sha(RUN_ROOT / "input_manifest.json"),
        "seed_hash": sha(RUN_ROOT / "seed_manifest.json"),
        "window_hash": sha(RUN_ROOT / "implementation_window.json"),
        "scope": SCOPE,
        "protocol": PROTOCOL,
    }
    return [
        {
            "task_id": f"{kind}/{s:03d}/{t}/{m}",
            "kind": kind,
            "model_id": m,
            "table_id": t,
            "seed_index": s,
            "seed": seeds[s],
            "focal_seats": [0, 1, 2, 3],
            "model_binding": inputs["models"][m],
            **binding,
        }
        for s in range(count)
        for t in TABLES
        for m in MODELS
    ]


def validate_task_set(tasks: list[dict[str, Any]], count: int = 64) -> None:
    expected = {(m, t, s) for m in MODELS for t in TABLES for s in range(count)}
    keys = [(x["model_id"], x["table_id"], x["seed_index"]) for x in tasks]
    if len(keys) != 4 * 2 * count or len(set(keys)) != len(keys) or set(keys) != expected:
        raise ValueError("missing/duplicate task identity")
    seeds: dict[int, int] = {}
    for x in tasks:
        if type(x["seed_index"]) is not int or type(x["seed"]) is not int:
            raise ValueError("noninteger seed")
        if x["seed_index"] in seeds and seeds[x["seed_index"]] != x["seed"]:
            raise ValueError("unpaired actual seed")
        seeds[x["seed_index"]] = x["seed"]
        if x["focal_seats"] != [0, 1, 2, 3]:
            raise ValueError("incomplete seats")
    if len(set(seeds.values())) != count:
        raise ValueError("reused seed")


def validate_rows(rows: list[dict[str, Any]], spec: dict[str, Any]) -> None:
    if len(rows) != 4 or {r["focal"] for r in rows} != {0, 1, 2, 3}:
        raise ValueError("missing/duplicate seat")
    assignments = balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    for row in rows:
        if row["spec"] != spec or type(row["focal"]) is not int:
            raise ValueError("row identity differs")
        f = row["focal"]
        players = row["players"]
        trace = row["trace"]
        if (
            row["labels"] != list(assignments[f])
            or len(players) != 4
            or [p["seat"] for p in players] != [0, 1, 2, 3]
        ):
            raise ValueError("opponent/seat identity differs")
        for p in players:
            if (
                type(p["rank"]) is not int
                or not 1 <= p["rank"] <= 4
                or type(p["first_place"]) is not bool
                or p["first_place"] != (p["rank"] == 1)
                or p["label"] != row["labels"][p["seat"]]
            ):
                raise ValueError("terminal player differs")
            if type(p["score"]) is not int:
                raise ValueError("invalid score")
        if any(p["rank"] != 1 + sum(q["rank"] < p["rank"] for q in players) for p in players):
            raise ValueError("invalid competition-rank gaps")
        if sorted(set(p["rank"] for p in players))[0] != 1:
            raise ValueError("missing first rank")
        if (
            trace["seed"] != spec["seed"]
            or trace["focal"] != f
            or trace["labels"] != row["labels"]
            or trace["terminal_digest"] != row["terminal_digest"]
        ):
            raise ValueError("trace identity differs")
        if (
            len(trace["action_ids"]) != row["decisions"]
            or len(trace["timeline"]) != row["decisions"]
        ):
            raise ValueError("action count differs")
        if (
            row["model_inference_calls"] < row["focal_model_inference_calls"]
            or row["focal_model_inference_calls"] <= 0
        ):
            raise ValueError("missing real inference count")
        if (
            row["replay"]["status"] != "PASS"
            or row["replay"]["terminal_digest"] != row["terminal_digest"]
        ):
            raise ValueError("dual replay missing")
        json.dumps(row, allow_nan=False)


def execute(
    spec: dict[str, Any], policies: dict[str, Any], finish: float, staging: Path | None = None
) -> list[dict[str, Any]]:
    assignments = balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    rows = []
    counted = {id(p): p for p in policies.values() if isinstance(p, CountedPolicy)}
    for focal, labels in enumerate(assignments):
        check(finish)
        before = sum(p.calls for p in counted.values())
        fb = policies["E"].calls
        if staging is not None:
            publish(
                staging / f"seat_{focal}_started.json",
                {
                    "task_id": spec["task_id"],
                    "focal": focal,
                    "started_at": time.time(),
                    "policy_calls_before": before,
                },
            )
        result = play_recorded_game(
            seed=spec["seed"],
            focal=focal,
            labels=labels,
            policies=policies,
            deadline_at=finish,
            trace_enabled=True,
            record_trace=True,
        )
        result.update(
            {
                "spec": spec,
                "focal": focal,
                "labels": list(labels),
                "model_inference_calls": sum(p.calls for p in counted.values()) - before,
                "focal_model_inference_calls": policies["E"].calls - fb,
            }
        )
        if staging is not None:
            publish(staging / f"rollout_f{focal}.json", result)
        result["replay"] = verify_replay(result["trace"], finish)
        rows.append(result)
    validate_rows(rows, spec)
    return rows


def directory(output: Path, spec: dict[str, Any]) -> Path:
    return output / str(spec["model_id"]) / str(spec["table_id"]) / f"seed_{spec['seed_index']:04d}"


def committed(output: Path, spec: dict[str, Any]) -> dict[str, Any] | None:
    d = directory(output, spec)
    if not (d / "commit.json").exists():
        return None
    commit = read(d / "commit.json")
    payload = read(d / "shard.json")
    if (
        commit["sha256"] != sha(d / "shard.json")
        or payload["spec"] != spec
        or commit["task_id"] != spec["task_id"]
    ):
        raise ValueError("transaction or task identity changed")
    validate_rows(payload["rows"], spec)
    return dict(commit)


def worker(channel: Any, output_text: str, finish: float) -> None:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("worker missing identity")
    register(own, "f44_evaluation_worker", native.identity(os.getppid()))
    from scripts.f38_native_deadline import arm_native_deadline

    arm_native_deadline(finish)
    try:
        with OperationDeadline(min(time.time() + 300, finish)):
            policies = load_policies()
        channel.send({"status": "READY", "pid": own.pid, "created_ticks": own.created_ticks})
        while True:
            request = channel.recv()
            if request is None:
                break
            spec = request["spec"]
            began = time.time()
            end = min(request["deadline"], finish)
            attempt = directory(Path(output_text), spec) / "attempts" / str(time.time_ns())
            with OperationDeadline(end):
                rows = execute(spec, policies[spec["model_id"]], end, attempt)
            d = directory(Path(output_text), spec)
            publish(d / "shard.json", {"spec": spec, "rows": rows})
            receipt = {
                "task_id": spec["task_id"],
                "sha256": sha(d / "shard.json"),
                "seconds": time.time() - began,
                "games": 4,
                "replay_games": 4,
                "model_inference_calls": sum(r["model_inference_calls"] for r in rows),
                "focal_model_inference_calls": sum(r["focal_model_inference_calls"] for r in rows),
                "completed_at": time.time(),
                "pid": own.pid,
                "created_ticks": own.created_ticks,
            }
            publish(d / "commit.json", receipt)
            channel.send({"status": "COMPLETE", "receipt": receipt})
    except BaseException as error:
        fail = {
            "status": "ERROR_OR_UNKNOWN",
            "task_spec": locals().get("spec"),
            "partial_attempt": str(locals().get("attempt", "NOT_DISPATCHED")),
            "inference_count_status": "PARTIAL_OR_UNKNOWN_NOT_ZERO",
            "error": str(error),
            "traceback": traceback.format_exc(),
            "at": time.time(),
            "pid": own.pid,
            "created_ticks": own.created_ticks,
        }
        publish(ENGINEERING / "evaluation_failures" / f"{time.time_ns()}.json", fail)
        try:
            channel.send(fail)
        except (OSError, EOFError):
            pass
        raise
    finally:
        channel.close()


def run_batch(
    tasks: list[dict[str, Any]], output: Path, finish: float, stop: float, progress: Path
) -> dict[str, Any]:
    count = 64 if len(tasks) == 512 else 2
    validate_task_set(tasks, count)
    started = time.time()
    pending = [s for s in tasks if committed(output, s) is None]
    ctx = mp.get_context("spawn")
    workers: list[dict[str, Any]] = []
    try:
        for _ in range(min(4, len(pending))):
            parent, child = ctx.Pipe()
            p = ctx.Process(target=worker, args=(child, str(output), finish))
            p.start()
            child.close()
            workers.append(
                {
                    "process": p,
                    "channel": parent,
                    "ready": False,
                    "task": None,
                    "started": time.time(),
                    "deadline": min(time.time() + 300, finish),
                }
            )
        remaining = iter(pending)
        exhausted = False
        complete_count = len(tasks) - len(pending)
        while workers:
            check(finish)
            active = False
            for w in workers:
                p = w["process"]
                ch = w["channel"]
                if ch.poll():
                    msg = ch.recv()
                    if msg["status"] not in {"READY", "COMPLETE"}:
                        raise RuntimeError("evaluation worker failed: " + str(msg))
                    w["ready"] = True
                    w["task"] = None
                    if msg["status"] == "COMPLETE":
                        complete_count += 1
                        complete = complete_count
                        publish(
                            progress,
                            {
                                "phase": "REPLICATION" if count == 64 else "ENGINEERING_PROBE",
                                "complete_tasks": complete,
                                "expected_tasks": len(tasks),
                                "at": time.time(),
                                "last_completed_at": msg["receipt"]["completed_at"],
                            },
                            mutable=True,
                        )
                if not p.is_alive():
                    raise RuntimeError("evaluation worker disappeared")
                if (w["task"] is not None or not w["ready"]) and time.time() >= w["deadline"]:
                    raise TimeoutError("worker task/initialization lease expired")
                if w["ready"] and w["task"] is None and not exhausted and time.time() < stop:
                    spec = next(remaining, None)
                    if spec is None:
                        exhausted = True
                    else:
                        end = min(time.time() + 900, finish)
                        ch.send({"spec": spec, "deadline": end})
                        w["task"] = spec
                        w["deadline"] = end
                active = active or w["task"] is not None or not w["ready"]
            if not active and (exhausted or time.time() >= stop):
                break
            time.sleep(0.1)
        receipts = [committed(output, s) for s in tasks]
        if any(x is None for x in receipts):
            raise RuntimeError("INCOMPLETE_REPLICATION_NO_RETRY")
        return {
            "status": "PASS",
            "tasks": len(tasks),
            "games": len(tasks) * 4,
            "replay_games": len(tasks) * 4,
            "model_inference_calls": sum(
                x["model_inference_calls"] for x in receipts if x is not None
            ),
            "focal_model_inference_calls": sum(
                x["focal_model_inference_calls"] for x in receipts if x is not None
            ),
            "wall_seconds": time.time() - started,
            "ended_at": time.time(),
        }
    finally:
        for w in workers:
            try:
                w["channel"].send(None)
            except (OSError, EOFError):
                pass
        until = min(time.time() + 15, finish)
        for w in workers:
            p = w["process"]
            p.join(timeout=max(0, until - time.time()))
            if p.is_alive():
                identity = native.identity(p.pid)
                if identity is not None:
                    native.terminate(identity, time.time() + 5)
            p.join(timeout=5)
            w["channel"].close()


def replicate() -> dict[str, Any]:
    require_stage(SCOPE, "replicate")
    verify_source()
    budget = read(RUN_ROOT / "budget.json")
    schedule = read(RUN_ROOT / "phase_schedule.json")
    if not budget["fits"]:
        raise ValueError("replication not admitted")
    expected = make_tasks(
        read(RUN_ROOT / "seed_manifest.json")["namespaces"]["REPLICATION"]["values"]
    )
    saved = read(RUN_ROOT / "task_manifest.json")
    if saved["tasks"] != expected:
        raise ValueError("frozen task inventory changed")
    began = time.time()
    result = run_batch(
        expected,
        RUN_ROOT / "evaluation",
        schedule["replication_finish_at"],
        schedule["dispatch_stop_at"],
        RUN_ROOT / "replication_progress.json",
    )
    result["wall_seconds"] = time.time() - began
    result["ended_at"] = time.time()
    result.update(
        {
            "task_manifest_sha256": sha(RUN_ROOT / "task_manifest.json"),
            "source_manifest_sha256": sha(RUN_ROOT / "source_manifest.json"),
        }
    )
    publish(RUN_ROOT / "replication_result.json", result)
    return result


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("stage", choices=("G1", "G5", "TARGETED"))
    stage = a.parse_args().stage
    from scripts.f44_instrument import run

    print(json.dumps(run(stage)))
