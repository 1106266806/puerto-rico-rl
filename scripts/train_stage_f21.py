"""F21 18-hour resumable six-run PPO controller. No PPO or rule changes."""

from __future__ import annotations

import argparse
import dataclasses
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
import traceback
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from datetime import UTC  # noqa: E402

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    save_checkpoint,
    seed_everything,
)
from puerto_rico.rl.stage_f4 import (  # noqa: E402
    F4PPORollout,
    f4_compositions_from_config,
    restore_f4_rng_state,
    validate_f4_sample_floors,
    verify_frozen_opponents,
)
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import train_stage_f20 as f20_runner  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    F20PPOUpdater,
    RoleSidecar,
    atomic_json,
    collector_decision_deadline,
    file_sha256,
    restore_opponents,
    snapshot_opponents,
    update_extra,
)
from scripts.stage_f21 import (  # noqa: E402
    EXPECTED_SHARDS,
    PARENT_GLOBAL_STEPS,
    PILOT_SAMPLES,
    PROTOCOL,
    RUN_IDS,
    SAMPLES_PER_UPDATE,
    SEED_SPECS,
    SEED_STRIDE,
    SEGMENT_SAMPLES,
    TARGET_SAMPLES,
    TOTAL_SECONDS,
    WAVES,
    GenerationStore,
    RecoveryIdentity,
    allocate_seeds,
    check_deadline,
    commit_update,
    freeze_budget,
    make_update_lease,
    read_json,
    validate_ready,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f21_role_exploration"
CONTRACT_PATH = ROOT / "configs/ppo_stage_f21_role_exploration.json"


def utc_now() -> str:
    from datetime import datetime

    return datetime.now(UTC).isoformat()


def checkpoint(
    root: Path, stage: str, status: str, evidence: list[str], missing: list[str], next_command: str
) -> None:
    atomic_json(
        root / "checkpoints" / f"{stage}.json",
        {
            "checkpoint": stage,
            "status": status,
            "completed_at_utc": utc_now(),
            "evidence_paths": evidence,
            "missing": missing,
            "next_command": next_command,
        },
    )


@contextmanager
def exclusive_controller_lock(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "controller.lock"
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump({"pid": os.getpid(), "created_at": time.time()}, stream)
    except FileExistsError as error:
        old = read_json(path)
        pid = int(old["pid"])
        try:
            import psutil  # type: ignore[import-untyped]

            alive = psutil.pid_exists(pid)
        except ImportError:
            alive = True
        if alive:
            raise RuntimeError(f"F21 controller lock held by PID {pid}") from error
        path.unlink()
        with path.open("x", encoding="utf-8") as stream:
            json.dump(
                {"pid": os.getpid(), "created_at": time.time(), "recovered_stale_pid": pid}, stream
            )
    try:
        yield
    finally:
        if path.exists() and int(read_json(path)["pid"]) == os.getpid():
            path.unlink()


def open_or_create_manifest(root: Path) -> dict[str, Any]:
    path = root / "manifest.json"
    if path.exists():
        manifest = read_json(path)
    else:
        started = time.time()
        manifest = {
            "protocol": PROTOCOL,
            "started_at": started,
            "deadline_at": started + TOTAL_SECONDS,
            "target_samples": TARGET_SAMPLES,
            "workers": 4,
            "torch_threads": 1,
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
        }
        with path.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
    if (
        manifest.get("protocol") != PROTOCOL
        or manifest.get("target_samples") != TARGET_SAMPLES
        or manifest.get("workers") != 4
        or manifest.get("torch_threads") != 1
        or abs(float(manifest["deadline_at"]) - float(manifest["started_at"]) - TOTAL_SECONDS)
        > 0.001
    ):
        raise ValueError("F21 manifest identity/budget differs")
    return manifest


def inputs() -> tuple[dict[str, Any], dict[str, Any], PPOConfig, Path]:
    contract = read_json(CONTRACT_PATH)
    if contract.get("protocol") != PROTOCOL or contract.get("formal_training_enabled") is not True:
        raise ValueError("F21 protocol contract differs")
    parent = ROOT / str(contract["starting_champion"]["checkpoint"])
    if not parent.is_file() or file_sha256(parent) != contract["starting_champion"]["sha256"]:
        raise ValueError("F21 D0 parent hash differs")
    source = read_json(ROOT / str(contract["f4_source_config"]))
    config_dict = read_json(ROOT / str(contract["ppo_config"]))
    config_dict["hidden_dims"] = tuple(config_dict["hidden_dims"])
    config_dict["eval_seeds"] = tuple(config_dict["eval_seeds"])
    config = PPOConfig(**config_dict)
    config.validate()
    if (config.rollout_steps, config.num_envs, config.reward_type, config.device) != (
        512,
        4,
        "terminal_rank",
        "cpu",
    ):
        raise ValueError("F21 base PPO config differs")
    return contract, source, config, parent


def source_hashes() -> dict[str, str]:
    paths = [
        "scripts/stage_f21.py",
        "scripts/train_stage_f21.py",
        "scripts/evaluate_stage_f21.py",
        "scripts/stage_f20.py",
        "scripts/train_stage_f20.py",
        "scripts/train_stage_f11.py",
        "configs/ppo_stage_f21_role_exploration.json",
        "configs/ppo_stage_c.json",
        "configs/ppo_stage_f4_targeted_mixed_table.json",
        "pyproject.toml",
    ]
    paths.extend(
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "src/puerto_rico").rglob("*.py"))
    )
    return {path: file_sha256(ROOT / path) for path in paths}


def source_identity() -> dict[str, Any]:
    torch = require_torch()
    return {
        "protocol": PROTOCOL,
        "files": source_hashes(),
        "runtime": {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": torch.__version__,
            "platform": sys.platform,
        },
    }


def verify_sources(root: Path) -> None:
    path = root / "source_manifest.json"
    if not path.exists() or read_json(path) != source_identity():
        raise ValueError("F21 frozen source identity changed")


