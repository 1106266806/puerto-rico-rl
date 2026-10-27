"""Authorized F31 postprocessing repair; original execution and data stay immutable.

Statistical and mechanism algorithms are copied from the frozen evaluator.
Only the checkpoint adapter, cached-G5 gate and output destination differ.
"""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from scripts import train_stage_f31 as runner  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402
from scripts.evaluate_stage_f31 import (  # noqa: E402
    CONTROL_TABLES,
    EVAL_MODELS,
    GUARD_TABLES,
    MIXED_TABLES,
    POOL_TABLES,
    RETENTION_TABLES,
    TABLE_ORDER,
    evidence_label,
    fixed_endpoint_ci,
    load_policies,
    model_paths,
    paired_gains,
    shard_dir,
    validated_shard,
    verify_finished_evaluation,
    verify_tasks,
)
from scripts.stage_f20 import file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json  # noqa: E402
from scripts.stage_f31 import PROTOCOL, crossed_ci  # noqa: E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa: E402


def load_inference_checkpoint(path: Path, model: Any, config: Any) -> dict[str, Any]:
    """Use the strict recovery loader with a temporary Adam, without any update.

    Keeps its schema/config validation and exact model loading, and restores the
    optimizer only in memory. No step, RNG restore, checkpoint write or game occurs.
    """
    from puerto_rico.rl.ppo import load_checkpoint, require_torch

    optimizer = require_torch().optim.Adam(model.parameters(), lr=config.learning_rate)
    return load_checkpoint(path, model, optimizer, config)


def verify_saved_g5(root: Path) -> None:
    """Require existing authenticated G5; never run training validation as fallback."""
    saved = read_json(root / "validation_g5.json")
    if saved.get("status") != "PASS" or saved.get("source") != runner.source_identity():
        raise ProtocolViolation("saved G5 source or status differs")
    rows = saved["results"]
    if [row["command"] for row in rows] != runner.validation_commands("G5"):
        raise ProtocolViolation("saved G5 command list differs")
    for row in rows:
        if row["exit_code"] != 0 or file_sha256(Path(row["log_path"])) != row["log_sha256"]:
            raise ProtocolViolation("saved G5 log evidence differs")


