"""Frozen-policy F46 tasks, transactional four-seat runs and bounded workers."""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f46_context import (
    CONDITIONS,
    ENGINEERING,
    PROTOCOL,
    RUN_ROOT,
    SCOPE,
    TABLES,
    read,
)
from scripts.f46_native import register
from scripts.f46_protocol import canonical, check, publish, sha, verify_source
from scripts.f46_trace import play_recorded_game, verify_replay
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


def model_bindings(split: str) -> dict[str, Any]:
    if split not in {"CAL", "DEV", "INSTRUMENT"}:
        raise ValueError("F46 evaluation scope")
    from scripts.f46_policy import source_pair

    inputs = read(RUN_ROOT / "input_manifest.json")
    sources = inputs["model_sources"]
    for b in sources.values():
        if (
            sha(Path(b["checkpoint_path"])) != b["checkpoint_sha256"]
            or sha(Path(b["config_path"])) != b["config_sha256"]
        ):
            raise ValueError("evaluation source changed")
    return {
        c: dict(
            role_source=sources[source_pair(c)[0]],
            other_source=sources[source_pair(c)[1]],
            routing_rule_version="CHOOSE_ROLE_ONLY_V1",
        )
        for c in CONDITIONS
    }


def make_tasks(split: str) -> list[dict[str, Any]]:
    models = model_bindings(split)
    if split == "INSTRUMENT":
        stage = os.environ["F46_VALIDATION_STAGE"]
        reserved = read(ENGINEERING / "engineering_eval_scope/seed_manifest.json")["namespaces"][
            f"{stage}_EVAL"
        ]
        common = dict(
            source_hash=sha(RUN_ROOT / "source_manifest.json"),
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
            seed_hash=sha(ENGINEERING / "engineering_eval_scope/seed_manifest.json"),
            window_hash=sha(RUN_ROOT / "implementation_window.json"),
            scope=SCOPE,
            protocol=PROTOCOL,
        )
        return [
            dict(
                task_id=f"INSTRUMENT/000/X01/{c}",
                kind=split,
                model_id=c,
                table_id="X01",
                seed_index=0,
                seed=reserved["base"] + 1,
                focal_seats=[0, 1, 2, 3],
                model_binding=models[c],
                **common,
            )
            for c in ("H", "HC0")
        ]
    seeds = read(RUN_ROOT / "seed_manifest.json")["namespaces"][split]
    expected = 4 if split == "CAL" else 64
    if seeds["count"] != expected or seeds["stride"] != 1:
        raise ValueError("seed space differs")
    common = dict(
        source_hash=sha(RUN_ROOT / "source_manifest.json"),
        input_hash=sha(RUN_ROOT / "input_manifest.json"),
        seed_hash=sha(RUN_ROOT / "seed_manifest.json"),
        window_hash=sha(RUN_ROOT / "implementation_window.json"),
        scope=SCOPE,
        protocol=PROTOCOL,
    )
    return [
        dict(
            task_id=f"{split}/{i:03d}/{table}/{model}",
            kind=split,
            model_id=model,
            table_id=table,
            seed_index=i,
            seed=seeds["base"] + i,
            focal_seats=[0, 1, 2, 3],
            model_binding=models[model],
            **common,
        )
        for i in range(expected)
        for table in TABLES
        if split == "CAL" or table == "X01" or i < 32
        for model in CONDITIONS
    ]


def validate_task_set(tasks: list[dict[str, Any]]) -> None:
    if not tasks or tasks[0]["kind"] not in {"CAL", "DEV", "INSTRUMENT"}:
        raise ValueError("invalid F46 tasks")
    expected = make_tasks(tasks[0]["kind"])
    actual = {s["task_id"]: s for s in tasks}
    if len(actual) != len(tasks) or canonical(actual) != canonical(
        {s["task_id"]: s for s in expected}
    ):
        raise ValueError("incomplete, duplicate, or incorrectly bound F46 task")


def trace_required(spec: dict[str, Any]) -> bool:
    if spec["kind"] == "INSTRUMENT":
        return True
    return bool(spec["seed_index"] < (2 if spec["kind"] == "CAL" else 8))