def seed_audit() -> dict[str, Any]:
    # F20's audit covers all earlier bounded progressions, but deliberately
    # excludes its own run tree. Add only F20 trajectories actually executed.
    history = f20_runner._history_seed_audit()
    f20_root = f20_runner.FORMAL_ROOT
    seed_file = f20_root / "seed_manifest.json"
    if not seed_file.is_file():
        raise FileNotFoundError("F20 seed manifest missing")
    seed_data = read_json(seed_file)["namespaces"]
    provenance = list(history["provenance"])
    provenance.append({"path": str(seed_file.relative_to(ROOT)), "sha256": file_sha256(seed_file)})
    for run_id in RUN_IDS:
        progress_path = f20_root / "pilot" / run_id / "progress.json"
        if not progress_path.is_file():
            raise FileNotFoundError(f"F20 pilot episode bound missing: {progress_path}")
        progress = read_json(progress_path)
        if int(progress.get("added_samples", -1)) != PILOT_SAMPLES:
            raise ValueError("F20 pilot sample bound incomplete")
        namespace = seed_data[f"PILOT_TRAIN_r{run_id[1]}"]
        count = int(progress["episode_cursor"])
        if count <= 0:
            raise ValueError("F20 pilot episode cursor missing")
        history["progressions"].add((int(namespace["base"]), SEED_STRIDE, count))
        provenance.append(
            {"path": str(progress_path.relative_to(ROOT)), "sha256": file_sha256(progress_path)}
        )
    eval_base = int(seed_data["PILOT_EVAL"]["base"])
    for index in range(6):
        history["values"].add(eval_base + index)
    evidence = f20_root / "pilot_summary.json"
    if not evidence.is_file() or read_json(evidence).get("pilot_eval", {}).get("games") != 624:
        raise ValueError("F20 pilot evaluation evidence incomplete")
    provenance.append({"path": str(evidence.relative_to(ROOT)), "sha256": file_sha256(evidence)})
    history["values"].add(f20_runner.G1_SEED)
    history["provenance"] = provenance
    return history


def run_g0(root: Path) -> dict[str, Any]:
    manifest = open_or_create_manifest(root)
    if time.time() >= float(manifest["deadline_at"]):
        raise TimeoutError("F21 manifest deadline expired")
    contract, source, _config, parent = inputs()
    checked = verify_frozen_opponents(source, ROOT)
    if checked["status"] != "PASS":
        raise ValueError(f"F21 opponent registry differs: {checked['errors']}")
    f19_path = ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json"
    f19 = read_json(f19_path)
    if f19.get("status") != "PASS" or f19.get("source_input_model_and_historical_hashes") != "PASS":
        raise ValueError("F19 integrity incomplete")
    expected_inputs = {
        "protocol": PROTOCOL,
        "D0_path": str(parent.relative_to(ROOT)),
        "D0_sha256": file_sha256(parent),
        "ppo_config_sha256": file_sha256(ROOT / contract["ppo_config"]),
        "f4_config_sha256": file_sha256(ROOT / contract["f4_source_config"]),
        "opponent_registry_hash": checked["registry"]["registry_hash"],
        "F19_integrity_sha256": file_sha256(f19_path),
        "F20_source_manifest_sha256": file_sha256(f20_runner.FORMAL_ROOT / "source_manifest.json"),
        "F20_pilot_sha256": file_sha256(f20_runner.FORMAL_ROOT / "pilot_summary.json"),
    }
    input_path = root / "input_manifest.json"
    if input_path.exists():
        if read_json(input_path) != expected_inputs:
            raise ValueError("F21 frozen input manifest differs")
    else:
        atomic_json(input_path, expected_inputs)
    seed_path = root / "seed_manifest.json"
    if seed_path.exists():
        frozen = read_json(seed_path)
        if frozen.get("protocol") != PROTOCOL:
            raise ValueError("F21 seed manifest protocol differs")
        # Revalidate historical source files without reassigning namespaces.
        for item in frozen["historical_sources"]:
            path = ROOT / item["path"]
            if not path.is_file() or file_sha256(path) != item["sha256"]:
                raise ValueError(f"F21 historical seed source changed: {path}")
    else:
        history = seed_audit()
        plan = allocate_seeds(history["values"], sorted(history["progressions"]))
        frozen = {
            "protocol": PROTOCOL,
            "namespaces": plan,
            "historical_literal_count": len(history["values"]),
            "historical_progressions": [list(item) for item in sorted(history["progressions"])],
            "historical_reservations_not_counted_as_used": [
                list(item) for item in sorted(history["reservations"])
            ],
            "historical_sources": history["provenance"],
            "historical_formula_sources": history["formula_sources"],
            "historical_cursor_sources": history["cursor_sources"],
        }
        atomic_json(seed_path, frozen)
    if set(frozen["namespaces"]) != {name for name, _count, _stride in SEED_SPECS}:
        raise ValueError("F21 seed namespace inventory differs")
    checkpoint(
        root,
        "G0",
        "PASS",
        [str(input_path), str(seed_path)],
        [],
        "python scripts/train_stage_f21.py --mode all --workers 4",
    )
    return {
        "status": "PASS",
        "seeds": {key: value["base"] for key, value in frozen["namespaces"].items()},
    }


def run_g1(root: Path) -> dict[str, Any]:
    # Key F20 parity and recovery tests remain executable; F21's dedicated
    # tests establish transaction and scheduler semantics before source freeze.
    commands = [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/training/test_stage_f20_training.py",
            "tests/training/test_stage_f20_evaluation.py",
            "tests/training/test_stage_f21_training.py",
            "tests/training/test_stage_f21_evaluation.py",
            "-k",
            "not test_f20_parent_wave_owns_worker_and_commits_complete_update",
            "--basetemp",
            "runs/f21_g1_pytest_tmp",
            "-o",
            "cache_dir=runs/f21_g1_pytest_cache",
        ],
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "tests/training/test_stage_f21_training.py",
            "tests/training/test_stage_f21_evaluation.py",
        ],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "tests/training/test_stage_f21_training.py",
            "tests/training/test_stage_f21_evaluation.py",
        ],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "--follow-imports=silent",
            "--cache-dir",
            "runs/f21_mypy_cache",
        ],
        [
            sys.executable,
            "-m",
            "compileall",
            "-q",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
        ],
    ]
    results = []
    for command in commands:
        start = time.perf_counter()
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        results.append(
            {
                "command": command,
                "exit_code": completed.returncode,
                "seconds": time.perf_counter() - start,
                "tail": (completed.stdout + completed.stderr)[-4000:],
            }
        )
        if completed.returncode:
            atomic_json(root / "g1_validation.json", {"status": "FAIL", "results": results})
            raise ValueError(f"F21 G1 validation failed: {command}")
    atomic_json(root / "g1_validation.json", {"status": "PASS", "results": results})
    source = source_identity()
    source_path = root / "source_manifest.json"
    if source_path.exists():
        if read_json(source_path) != source:
            raise ValueError("F21 source changed after G1 freeze")
    else:
        atomic_json(source_path, source)
    checkpoint(
        root,
        "G1",
        "PASS",
        [str(root / "g1_validation.json"), str(source_path)],
        [],
        "python scripts/train_stage_f21.py --mode all --workers 4",
    )
    return {"status": "PASS", "source_manifest_sha256": file_sha256(source_path)}