def summarize_complete(root: Path, output_dir: Path) -> dict[str, Any]:
    verify_saved_g5(root)
    verify_finished_evaluation(root, "EVALUATION")
    specs = verify_tasks(root, "EVALUATION")
    if len(specs) != 14784:
        raise ProtocolViolation("F31 complete evaluation task count differs")
    ranks = np.full((11, 28, 48, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    margins = np.full_like(ranks, np.nan)
    scores = np.full_like(ranks, np.nan)
    diagnostics: dict[str, dict[str, list[dict[str, Any]]]] = {
        model: {table: [] for table in TABLE_ORDER} for model in EVAL_MODELS
    }
    coverage = np.zeros_like(ranks, dtype=np.int8)
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            raise ProtocolViolation("F31 evaluation shard missing")
        record = read_json(shard_dir(root, spec) / "shard.json")
        m = EVAL_MODELS.index(spec["model_id"])
        t = TABLE_ORDER.index(spec["table_id"])
        seed = int(spec["seed_index"])
        for row in record["rows"]:
            seat = int(row["focal"])
            if coverage[m, t, seed, seat]:
                raise ProtocolViolation("F31 evaluation row duplicated")
            coverage[m, t, seed, seat] = 1
            ranks[m, t, seed, seat] = int(row["terminal_rank"])
            first[m, t, seed, seat] = int(row["first_place"])
            scores[m, t, seed, seat] = float(row["terminal_score"])
            margins[m, t, seed, seat] = float(row["score_margin"])
            diagnostics[spec["model_id"]][spec["table_id"]].append(
                {
                    "seed_index": seed,
                    "focal": seat,
                    "role_counts": row["role_counts"],
                    "behavior": row["behavior"],
                    "public_opportunities": row["public_opportunities"],
                }
            )
    if not np.all(coverage == 1):
        raise ProtocolViolation("F31 evaluation tensor incomplete")
    rank_gains, first_gains = paired_gains(ranks, first)
    rng = np.random.default_rng(30030)
    rep_draws = rng.integers(0, 5, size=(10_000, 5))
    seed_draws = rng.integers(0, 48, size=(10_000, 48))
    group = [TABLE_ORDER.index(name) for name in POOL_TABLES]
    retention = [TABLE_ORDER.index(name) for name in RETENTION_TABLES]
    comparisons = {}
    for name in rank_gains:
        rank = rank_gains[name]
        first_gain = first_gains[name]
        tables = {
            table: {
                "rank": crossed_ci(rank, [index], rep_draws, seed_draws),
                "first_place": crossed_ci(first_gain, [index], rep_draws, seed_draws),
            }
            for index, table in enumerate(TABLE_ORDER)
        }
        comparisons[name] = {
            "pool_rank": crossed_ci(rank, group, rep_draws, seed_draws),
            "pool_first_place": crossed_ci(first_gain, group, rep_draws, seed_draws),
            "replicate_pool": rank[:, group, :].mean(axis=(1, 2)).tolist(),
            "retention_rank": crossed_ci(rank, retention, rep_draws, seed_draws),
            "retention_first_place": crossed_ci(first_gain, retention, rep_draws, seed_draws),
            "replicate_retention": rank[:, retention, :].mean(axis=(1, 2)).tolist(),
            "macro_rank": crossed_ci(rank, list(range(28)), rep_draws, seed_draws),
            "tables": tables,
            "controls": {key: tables[key] for key in CONTROL_TABLES},
            "guards": {key: tables[key] for key in GUARD_TABLES},
            "original_mixed": {key: tables[key] for key in MIXED_TABLES},
            "expert_concentration": {
                key: tables[key] for key in TABLE_ORDER if key.startswith("X")
            },
        }
    absolute = {
        model: {
            table: {
                "mean_rank": float(ranks[m, t].mean()),
                "mean_rank_ci": fixed_endpoint_ci(ranks[m, t], seed_draws),
                "first_place_rate": float(first[m, t].mean()),
                "first_place_ci": fixed_endpoint_ci(first[m, t], seed_draws),
                "mean_terminal_score": float(scores[m, t].mean()),
                "mean_terminal_margin": float(margins[m, t].mean()),
                "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
                "seed_count": 48,
                "games": 192,
            }
            for t, table in enumerate(TABLE_ORDER)
        }
        for m, model in enumerate(EVAL_MODELS)
    }
    mechanism = same_state_mechanism(root, output_dir)
    return {
        "protocol": PROTOCOL,
        "shape": list(ranks.shape),
        "shards": 14784,
        "games": 59_136,
        "comparisons": comparisons,
        "absolute": absolute,
        "descriptive_diagnostics": diagnostics,
        "diagnostics_seed_count": 48,
        "diagnostics_interpretation": "DESCRIPTIVE_ONLY_LESS_THAN_50_SEEDS",
        "learning_evidence_status": evidence_label(
            "COMPLETE",
            comparisons["R_minus_U"],
            comparisons["R_minus_PARENT"],
        ),
        "promotion_status": "NOT_AUTHORIZED",
        "same_state_mechanism": mechanism,
    }


def same_state_mechanism(root: Path, output_dir: Path) -> dict[str, Any]:
    """Read only eight authenticated F29 parent trajectories after complete evaluation."""
    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f29 import compare_same_states, shard_directory, validated_commit
    from scripts.train_stage_f20 import _digest
    from scripts.train_stage_f31 import active_window, verify_inputs, write_once

    verify_finished_evaluation(root, "EVALUATION")
    deadline = float(active_window(root)["production_finish_at"])
    check_deadline(deadline)
    inputs, _, _ = verify_inputs()
    prior_root = ROOT / "runs/strategy_diagnostics/stage_f29_frozen_retention_diagnostics"
    specs = [
        s
        for s in read_json(prior_root / "task_manifest.json")["tasks"]
        if s["model_id"] == "PARENT"
    ]
    if len(specs) != 8:
        raise ProtocolViolation("same-state diagnostic inventory differs")
    identity = {
        "protocol": PROTOCOL,
        "input_hashes": inputs["f29_parent_commits"],
        "endpoints_sha256": file_sha256(root / "endpoint_models.json"),
        "source_hash": file_sha256(root / "source_manifest.json"),
        "milestone_hashes": {
            f"{run}@{samples}": file_sha256(root / "formal" / run / f"milestone_{samples:09d}.pt")
            for run in EVAL_MODELS[1:]
            for samples in (131072, 262144, 524288)
        },
    }
    output = output_dir / "same_state_mechanism.json"
    if output.exists():
        value = read_json(output)
        if value["identity"] != identity or value["status"] != "PASS":
            raise ProtocolViolation("same-state saved diagnostic identity differs")
        return value
    torch = require_torch()
    policies = load_policies(root, "EVALUATION")
    models = {
        name: bundle["E"].model.eval().requires_grad_(False) for name, bundle in policies.items()
    }
    from puerto_rico.rl.ppo import build_policy
    from scripts.stage_f31 import GenerationStore, config_for_model
    from scripts.train_stage_f31 import recovery_identity, runtime_inputs

    parent_config = runtime_inputs(root)[1]
    for run_id in EVAL_MODELS[1:]:
        generation_store = GenerationStore(
            root / "formal" / run_id, recovery_identity(root, run_id, "FORMAL")
        )
        for samples in (131072, 262144):
            path = generation_store.run_dir / f"milestone_{samples:09d}.pt"
            expected_hash = read_json(generation_store.receipt_path(samples // 2048))["sha256"]
            if file_sha256(path) != expected_hash:
                raise ProtocolViolation("mechanism milestone changed")
            config = config_for_model(run_id, parent_config)
            with torch.random.fork_rng(devices=[]):
                model = build_policy(config)
                load_inference_checkpoint(path, model, config)
            models[f"{run_id}@{samples}"] = model.eval().requires_grad_(False)
    mechanism_models = tuple(name for name in models if name != "PARENT")
    fingerprints = {name: _digest(model.state_dict()) for name, model in models.items()}
    metrics: dict[str, dict[str, dict[str, list[Any]]]] = {}
    for spec in specs:
        check_deadline(deadline)
        if validated_commit(prior_root, spec) is None:
            raise ProtocolViolation("same-state source commit missing")
        with np.load(shard_directory(prior_root, spec) / "rows.npz", allow_pickle=False) as data:
            observation = data["observation"].copy()
            mask = np.unpackbits(data["packed_mask"], axis=1)[
                :, : models["PARENT"].policy_head.out_features
            ].astype(bool)
            kind = data["kind"].copy()
            focal = data["focal"].copy()
        if len(observation) != len(kind) or len(kind) != len(focal) or set(focal) != {0, 1, 2, 3}:
            raise ProtocolViolation("same-state source arrays differ")
        per_model: dict[str, dict[str, list[Any]]] = {name: {} for name in mechanism_models}
        for start in range(0, len(observation), 512):
            check_deadline(deadline)
            obs = torch.as_tensor(observation[start : start + 512], dtype=torch.float32)
            legal = torch.as_tensor(mask[start : start + 512], dtype=torch.bool)
            with torch.inference_mode():
                parent_logits, _ = models["PARENT"](obs)
                for name in mechanism_models:
                    logits, _ = models[name](obs)
                    compared = compare_same_states(parent_logits, logits, legal)
                    for key in ("kl", "tv", "changed"):
                        per_model[name].setdefault(key, []).append(compared[key].cpu().numpy())
        table = str(spec["table_id"])
        for name in mechanism_models:
            arrays = {
                key: np.concatenate(parts).astype(float) for key, parts in per_model[name].items()
            }
            for group, selected in (
                ("ALL", np.ones(len(kind), dtype=bool)),
                ("role", kind == "choose_role"),
                ("other", kind != "choose_role"),
            ):
                store = metrics.setdefault(table, {}).setdefault(name, {}).setdefault(group, [])
                for seat in range(4):
                    chosen = selected & (focal == seat)
                    store.append(
                        {
                            "seed_index": spec["seed_index"],
                            "focal": seat,
                            "samples": int(chosen.sum()),
                            "values": {
                                key: array[chosen].tolist() for key, array in arrays.items()
                            },
                        }
                    )
    summary: dict[str, Any] = {}
    for table, names in metrics.items():
        summary[table] = {}
        for name, groups in names.items():
            summary[table][name] = {}
            for group, games in groups.items():
                count = sum(game["samples"] for game in games)
                record: dict[str, Any] = {
                    "samples": count,
                    "source_games": 8,
                    "games_with_samples": sum(game["samples"] > 0 for game in games),
                }
                for key in ("kl", "tv", "changed"):
                    values = [v for game in games for v in game["values"][key]]
                    game_means = [
                        float(np.mean(game["values"][key])) for game in games if game["samples"]
                    ]
                    record[key] = {
                        "sample_mean": float(np.mean(values)) if values else None,
                        "game_mean": float(np.mean(game_means)) if game_means else None,
                    }
                summary[table][name][group] = record
    reductions = {
        table: {
            group: {
                key: [
                    summary[table][f"s{i}U"][group][key]["sample_mean"]
                    - summary[table][f"s{i}R"][group][key]["sample_mean"]
                    if summary[table][f"s{i}U"][group][key]["sample_mean"] is not None
                    else None
                    for i in range(5)
                ]
                for key in ("kl", "tv", "changed")
            }
            for group in ("ALL", "role", "other")
        }
        for table in summary
    }
    if fingerprints != {name: _digest(model.state_dict()) for name, model in models.items()} or any(
        parameter.grad is not None for model in models.values() for parameter in model.parameters()
    ):
        raise ProtocolViolation("same-state model changed")
    model_paths(root, "EVALUATION")
    if verify_inputs()[0] != inputs:
        raise ProtocolViolation("same-state historical inputs changed during inference")
    check_deadline(deadline)
    result = {
        "identity": identity,
        "status": "PASS",
        "source_shards": 8,
        "source_seed_count": 2,
        "new_games": 0,
        "training_consumed": False,
        "interpretation": "DESCRIPTIVE_REUSED_PARENT_STATES_NO_CAUSAL_OR_STRENGTH_CLAIM",
        "summary": summary,
        "paired_U_minus_W": reductions,
    }
    write_once(output, result)
    return result


def snapshot(root: Path) -> dict[str, Any]:
    """Bind every original file's bytes, length and nanosecond modification time."""
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            result[path.relative_to(root).as_posix()] = {
                "sha256": file_sha256(path),
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
    return result


def verify_local_commit() -> dict[str, Any]:
    """Require committed repair code and the unchanged original execution source."""
    names = (
        "scripts/postprocess_stage_f31.py",
        "scripts/audit_stage_f31_postprocess.py",
        "tests/training/test_stage_f31_postprocess.py",
        "prompts/78_STAGE_F31_READONLY_POSTPROCESS_REPAIR_PROMPT.md",
    )
    commit = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, timeout=10).decode().strip()
    )
    hashes = {}
    for name in names:
        blob = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT, timeout=10)
        actual = (ROOT / name).read_bytes()
        if blob.replace(b"\r\n", b"\n") != actual.replace(b"\r\n", b"\n"):
            raise ProtocolViolation(f"uncommitted postprocess file: {name}")
        hashes[name] = file_sha256(ROOT / name)
    return {
        "commit": commit,
        "files": hashes,
        "original_source_sha256": runner.verify_source(runner.RUN_ROOT),
    }


def worker(output: Path) -> None:
    """Read existing artifacts; publish only to the new postprocessing directory."""
    from scripts.audit_stage_f31_postprocess import audit

    root = runner.RUN_ROOT
    for _ in range(100):
        if (output / "launch.json").exists():
            break
        time.sleep(0.1)
    launch = read_json(output / "launch.json")
    deadline = float(launch["deadline"])
    check_deadline(deadline)
    own = native.identity(os.getpid())
    if own is None or dataclasses.asdict(own) != launch["worker"]:
        raise ProtocolViolation("postprocess worker identity differs")
    if native.identity(launch["watchdog"]["pid"]) != ProcessIdentity(**launch["watchdog"]):
        raise ProtocolViolation("postprocess watchdog missing")
    source = verify_local_commit()
    if (root / "controller.lock").exists() or (root / "lock.json").exists():
        raise ProtocolViolation("original controller lock present")
    status = read_json(root / "execution_status.json")
    if status["status"] != "NEEDS_HANDOFF":
        raise ProtocolViolation("unexpected original execution state")
    closed = read_json(root / "windows/0001/delivery_postcheck.json")
    if (
        not closed["safe_to_sleep"]
        or closed["registered_survivors"]
        or closed["watchdog_survivors"]
    ):
        raise ProtocolViolation("original closure is not safe")
    before = snapshot(root)
    runner.write_once(output / "original_before.json", before)
    runner.write_once(output / "source.json", source)
    print("Original snapshot and source verified; checking G5 and existing shards.", flush=True)
    verify_saved_g5(root)
    summary = summarize_complete(root, output)
    check_deadline(deadline)
    runner.write_once(output / "summary.json", summary)
    print("Mechanism and summary complete; independent statistical audit running.", flush=True)
    checked = audit(root, summary, deadline)
    checked["summary_sha256"] = file_sha256(output / "summary.json")
    runner.write_once(output / "independent_statistics_audit.json", checked)
    after = snapshot(root)
    if before != after:
        raise ProtocolViolation("original artifacts changed during postprocessing")
    if verify_local_commit() != source:
        raise ProtocolViolation("repair source changed during postprocessing")
    check_deadline(deadline)
    runner.write_once(
        output / "result.json",
        {
            "status": "POSTPROCESS_COMPLETE",
            "original_execution_status": status,
            "learning_evidence_status": summary["learning_evidence_status"],
            "promotion_status": "NOT_AUTHORIZED",
            "finished_at": time.time(),
            "original_files_unchanged": len(before),
            "new_games": 0,
            "training_updates": 0,
            "summary_sha256": file_sha256(output / "summary.json"),
            "audit_sha256": file_sha256(output / "independent_statistics_audit.json"),
            "source": source,
        },
    )
    print("POSTPROCESS_COMPLETE; original bytes and mtimes unchanged.", flush=True)


def watchdog(
    output: Path,
    owner_pid: int,
    owner_ticks: int,
    child_pid: int,
    child_ticks: int,
    deadline: float,
) -> None:
    """Stop only the authenticated worker on deadline or supervisor death."""
    owner = ProcessIdentity(owner_pid, owner_ticks)
    child = ProcessIdentity(child_pid, child_ticks)
    reason = "worker_exited"
    while native.identity(child.pid) == child:
        if native.identity(owner.pid) != owner or time.time() >= deadline:
            reason = "owner_exited_or_deadline"
            native.terminate(child, min(deadline + 10, 1791777600))
            break
        time.sleep(0.2)
    runner.write_once(
        output / "watchdog_exit.json",
        {
            "at": time.time(),
            "reason": reason,
            "worker_alive": native.identity(child.pid) == child,
        },
    )


def main() -> int:
    """Supervise one separately identified, deadline-bounded readonly completion."""
    output = Path(sys.argv[2]).resolve()
    if sys.argv[1] == "--worker":
        worker(output)
        return 0
    if sys.argv[1] == "--watchdog":
        watchdog(
            output,
            int(sys.argv[3]),
            int(sys.argv[4]),
            int(sys.argv[5]),
            int(sys.argv[6]),
            float(sys.argv[7]),
        )
        return 0
    if sys.argv[1] != "--run":
        raise ValueError("expected --run, --worker or --watchdog")
    source = verify_local_commit()
    root = runner.RUN_ROOT.resolve()
    if output == root or root in output.parents or output in root.parents:
        raise ValueError("postprocess output must be separate from original data")
    deadline = min(time.time() + 1800, float(runner.active_window(root)["production_finish_at"]))
    check_deadline(deadline)
    output.mkdir(parents=True, exist_ok=False)
    owner = native.identity(os.getpid())
    if owner is None:
        raise RuntimeError("supervisor native identity unavailable")
    started = time.time()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    with (output / "worker.log").open("xb") as log:
        child = subprocess.Popen(
            [sys.executable, __file__, "--worker", str(output)],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        wd = None
        try:
            child_id = native.identity(child.pid)
            if child_id is None:
                raise RuntimeError("worker native identity unavailable")
            wd = subprocess.Popen(
                [
                    sys.executable,
                    __file__,
                    "--watchdog",
                    str(output),
                    str(owner.pid),
                    str(owner.created_ticks),
                    str(child_id.pid),
                    str(child_id.created_ticks),
                    str(deadline),
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            wd_id = native.identity(wd.pid)
            if wd_id is None:
                raise RuntimeError("watchdog native identity unavailable")
            runner.write_once(
                output / "launch.json",
                {
                    "started_at": started,
                    "deadline": deadline,
                    "source": source,
                    "owner": dataclasses.asdict(owner),
                    "worker": dataclasses.asdict(child_id),
                    "watchdog": dataclasses.asdict(wd_id),
                },
            )
            code = child.wait(timeout=max(0.1, deadline - time.time() + 5))
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=10)
            if wd is not None:
                wd.wait(timeout=15)
    exited = read_json(output / "watchdog_exit.json")
    safe = (
        not exited["worker_alive"]
        and native.identity(child_id.pid) != child_id
        and native.identity(wd_id.pid) != wd_id
    )
    runner.write_once(
        output / "process_receipt.json",
        {
            "started_at": started,
            "ended_at": time.time(),
            "exit_code": code,
            "worker_and_watchdog_exited": safe,
            "log_sha256": file_sha256(output / "worker.log"),
        },
    )
    print(json.dumps({"exit_code": code, "safe": safe, "output": str(output)}))
    return code if safe else 125


if __name__ == "__main__":
    raise SystemExit(main())