def load_policies(split: str) -> dict[str, Any]:
    import torch

    from puerto_rico.rl.crossplay import load_model_policies
    from puerto_rico.rl.ppo import configure_torch_threads
    from scripts.f39_assets import ASSET_ROOT, F21_ROOT, pool_source
    from scripts.f46_policy import FrozenSource, make_conditions
    from scripts.train_stage_f11 import _load_frozen_policies

    configure_torch_threads(1)
    inputs = read(RUN_ROOT / "input_manifest.json")
    for text, digest in inputs["runtime_asset_hashes"].items():
        if sha(Path(text)) != digest:
            raise ValueError(f"runtime input changed: {text}")
    sources = inputs["model_sources"]
    model_bindings(split)
    frozen, *_ = _load_frozen_policies(ASSET_ROOT, pool_source())
    endpoints = read(F21_ROOT / "endpoint_models.json")
    payloads = [
        dict(id=m, checkpoint=b["checkpoint_path"], config=b["config_path"])
        for m, b in sources.items()
    ]
    payloads += [
        dict(
            id=f"P{i}",
            checkpoint=endpoints[f"r{i}A"]["path"],
            config=str(ASSET_ROOT / "configs/ppo_stage_c.json"),
        )
        for i in range(3)
    ]
    models = load_model_policies(payloads)
    for p in models.values():
        p.model.eval()
        p.model.requires_grad_(False)
    if torch.get_num_threads() != 1 or any(p.device != "cpu" for p in models.values()):
        raise ValueError("resource identity differs")
    common = {k: CountedPolicy(v) if hasattr(v, "model") else v for k, v in frozen.items()}
    common.update({f"P{i}": CountedPolicy(models[f"P{i}"]) for i in range(3)})
    conditions = make_conditions(
        {m: FrozenSource(m, b["checkpoint_sha256"], models[m]) for m, b in sources.items()}
    )
    return {c: {**common, "E": conditions[c]} for c in CONDITIONS}


def validate_rows(rows: list[dict[str, Any]], spec: dict[str, Any]) -> None:
    if len(rows) != 4 or {r["focal"] for r in rows} != {0, 1, 2, 3}:
        raise ValueError("missing/duplicate seat")
    assignments = balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    for row in rows:
        if canonical(row["spec"]) != canonical(spec) or type(row["focal"]) is not int:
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
                type(p["seat"]) is not int
                or type(p["rank"]) is not int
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
        if trace_required(spec):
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
        elif trace is not None:
            raise ValueError("unexpected trace outside fixed subset")
        if (
            type(row["model_inference_calls"]) is not int
            or type(row["focal_model_inference_calls"]) is not int
            or row["model_inference_calls"] < row["focal_model_inference_calls"]
            or row["focal_model_inference_calls"] <= 0
        ):
            raise ValueError("missing real inference count")
        if (
            row["replay"]["status"] != ("PASS" if trace_required(spec) else "NOT_SAMPLED")
            or row["replay"]["terminal_digest"] != row["terminal_digest"]
        ):
            raise ValueError("dual replay missing")
        if "model_binding" in spec:
            from scripts.f46_policy import source_pair

            role, other = source_pair(spec["model_id"])
            counts = row["routing_counts"]
            if (
                set(counts["sources"]) - {role, other}
                or set(counts["routes"]) - {"role", "other"}
                or any(
                    type(v) is not int or v < 0 for group in counts.values() for v in group.values()
                )
            ):
                raise ValueError("unknown or noninteger routing provenance")
            roles = sum(row["role_counts"].values())
            total = row["focal_model_inference_calls"]
            expected_sources = {role: roles}
            expected_sources[other] = expected_sources.get(other, 0) + total - roles
            if (
                {k: v for k, v in counts["sources"].items() if v}
                != {k: v for k, v in expected_sources.items() if v}
                or sum(counts["routes"].values()) != total
                or counts["routes"].get("role", 0) != roles
            ):
                raise ValueError("routing provenance differs")
        json.dumps(row, allow_nan=False)


def execute(
    spec: dict[str, Any], policies: dict[str, Any], finish: float, staging: Path | None = None
) -> list[dict[str, Any]]:
    assignments = balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    rows = []
    counted = {id(p): p for p in policies.values() if hasattr(p, "calls")}
    for focal, labels in enumerate(assignments):
        check(finish)
        before = sum(p.calls for p in counted.values())
        fb = policies["E"].calls
        before_route = policies["E"].counters() if hasattr(policies["E"], "counters") else None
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
            record_trace=trace_required(spec),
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
        if before_route is not None:
            after = policies["E"].counters()
            result["routing_counts"] = {
                group: {
                    k: after[group].get(k, 0) - before_route[group].get(k, 0)
                    for k in set(after[group]) | set(before_route[group])
                }
                for group in ("sources", "routes")
            }
            role_count = sum(result["role_counts"].values())
            if result["routing_counts"]["routes"].get("role", 0) != role_count:
                raise ValueError("role invocation count differs from semantic role events")
        if staging is not None:
            publish(staging / f"rollout_f{focal}.json", result)
        result["replay"] = (
            verify_replay(result["trace"], finish)
            if trace_required(spec)
            else {"status": "NOT_SAMPLED", "terminal_digest": result["terminal_digest"]}
        )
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
        or canonical(payload["spec"]) != canonical(spec)
        or commit["task_id"] != spec["task_id"]
    ):
        raise ValueError("transaction or task identity changed")
    validate_rows(payload["rows"], spec)
    return dict(commit)