def recovery_identity(root: Path, run_id: str, kind: str, training_seed: int) -> RecoveryIdentity:
    manifest = read_json(root / "manifest.json")
    plan_path = root / ("pilot_spec.json" if kind == "PILOT" else "frozen_plan.json")
    return RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind=kind,
        run_id=run_id,
        arm=run_id[-1],
        replicate=int(run_id[1]),
        target_samples=PILOT_SAMPLES if kind == "PILOT" else TARGET_SAMPLES,
        schedule_target_samples=TARGET_SAMPLES,
        training_seed=training_seed,
        started_at=float(manifest["started_at"]),
        deadline_at=float(manifest["deadline_at"]),
        source_manifest_hash=file_sha256(root / "source_manifest.json"),
        input_manifest_hash=file_sha256(root / "input_manifest.json"),
        seed_manifest_hash=file_sha256(root / "seed_manifest.json"),
        plan_hash=file_sha256(plan_path),
    )


def ready_expected(root: Path) -> dict[str, Any]:
    manifest = read_json(root / "manifest.json")
    return {
        "protocol": PROTOCOL,
        "target_samples": TARGET_SAMPLES,
        "started_at": manifest["started_at"],
        "deadline_at": manifest["deadline_at"],
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "input_manifest_hash": file_sha256(root / "input_manifest.json"),
        "seed_manifest_hash": file_sha256(root / "seed_manifest.json"),
        "frozen_plan_hash": file_sha256(root / "frozen_plan.json"),
    }


def validate_formal_ready(root: Path) -> None:
    expected = ready_expected(root)
    validate_ready(read_json(root / "READY_FOR_FORMAL.json"), expected)


def build_runtime(root: Path, run_id: str, kind: str) -> dict[str, Any]:
    verify_sources(root)
    if kind == "FORMAL":
        validate_formal_ready(root)  # Must precede any weight load.
    if kind not in {"PILOT", "FORMAL"}:
        raise ValueError("F21 instrument cannot enter formal runtime")
    _contract, source, config, parent = inputs()
    seed_name = ("PILOT_TRAIN" if kind == "PILOT" else "TRAIN") + "_r" + run_id[1]
    namespace = read_json(root / "seed_manifest.json")["namespaces"][seed_name]
    seed = int(namespace["base"])
    identity = recovery_identity(root, run_id, kind, seed)
    run_dir = root / kind.lower() / run_id
    store = GenerationStore(run_dir, identity)
    store.ensure_milestone()
    store.rebuild_progress()
    committed = store.committed_checkpoint()
    torch = require_torch()
    configure_torch_threads(1)
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    saved = None
    if committed is None:
        parent_payload = load_checkpoint(parent, model, optimizer, config)
        if int(parent_payload["global_env_steps"]) != PARENT_GLOBAL_STEPS:
            raise ValueError("F21 parent global steps differ")
        seed_everything(seed)
        initial = {
            "model_digest": f20_runner._digest(model.state_dict()),
            "adam_digest": f20_runner._digest(optimizer.state_dict()),
            "training_seed": seed,
            "run_kind": kind,
        }
        initial_path = run_dir / "initial.json"
        if initial_path.exists():
            if read_json(initial_path) != initial:
                raise ValueError("F21 A/B initial model/Adam differs")
        else:
            atomic_json(initial_path, initial)
        payload = parent_payload
    else:
        preview = torch.load(committed, map_location="cpu", weights_only=False)
        saved = preview.get("stage_f21_state")
        if not isinstance(saved, dict) or saved.get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ValueError("F21 committed recovery identity differs before loading weights")
        payload = load_checkpoint(committed, model, optimizer, config)
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    collector_state: Mapping[str, Any] | None = saved["collector_state"] if saved else None
    collector = F4PPORollout(
        model,
        config,
        f4_compositions_from_config(source),
        frozen,
        phase=f"stage_f21_{kind.lower()}_{run_id}",
        episode_start=int(collector_state["episode_cursor"]) if collector_state else 0,
        distribution_state=collector_state["distribution"] if collector_state else None,
        health_state=collector_state["health"] if collector_state else None,
        training_seed_base=seed,
        training_seed_stride=SEED_STRIDE,
        scheduler_state=collector_state["sample_weighted_scheduler"] if collector_state else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=None,
    )
    if saved:
        assert collector_state is not None
        restore_opponents(collector, saved["opponents"])
        restore_f4_rng_state(collector_state["rng_state"], collector.lanes)
    episode_start = collector._start_lane

    def bounded_episode_start(lane: Any) -> None:
        if collector.next_episode_id >= int(namespace["count"]):
            raise ValueError("F21 training episode seed bound exceeded")
        episode_start(lane)

    collector._start_lane = bounded_episode_start  # type: ignore[method-assign]
    complete_episode = collector.sample_scheduler.complete_episode

    def checked_complete_episode(episode_id: int) -> None:
        if int(collector.sample_scheduler._episode_sample_counters.get(str(episode_id), 0)) <= 0:
            raise ValueError("F21 completed episode has zero learner samples")
        complete_episode(episode_id)

    collector.sample_scheduler.complete_episode = checked_complete_episode  # type: ignore[method-assign]
    parent_updates = int(torch.load(parent, map_location="cpu", weights_only=False)["update_count"])
    added = int(payload["global_env_steps"]) - PARENT_GLOBAL_STEPS
    updates = added // SAMPLES_PER_UPDATE
    target = PILOT_SAMPLES if kind == "PILOT" else TARGET_SAMPLES
    if added < 0 or added % SAMPLES_PER_UPDATE or added > target:
        raise ValueError("F21 checkpoint learner sample count invalid")
    if int(payload["update_count"]) != parent_updates + updates:
        raise ValueError("F21 checkpoint update count invalid")
    if saved and (int(saved["added_samples"]) != added or int(saved["added_updates"]) != updates):
        raise ValueError("F21 stage counters differ from core payload")
    telemetry = (
        dict(saved["telemetry"])
        if saved
        else {
            "role_samples": 0,
            "rollout_seconds": 0.0,
            "ppo_update_seconds": 0.0,
            "checkpoint_seconds": 0.0,
            "completed_games": 0,
        }
    )
    return {
        "model": model,
        "optimizer": optimizer,
        "collector": collector,
        "updater": F20PPOUpdater(model, config, optimizer),
        "config": config,
        "identity": identity,
        "store": store,
        "added": added,
        "updates": updates,
        "parent_updates": parent_updates,
        "seed": seed,
        "telemetry": telemetry,
        "target": target,
        "kind": kind,
        "run_id": run_id,
        "namespace_count": int(namespace["count"]),
    }


def execute_one_update(runtime: dict[str, Any], lease: Any) -> dict[str, Any]:
    before = int(runtime["added"])
    if lease.run_id != runtime["run_id"] or lease.from_samples != before:
        raise ValueError("F21 stale update lease")
    if lease.to_samples != before + SAMPLES_PER_UPDATE or lease.to_samples > runtime["target"]:
        raise ValueError("F21 wrong update lease size")
    check_deadline(lease.deadline_at)
    collector = runtime["collector"]
    sidecar = RoleSidecar(512, 4)
    collector.sample_hook = sidecar.hook
    started = time.perf_counter()
    with collector_decision_deadline(collector, lease.deadline_at):
        buffer, rollout = collector.collect()
    rollout_seconds = time.perf_counter() - started
    flags = sidecar.verify(buffer)
    if buffer.flattened()["actions"].shape != (SAMPLES_PER_UPDATE,) or flags.shape != (
        SAMPLES_PER_UPDATE,
    ):
        raise ValueError("F21 formal rollout shape differs")
    extra = update_extra(runtime["run_id"][-1], before, TARGET_SAMPLES)
    started = time.perf_counter()
    update = runtime["updater"].update(buffer, flags, extra, deadline_at=lease.deadline_at)
    update_seconds = time.perf_counter() - started
    if not all(np.isfinite(float(value)) for value in update.values()):
        raise FloatingPointError("F21 PPO metrics nonfinite")
    torch = require_torch()
    for tensor in runtime["model"].state_dict().values():
        if not torch.isfinite(tensor).all():
            raise FloatingPointError("F21 model parameter nonfinite")
    for state in runtime["optimizer"].state.values():
        for value in state.values():
            if isinstance(value, torch.Tensor) and not torch.isfinite(value).all():
                raise FloatingPointError("F21 Adam state nonfinite")
    if any(int(value) != 0 for value in collector.health.values()):
        raise ValueError("F21 collector health violation")
    if collector.next_episode_id > runtime["namespace_count"]:
        raise ValueError("F21 training episode bound exceeded")
    after = lease.to_samples
    count = after // SAMPLES_PER_UPDATE
    store: GenerationStore = runtime["store"]
    temporary = store.run_dir / "checkpoints" / "core_payload.tmp"
    save_checkpoint(
        temporary,
        runtime["model"],
        runtime["optimizer"],
        runtime["config"],
        PARENT_GLOBAL_STEPS + after,
        runtime["parent_updates"] + count,
        runtime["seed"],
        collector.next_episode_id,
    )
    payload = torch.load(temporary, map_location="cpu", weights_only=False)
    temporary.unlink()
    telemetry = dict(runtime["telemetry"])
    telemetry["role_samples"] += int(flags.sum())
    telemetry["rollout_seconds"] += rollout_seconds
    telemetry["ppo_update_seconds"] += update_seconds
    telemetry["completed_games"] = collector.episodes_completed
    payload["stage_f21_state"] = {
        "protocol": PROTOCOL,
        "recovery_identity": dataclasses.asdict(runtime["identity"]),
        "added_samples": after,
        "added_updates": count,
        "parent_update_count": runtime["parent_updates"],
        "collector_state": collector.state_snapshot(),
        "opponents": snapshot_opponents(collector),
        "telemetry": telemetry,
        "last_rollout": rollout,
        "last_update": update,
        "last_extra": extra,
        "last_role_samples": int(flags.sum()),
    }
    receipt = {"task_id": lease.task_id, "added_samples": after, "update_count": count}
    started = time.perf_counter()
    committed = commit_update(store, payload, receipt, lease.deadline_at)
    checkpoint_seconds = time.perf_counter() - started
    telemetry["checkpoint_seconds"] += checkpoint_seconds
    # The next checkpoint carries cumulative checkpoint time; the current
    # pointer is already authoritative even if this ACK is lost.
    runtime["added"] = after
    runtime["updates"] = count
    runtime["telemetry"] = telemetry
    ack = {
        "task_id": lease.task_id,
        "added_samples": after,
        "update_count": count,
        "sha256": file_sha256(committed),
        "role_samples": int(flags.sum()),
        "rollout_seconds": rollout_seconds,
        "update_seconds": update_seconds,
        "checkpoint_seconds": checkpoint_seconds,
    }
    atomic_json(store.run_dir / "receipts" / f"update_{count:06d}.json", ack)
    return ack