def worker(channel: Any, output_text: str, finish: float) -> None:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("worker missing identity")
    register(own, "f46_evaluation_worker", native.identity(os.getppid()))
    from scripts.f38_native_deadline import arm_native_deadline

    arm_native_deadline(finish)
    try:
        with OperationDeadline(min(time.time() + 300, finish)):
            policies = load_policies(Path(output_text).name)
        initial_weights = model_digests(policies)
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
                "replay_games": 4 if trace_required(spec) else 0,
                "model_inference_calls": sum(r["model_inference_calls"] for r in rows),
                "focal_model_inference_calls": sum(r["focal_model_inference_calls"] for r in rows),
                "completed_at": time.time(),
                "pid": own.pid,
                "created_ticks": own.created_ticks,
            }
            publish(d / "commit.json", receipt)
            channel.send({"status": "COMPLETE", "receipt": receipt})
        final_weights = model_digests(policies)
        if final_weights != initial_weights:
            raise ValueError("frozen H/C parameters changed in memory")
        publish(
            ENGINEERING / "worker_model_integrity" / f"{own.pid}_{own.created_ticks}.json",
            dict(
                status="PASS",
                initial=initial_weights,
                final=final_weights,
                phase=Path(output_text).name,
            ),
        )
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
    validate_task_set(tasks)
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
            if p.pid is None:
                raise RuntimeError("spawn missing PID")
            expected_identity = native.identity(p.pid)
            if expected_identity is None:
                raise RuntimeError("evaluation spawn identity unavailable")
            register(expected_identity, "evaluation_spawn", native.identity(os.getpid()))
            workers.append(
                {
                    "process": p,
                    "identity": expected_identity,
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
                                "phase": tasks[0]["kind"],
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
            "replay_games": sum(x["replay_games"] for x in receipts if x is not None),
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
        exit_failures = []
        for w in workers:
            p = w["process"]
            p.join(timeout=max(0, until - time.time()))
            if p.is_alive():
                native.terminate(w["identity"], time.time() + 5)
            p.join(timeout=5)
            w["channel"].close()
            if p.exitcode != 0:
                exit_failures.append(p.exitcode)
        if exit_failures:
            raise RuntimeError(f"evaluation workers did not exit normally: {exit_failures}")


def model_digests(policies: dict[str, Any]) -> dict[str, str]:
    from scripts.train_stage_f20 import _digest

    result = {}
    for condition in policies.values():
        policy = condition["E"]
        for source in (policy.role_source, policy.other_source):
            if source.policy.model.training or any(
                p.requires_grad for p in source.policy.model.parameters()
            ):
                raise ValueError("frozen model mode/gradient state changed")
            if source.checkpoint_sha256 not in result:
                result[source.checkpoint_sha256] = _digest(source.policy.model.state_dict())
    return result


def evaluate(split: str, finish: float) -> dict[str, Any]:
    verify_source()
    if split == "DEV" and not read(RUN_ROOT / "budget.json")["fits"]:
        raise ValueError("formal budget refused")
    tasks = make_tasks(split)
    validate_task_set(tasks)
    publish(RUN_ROOT / f"{split.lower()}_task_manifest.json", dict(protocol=PROTOCOL, tasks=tasks))
    started = time.time()
    result = run_batch(
        tasks,
        RUN_ROOT / "evaluation" / split,
        finish,
        finish - 900 if split == "DEV" else finish,
        RUN_ROOT / f"{split.lower()}_progress.json",
    )
    result["wall_seconds"] = time.time() - started
    if split == "CAL":
        slow = {
            f"{table}/{c}": max(
                receipt["seconds"]
                for s in tasks
                if s["table_id"] == table and s["model_id"] == c
                for receipt in [committed(RUN_ROOT / "evaluation" / split, s)]
                if receipt is not None
            )
            for table in TABLES
            for c in CONDITIONS
        }
        result["per_table_condition_slowest_four_seat_seconds"] = slow
        result["dev_task_projection_seconds"] = (
            sum(v * (64 if k.startswith("X01/") else 32) for k, v in slow.items()) / 4
        )
    result["resources"] = dict(workers=4, torch_threads=1, device="cpu")
    result["task_manifest_sha256"] = sha(RUN_ROOT / f"{split.lower()}_task_manifest.json")
    result["extra_shadow_inference_calls"] = 0
    publish(RUN_ROOT / f"{split.lower()}_result.json", result)
    return result