def _training_worker(conn: Any, root_text: str, run_id: str, kind: str) -> None:
    try:
        load_started = time.perf_counter()
        runtime = build_runtime(Path(root_text), run_id, kind)
        conn.send(
            {
                "status": "READY",
                "added_samples": runtime["added"],
                "load_seconds": time.perf_counter() - load_started,
            }
        )
        while True:
            command = conn.recv()
            if command == "STOP":
                break
            if not isinstance(command, dict) or command.get("op") != "UPDATE":
                raise ValueError("F21 worker received unknown command")
            from scripts.stage_f21 import UpdateLease

            lease = UpdateLease(**command["lease"])
            ack = execute_one_update(runtime, lease)
            conn.send({"status": "COMMITTED", "ack": ack})
    except BaseException as error:
        try:
            conn.send(
                {
                    "status": "ERROR",
                    "error": str(error),
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        conn.close()


def _stop_owned(children: dict[str, tuple[Any, Any]]) -> None:
    for process, conn in children.values():
        if process.is_alive():
            try:
                conn.send("STOP")
            except (BrokenPipeError, EOFError, OSError):
                pass
            process.join(timeout=2)
        if process.is_alive():
            process.terminate()
            process.join(timeout=3)
        if process.is_alive():
            process.kill()
            process.join(timeout=3)
        conn.close()


def run_training_wave(
    root: Path, run_ids: tuple[str, ...], until_samples: int, kind: str, phase_finish: float
) -> dict[str, Any]:
    if len(run_ids) > 4 or until_samples % SAMPLES_PER_UPDATE:
        raise ValueError("F21 invalid training wave")
    if time.time() >= phase_finish:
        raise TimeoutError("F21 training dispatch phase closed")
    wave_dir = root / kind.lower() / "waves"
    wave_dir.mkdir(parents=True, exist_ok=True)
    wave_path = wave_dir / f"{until_samples:09d}_{'_'.join(run_ids)}.json"
    if wave_path.exists():
        wave_record = read_json(wave_path)
        if wave_record.get("status") == "PASS":
            if (
                wave_record.get("run_ids") != list(run_ids)
                or wave_record.get("until_samples") != until_samples
            ):
                raise ValueError("F21 completed wave identity differs")
            for run_id in run_ids:
                seed_key = ("PILOT_TRAIN" if kind == "PILOT" else "TRAIN") + "_r" + run_id[1]
                seed = int(read_json(root / "seed_manifest.json")["namespaces"][seed_key]["base"])
                store = GenerationStore(
                    root / kind.lower() / run_id, recovery_identity(root, run_id, kind, seed)
                )
                if store.committed_samples() != until_samples:
                    raise ValueError("F21 completed wave pointer differs")
            return wave_record
        if wave_record.get("status") != "STARTED":
            raise ValueError("F21 pilot wave timing journal malformed")
        first_started_at = float(wave_record["started_at"])
    else:
        first_started_at = time.time()
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": first_started_at,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
            },
        )
    ctx = mp.get_context("spawn")
    children: dict[str, tuple[Any, Any]] = {}
    cursors: dict[str, int] = {}
    active: dict[str, Any] = {}
    acks: dict[str, list[dict[str, Any]]] = {run_id: [] for run_id in run_ids}
    load_seconds = 0.0
    try:
        for run_id in run_ids:
            parent_conn, child_conn = ctx.Pipe()
            process = ctx.Process(
                target=_training_worker, args=(child_conn, str(root), run_id, kind)
            )
            process.start()
            child_conn.close()
            children[run_id] = (process, parent_conn)
        while True:
            for run_id, (process, conn) in children.items():
                if conn.poll():
                    try:
                        message = conn.recv()
                    except EOFError as error:
                        raise RuntimeError(f"F21 {run_id} worker pipe ended") from error
                    if message["status"] == "ERROR":
                        raise RuntimeError(
                            f"F21 {run_id} worker failed: {message['error']}\n"
                            f"{message['traceback']}"
                        )
                    if message["status"] == "READY":
                        if run_id in cursors:
                            raise ValueError("F21 duplicate worker READY")
                        cursor = int(message["added_samples"])
                        if cursor > until_samples or cursor % SAMPLES_PER_UPDATE:
                            raise ValueError("F21 worker ahead of current wave barrier")
                        cursors[run_id] = cursor
                        load_seconds += float(message["load_seconds"])
                    elif message["status"] == "COMMITTED":
                        lease = active.pop(run_id, None)
                        if lease is None:
                            raise ValueError("F21 worker ACK has no active lease")
                        ack = message["ack"]
                        store = GenerationStore(
                            root / kind.lower() / run_id,
                            recovery_identity(
                                root,
                                run_id,
                                kind,
                                int(
                                    read_json(root / "seed_manifest.json")["namespaces"][
                                        ("PILOT_TRAIN" if kind == "PILOT" else "TRAIN")
                                        + "_r"
                                        + run_id[1]
                                    ]["base"]
                                ),
                            ),
                        )
                        pointer = store.pointer()
                        if (
                            pointer is None
                            or ack["task_id"] != lease.task_id
                            or pointer["current"]["task_id"] != lease.task_id
                            or pointer["current"]["sha256"] != ack["sha256"]
                            or int(pointer["current"]["added_samples"]) != lease.to_samples
                        ):
                            raise ValueError("F21 worker ACK differs from committed pointer")
                        cursors[run_id] = lease.to_samples
                        acks[run_id].append(ack)
                    else:
                        raise ValueError("F21 unknown worker message")
                if run_id in active and time.time() >= active[run_id].deadline_at:
                    # A pointer may have committed just before the ACK was lost.
                    lease = active[run_id]
                    seed_key = ("PILOT_TRAIN" if kind == "PILOT" else "TRAIN") + "_r" + run_id[1]
                    seed = int(
                        read_json(root / "seed_manifest.json")["namespaces"][seed_key]["base"]
                    )
                    store = GenerationStore(
                        root / kind.lower() / run_id, recovery_identity(root, run_id, kind, seed)
                    )
                    if store.committed_samples() == lease.to_samples:
                        cursors[run_id] = lease.to_samples
                        active.pop(run_id)
                        continue
                    raise TimeoutError(f"F21 UNIT_TIMEOUT: {lease.task_id}")
                if not process.is_alive() and run_id in active:
                    lease = active[run_id]
                    seed_key = ("PILOT_TRAIN" if kind == "PILOT" else "TRAIN") + "_r" + run_id[1]
                    seed = int(
                        read_json(root / "seed_manifest.json")["namespaces"][seed_key]["base"]
                    )
                    store = GenerationStore(
                        root / kind.lower() / run_id, recovery_identity(root, run_id, kind, seed)
                    )
                    if store.committed_samples() == lease.to_samples:
                        cursors[run_id] = lease.to_samples
                        active.pop(run_id)
                    else:
                        raise RuntimeError(
                            f"F21 {run_id} worker exited before committing {lease.task_id}"
                        )
            for run_id, (process, conn) in children.items():
                if run_id not in cursors or run_id in active or cursors[run_id] >= until_samples:
                    continue
                if not process.is_alive():
                    raise RuntimeError(f"F21 {run_id} worker exited before barrier")
                lease = make_update_lease(run_id, cursors[run_id], phase_finish, time.time())
                conn.send({"op": "UPDATE", "lease": dataclasses.asdict(lease)})
                active[run_id] = lease
            if (
                len(cursors) == len(run_ids)
                and all(value == until_samples for value in cursors.values())
                and not active
            ):
                break
            if any(
                not process.is_alive() and run_id not in cursors
                for run_id, (process, _conn) in children.items()
            ):
                raise RuntimeError("F21 worker exited before READY")
            time.sleep(0.2)
    finally:
        _stop_owned(children)
    first_update = max(0, until_samples - (PILOT_SAMPLES if kind == "PILOT" else SEGMENT_SAMPLES))
    complete_acks: dict[str, list[dict[str, Any]]] = {}
    for run_id in run_ids:
        complete_acks[run_id] = []
        for samples in range(
            first_update + SAMPLES_PER_UPDATE, until_samples + 1, SAMPLES_PER_UPDATE
        ):
            receipt_path = (
                root
                / kind.lower()
                / run_id
                / "receipts"
                / f"update_{samples // SAMPLES_PER_UPDATE:06d}.json"
            )
            if not receipt_path.is_file():
                raise ValueError(f"F21 wave lacks committed update timing receipt: {receipt_path}")
            receipt = read_json(receipt_path)
            if int(receipt["added_samples"]) != samples:
                raise ValueError("F21 update timing receipt count differs")
            complete_acks[run_id].append(receipt)
    result = {
        "status": "PASS",
        "run_ids": list(run_ids),
        "until_samples": until_samples,
        "started_at": first_started_at,
        "finished_at": time.time(),
        "wall_seconds": time.time() - first_started_at,
        "acks": complete_acks,
        "worker_active_seconds": load_seconds
        + sum(
            ack["rollout_seconds"] + ack["update_seconds"] + ack["checkpoint_seconds"]
            for rows in complete_acks.values()
            for ack in rows
        ),
    }
    atomic_json(wave_path, result)
    return result


def pilot_timing(waves: list[dict[str, Any]]) -> float:
    if len(waves) != 2:
        raise ValueError("F21 pilot needs two waves")
    actual = sum(float(wave["wall_seconds"]) for wave in waves)
    conservative = 0.0
    for wave in waves:
        last_four = []
        for rows in wave["acks"].values():
            if len(rows) != 8:
                raise ValueError("F21 pilot update count incomplete")
            last_four.append(
                sum(
                    float(
                        row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"]
                    )
                    for row in rows[-4:]
                )
                / 4
            )
        active = max(
            sum(
                float(row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"])
                for row in rows
            )
            for rows in wave["acks"].values()
        )
        fixed = max(0.0, float(wave["wall_seconds"]) - active)
        conservative += fixed + 8 * max(last_four)
    return max(actual, conservative)


def task_manifest(root: Path) -> dict[str, Any]:
    namespaces = read_json(root / "seed_manifest.json")["namespaces"]
    protocols = tuple(F4_PROTOCOL_TEMPLATES)
    if len(protocols) != 13:
        raise ValueError("F21 opponent protocol count differs")
    tasks: dict[str, list[list[Any]]] = {}
    for split, candidates, count in (
        ("PILOT_EVAL", ("r0A", "r0B"), 6),
        ("DEV", ("D0",) + RUN_IDS, 12),
        ("HOLDOUT", ("D0",) + RUN_IDS, 96),
    ):
        rows = [
            [
                candidate,
                0
                if candidate == "D0"
                else (PILOT_SAMPLES if split == "PILOT_EVAL" else TARGET_SAMPLES),
                protocol,
                index,
                int(namespaces[split]["base"]) + index,
            ]
            for candidate in candidates
            for protocol in protocols
            for index in range(count)
        ]
        if len(rows) != EXPECTED_SHARDS[split] or len({tuple(row) for row in rows}) != len(rows):
            raise ValueError(f"F21 {split} task inventory differs")
        tasks[split] = rows
    return {"shards": tasks, "games": {split: len(rows) * 4 for split, rows in tasks.items()}}


def run_or_restore_pilot(root: Path, workers: int) -> dict[str, Any]:
    verify_sources(root)
    pilot_spec = {
        "protocol": PROTOCOL,
        "kind": "PILOT",
        "target_samples": PILOT_SAMPLES,
        "schedule_target_samples": TARGET_SAMPLES,
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "task_manifest": task_manifest(root)["shards"]["PILOT_EVAL"],
    }
    spec_path = root / "pilot_spec.json"
    if spec_path.exists():
        if read_json(spec_path) != pilot_spec:
            raise ValueError("F21 pilot specification changed")
    else:
        atomic_json(spec_path, pilot_spec)
    existing = root / "pilot_summary.json"
    if existing.exists():
        result = read_json(existing)
        if result.get("status") not in {"PASS", "BUDGET_INSUFFICIENT"}:
            raise ValueError("F21 pilot summary invalid")
        return result
    first = run_training_wave(
        root,
        WAVES[0],
        PILOT_SAMPLES,
        "PILOT",
        float(read_json(root / "manifest.json")["deadline_at"]),
    )
    second = run_training_wave(
        root,
        WAVES[1],
        PILOT_SAMPLES,
        "PILOT",
        float(read_json(root / "manifest.json")["deadline_at"]),
    )
    for replicate in range(3):
        a = read_json(root / "pilot" / f"r{replicate}A" / "initial.json")
        b = read_json(root / "pilot" / f"r{replicate}B" / "initial.json")
        if a != b:
            raise ValueError(f"F21 pilot r{replicate} A/B initial state differs")
    from scripts import evaluate_stage_f21 as evaluator

    evaluation = evaluator.run_evaluation(
        root, "PILOT_EVAL", workers, float(read_json(root / "manifest.json")["deadline_at"])
    )
    if evaluation["complete_shards"] != EXPECTED_SHARDS["PILOT_EVAL"]:
        raise ValueError("F21 pilot evaluation incomplete")
    cycle = pilot_timing([first, second])
    per_game = max(evaluation["wall_seconds"] / 624, evaluation["worker_seconds"] / (624 * workers))
    # Per-protocol extrapolation preserves slow mixed-table compositions.
    by_protocol = evaluation["per_protocol_game_seconds"]
    if set(by_protocol) != set(F4_PROTOCOL_TEMPLATES):
        raise ValueError("F21 pilot lacks per-protocol timing")
    dev = max(
        per_game * 4368, sum(float(value) / workers * (336 / 48) for value in by_protocol.values())
    )
    holdout = max(
        per_game * 34944,
        sum(float(value) / workers * (2688 / 48) for value in by_protocol.values()),
    )
    manifest = read_json(root / "manifest.json")
    budget = freeze_budget(
        started_at=float(manifest["started_at"]),
        now=time.time(),
        pilot_cycle_seconds=cycle,
        dev_seconds=dev,
        holdout_seconds=holdout,
    )
    result = {
        "status": "PASS" if budget else "BUDGET_INSUFFICIENT",
        "cycle_seconds": cycle,
        "dev_seconds_estimate": dev,
        "holdout_seconds_estimate": holdout,
        "budget": dataclasses.asdict(budget) if budget else None,
        "waves": [first, second],
        "evaluation": evaluation,
        "completed_at_utc": utc_now(),
    }
    atomic_json(existing, result)
    if budget is None:
        checkpoint(root, "G2", "BUDGET_INSUFFICIENT", [str(existing)], [], "archive actual result")
        return result
    plan = {
        "protocol": PROTOCOL,
        "target_samples": TARGET_SAMPLES,
        "pilot_summary_sha256": file_sha256(existing),
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "input_manifest_hash": file_sha256(root / "input_manifest.json"),
        "seed_manifest_hash": file_sha256(root / "seed_manifest.json"),
        "tasks": task_manifest(root),
        "budget": dataclasses.asdict(budget),
    }
    atomic_json(root / "frozen_plan.json", plan)
    ready = {
        "status": "PASS",
        "all_g1_pass": read_json(root / "checkpoints/G1.json")["status"] == "PASS",
        "missing": [],
        **ready_expected(root),
    }
    validate_ready(ready, ready_expected(root))
    atomic_json(root / "READY_FOR_FORMAL.json", ready)
    checkpoint(
        root,
        "G2",
        "PASS",
        [str(existing), str(root / "frozen_plan.json"), str(root / "READY_FOR_FORMAL.json")],
        [],
        "python scripts/train_stage_f21.py --mode all --workers 4",
    )
    return result


def _formal_store(root: Path, run_id: str) -> GenerationStore:
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    seed = int(seeds[f"TRAIN_r{run_id[1]}"]["base"])
    return GenerationStore(
        root / "formal" / run_id, recovery_identity(root, run_id, "FORMAL", seed)
    )


def run_formal_training(root: Path) -> dict[str, Any]:
    verify_sources(root)
    validate_formal_ready(root)
    budget = read_json(root / "frozen_plan.json")["budget"]
    phase_finish = float(budget["train_finish"])
    if time.time() >= phase_finish and any(
        _formal_store(root, run_id).committed_samples() < TARGET_SAMPLES for run_id in RUN_IDS
    ):
        raise TimeoutError("F21 training dispatch deadline passed")
    started = time.perf_counter()
    wave_results = []
    segments = root / "segments"
    segments.mkdir(parents=True, exist_ok=True)
    for segment_end in range(SEGMENT_SAMPLES, TARGET_SAMPLES + 1, SEGMENT_SAMPLES):
        segment_path = segments / f"segment_{segment_end:09d}.json"
        before = {run_id: _formal_store(root, run_id).committed_samples() for run_id in RUN_IDS}
        if segment_path.exists():
            journal = read_json(segment_path)
            if journal.get("status") != "PASS" or journal.get("cursors") != {
                run_id: segment_end for run_id in RUN_IDS
            }:
                raise ValueError("F21 committed segment journal differs")
            if any(value < segment_end for value in before.values()):
                raise ValueError("F21 pointer lags committed segment")
            continue
        if any(value > segment_end for value in before.values()):
            raise ValueError("F21 run crossed uncommitted segment barrier")
        if all(value == segment_end for value in before.values()):
            atomic_json(
                segment_path,
                {
                    "status": "PASS",
                    "cursors": before,
                    "reconstructed_from_pointers": True,
                    "committed_at_utc": utc_now(),
                },
            )
            continue
        previous = segment_end - SEGMENT_SAMPLES
        if any(value < previous for value in before.values()):
            raise ValueError("F21 run lags earlier segment barrier")
        for wave in WAVES:
            wave_before = {
                run_id: _formal_store(root, run_id).committed_samples() for run_id in wave
            }
            if all(value == segment_end for value in wave_before.values()):
                continue
            result = run_training_wave(root, wave, segment_end, "FORMAL", phase_finish)
            wave_results.append(
                {
                    "segment_end": segment_end,
                    "wave": list(wave),
                    "wall_seconds": result["wall_seconds"],
                    "worker_active_seconds": result["worker_active_seconds"],
                }
            )
            atomic_json(
                root / "training_progress.json",
                {
                    "segment_end": segment_end,
                    "wave": list(wave),
                    "updated_at_utc": utc_now(),
                    "cursors": {
                        run_id: _formal_store(root, run_id).committed_samples()
                        for run_id in RUN_IDS
                    },
                },
            )
        after = {run_id: _formal_store(root, run_id).committed_samples() for run_id in RUN_IDS}
        if any(value != segment_end for value in after.values()):
            raise ValueError(f"F21 segment barrier mismatch: {after}")
        atomic_json(
            segment_path, {"status": "PASS", "cursors": after, "committed_at_utc": utc_now()}
        )
        print(
            json.dumps(
                {
                    "stage": "train",
                    "segment_end": segment_end,
                    "target": TARGET_SAMPLES,
                    "elapsed_seconds": time.perf_counter() - started,
                }
            ),
            flush=True,
        )
    endpoints = {}
    for run_id in RUN_IDS:
        store = _formal_store(root, run_id)
        if store.committed_samples() != TARGET_SAMPLES:
            raise ValueError("F21 final run sample floor incomplete")
        endpoint = store.run_dir / f"milestone_{TARGET_SAMPLES:09d}.pt"
        pointer = store.pointer()
        if (
            not endpoint.is_file()
            or pointer is None
            or file_sha256(endpoint) != pointer["current"]["sha256"]
        ):
            raise ValueError("F21 final immutable milestone missing/different")
        state = require_torch().load(endpoint, map_location="cpu", weights_only=False)[
            "stage_f21_state"
        ]
        distribution = state["collector_state"]["distribution"]
        floors = validate_f4_sample_floors(
            {
                bucket: float(data["percentage_training"])
                for bucket, data in distribution["buckets"].items()
            },
            require_target_deviation=False,
        )
        if floors["status"] != "PASS":
            raise ValueError(f"F21 final curriculum floor failed: {run_id}: {floors}")
        endpoints[run_id] = {
            "path": str(endpoint),
            "sha256": file_sha256(endpoint),
            "added_samples": TARGET_SAMPLES,
            "updates": 512,
            "role_samples": state["telemetry"]["role_samples"],
            "completed_games": state["telemetry"]["completed_games"],
            "sample_floors": floors,
        }
    path = root / "endpoint_models.json"
    if path.exists():
        if read_json(path) != endpoints:
            raise ValueError("F21 frozen endpoint model hashes changed")
    else:
        atomic_json(path, endpoints)
    result = {
        "status": "PASS",
        "target_samples": TARGET_SAMPLES,
        "wall_seconds": time.perf_counter() - started,
        "waves_this_controller": wave_results,
        "endpoints": endpoints,
    }
    atomic_json(root / "training_summary.json", result)
    checkpoint(
        root,
        "G3",
        "PASS",
        [str(path), str(root / "training_summary.json")],
        [],
        "python scripts/evaluate_stage_f21.py --mode dev --workers 4",
    )
    return result


def run_g5(root: Path) -> dict[str, Any]:
    commands = [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            "runs/f21_pytest_tmp",
            "-o",
            "cache_dir=runs/f21_pytest_cache",
        ],
        [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "tests/training/test_stage_f21_training.py",
            "tests/training/test_stage_f21_evaluation.py",
        ],
        [sys.executable, "-m", "mypy", "src", "--cache-dir", "runs/f21_mypy_cache"],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "--follow-imports=silent",
            "--cache-dir",
            "runs/f21_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]
    results = []
    for command in commands:
        started = time.perf_counter()
        run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        results.append(
            {
                "command": command,
                "exit_code": run.returncode,
                "seconds": time.perf_counter() - started,
                "tail": (run.stdout + run.stderr)[-4000:],
            }
        )
        atomic_json(root / "validation_progress.json", {"completed": results})
        if run.returncode:
            checkpoint(
                root,
                "G5",
                "FAIL",
                [str(root / "validation_progress.json")],
                [str(command)],
                "inspect test failure; do not reinterpret experiment",
            )
            raise ValueError(f"F21 G5 validation failed: {command}")
    # Historical inputs, model and source are checked after all evaluation.
    run_g0(root)
    verify_sources(root)
    runner_sources = read_json(root / "source_manifest.json")["files"]
    if runner_sources != source_hashes():
        raise ValueError("F21 source changed after training")
    for run_id, item in read_json(root / "endpoint_models.json").items():
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"F21 endpoint model hash changed: {run_id}")
    result = {"status": "PASS", "results": results, "completed_at_utc": utc_now()}
    checkpoint(
        root,
        "G5",
        "PASS",
        [str(root / "validation_progress.json")],
        [],
        "python scripts/evaluate_stage_f21.py --mode summarize",
    )
    return result


def _phase_ledger(root: Path, stage: str, started: float, ended: float, status: str) -> None:
    path = root / "timing_ledger.json"
    ledger = read_json(path) if path.exists() else {"phases": []}
    ledger["phases"].append(
        {
            "stage": stage,
            "started_at": started,
            "ended_at": ended,
            "seconds": ended - started,
            "status": status,
        }
    )
    atomic_json(path, ledger)


def persist_missing(root: Path, execution_status: str) -> None:
    """Report actual committed work; never infer progress from display files."""
    cursors: dict[str, int] = {}
    integrity_errors = []
    pending: list[str] = []
    has_plan = (root / "frozen_plan.json").exists()
    for run_id in RUN_IDS:
        try:
            value = _formal_store(root, run_id).committed_samples() if has_plan else 0
        except Exception as error:
            value = -1
            integrity_errors.append(f"formal/{run_id}: {error}")
        cursors[run_id] = value
        if has_plan and value >= 0:
            pending.extend(
                f"train/{run_id}/{sample:09d}"
                for sample in range(
                    value + SAMPLES_PER_UPDATE, TARGET_SAMPLES + 1, SAMPLES_PER_UPDATE
                )
            )
    if has_plan:
        tasks = read_json(root / "frozen_plan.json")["tasks"]["shards"]
        from scripts.evaluate_stage_f21 import shard_path

        for split in ("DEV", "HOLDOUT"):
            for candidate, samples, protocol, index, seed in tasks[split]:
                path = shard_path(
                    root,
                    {
                        "split": split,
                        "candidate_id": candidate,
                        "checkpoint_samples": samples,
                        "protocol": protocol,
                        "seed_index": index,
                        "seed": seed,
                    },
                )
                if not path.is_file():
                    pending.append(f"eval/{split}/{candidate}/{protocol}/{index:04d}")
    else:
        pending.append("frozen_plan.json")
    atomic_json(
        root / "missing.json",
        {
            "execution_status": execution_status,
            "formal_run_samples": cursors,
            "pending_count": len(pending),
            "pending": pending,
            "integrity_errors": integrity_errors,
            "expected_formal_games": {"DEV": 4368, "HOLDOUT": 34944},
        },
    )


def run_all(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    if workers != 4:
        raise ValueError("F21 formal worker configuration must be four")
    with exclusive_controller_lock(root):
        manifest = open_or_create_manifest(root)
        phase = "G0"
        started = time.time()
        result: dict[str, Any]
        try:
            run_g0(root)
            _phase_ledger(root, phase, started, time.time(), "PASS")
            phase, started = "G1", time.time()
            run_g1(root)
            _phase_ledger(root, phase, started, time.time(), "PASS")
            phase, started = "G2", time.time()
            pilot = run_or_restore_pilot(root, workers)
            _phase_ledger(root, phase, started, time.time(), pilot["status"])
            if pilot["status"] == "BUDGET_INSUFFICIENT":
                result = {
                    "execution_status": "BUDGET_INSUFFICIENT",
                    "learning_evidence_status": "NOT_ASSESSED",
                    "promotion_status": "NOT_AUTHORIZED",
                }
            else:
                validate_formal_ready(root)
                phase, started = "G3", time.time()
                run_formal_training(root)
                _phase_ledger(root, phase, started, time.time(), "PASS")
                from scripts import evaluate_stage_f21 as evaluator

                phase, started = "DEV", time.time()
                budget = read_json(root / "frozen_plan.json")["budget"]
                dev = evaluator.run_evaluation(root, "DEV", workers, float(budget["dev_finish"]))
                if dev["complete_shards"] != EXPECTED_SHARDS["DEV"]:
                    raise ValueError("F21 development evaluation incomplete")
                _phase_ledger(root, phase, started, time.time(), "PASS")
                phase, started = "HOLDOUT", time.time()
                holdout = evaluator.run_evaluation(
                    root, "HOLDOUT", workers, float(budget["holdout_finish"])
                )
                if holdout["complete_shards"] != EXPECTED_SHARDS["HOLDOUT"]:
                    raise ValueError("F21 holdout evaluation incomplete")
                _phase_ledger(root, phase, started, time.time(), "PASS")
                checkpoint(
                    root,
                    "G4",
                    "PASS",
                    [str(root / "evaluation/HOLDOUT/summary.json")],
                    [],
                    "run F21 G5 validation and summarize",
                )
                phase, started = "G5", time.time()
                run_g5(root)
                _phase_ledger(root, phase, started, time.time(), "PASS")
                result = evaluator.summarize(root)
        except BaseException as error:
            timed = isinstance(error, TimeoutError)
            result = {
                "execution_status": "INCOMPLETE" if timed else "INVALID",
                "learning_evidence_status": "NOT_ASSESSED",
                "promotion_status": "NOT_AUTHORIZED",
                "error": str(error),
                "phase": phase,
                "traceback": traceback.format_exc()[-8000:],
            }
            _phase_ledger(root, phase, started, time.time(), result["execution_status"])
            if not timed:
                atomic_json(
                    root / "needs_astra.json",
                    {
                        "reason_code": "F21_PROTOCOL_OR_ENGINEERING_FAILURE",
                        "phase": phase,
                        "error": str(error),
                        "traceback": result["traceback"],
                        "reproduce_command": (
                            "python scripts/train_stage_f21.py --mode all --workers 4"
                        ),
                        "source_commit": manifest["source_commit"],
                        "remaining_wall_seconds": max(
                            0.0, float(manifest["deadline_at"]) - time.time()
                        ),
                    },
                )
        finally:
            result["started_at"] = manifest["started_at"]
            result["ended_at"] = time.time()
            result["wall_seconds"] = result["ended_at"] - float(manifest["started_at"])
            atomic_json(root / "final_execution.json", result)
            persist_missing(root, result["execution_status"])
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("preflight", "pilot", "train", "all"), default="preflight"
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.mode == "all":
        result = run_all(RUN_ROOT, args.workers)
    else:
        with exclusive_controller_lock(RUN_ROOT):
            if args.mode == "preflight":
                result = run_g0(RUN_ROOT)
                result["G1"] = run_g1(RUN_ROOT)
            elif args.mode == "pilot":
                run_g0(RUN_ROOT)
                run_g1(RUN_ROOT)
                result = run_or_restore_pilot(RUN_ROOT, args.workers)
            else:
                result = run_formal_training(RUN_ROOT)
    print(json.dumps(result, ensure_ascii=False, default=str))
    return (
        0
        if result.get("execution_status", result.get("status", "PASS"))
        in {"COMPLETE", "PASS", "BUDGET_INSUFFICIENT"}
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
