"""F40 paired C/K curricula with one immutable authorized execution window."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))
from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    seed_everything,
)
from puerto_rico.rl.ppo import (  # noqa: E402
    require_torch as require_torch,
)
from puerto_rico.rl.stage_f4 import f4_compositions_from_config, restore_f4_rng_state  # noqa: E402
from scripts import evaluate_stage_f23 as f23  # noqa: E402
from scripts import stage_f24 as legacy_component  # noqa: E402
from scripts import train_stage_f25 as origin  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402
from scripts import training_runtime_safety as safety  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    RoleSidecar,
    collector_decision_deadline,
    progression_intersects,
    restore_opponents,
    snapshot_opponents,
)
from scripts.stage_f20 import (  # noqa: E402
    file_sha256 as file_sha256,
)
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    supervise_workers,
)
from scripts.stage_f21 import (  # noqa: E402
    read_json as read_json,
)
from scripts.stage_f21 import (  # noqa: E402
    sha256_json as sha256_json,
)
from scripts.stage_f40 import (  # noqa: E402
    INITIAL_UPDATES,
    INSTRUMENT_COUNT,
    LEARNING_RATE,
    OPTIMIZER_TRANSITION,
    PARENT_GLOBAL_STEPS,
    PILOT_SAMPLES,
    RUN_IDS,
    RUN_SPEC,
    SAMPLES_PER_UPDATE,
    SEED_STRIDE,
    SEGMENT_SAMPLES,
    TARGET_SAMPLES,
    TEACHER_GLOBAL_STEPS,
    TEACHER_UPDATES,
    WAVES,
    F40PPOUpdater,
    RecoveryIdentity,
    config_for_model,
    curriculum,
    curriculum_identity,
    execution_window,
    experiment_spec,
    next_barrier,
    objective,
    validate_core_config,
    validate_distribution,
    validate_update_metrics,
)
from scripts.stage_f40 import (  # noqa: E402
    PARENT_SHA256 as PARENT_SHA256,
)
from scripts.stage_f40 import (  # noqa: E402
    PROTOCOL as PROTOCOL,
)
from scripts.stage_f40 import (  # noqa: E402
    GenerationStore as GenerationStore,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402
from scripts.train_stage_f20 import _digest  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f39_f41_diagnostic_restart"
from scripts.f39_assets import ASSET_ROOT as ASSET_ROOT  # noqa: E402
from scripts.f39_assets import F21_ROOT, F35_ROOT, F38_ROOT, H_PATH, pool_source  # noqa: E402

PARENT = H_PATH
F24PPORollout = legacy_component.F24PPORollout
from scripts.stage_f39_f41 import DEADLINE_AT as DEADLINE_AT  # noqa: E402


def start_checkpoint(replicate: int) -> tuple[Path, str]:
    if not 0 <= replicate < 3:
        raise ProtocolViolation("invalid replicate")
    return PARENT, PARENT_SHA256


utc_now = origin.utc_now
_NATIVE_OWNED: dict[tuple[int, float], safety.ProcessIdentity] = {}


def write_once(path: Path, value: Mapping[str, Any]) -> None:
    if path.exists():
        if f23.canonical_json_bytes(read_json(path)) != f23.canonical_json_bytes(dict(value)):
            raise ProtocolViolation("immutable JSON differs")
        return
    try:
        safety.publish_once(path, value)
    except safety.RuntimeEvidenceError as error:
        raise ProtocolViolation(str(error)) from error


def process_start(pid: int) -> float | None:
    current = native.identity(pid)
    return native.unix_time(current) if current is not None else None


def save_checkpoint(
    path: Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int = 0,
    *,
    git_commit: str | None = None,
) -> Path:
    """Use the existing checkpoint schema with explicit, preverified provenance.

    The original saver probes Git worktree metadata. In F34 that optional probe
    cannot block an update boundary; source identity is already in the transaction.
    """
    from puerto_rico.rl import ppo
    from puerto_rico.rl.action_codec import ActionCodec
    from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION

    config.validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ppo_schema_version": ppo.PPO_SCHEMA_VERSION,
        "model_state": model.state_dict(),
        "optimizer_state": optimizer.state_dict(),
        "global_env_steps": int(global_env_steps),
        "update_count": int(update_count),
        "episode_cursor": int(episode_cursor),
        "config": config.to_dict(),
        "seed": int(seed),
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "ruleset_version": "basic-4p-v1",
        "git_commit": git_commit,
        "git_worktree_dirty": None,
        "git_provenance_source": "VERIFIED_EXECUTION_MANIFEST",
    }
    require_torch().save(payload, path)
    return path


def process_running(pid: int, created_at: float) -> bool:
    current = native.identity(pid)
    return current is not None and native.unix_time(current) == created_at


def process_children(parent: int) -> set[int]:
    owner = native.identity(parent)
    return set(native.descendants(owner)) if owner is not None else set()


def terminate_registered(
    pid: int, created_at: float, deadline_at: float | None = None, *, root: Path = RUN_ROOT
) -> bool:
    current = native.identity(pid)
    if current is None or native.unix_time(current) != created_at:
        return False
    # Authorization uses the persistent native ticks, then the same held kill handle.
    if _NATIVE_OWNED.get((pid, created_at)) == current:
        return native.terminate(
            current, deadline_at if deadline_at is not None else time.time() + 5
        )
    candidates = list((root / "windows").glob("*/processes/*.json"))
    candidates += list((root / "windows").glob("*/launches/*.json"))
    expected = next(
        (
            r
            for p in candidates
            if (r := read_json(p)).get("pid") == pid and r.get("created_at") == created_at
        ),
        None,
    )
    if expected is None or expected.get("created_ticks") != current.created_ticks:
        raise NeedsHandoff("termination lacks a native ownership receipt")
    return native.terminate(current, deadline_at if deadline_at is not None else time.time() + 5)


def atomic_json(path: str | Path, value: Mapping[str, Any]) -> None:
    """Mutable derived records use unique temporary files and strict JSON."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    expected = f23.canonical_json_bytes(dict(value))
    descriptor, name = tempfile.mkstemp(prefix=output.name + ".", suffix=".tmp", dir=output.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(expected)
            stream.flush()
            os.fsync(stream.fileno())
        if f23.canonical_json_bytes(read_json(temporary)) != expected:
            raise ProtocolViolation("derived JSON readback differs")
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


SOURCE_FILES = (
    "scripts/stage_f39_f41.py",
    "README.md",
    "docs/architecture.md",
    "docs/test-matrix.md",
    "scripts/f39_assets.py",
    "scripts/f38_native_deadline.py",
    "scripts/f41_restart.py",
    "scripts/f41_restart_delivery.py",
    "scripts/f41_restart_watch.py",
    "scripts/f41_restart_status.py",
    "tests/training/f41_restart_evidence.py",
    "tests/training/test_f41_restart.py",
    "prompts/84_STAGE_F39_F41_DIAGNOSTIC_RESTART_PROMPT.md",
    "scripts/f41_backup_budget.py",
    "scripts/f41_resume.py",
    "scripts/f39_inputs.py",
    "tests/training/f39_legacy_asset_compat.py",
    "scripts/f40_update.py",
    "scripts/f39_trace.py",
    "scripts/stage_f40.py",
    "scripts/train_stage_f40.py",
    "scripts/run_stage_f39_f41.py",
    "scripts/evaluate_stage_f41.py",
    "scripts/f41_statistics.py",
    "scripts/f41_audit.py",
    "scripts/f41_delivery.py",
    "scripts/validate_stage_f41.py",
    "scripts/f41_maintenance.py",
    "scripts/f41_night.py",
    "tests/training/test_stage_f39_f41.py",
    "configs/ppo_stage_f40.json",
    "configs/stage_f40_objective.json",
    "docs/stage-f39-f41-retention-diagnostic.md",
    "prompts/83_STAGE_F39_F41_RETENTION_DIAGNOSTIC_PROMPT.md",
)


@contextmanager
def exclusive_controller_lock(root: Path) -> Iterator[None]:
    window = active_window(root)
    if (root / "windows" / window["window_id"] / "closing.json").exists():
        raise NeedsHandoff("closing window forbids controller reentry")
    path = root / "controller.lock"
    created = time.time()
    own = native.identity(os.getpid())
    if own is None:
        raise NeedsHandoff("controller native identity unavailable")
    identity = {
        "pid": os.getpid(),
        "created_at": process_start(os.getpid()),
        "created_ticks": own.created_ticks,
        "locked_at": created,
    }
    if identity["created_at"] is None:
        raise NeedsHandoff("F34 own process creation time cannot be verified")
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(identity, stream)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as error:
        old = read_json(path)
        actual = process_start(int(old["pid"]))
        same = actual is not None and abs(actual - float(old["created_at"])) < 0.01
        if same:
            raise NeedsHandoff("F34 controller lock remains occupied or unverified") from error
        raise NeedsHandoff("F34 stale lock requires documented recovery") from error
    try:
        yield
    finally:
        if path.exists() and read_json(path) == identity:
            path.unlink()


def build_runtime(root: Path, run_id: str, kind: str) -> dict[str, Any]:
    from scripts.f41_restart import guard_root_stage

    guard_root_stage(root, kind)
    # All source, READY, and identity checks precede checkpoint weight loading.
    verify_source(root)
    if kind != "INSTRUMENT":
        verify_preflight(root)
        verify_local_commit(root)
    if kind == "FORMAL":
        validate_ready(root)
    identity = recovery_identity(root, run_id, kind)
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    namespace = (
        seeds[f"INSTRUMENT_s{identity.replicate}"]
        if kind == "INSTRUMENT"
        else seeds[f"{'PILOT' if kind == 'PILOT' else 'TRAIN'}_s{identity.replicate}"]
    )
    run_dir = root / kind.lower() / run_id
    store = GenerationStore(run_dir, identity)
    store.reconcile()
    committed = store.committed_checkpoint()
    _inputs, parent_config, parent_updates = runtime_inputs(root)
    config = config_for_model(run_id, parent_config)
    configure_torch_threads(1)
    torch = require_torch()
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    saved: dict[str, Any] | None = None
    if committed is None:
        initial_path, initial_sha = start_checkpoint(identity.replicate)
        payload = load_checkpoint(initial_path, model, optimizer, parent_config)
        common_initial = {
            "initial_sha256": initial_sha,
            "model_digest": _digest(model.state_dict()),
            "adam_digest": _digest(optimizer.state_dict()),
        }
        write_once(root / kind.lower() / f"s{identity.replicate}_initial.json", common_initial)
        before_optimizer = _digest(optimizer.state_dict()["state"])
        before_groups = [
            {k: v for k, v in group.items() if k != "lr"}
            for group in optimizer.state_dict()["param_groups"]
        ]
        for group in optimizer.param_groups:
            group["lr"] = config.learning_rate
        if _digest(optimizer.state_dict()["state"]) != before_optimizer or before_groups != [
            {k: v for k, v in group.items() if k != "lr"}
            for group in optimizer.state_dict()["param_groups"]
        ]:
            raise ProtocolViolation("F34 Adam changed beyond learning rate")
        write_once(
            root / kind.lower() / run_id / "initial_transition.json",
            {
                **common_initial,
                "learning_rate": config.learning_rate,
                "config_hash": sha256_json(config.to_dict()),
                "optimizer_transition": OPTIMIZER_TRANSITION,
                "effective_adam_digest": _digest(optimizer.state_dict()),
            },
        )
        if int(payload["update_count"]) != parent_updates:
            raise ProtocolViolation("F34 parent Adam/update identity differs")
        seed_everything(identity.training_seed)
    else:
        preview = torch.load(committed, map_location="cpu", weights_only=False)
        saved = preview.get("stage_f24_state")
        if not isinstance(saved, dict) or saved.get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ProtocolViolation("F34 checkpoint identity differs before weight loading")
        validate_core_config(preview, config)
        parent_preview = torch.load(PARENT, map_location="cpu", weights_only=False)
        if saved.get("objective") != objective(identity.arm) or saved.get(
            "reference_model_digest"
        ) != _digest(parent_preview["model_state"]):
            raise ProtocolViolation(
                "F34 checkpoint reference/objective differs before weight loading"
            )
        payload = load_checkpoint(committed, model, optimizer, config)
        if any(group["lr"] != config.learning_rate for group in optimizer.param_groups):
            raise ProtocolViolation("F34 restored Adam learning rate differs")
    with torch.random.fork_rng(devices=[]):
        reference = build_policy(parent_config).to(config.device)
        reference_optimizer = torch.optim.Adam(
            reference.parameters(), lr=parent_config.learning_rate
        )
        reference_payload = load_checkpoint(PARENT, reference, reference_optimizer, parent_config)
        del reference_optimizer
    if (
        int(reference_payload["update_count"]) != TEACHER_UPDATES
        or int(reference_payload["global_env_steps"]) != TEACHER_GLOBAL_STEPS
    ):
        raise ProtocolViolation("F34 reference counters differ")
    reference.eval()
    reference.requires_grad_(False)
    reference_digest = _digest(reference.state_dict())
    if reference_digest != _digest(reference_payload["model_state"]):
        raise ProtocolViolation("F34 loaded reference parameters differ")
    source = pool_source()
    frozen, registry, hashes, _pool = _load_frozen_policies(ASSET_ROOT, source)
    from puerto_rico.rl.crossplay import load_model_policies

    endpoints = read_json(F21_ROOT / "endpoint_models.json")
    models = load_model_policies(
        [
            {
                "id": f"P{i}",
                "checkpoint": endpoints[f"r{i}A"]["path"],
                "config": str(ROOT / "configs/ppo_stage_c.json"),
            }
            for i in range(3)
        ]
    )
    frozen.update(models)
    hashes.update({f"P{i}": endpoints[f"r{i}A"]["sha256"] for i in range(3)})
    collector_state: Mapping[str, Any] | None = saved["collector_state"] if saved else None
    common: dict[str, Any] = dict(
        phase=f"stage_f40_{kind.lower()}_{run_id}",
        episode_start=int(collector_state["episode_cursor"]) if collector_state else 0,
        distribution_state=collector_state["distribution"] if collector_state else None,
        health_state=collector_state["health"] if collector_state else None,
        training_seed_base=identity.training_seed,
        training_seed_stride=SEED_STRIDE,
        scheduler_state=collector_state["sample_weighted_scheduler"] if collector_state else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=None,
    )
    collector_class = F24PPORollout
    collector = collector_class(
        model,
        config,
        f4_compositions_from_config(source),
        frozen,
        seed_namespace_count=int(namespace["count"]),
        scheduler_targets=curriculum(identity.arm)[0],
        scheduler_floors=curriculum(identity.arm)[1],
        **common,
    )
    if saved:
        assert collector_state is not None
        restore_opponents(collector, saved["opponents"])
        restore_f4_rng_state(collector_state["rng_state"], collector.lanes)
    added = int(payload["global_env_steps"]) - PARENT_GLOBAL_STEPS
    if (
        added < 0
        or added > identity.target_samples
        or added % SAMPLES_PER_UPDATE
        or int(payload["update_count"]) != parent_updates + added // SAMPLES_PER_UPDATE
        or (saved is not None and int(saved["added_samples"]) != added)
    ):
        raise ProtocolViolation("F34 saved model/Adam counters differ")
    telemetry = (
        dict(saved["telemetry"])
        if saved
        else {
            "role_samples": 0,
            "rollout_seconds": 0.0,
            "ppo_update_seconds": 0.0,
            "reference_forward_seconds": 0.0,
            "completed_games": 0,
        }
    )
    return {
        "root": root,
        "model": model,
        "optimizer": optimizer,
        "collector": collector,
        "updater": F40PPOUpdater(
            model,
            config,
            optimizer,
            reference,
            RUN_SPEC[run_id]["anchor_beta"],
            RUN_SPEC[run_id]["anchor_beta"],
        ),
        "reference": reference,
        "reference_digest": reference_digest,
        "config": config,
        "identity": identity,
        "store": store,
        "added": added,
        "parent_updates": parent_updates,
        "telemetry": telemetry,
        "target": identity.target_samples,
        "seed": identity.training_seed,
        "run_id": run_id,
        "kind": kind,
        "namespace_count": int(namespace["count"]),
    }


def training_lease_bindings(root: Path, identity: RecoveryIdentity, before: int) -> dict[str, Any]:
    store = GenerationStore(root / identity.run_kind.lower() / identity.run_id, identity)
    pointer = store.pointer()
    if (pointer is None and before != 0) or (
        pointer is not None and pointer["current"]["added_samples"] != before
    ):
        raise ProtocolViolation("training input checkpoint cursor differs")
    return {
        "source_hash": identity.source_hash,
        "input_hash": identity.input_hash,
        "seed_hash": identity.seed_hash,
        "execution_identity_hash": sha256_json(dataclasses.asdict(identity)),
        "model_id": identity.run_id,
        "effective_config_hash": identity.effective_config_hash,
        "training_seed": identity.training_seed,
        "reference_checkpoint_sha256": identity.reference_checkpoint_sha256,
        "uniform_anchor_beta": identity.uniform_anchor_beta,
        "input_checkpoint_sha256": pointer["current"]["sha256"] if pointer else PARENT_SHA256,
        "previous_receipt_sha256": file_sha256(store.receipt_path(before // 2048))
        if before
        else None,
    }


def execute_one_update(runtime: dict[str, Any], lease: Mapping[str, Any]) -> dict[str, Any]:
    store: GenerationStore = runtime["store"]
    validate_lease(runtime["root"], lease)
    store.reconcile()
    before = int(runtime["added"])
    bindings = training_lease_bindings(runtime["root"], runtime["identity"], before)
    if any(lease.get(k) != v for k, v in bindings.items()):
        raise ProtocolViolation("training lease source/input/model/seed/previous commit differs")
    if (
        lease["run_id"] != runtime["run_id"]
        or int(lease["from_samples"]) != before
        or int(lease["to_samples"]) != before + SAMPLES_PER_UPDATE
        or int(lease["to_samples"]) > runtime["target"]
    ):
        raise ProtocolViolation("F34 stale or oversized update lease")
    deadline = float(lease["deadline_at"])
    check_deadline(deadline)
    collector = runtime["collector"]
    sidecar = RoleSidecar(512, 4)
    collector.sample_hook = sidecar.hook
    started = time.perf_counter()
    with collector_decision_deadline(collector, deadline):
        buffer, rollout = collector.collect()
    rollout_seconds = time.perf_counter() - started
    flags = sidecar.verify(buffer)
    if buffer.flattened()["actions"].shape != (2048,) or flags.shape != (2048,):
        raise ProtocolViolation("F34 rollout/sidecar shape differs")
    started = time.perf_counter()
    update = runtime["updater"].update(buffer, flags, 0.0, deadline_at=deadline)
    update_seconds = time.perf_counter() - started
    validate_update_metrics(update)
    torch = require_torch()
    for tensor in runtime["model"].state_dict().values():
        if not torch.isfinite(tensor).all():
            raise FloatingPointError("F34 model parameter nonfinite")
    for state in runtime["optimizer"].state.values():
        for value in state.values():
            if isinstance(value, torch.Tensor) and not torch.isfinite(value).all():
                raise FloatingPointError("F34 Adam state nonfinite")
    if any(int(value) != 0 for value in collector.health.values()):
        raise ProtocolViolation("F34 collector health violation")
    if collector.next_episode_id > runtime["namespace_count"]:
        raise ProtocolViolation("F34 episode seed bound exceeded")
    after = int(lease["to_samples"])
    count = after // SAMPLES_PER_UPDATE
    temporary = store.run_dir / "checkpoints/core_payload.tmp"
    temporary.parent.mkdir(parents=True, exist_ok=True)
    save_checkpoint(
        temporary,
        runtime["model"],
        runtime["optimizer"],
        runtime["config"],
        PARENT_GLOBAL_STEPS + after,
        runtime["parent_updates"] + count,
        runtime["seed"],
        collector.next_episode_id,
        git_commit=read_json(runtime["root"] / "local_backup.json")["local_commit"]
        if (runtime["root"] / "local_backup.json").exists()
        else None,
    )
    payload = torch.load(temporary, map_location="cpu", weights_only=False)
    temporary.unlink()
    telemetry = dict(runtime["telemetry"])
    telemetry["role_samples"] += int(flags.sum())
    telemetry["rollout_seconds"] += rollout_seconds
    telemetry["ppo_update_seconds"] += update_seconds
    telemetry["reference_forward_seconds"] += runtime["updater"].last_reference_seconds
    telemetry["completed_games"] = collector.episodes_completed
    payload["stage_f24_state"] = {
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
        "last_extra": 0.0,
        "reference_model_digest": runtime["reference_digest"],
        "objective": objective(runtime["identity"].arm),
        "last_role_samples": int(flags.sum()),
    }
    receipt = {
        **bindings,
        "task_id": lease["task_id"],
        "window_id": lease["window_id"],
        "window_hash": lease["window_hash"],
        "deadline_at": lease["deadline_at"],
        "dispatched_at": lease["dispatched_at"],
        "added_samples": after,
        "update_count": count,
        "role_samples": int(flags.sum()),
        "rollout_seconds": rollout_seconds,
        "update_seconds": update_seconds,
        "update_metrics": update,
        "update_metrics_sha256": sha256_json(update),
        "previous_receipt_sha256": file_sha256(store.receipt_path(count - 1))
        if count > 1
        else None,
    }
    committed = store.commit(payload, receipt, deadline)
    runtime["added"] = after
    runtime["telemetry"] = telemetry
    return committed


def _training_worker(channel: Any, root_text: str, run_id: str, kind: str) -> None:
    try:
        started = time.perf_counter()
        register_process(Path(root_text), os.getpid(), "training_worker")
        runtime = build_runtime(Path(root_text), run_id, kind)
        channel.send(
            {
                "status": "READY",
                "added_samples": runtime["added"],
                "load_seconds": time.perf_counter() - started,
            }
        )
        while True:
            request = channel.recv()
            if request == "STOP":
                return
            if not isinstance(request, dict) or request.get("op") != "UPDATE":
                raise ProtocolViolation("F34 worker received unknown command")
            ack = execute_one_update(runtime, request["lease"])
            channel.send({"status": "COMMITTED", "ack": ack})
    except BaseException as error:
        try:
            channel.send(
                {
                    "status": "ERROR",
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        channel.close()


def run_training_wave(
    root: Path,
    run_ids: tuple[str, ...],
    until_samples: int,
    kind: str,
    phase_finish: float,
) -> dict[str, Any]:
    from scripts.f41_restart import guard_root_stage

    guard_root_stage(root, kind)
    if not run_ids or len(run_ids) > 4 or any(run_id not in RUN_IDS for run_id in run_ids):
        raise ValueError("invalid F34 training wave")
    if kind != "INSTRUMENT":
        verify_preflight(root)
        verify_local_commit(root)
    if kind == "FORMAL":
        validate_ready(root)
    phase_finish = min(phase_finish, float(active_window(root)["compute_finish_at"]))
    identities = {run_id: recovery_identity(root, run_id, kind) for run_id in run_ids}
    stores = {
        run_id: GenerationStore(root / kind.lower() / run_id, identity)
        for run_id, identity in identities.items()
    }
    cursors = {}
    for run_id, store in stores.items():
        store.reconcile()
        cursors[run_id] = store.committed_samples()
        if cursors[run_id] > until_samples:
            raise ProtocolViolation("F34 run crossed an unfinished sample barrier")
    active: set[str] = set()
    closed = pause_requested(root) or time.time() >= min(
        phase_finish - 900, active_window(root)["dispatch_stop_at"]
    )
    wave_path = root / kind.lower() / (f"wave_{until_samples:09d}_{'_'.join(run_ids)}.json")
    prior = read_json(wave_path) if wave_path.exists() else None
    began = float(prior["started_at"]) if prior else time.time()
    if prior is not None and (
        prior.get("run_ids") != list(run_ids) or prior.get("until_samples") != until_samples
    ):
        raise ProtocolViolation("F34 wave journal identity differs")
    if prior is not None and prior.get("status") == "PASS":
        if not all(value == until_samples for value in cursors.values()):
            raise ProtocolViolation("F34 saved wave PASS differs from committed pointers")
        for run_id in run_ids:
            first_update = max(0, until_samples - SEGMENT_SAMPLES) // SAMPLES_PER_UPDATE + 1
            for update in range(first_update, until_samples // SAMPLES_PER_UPDATE + 1):
                receipt = read_json(stores[run_id].receipt_path(update))
                if receipt.get(
                    "added_samples"
                ) != update * SAMPLES_PER_UPDATE or f23.canonical_json_bytes(
                    receipt
                ) != f23.canonical_json_bytes(prior["acks"][run_id][update - first_update]):
                    raise ProtocolViolation("F34 saved wave receipt differs")
        if kind == "PILOT" and (
            prior.get("unknown_activity_seconds") or prior.get("unknown_checkpoint_seconds")
        ):
            raise NeedsHandoff("F34 saved pilot wave has unknown timing")
        return prior
    if prior is not None and prior.get("status") not in {"STARTED", "INCOMPLETE"}:
        raise ProtocolViolation("F34 saved wave status differs")
    intervals = list(prior.get("activity_intervals", [])) if prior else []
    if prior and not intervals:
        raise NeedsHandoff("F34 wave has no persisted activity interval")
    unknown_activity = bool(prior.get("unknown_activity_seconds", False)) if prior else False
    if intervals and intervals[-1].get("ended_at") is None:
        if kind == "PILOT":
            raise NeedsHandoff("F34 interrupted pilot activity timing is unknown")
        unknown_activity = True
    active_start = time.time()
    intervals.append({"started_at": active_start, "ended_at": None})
    if prior is None:
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": began,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
                "activity_intervals": intervals,
            },
        )
    else:
        atomic_json(wave_path, {**prior, "status": "STARTED", "activity_intervals": intervals})

    def done() -> bool:
        return all(value == until_samples for value in cursors.values()) or (closed and not active)

    def next_job(index: int) -> WorkerJob | None:
        nonlocal closed
        run_id = run_ids[index]
        if cursors[run_id] == until_samples:
            return None
        now = time.time()
        if pause_requested(root) or now >= min(
            phase_finish - 900, active_window(root)["dispatch_stop_at"]
        ):
            closed = True
            return None
        following = cursors[run_id] + SAMPLES_PER_UPDATE
        deadline = min(now + 900, phase_finish)
        task_id = f"train/{kind}/{run_id}/{following:09d}"
        lease = {
            "task_id": task_id,
            "run_id": run_id,
            "from_samples": cursors[run_id],
            "to_samples": following,
            "dispatched_at": now,
            "deadline_at": deadline,
            "window_id": active_window(root)["window_id"],
            "window_hash": window_hash(root),
        }
        lease.update(training_lease_bindings(root, identities[run_id], cursors[run_id]))
        active.add(task_id)
        return WorkerJob(task_id, {"op": "UPDATE", "lease": lease}, deadline)

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        run_id = job.request["lease"]["run_id"]
        store = stores[run_id]
        receipt = store.reconcile()
        if receipt is None or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]:
            return None
        if receipt["task_id"] != job.task_id:
            raise ProtocolViolation("F34 committed training task differs")
        return receipt

    def on_commit(index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        run_id = run_ids[index]
        if (
            job.task_id not in active
            or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]
        ):
            raise ProtocolViolation("F34 training ACK differs")
        cursors[run_id] = int(receipt["added_samples"])
        active.remove(job.task_id)

    try:
        if not done():
            supervise_workers(
                root=root,
                targets=[(_training_worker, (str(root), run_id, kind)) for run_id in run_ids],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=done,
                phase_finish=phase_finish,
                recovery_keys=[f"train/{kind}/{run_id}" for run_id in run_ids],
                journal_path=wave_path.with_name(
                    wave_path.stem + "_w" + active_window(root)["window_id"] + ".events.json"
                ),
                instrument=kind == "INSTRUMENT",
            )
    finally:
        intervals[-1]["ended_at"] = time.time()
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": began,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
                "activity_intervals": intervals,
                "unknown_activity_seconds": unknown_activity,
            },
        )
    receipts = {
        run_id: [
            read_json(stores[run_id].receipt_path(count))
            for count in range(
                max(0, until_samples - SEGMENT_SAMPLES) // SAMPLES_PER_UPDATE + 1,
                cursors[run_id] // SAMPLES_PER_UPDATE + 1,
            )
        ]
        for run_id in run_ids
    }
    events_path = wave_path.with_name(
        wave_path.stem + "_w" + active_window(root)["window_id"] + ".events.json"
    )
    events = read_json(events_path)["events"] if events_path.exists() else []
    load_seconds = sum(
        float(row.get("load_seconds") or 0) for row in events if row["kind"] == "READY"
    )
    completed = all(value == until_samples for value in cursors.values())
    result = {
        "status": "PASS" if completed else "INCOMPLETE",
        "run_ids": list(run_ids),
        "until_samples": until_samples,
        "started_at": began,
        "ended_at": time.time(),
        "wall_seconds": sum(
            float(row["ended_at"]) - float(row["started_at"])
            for row in intervals
            if row.get("ended_at") is not None
        ),
        "activity_intervals": intervals,
        "unknown_activity_seconds": unknown_activity,
        "cursors": cursors,
        "acks": receipts,
        "load_seconds": load_seconds,
        "unknown_checkpoint_seconds": any(
            row.get("checkpoint_seconds") is None for rows in receipts.values() for row in rows
        ),
    }
    atomic_json(wave_path, result)
    return result


def pilot_cycle_seconds(waves: list[dict[str, Any]]) -> float:
    if len(waves) != 2 or any(
        w["status"] != "PASS" or w["unknown_activity_seconds"] or w["unknown_checkpoint_seconds"]
        for w in waves
    ):
        raise ProtocolViolation("pilot lacks two complete measured waves")
    return sum(float(w["wall_seconds"]) for w in waves)


def validation_commands(stage: str) -> list[list[str]]:
    engineering = (
        ROOT
        / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
        / "engineering_seed_scope/seed_manifest.json"
    )
    seeds = read_json(engineering)["namespaces"]
    random_seed = str(seeds[f"{stage}_RANDOM"]["base"])
    replay_seed = str(seeds[f"{stage}_REPLAY"]["base"])
    py = sys.executable
    entries = [n for n in SOURCE_FILES if n.startswith("scripts/") and n.endswith(".py")]
    return [
        [
            py,
            "-m",
            "pytest",
            str(ASSET_ROOT / "tests"),
            str(ROOT / "tests/training/test_stage_f36_f38.py"),
            str(ROOT / "tests/training/test_stage_f39_f41.py"),
            str(ROOT / "tests/training/test_f41_restart.py"),
            str(ROOT / "tests/integration/test_h_frozen_selection.py"),
            "--import-mode=importlib",
            "--maxfail=1",
            "-p",
            "tests.training.f25_legacy_compat",
            "-p",
            "tests.training.f27_legacy_web_compat",
            "-p",
            "tests.training.f39_legacy_asset_compat",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--showlocals",
            "--basetemp",
            str(ASSET_ROOT / f"runs/f27_f39_f41_{stage.lower()}_pytest_tmp"),
            "-o",
            f"cache_dir={engineering.parent.parent / (stage.lower() + '_pytest_cache')}",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            *entries,
            "tests/training/test_stage_f39_f41.py",
            "tests/training/test_f41_restart.py",
            "tests/training/f41_restart_evidence.py",
            "tests/training/f39_legacy_asset_compat.py",
            "tests/integration/test_h_frozen_selection.py",
            "src/puerto_rico/server/frozen_policy.py",
            "src/puerto_rico/server/human_api.py",
            "src/puerto_rico/server/human_session.py",
        ],
        [
            py,
            "-m",
            "mypy",
            "src",
            "--cache-dir",
            "runs/engineering_validation/stage_f39_f41_diagnostic_restart/mypy_cache",
        ],
        [
            py,
            "-m",
            "mypy",
            *entries,
            "--follow-imports=silent",
            "--cache-dir",
            "runs/engineering_validation/stage_f39_f41_diagnostic_restart/mypy_cache",
        ],
        [py, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [py, "scripts/play_random_games.py", "--games", "10", "--seed", random_seed],
        [py, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", replay_seed],
        [py, "scripts/validate_stage_f41.py", "--stage", stage],
        [py, "scripts/validate_stage_f41.py", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def verify_local_commit(root: Path) -> dict[str, Any]:
    """Require a readable committed copy of every frozen execution dependency."""
    files = tuple(read_json(root / "source_manifest.json")["files"])
    source_hash = verify_source(root)

    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.strip()

    if git("branch", "--show-current") in {"main", "master", ""}:
        raise ProtocolViolation("F34 requires a development branch")
    record_path = root / "local_backup.json"
    existing = read_json(record_path) if record_path.exists() else None
    commit = str(existing["local_commit"]) if existing else git("rev-parse", "HEAD")
    git("cat-file", "-e", f"{commit}^{{commit}}")
    git("ls-files", "--error-unmatch", "--", *files)
    git("diff", "--exit-code", commit, "--", *files)
    # Read every committed blob; diff alone can hide assume-unchanged files.
    import io

    batch = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(f"{commit}:{name}\n" for name in files).encode("utf-8"),
        cwd=ROOT,
        capture_output=True,
        timeout=30,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stream = io.BytesIO(batch.stdout)
    blobs = {}
    normalized = []
    for name in files:
        header = stream.readline().decode("ascii").strip().split()
        if len(header) != 3 or header[1] != "blob":
            raise ProtocolViolation(f"committed execution blob missing: {name}")
        content = stream.read(int(header[2]))
        if stream.read(1) != b"\n":
            raise ProtocolViolation("malformed Git batch evidence")
        current = (ROOT / name).read_bytes()
        if content.replace(b"\r\n", b"\n") != current.replace(b"\r\n", b"\n"):
            raise ProtocolViolation(f"committed execution bytes differ: {name}")
        blobs[name] = header[0]
        if content != current:
            normalized.append(name)
    if stream.read():
        raise ProtocolViolation("unexpected trailing Git batch data")
    record = {
        "status": "VERIFIED",
        "local_commit": commit,
        "source_manifest_sha256": source_hash,
        "execution_file_count": len(files),
        "file_git_blobs": blobs,
        "line_ending_normalized_paths": normalized,
    }
    write_once(record_path, record)
    return record


class EngineeringValidationFailure(RuntimeError):
    """A normally exited engineering command failed; not an identity waiver."""


class WindowPause(Exception):
    """A clean boundary, distinct from a failed or unknown interruption."""


def validate_manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    expected = experiment_spec()
    if value.get("run_kind") == "INSTRUMENT":
        expected["run_kind"] = "INSTRUMENT"
    if f23.canonical_json_bytes(
        {k: v for k, v in value.items() if k != "started_at"}
    ) != f23.canonical_json_bytes(expected) or set(value) != set(expected) | {"started_at"}:
        raise ProtocolViolation("F34 manifest scientific identity changed")
    if type(value["started_at"]) not in (float, int) or not np.isfinite(value["started_at"]):
        raise ProtocolViolation("invalid experiment start")
    return value


def active_window(root: Path) -> dict[str, Any]:
    validate_manifest(root)
    paths = sorted((root / "windows").glob("*/window.json"))
    if not paths:
        raise ProtocolViolation("execution window missing")
    pointer = root / "active_window.json"
    identifier = read_json(pointer)["window_id"] if pointer.exists() else paths[-1].parent.name
    previous: Path | None = None
    result: dict[str, Any] | None = None
    for index, path in enumerate(paths, 1):
        value = read_json(path)
        if value.get("window_id") != f"{index:04d}" or path.parent.name != value["window_id"]:
            raise ProtocolViolation("noncontiguous execution windows")
        expected = execution_window(float(value["started_at"]), float(value["stop_at"]))
        if any(value.get(k) != v for k, v in expected.items()) or value.get(
            "manifest_hash"
        ) != file_sha256(root / "manifest.json"):
            raise ProtocolViolation("window identity or clock differs")
        if previous is None:
            if value.get("previous_closure_sha256") is not None:
                raise ProtocolViolation("first window has previous closure")
        else:
            closure_path = previous.parent / "closure.json"
            closure = read_json(closure_path)
            if (
                value.get("previous_closure_sha256") != file_sha256(closure_path)
                or not closure.get("safe_to_sleep")
                or closure.get("survivors")
                or float(closure["ended_at"]) > float(value["started_at"])
            ):
                raise ProtocolViolation("window overlap or unsafe previous closure")
            if closure.get("window_hash") != file_sha256(previous) or closure.get(
                "window_result_sha256"
            ) != file_sha256(previous.parent / "pause_result.json"):
                raise ProtocolViolation("previous pause closure provenance differs")
        if value["window_id"] == identifier:
            result = value
        previous = path
    if result is None or identifier != paths[-1].parent.name:
        raise ProtocolViolation("active window pointer is stale")
    return result


def window_hash(root: Path) -> str:
    return file_sha256(root / "windows" / active_window(root)["window_id"] / "window.json")


def validate_lease(root: Path, lease: Mapping[str, Any]) -> None:
    window = active_window(root)
    deadline: Any = lease.get("deadline_at", lease.get("deadline"))
    dispatched: Any = lease.get("dispatched_at")
    if (
        lease.get("window_id") != window["window_id"]
        or lease.get("window_hash") != window_hash(root)
        or type(deadline) not in (float, int)
        or not np.isfinite(deadline)
        or deadline > window["compute_finish_at"]
        or deadline <= window["started_at"]
        or type(dispatched) not in (float, int)
        or not np.isfinite(dispatched)
        or not window["started_at"] <= dispatched < window["dispatch_stop_at"]
        or not dispatched < deadline <= dispatched + 900
        or (root / "windows" / window["window_id"] / "closure.json").exists()
    ):
        raise ProtocolViolation("stale or invalid window lease")
    if root == RUN_ROOT:
        task_id = str(lease.get("task_id", ""))
        if task_id.startswith("train/FORMAL/"):
            schedule = freeze_training_schedule(root)
            if (
                dispatched >= schedule["training_dispatch_stop_at"]
                or deadline > schedule["training_finish_at"]
            ):
                raise ProtocolViolation("formal lease exceeds frozen phase cutoff")
        if task_id.startswith(("eval/DEV/", "eval/DIAGNOSTIC/", "eval/CALIBRATION/")):
            finish = evaluation_finish_at(root, task_id.split("/")[1])
            if dispatched >= finish - 900 or deadline > finish:
                raise ProtocolViolation("evaluation lease exceeds frozen phase cutoff")
    check_deadline(float(deadline))


def verify_receipt_window(root: Path, receipt: Mapping[str, Any]) -> None:
    identifier = receipt.get("window_id")
    if not isinstance(identifier, str) or len(identifier) != 4 or not identifier.isdecimal():
        raise ProtocolViolation("receipt window identifier differs")
    path = root / "windows" / identifier / "window.json"
    window = read_json(path)
    if receipt.get("window_hash") != file_sha256(path) or window["manifest_hash"] != file_sha256(
        root / "manifest.json"
    ):
        raise ProtocolViolation("receipt window provenance differs")
    dispatched: Any = receipt.get("dispatched_at")
    deadline: Any = receipt.get("deadline_at")
    if (
        type(dispatched) not in (float, int)
        or type(deadline) not in (float, int)
        or not np.isfinite(dispatched)
        or not np.isfinite(deadline)
        or not window["started_at"] <= dispatched < window["dispatch_stop_at"]
        or not dispatched < deadline <= min(dispatched + 900, window["compute_finish_at"])
    ):
        raise ProtocolViolation("receipt lease bounds differ")
    if root == RUN_ROOT:
        task_id = str(receipt.get("task_id", ""))
        if task_id.startswith("train/FORMAL/"):
            phase = read_json(root / "windows" / identifier / "training_schedule.json")
            if (
                dispatched >= phase["training_dispatch_stop_at"]
                or deadline > phase["training_finish_at"]
            ):
                raise ProtocolViolation("formal receipt exceeds frozen phase cutoff")
        if task_id.startswith(("eval/DEV/", "eval/DIAGNOSTIC/", "eval/CALIBRATION/")):
            finish = evaluation_finish_at(root, task_id.split("/")[1])
            if dispatched >= finish - 900 or deadline > finish:
                raise ProtocolViolation("evaluation receipt exceeds frozen phase cutoff")


def pause_requested(root: Path) -> bool:
    request = root / "windows" / active_window(root)["window_id"] / "pause_request.json"
    if not request.exists():
        return False
    identifier = read_json(request)["request_id"]
    return not (root / "pause_consumed" / f"{identifier}.json").exists()


def dispatch_open(root: Path) -> bool:
    window = active_window(root)
    return (
        not pause_requested(root)
        and not (root / "windows" / window["window_id"] / "closing.json").exists()
        and time.time() < window["dispatch_stop_at"]
        and not (root / "windows" / window["window_id"] / "closure.json").exists()
    )


def require_dispatch(root: Path) -> None:
    if not dispatch_open(root):
        raise WindowPause("window dispatch closed")


def verify_historical_sources(root: Path) -> dict[str, str]:
    source = read_json(root / "source_manifest.json")
    commit = read_json(root / "local_backup.json")["local_commit"]
    changed = {}
    for name, expected in source["files"].items():
        actual = file_sha256(ROOT / name)
        if actual == expected:
            continue
        if name != "src/puerto_rico/server/app.py":
            raise ProtocolViolation(f"historical dependency changed: {name}")
        for ref, digest in (
            (commit, expected),
            ("1fec08a760caa8173735cfe3521646dce558cdd6", actual),
        ):
            safety.read_git_blob(
                ROOT,
                ref,
                name,
                digest,
                deadline_at=time.time() + 60,
                evidence_directory=RUN_ROOT / "admission_git_attempts",
            )
        changed[name] = actual
    return changed


def verify_inputs() -> tuple[dict[str, Any], PPOConfig, int]:
    from puerto_rico.rl.ppo import _config_from_payload
    from scripts.f39_assets import H_SHA
    from scripts.f39_inputs import verify_history

    history = verify_history()
    from scripts.f39_inputs import verify_original_checkout
    from scripts.f42_context import guard_file

    original_guard = guard_file(RUN_ROOT / "original_checkout_guard.json")
    verify_original_checkout(original_guard)
    historical_manifest = read_json(F35_ROOT / "manifest.json")
    historical_runtime = read_json(F35_ROOT / "source_manifest.json")["runtime"]
    if (
        historical_manifest["workers"] != 4
        or historical_manifest["torch_threads"] != 1
        or historical_runtime
        != {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": str(require_torch().__version__),
        }
    ):
        raise ProtocolViolation("historical resource/runtime basis differs")
    prior = read_json(F35_ROOT / "input_manifest.json")
    assets = {
        **prior["runtime_asset_hashes"],
        **history["additional_assets"],
        str(original_guard): file_sha256(original_guard),
    }
    assets[str(PARENT)] = H_SHA
    config_path = ASSET_ROOT / "configs/ppo_stage_f32.json"
    assets[str(config_path)] = file_sha256(config_path)
    from scripts.f42_context import engineering_root

    legacy_bindings = (
        engineering_root(ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart")
        / "legacy_test_sources.json"
    )
    if legacy_bindings.exists():
        assets[str(legacy_bindings)] = file_sha256(legacy_bindings)
    for path, digest in assets.items():
        if file_sha256(Path(path)) != digest:
            raise ProtocolViolation("historical runtime asset changed")
    payload = require_torch().load(PARENT, map_location="cpu", weights_only=False)
    config = _config_from_payload(payload["config"])
    if (
        payload["global_env_steps"] != PARENT_GLOBAL_STEPS
        or payload["update_count"] != INITIAL_UPDATES
    ):
        raise ProtocolViolation("H initial counters differ")
    from puerto_rico.rl.action_codec import ActionCodec
    from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
    from puerto_rico.rl.ppo import PPO_SCHEMA_VERSION

    expected_schema = {
        "ppo_schema_version": PPO_SCHEMA_VERSION,
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "ruleset_version": "basic-4p-v1",
    }
    if any(payload.get(k) != v for k, v in expected_schema.items()):
        raise ProtocolViolation("H checkpoint schema differs")
    optimizer = payload["optimizer_state"]
    parameter_ids = [p for group in optimizer["param_groups"] for p in group["params"]]
    if (
        len(parameter_ids) != len(set(parameter_ids))
        or set(parameter_ids) != set(optimizer["state"])
        or len(parameter_ids) != len(payload["model_state"])
    ):
        raise ProtocolViolation("H complete Adam parameter identity differs")
    model_tensors = list(payload["model_state"].values())
    for position, parameter_id in enumerate(parameter_ids):
        state = optimizer["state"][parameter_id]
        if (
            state["exp_avg"].shape != model_tensors[position].shape
            or state["exp_avg_sq"].shape != model_tensors[position].shape
        ):
            raise ProtocolViolation("H Adam moment shape differs")
        if (state["exp_avg_sq"] < 0).any():
            raise ProtocolViolation("H Adam second moment invalid")
    for _parameter, state in optimizer["state"].items():
        if set(state) != {"step", "exp_avg", "exp_avg_sq"} or any(
            not require_torch().isfinite(v).all() for v in state.values()
        ):
            raise ProtocolViolation("H Adam state incomplete/nonfinite")
        if state["step"].item() != 24524:
            raise ProtocolViolation("H Adam optimizer-step counter differs")
    objectives = {a: objective(a) for a in ("C", "K")}
    if (
        read_json(ROOT / "configs/stage_f40_objective.json") != objectives
        or read_json(ROOT / "configs/ppo_stage_f40.json")
        != config_for_model("s0C", config).to_dict()
    ):
        raise ProtocolViolation("F37 effective config/objective differs")
    return (
        {
            "protocol": PROTOCOL,
            "asset_root": str(ASSET_ROOT),
            "historical_inputs": prior["historical_inputs"],
            "runtime_asset_hashes": assets,
            "historical_result_bindings": history["bindings"],
            "reference_config_hash": sha256_json(config.to_dict()),
            "initial_models": {f"s{i}": history["H"] for i in range(3)},
            "curricula": {a: curriculum_identity(a) for a in ("C", "K")},
            "objectives": objectives,
        },
        config,
        INITIAL_UPDATES,
    )


def source_identity() -> dict[str, Any]:
    names = set(SOURCE_FILES)
    for folder in ("src", "scripts", "tests", "validation"):
        names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob("*.py"))
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "configs").glob("*.json"))
    names.update(
        p.relative_to(ROOT).as_posix() for p in (ROOT / "web/src").rglob("*") if p.is_file()
    )
    names.update(["pyproject.toml", "web/package.json", "web/package-lock.json"])
    return {
        "protocol": PROTOCOL,
        "files": {n: file_sha256(ROOT / n) for n in sorted(names)},
        "runtime": {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": str(require_torch().__version__),
        },
        "origin_source_sha256": file_sha256(F38_ROOT / "source_manifest.json"),
    }


def verify_source(root: Path) -> str:
    if read_json(root / "source_manifest.json") != source_identity():
        raise ProtocolViolation("F34 frozen execution source/runtime differs")
    return file_sha256(root / "source_manifest.json")


def runtime_inputs(root: Path) -> tuple[dict[str, Any], PPOConfig, int]:
    inputs = read_json(root / "input_manifest.json")
    context = read_json(root / "runtime_context.json")
    if context.get("protocol") != PROTOCOL or any(
        context[k] != file_sha256(root / name)
        for k, name in (
            ("manifest_hash", "manifest.json"),
            ("source_hash", "source_manifest.json"),
            ("input_hash", "input_manifest.json"),
        )
    ):
        raise ProtocolViolation("verified runtime context changed")
    from puerto_rico.rl.ppo import _config_from_payload

    parent = _config_from_payload(context["parent_config"])
    if sha256_json(parent.to_dict()) != inputs["reference_config_hash"]:
        raise ProtocolViolation("runtime parent config changed")
    if file_sha256(PARENT) != PARENT_SHA256:
        raise ProtocolViolation("parent checkpoint changed")
    if any(
        file_sha256(Path(path)) != digest for path, digest in inputs["runtime_asset_hashes"].items()
    ):
        raise ProtocolViolation("frozen pool asset changed")
    return inputs, parent, int(context["parent_updates"])


def build_verified_runtime_context(root: Path, parent: PPOConfig, updates: int) -> dict[str, Any]:
    inputs = read_json(root / "input_manifest.json")
    if file_sha256(PARENT) != PARENT_SHA256:
        raise ProtocolViolation("runtime reference hash differs")
    payload = require_torch().load(PARENT, map_location="cpu", weights_only=False)
    if (
        payload["update_count"] != TEACHER_UPDATES
        or payload["global_env_steps"] != TEACHER_GLOBAL_STEPS
    ):
        raise ProtocolViolation("runtime parent counters differ")
    if inputs["reference_config_hash"] != sha256_json(parent.to_dict()):
        raise ProtocolViolation("runtime parent config provenance differs")
    return {
        "protocol": PROTOCOL,
        "manifest_hash": file_sha256(root / "manifest.json"),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "source_hash": verify_source(root),
        "parent_config": parent.to_dict(),
        "parent_updates": updates,
    }


def freeze_input_and_source(root: Path) -> tuple[str, str]:
    inputs, parent, updates = verify_inputs()
    write_once(root / "input_manifest.json", inputs)
    write_once(root / "source_manifest.json", source_identity())
    write_once(root / "runtime_context.json", build_verified_runtime_context(root, parent, updates))
    return file_sha256(root / "input_manifest.json"), verify_source(root)


def protected_history_roots() -> tuple[Path, ...]:
    from scripts.f39_assets import ASSET_ROOT, F38_ROOT, PREVIOUS_ROOT

    old_failed = (
        Path("C:/Users/Lenovo/.codex/worktrees/f39-f41-retention-diagnostic") / ASSET_ROOT.name
    )
    return (
        *(
            ASSET_ROOT / "runs/ppo_baseline" / name
            for name in (
                "stage_f31_role_only_parent_anchor",
                "stage_f30r_role_weighted_parent_anchor",
                "stage_f32_frozen_state_rehearsal",
                "stage_f33_f35_curriculum_confirmation",
            )
        ),
        F38_ROOT,
        PREVIOUS_ROOT / "runs/engineering_validation/stage_f36_f38",
        old_failed / "runs",
        ASSET_ROOT / "runs/analysis/stage_f31_postprocess_repair_01",
    )


def verify_history_inventory(root: Path) -> dict[str, Any]:
    from scripts.f39_inputs import verify_original_checkout
    from scripts.f42_context import guard_file

    verify_original_checkout(guard_file(RUN_ROOT / "original_checkout_guard.json"))
    finish = active_window(root)["compute_finish_at"]
    if not (root / "PREPARATION_READY.json").exists():
        finish = min(
            finish, read_json(root / "implementation_window.json")["engineering_deadline_at"]
        )
    files = {}
    for previous in protected_history_roots():
        if not previous.is_dir():
            raise ProtocolViolation("protected history directory missing")
        for path in sorted(previous.rglob("*")):
            if path.is_file():
                check_deadline(finish)
                before = path.stat()
                digest = file_sha256(path)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ProtocolViolation("history changed while hashing")
                files[str(path)] = {
                    "sha256": digest,
                    "size": after.st_size,
                    "mtime_ns": after.st_mtime_ns,
                }
    check_deadline(finish)
    value = {"status": "PASS", "protocol": PROTOCOL, "files": files}
    write_once(root / "protected_inventory.json", value)
    return value


def allocate_seeds(root: Path, engineering_only: bool = False) -> dict[str, Any]:
    if os.getenv("F55_CONTEXT") is not None and not engineering_only:
        from scripts.f55_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F55_VALIDATION_STAGE"])
    if os.getenv("F54_CONTEXT") is not None and not engineering_only:
        from scripts.f54_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F54_VALIDATION_STAGE"])
    if os.getenv("F53_CONTEXT") is not None and not engineering_only:
        from scripts.f53_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F53_VALIDATION_STAGE"])
    if os.getenv("F52_CONTEXT") is not None and not engineering_only:
        from scripts.f52_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F52_VALIDATION_STAGE"])
    if os.getenv("F51_CONTEXT") is not None and not engineering_only:
        from scripts.f51_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F51_VALIDATION_STAGE"])
    if os.getenv("F50_CONTEXT") is not None and not engineering_only:
        from scripts.f50_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F50_VALIDATION_STAGE"])
    if os.getenv("F49_CONTEXT") is not None and not engineering_only:
        from scripts.f49_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F49_VALIDATION_STAGE"])
    if os.getenv("F48_CONTEXT") is not None and not engineering_only:
        from scripts.f48_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F48_VALIDATION_STAGE"])
    if os.getenv("F47_CONTEXT") is not None and not engineering_only:
        from scripts.f47_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F47_VALIDATION_STAGE"])
    if os.getenv("F46_CONTEXT") is not None and not engineering_only:
        from scripts.f46_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F46_VALIDATION_STAGE"])
    if os.getenv("F45_CONTEXT") is not None and not engineering_only:
        from scripts.f45_seeds import allocate_instrument

        return allocate_instrument(root, os.environ["F45_VALIDATION_STAGE"])
    from scripts.f39_assets import ASSET_ROOT

    historical = ASSET_ROOT / "runs/engineering_validation/stage_f21_v3/seed_history.json"
    evidence = read_json(historical)
    progressions = [tuple(map(int, x)) for x in evidence["progressions"]]
    values = set(map(int, evidence["values"]))
    paths = (
        set((ASSET_ROOT / "runs").rglob("seed_manifest.json"))
        | set((ROOT / "runs").rglob("seed_manifest.json"))
        | set(
            (
                Path("C:/Users/Lenovo/.codex/worktrees/f39-f41-retention-diagnostic")
                / ASSET_ROOT.name
                / "runs"
            ).rglob("seed_manifest.json")
        )
        | set(
            (
                Path("C:/Users/Lenovo/.codex/worktrees/f36-f38-h-continuation")
                / ASSET_ROOT.name
                / "runs"
            ).rglob("seed_manifest.json")
        )
    )
    hashes = {str(historical): file_sha256(historical)}
    for path in sorted(paths):
        if path.resolve() == (root / "seed_manifest.json").resolve():
            continue
        previous = read_json(path)
        hashes[str(path)] = file_sha256(path)
        for item in previous.get("namespaces", {}).values():
            triple = (int(item["base"]), int(item["stride"]), int(item["count"]))
            if triple[1] <= 0 or triple[2] <= 0:
                raise ProtocolViolation("unbounded historical seed scope")
            progressions.append(triple)
        reservation = previous.get("instrument_reservation")
        if reservation:
            progressions.append(tuple(map(int, reservation)))
    from scripts.f42_context import OLD_WORKSPACE, active

    if active() is not None:
        for previous_path in (OLD_WORKSPACE / "runs").rglob("seed_manifest.json"):
            previous = read_json(previous_path)
            hashes[str(previous_path)] = file_sha256(previous_path)
            progressions.extend(
                (int(item["base"]), int(item["stride"]), int(item["count"]))
                for item in previous.get("namespaces", {}).values()
            )
    specs = (
        [(f"TRAIN_s{i}", TARGET_SAMPLES + 4, SEED_STRIDE) for i in range(3)]
        + [(f"PILOT_s{i}", PILOT_SAMPLES + 4, SEED_STRIDE) for i in range(3)]
        + [(f"INSTRUMENT_s{i}", INSTRUMENT_COUNT, SEED_STRIDE) for i in range(3)]
        + [("CALIBRATION", 6, 1), ("DEV", 32, 1), ("DIAGNOSTIC", 16, 1), ("INSTRUMENT", 2, 1)]
    )
    if active() is not None and not engineering_only:
        specs = [(f"INSTRUMENT_s{i}", INSTRUMENT_COUNT, SEED_STRIDE) for i in range(3)] + [
            ("INSTRUMENT", 2, 1)
        ]
    if engineering_only:
        specs = [
            (f"{stage}_{kind}", count, 1)
            for stage in ("G1", "G5")
            for kind, count in (("RANDOM", 10), ("REPLAY", 2))
        ]
    allocated = {}
    for name, count, stride in specs:
        for base in range(480_000_000, 480_200_000):
            triple = (base, stride, count)
            if any(progression_intersects(*triple, *old) for old in progressions):
                continue
            if any(
                v >= base and (v - base) % stride == 0 and (v - base) // stride < count
                for v in values
            ):
                continue
            allocated[name] = {"base": base, "stride": stride, "count": count}
            progressions.append(triple)
            break
        else:
            raise ProtocolViolation("seed namespace exhausted")
    value = {
        "protocol": PROTOCOL,
        "namespaces": allocated,
        "historical_seed_hashes": hashes,
        "provenance": {"history_sha256": file_sha256(historical)},
        "pairing": "C_K_SHARE_WITHIN_REPLICATE_ONLY",
    }
    write_once(root / "seed_manifest.json", value)
    return value


def recovery_identity(root: Path, run_id: str, kind: str) -> RecoveryIdentity:
    manifest = validate_manifest(root)
    if run_id not in RUN_SPEC or kind not in {"INSTRUMENT", "PILOT", "FORMAL"}:
        raise ProtocolViolation("invalid runtime identity")
    if (kind == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter experiment")
    name = {
        "INSTRUMENT": "instrument_spec.json",
        "PILOT": "pilot_spec.json",
        "FORMAL": "frozen_plan.json",
    }[kind]
    plan = read_json(root / name)
    _inputs, parent, updates = runtime_inputs(root)
    spec = RUN_SPEC[run_id]
    prefix = "INSTRUMENT" if kind == "INSTRUMENT" else "PILOT" if kind == "PILOT" else "TRAIN"
    seed = read_json(root / "seed_manifest.json")["namespaces"][f"{prefix}_s{spec['replicate']}"][
        "base"
    ]
    identity = RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind=kind,
        run_id=run_id,
        arm=spec["arm"],
        replicate=spec["replicate"],
        parent_checkpoint_sha256=PARENT_SHA256,
        parent_global_steps=PARENT_GLOBAL_STEPS,
        parent_update_count=updates,
        target_samples=int(plan["target_samples"]),
        training_seed=int(seed),
        curriculum_hash=sha256_json(curriculum_identity(spec["arm"])),
        started_at=float(manifest["started_at"]),
        manifest_hash=file_sha256(root / "manifest.json"),
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        plan_hash=file_sha256(root / name),
        learning_rate=LEARNING_RATE,
        effective_config_hash=sha256_json(config_for_model(run_id, parent).to_dict()),
        optimizer_transition=OPTIMIZER_TRANSITION,
        objective_config_hash=sha256_json(objective(spec["arm"])),
        reference_checkpoint_sha256=PARENT_SHA256,
        reference_config_hash=sha256_json(parent.to_dict()),
        uniform_anchor_beta=float(spec["anchor_beta"]),
        numpy_version=np.__version__,
    )
    identity.validate()
    return identity


def validate_ready(root: Path) -> None:
    verify_preflight(root)
    plan = read_json(root / "frozen_plan.json")
    expected = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "manifest_hash": file_sha256(root / "manifest.json"),
        "target_samples": TARGET_SAMPLES,
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "plan_hash": file_sha256(root / "frozen_plan.json"),
        "missing": [],
    }
    if read_json(root / "READY_FOR_EXECUTION.json") != expected or plan.get("runs") != list(
        RUN_IDS
    ):
        raise ProtocolViolation("formal READY differs")
    if read_json(root / "budget.json").get("pilot_summary_sha256") != file_sha256(
        root / "pilot_summary.json"
    ):
        raise ProtocolViolation("frozen budget pilot identity differs")


def run_validation(root: Path, stage: str) -> dict[str, Any]:
    if stage not in {"G1", "G5"}:
        raise ValueError("unknown validation stage")
    commands, source = validation_commands(stage), source_identity()
    path = root / f"validation_{stage.lower()}.json"
    if path.exists():
        saved = read_json(path)
        if (
            saved.get("status") != "PASS"
            or saved.get("source") != source
            or [r["command"] for r in saved["results"]] != commands
            or any(r["exit_code"] != 0 for r in saved["results"])
        ):
            raise ProtocolViolation("cached validation differs")
        for row in saved["results"]:
            if file_sha256(Path(row["log_path"])) != row["log_sha256"]:
                raise ProtocolViolation("validation log evidence changed")
        return saved
    attempt_id = sha256_json({"source": source, "commands": commands})
    attempt_dir = root / "validation_attempts" / stage.lower() / attempt_id
    write_once(
        attempt_dir / "identity.json",
        {"attempt_id": attempt_id, "source": source, "commands": commands},
    )
    saved_attempt = attempt_dir / "result.json"
    if saved_attempt.exists():
        saved = read_json(saved_attempt)
        if (
            saved.get("status") != "PASS"
            or saved.get("source") != source
            or [row["command"] for row in saved["results"]] != commands
            or any(
                row["exit_code"] != 0 or file_sha256(Path(row["log_path"])) != row["log_sha256"]
                for row in saved["results"]
            )
        ):
            raise ProtocolViolation("committed validation attempt evidence differs")
        write_once(path, saved)
        return saved
    progress = attempt_dir / "progress.json"
    prior = read_json(progress) if progress.exists() else None
    if prior and (prior["source"] != source or prior["commands"] != commands):
        raise ProtocolViolation("validation attempt identity changed")
    results = list(prior["results"]) if prior else []
    for index, row in enumerate(results):
        if (
            row["command"] != commands[index]
            or row["exit_code"] != 0
            or file_sha256(Path(row["log_path"])) != row["log_sha256"]
        ):
            raise ProtocolViolation("partial validation evidence differs")
    for index in range(len(results), len(commands)):
        validation_finish = (
            min(
                active_window(root)["compute_finish_at"],
                read_json(root / "engineering_started.json")["started_at"] + 21600,
            )
            if stage == "G1" and (root / "engineering_started.json").exists()
            else (
                frozen_phase_schedule(root)["validation_finish_at"]
                if stage == "G5"
                else active_window(root)["compute_finish_at"]
            )
        )
        if pause_requested(root) or time.time() >= validation_finish:
            raise WindowPause("validation window closed")
        command = commands[index]
        # pytest deletes an existing basetemp on startup. Retain every attempt's
        # instrument checkpoints while keeping the canonical command cache key.
        execution_command = list(command)
        if len(command) >= 3 and command[1:3] == ["-m", "pytest"] and "--basetemp" in command:
            temp_index = command.index("--basetemp") + 1
            execution_command[temp_index] = (
                f"{command[temp_index]}_w{active_window(root)['window_id']}_{uuid.uuid4().hex}"
            )
        window = active_window(root)
        logfile = (
            root
            / "logs"
            / f"{stage.lower()}_{index:02d}_w{window['window_id']}_{uuid.uuid4().hex[:8]}.log"
        )
        logfile.parent.mkdir(parents=True, exist_ok=True)
        began = time.time()
        with logfile.open("wb") as stream:
            process = subprocess.Popen(
                execution_command,
                cwd=ROOT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env={
                    **os.environ,
                    "PYTHONUTF8": "1",
                    "PYTHONUNBUFFERED": "1",
                    "F41_PYTEST_EVIDENCE": str(logfile.with_suffix(".tests.jsonl")),
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": str(ROOT / "src"),
                },
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            register_direct_process(root, process, f"validation/{stage}/{index}")
            while process.poll() is None:
                register_descendants(root, process.pid)
                if time.time() >= validation_finish:
                    reap_registered(root, window["stop_at"])
                    process.wait(timeout=5)
                    attempt = {
                        "attempt_id": attempt_id,
                        "command": command,
                        "execution_command": execution_command,
                        "started_at": began,
                        "ended_at": time.time(),
                        "exit_code": process.returncode,
                        "log_path": str(logfile),
                        "reason": "WINDOW_COMPUTE_CUTOFF",
                        "window_id": window["window_id"],
                    }
                    write_once(
                        root / "validation_attempts" / f"{stage}_{index}_{uuid.uuid4().hex}.json",
                        attempt,
                    )
                    raise WindowPause("validation command incomplete at window end")
                time.sleep(0.2)
        row = {
            "attempt_id": attempt_id,
            "command": command,
            "execution_command": execution_command,
            "exit_code": process.returncode,
            "started_at": began,
            "ended_at": time.time(),
            "seconds": time.time() - began,
            "log_path": str(logfile),
            "log_sha256": file_sha256(logfile),
            "window_id": window["window_id"],
            "output_tail": logfile.read_text(encoding="utf-8", errors="replace")[-4000:],
        }
        if process.returncode != 0:
            write_once(
                root / "validation_attempts" / f"{stage}_{index}_{uuid.uuid4().hex}.json", row
            )
            raise EngineeringValidationFailure(
                f"{stage} validation failed: {row['output_tail'][-1500:]}"
            )
        results.append(row)
        atomic_json(progress, {"source": source, "commands": commands, "results": results})
        atomic_json(
            root / f"validation_{stage.lower()}_progress.json",
            {"attempt_id": attempt_id, "source": source, "commands": commands, "results": results},
        )
    result = {
        "status": "PASS",
        "stage": stage,
        "source": source,
        "results": results,
        "completed_at": utc_now(),
        "attempt_id": attempt_id,
    }
    write_once(attempt_dir / "result.json", result)
    write_once(path, result)
    return result


def preflight(root: Path = RUN_ROOT) -> dict[str, Any]:
    from scripts.f39_inputs import select_history

    verify_agent_configuration()
    validate_manifest(root)
    select_history(root)
    from scripts.f39_inputs import diagnose

    diagnose(root)
    verify_inputs()
    engineering = (
        ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart/engineering_seed_scope"
    )
    if not (engineering / "seed_manifest.json").exists():
        allocate_seeds(engineering, engineering_only=True)
    verify_history_inventory(root)
    run_validation(root, "G1")
    write_once(
        root / "integration_status.json",
        {
            "status": "PASS",
            "default_model": "F21_r0A",
            "optional_model": "F32_s0U",
            "h1_changed": False,
            "existing_sessions_compatible": True,
            "validation_g1_sha256": file_sha256(root / "validation_g1.json"),
        },
    )
    input_hash, source_hash = freeze_input_and_source(root)
    seeds = allocate_seeds(root)
    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "validation_sha256": file_sha256(root / "validation_g1.json"),
        "source_hash": source_hash,
        "input_hash": input_hash,
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "seed_namespaces": list(seeds["namespaces"]),
    }
    write_once(root / "PREPARATION_READY.json", value)
    return value


def verify_preflight(root: Path) -> dict[str, Any]:
    value = read_json(root / "PREPARATION_READY.json")
    if (
        value.get("status") != "PASS"
        or value.get("protocol") != PROTOCOL
        or value.get("source_hash") != verify_source(root)
        or value.get("input_hash") != file_sha256(root / "input_manifest.json")
        or value.get("seed_hash") != file_sha256(root / "seed_manifest.json")
        or value.get("validation_sha256") != file_sha256(root / "validation_g1.json")
    ):
        raise ProtocolViolation("preparation identity differs")
    run_validation(root, "G1")
    runtime_inputs(root)
    return value


def frozen_phase_schedule(root: Path) -> dict[str, Any]:
    """Verify real complete G1 timings and freeze this window's evaluation cutoff."""
    from scripts.f41_restart import schedule

    g1 = run_validation(root, "G1")
    value = schedule(root, g1)
    if (root / "budget.json").exists():
        write_once(root / "windows/0001/phase_schedule.json", value)
    return value


def evaluation_finish_at(root: Path, split: str) -> float:
    if split == "DIAGNOSTIC":
        return float(read_json(root / "diagnostic_schedule.json")["finish_at"])
    if split == "CALIBRATION":
        path = root / "pilot_schedule.json"
        return (
            float(read_json(path)["finish_at"])
            if path.exists()
            else float(frozen_phase_schedule(root)["evaluation_finish_at"])
        )
    if split == "INSTRUMENT":
        return float(active_window(root)["compute_finish_at"])
    schedule = read_json(root / "windows/0001/training_schedule.json")
    return float(schedule["dev_finish_at" if split == "DEV" else "confirm_finish_at"])


def _publish_owned_process(
    root: Path, child: safety.ProcessIdentity, owner: safety.ProcessIdentity, purpose: str
) -> dict[str, Any]:
    # Native ancestry or a retained direct-spawn handle was authenticated by the
    # caller. Persist that proof once; a natural exit must not revoke prior ownership.
    window = active_window(root)
    value = {
        "pid": child.pid,
        "created_at": native.unix_time(child),
        "created_ticks": child.created_ticks,
        "purpose": purpose,
        "owner_pid": owner.pid,
        "owner_created_ticks": owner.created_ticks,
        "window_id": window["window_id"],
    }
    _NATIVE_OWNED[(child.pid, native.unix_time(child))] = child
    path = (
        root
        / "windows"
        / window["window_id"]
        / "processes"
        / f"{child.pid}_{child.created_ticks}.json"
    )
    if path.exists():
        saved = read_json(path)
        if any(saved.get(k) != v for k, v in value.items() if k != "purpose"):
            raise ProtocolViolation("process registration identity conflict")
        return saved
    try:
        write_once(path, value)
    except ProtocolViolation:
        saved = read_json(path)
        if any(saved.get(k) != v for k, v in value.items() if k != "purpose"):
            raise
        return saved
    return value


def register_process(
    root: Path, pid: int, purpose: str, owner_pid: int | None = None
) -> dict[str, Any]:
    child = native.identity(pid)
    if owner_pid is None:
        launch = root / "controller_launch.json"
        owner_pid = int(read_json(launch)["pid"]) if launch.exists() else os.getpid()
    owner = native.identity(owner_pid)
    if child is None or owner is None:
        raise NeedsHandoff("process native identity unavailable")
    if child == owner and pid != os.getpid():
        caller = native.identity(os.getpid())
        if caller is None or native.descendants(caller).get(pid) != child:
            raise NeedsHandoff("external controller lacks a direct ancestry proof")
    if child != owner and native.descendants(owner).get(pid) != child:
        raise NeedsHandoff("process ownership cannot be authenticated")
    return _publish_owned_process(root, child, owner, purpose)


def register_direct_process(root: Path, process: Any, purpose: str) -> dict[str, Any]:
    owner = native.identity(os.getpid())
    ticks = native._ticks(native._kernel(), process._handle)
    if owner is None or ticks is None or ticks < owner.created_ticks:
        raise NeedsHandoff("direct process handle cannot be authenticated")
    return _publish_owned_process(root, safety.ProcessIdentity(process.pid, ticks), owner, purpose)


def registered(root: Path, window_id: str) -> list[dict[str, Any]]:
    return [read_json(p) for p in (root / "windows" / window_id / "processes").glob("*.json")]


def register_descendants(
    root: Path, parent: int, *, owner_pid: int | None = None
) -> dict[int, dict[str, Any]]:
    # The watchdog passes parent == owner and observes the whole controller.
    # A validation command must not acquire unrelated descendants of its host.
    owner = native.identity(os.getpid() if owner_pid is None else owner_pid)
    if owner is None:
        return {}
    window = active_window(root)
    if parent == owner.pid:
        selected = native.descendants(owner)
    else:
        command = native.identity(parent)
        if command is None:
            return {}  # Existing receipts still cover previously observed orphans.
        saved = next(
            (
                entry
                for entry in registered(root, window["window_id"])
                if entry["pid"] == parent and entry["created_ticks"] == command.created_ticks
            ),
            None,
        )
        if saved is None or (saved["owner_pid"], saved["owner_created_ticks"]) != (
            owner.pid,
            owner.created_ticks,
        ):
            raise NeedsHandoff("command subtree lacks matching native ownership receipt")
        try:
            snapshot = native.snapshot()
            owned = safety.authenticated_descendants(owner, snapshot, native.identity)
            if owned.get(parent) != command:
                return {}
            subtree = safety.authenticated_descendants(command, snapshot, native.identity)
            selected = {pid: item for pid, item in subtree.items() if owned.get(pid) == item}
        except safety.RuntimeEvidenceError:
            return {}  # A racing exit grants no new ownership; retry on the next poll.
    excluded = {
        read_json(p)["pid"]
        for p in (root / "windows" / window["window_id"] / "watchdogs").glob("*.json")
    }
    excluded.add(os.getpid())
    return {
        pid: _publish_owned_process(root, item, owner, "descendant")
        for pid, item in selected.items()
        if pid not in excluded
    }


def reap_registered(
    root: Path, deadline: float, owner_pid: int | None = None
) -> list[dict[str, Any]]:
    window = active_window(root)
    entries = [
        r
        for r in registered(root, window["window_id"])
        if owner_pid is None or r["owner_pid"] == owner_pid
    ]
    for row in reversed(entries):
        item = safety.ProcessIdentity(int(row["pid"]), int(row["created_ticks"]))
        if item.pid != os.getpid() and native.identity(item.pid) == item:
            native.terminate(item, deadline)
    return [
        r
        for r in entries
        if r["pid"] != os.getpid()
        and native.identity(r["pid"]) == safety.ProcessIdentity(r["pid"], r["created_ticks"])
    ]


def controller_exit_path(root: Path, pid: int, created: float, window_id: str) -> Path:
    return root / "windows" / window_id / "exits" / f"{pid}_{int(created * 1_000_000)}.json"


def record_controller_exit(
    root: Path, mode: str, outcome: str, result: Mapping[str, Any], artifacts: list[Path]
) -> dict[str, Any]:
    """A completed phase needs durable evidence before the controller releases its lock."""
    window = active_window(root)
    created = process_start(os.getpid())
    if created is None:
        raise NeedsHandoff("controller exit identity unavailable")
    verified = {}
    for path in artifacts:
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
            raise ProtocolViolation("controller exit evidence outside run root or missing")
        verified[resolved.relative_to(root.resolve()).as_posix()] = file_sha256(resolved)
    value = {
        "pid": os.getpid(),
        "created_at": created,
        "mode": mode,
        "outcome": outcome,
        "result": dict(result),
        "artifacts": verified,
        "window_id": window["window_id"],
        "window_hash": window_hash(root),
        "recorded_at": time.time(),
    }
    write_once(controller_exit_path(root, os.getpid(), created, window["window_id"]), value)
    return value


def verified_controller_exit(root: Path, pid: int, created: float, window_id: str) -> bool:
    """Authenticate phase-specific disk facts; a zero exit code alone is insufficient."""
    path = controller_exit_path(root, pid, created, window_id)
    if not path.exists():
        return False
    value = read_json(path)
    window_path = root / "windows" / window_id / "window.json"
    if (
        value.get("pid") != pid
        or value.get("created_at") != created
        or value.get("window_id") != window_id
        or value.get("window_hash") != file_sha256(window_path)
        or not isinstance(value.get("artifacts"), dict)
        or not value["artifacts"]
    ):
        return False
    for name, digest in value["artifacts"].items():
        artifact = (root / name).resolve()
        if (
            not artifact.is_relative_to(root.resolve())
            or not artifact.is_file()
            or file_sha256(artifact) != digest
        ):
            return False
    outcome, mode, result = value.get("outcome"), value.get("mode"), value.get("result", {})
    required = {
        "preflight": "PREPARATION_READY.json",
        "pilot": "READY_FOR_EXECUTION.json",
        "train": "training_summary.json",
        "evaluate": "evaluation_status.json",
        "summarize": "summary.json",
        "instrument": "instrument_result.json",
    }
    if outcome == "PASS_STAGE" and mode in required:
        name = required[mode]
        saved = read_json(root / name) if name in value["artifacts"] else {}
        return bool(saved) and (mode == "summarize" or saved.get("status") == "PASS")
    if outcome == "CHECKPOINT" and mode == "all":
        return (
            "final.json" in value["artifacts"]
            and read_json(root / "final.json").get("status") == "ENGINEERING_CHECKPOINT"
        )
    if outcome == "COMPLETE" and mode == "all":
        return (
            "final.json" in value["artifacts"]
            and read_json(root / "final.json").get("status") == "COMPLETE"
        )
    if outcome == "PAUSED":
        name = f"windows/{window_id}/pause_result.json"
        return name in value["artifacts"] and result.get("status") in {
            "PAUSED",
            "ENGINEERING_CHECKPOINT",
            "NEEDS_HANDOFF",
        }
    if outcome == "ERROR":
        return any(name.startswith("failures/") for name in value["artifacts"]) and result.get(
            "status"
        ) in {"ENGINEERING", "INVALID", "NEEDS_HANDOFF"}
    if mode == "engineering_command" and outcome in {"PASS_STAGE", "ENGINEERING_FAILURE"}:
        return (
            result.get("survivors") == []
            and type(result.get("exit_code")) is int
            and (outcome != "PASS_STAGE" or result["exit_code"] == 0)
        )
    return False


def watchdog(root: Path, controller_pid: int, controller_created: float, window_id: str) -> None:
    window = active_window(root)
    if window["window_id"] != window_id:
        raise ProtocolViolation("watchdog belongs to different window")
    seen: dict[int, float] = {}
    while True:
        alive = process_running(controller_pid, controller_created)
        if alive:
            for pid, row in register_descendants(
                root, controller_pid, owner_pid=controller_pid
            ).items():
                seen[pid] = row["created_at"]
        cutoff = float(window["watchdog_reap_at"])
        status_path = root / "execution_status.json"
        state = read_json(status_path) if status_path.exists() else {}
        phase = state.get("phase")
        if phase == "DIAGNOSTIC" and (root / "diagnostic_schedule.json").exists():
            cutoff = min(cutoff, float(read_json(root / "diagnostic_schedule.json")["finish_at"]))
        if phase in {"PILOT", "CALIBRATION"} and (root / "pilot_schedule.json").exists():
            trial = read_json(root / "pilot_schedule.json")
            cutoff = min(
                cutoff, float(trial["pilot_finish_at"] if phase == "PILOT" else trial["finish_at"])
            )
        schedule_path = root / "windows/0001/training_schedule.json"
        if schedule_path.exists():
            schedule = read_json(schedule_path)
            field = {
                "FORMAL_TRAINING": "training_finish_at",
                "DEV": "dev_finish_at",
                "G5": "validation_finish_at",
                "STATISTICS": "statistics_finish_at",
                "INDEPENDENT_AUDIT": "independent_audit_finish_at",
            }.get(str(phase))
            if field is not None:
                cutoff = min(cutoff, float(schedule[field]))
        hard = alive and time.time() >= cutoff
        if not alive or hard:
            survivors = reap_registered(root, window["stop_at"], controller_pid)
            if hard:
                terminate_registered(
                    controller_pid, controller_created, window["stop_at"], root=root
                )
            controller_alive = process_running(controller_pid, controller_created)
            if controller_alive:
                survivors.append({"pid": controller_pid, "created_at": controller_created})
            lock_path = root / "controller.lock"
            if not controller_alive and not survivors and lock_path.exists():
                locked = read_json(lock_path)
                if (
                    locked.get("pid") == controller_pid
                    and locked.get("created_at") == controller_created
                    and not any(
                        process_running(e["pid"], e["created_at"])
                        for e in registered(root, window_id)
                    )
                ):
                    lock_path.unlink()
            record = {
                "status": "HARD_STOP" if hard else "CONTROLLER_EXIT_CLEANUP",
                "ended_at": time.time(),
                "controller_pid": controller_pid,
                "controller_created": controller_created,
                "registered_descendants": {str(pid): stamp for pid, stamp in seen.items()},
                "survivors": survivors,
                "window_id": window_id,
            }
            normal = False
            if not hard:
                try:
                    normal = verified_controller_exit(
                        root, controller_pid, controller_created, window_id
                    )
                except (OSError, ValueError, KeyError, ProtocolViolation):
                    normal = False
            record["verified_normal_exit"] = normal
            write_once(
                root
                / "windows"
                / window_id
                / "cleanups"
                / f"{controller_pid}_{int(controller_created * 1_000_000)}.json",
                record,
            )
            if hard:
                write_once(root / "windows" / window_id / "HARD_STOP.json", record)
                atomic_json(
                    root / "execution_status.json",
                    {"status": "NEEDS_HANDOFF", "reason": "HARD_STOP", "window_id": window_id},
                )
            elif not normal:
                atomic_json(
                    root / "execution_status.json",
                    {
                        "status": "NEEDS_HANDOFF",
                        "reason": "UNEXPECTED_CONTROLLER_EXIT",
                        "window_id": window_id,
                        "controller_pid": controller_pid,
                        "controller_created": controller_created,
                        "learning_evidence_status": "NOT_ASSESSED",
                    },
                )
            state_path = root / "execution_status.json"
            state = read_json(state_path) if state_path.exists() else {}
            if (
                state.get("status")
                in {"PAUSED", "ENGINEERING_CHECKPOINT", "COMPLETE", "INVALID", "NEEDS_HANDOFF"}
                and not controller_alive
            ):
                all_survivors = [
                    e
                    for e in registered(root, window_id)
                    if process_running(e["pid"], e["created_at"])
                ]
                safe = not all_survivors and not (root / "controller.lock").exists()
                if safe:
                    write_once(
                        root / "windows" / window_id / "closure.json",
                        {
                            "window_id": window_id,
                            "window_hash": file_sha256(
                                root / "windows" / window_id / "window.json"
                            ),
                            "ended_at": time.time(),
                            "safe_to_sleep": True,
                            "survivors": [],
                            "execution_status_hash": file_sha256(state_path),
                            "window_result_sha256": file_sha256(
                                root / "windows" / window_id / "pause_result.json"
                            )
                            if (root / "windows" / window_id / "pause_result.json").exists()
                            else None,
                            "status": state["status"],
                            "registered_processes": len(registered(root, window_id)),
                            "lock_released": True,
                        },
                    )
            return
        time.sleep(0.5)


def start_watchdog(root: Path, *, persist_launch: bool = True) -> subprocess.Popen[Any]:
    created = process_start(os.getpid())
    if created is None:
        raise NeedsHandoff("controller process identity unavailable")
    window = active_window(root)
    directory = root / "windows" / window["window_id"]
    controller_identity = native.identity(os.getpid())
    if controller_identity is None:
        raise NeedsHandoff("controller native identity unavailable")
    launch = {
        "pid": os.getpid(),
        "created_at": created,
        "created_ticks": controller_identity.created_ticks,
        "command": sys.argv,
        "window_id": window["window_id"],
        "started_at": time.time(),
    }
    if persist_launch:
        atomic_json(root / "controller_launch.json", launch)
    write_once(directory / "launches" / f"{os.getpid()}_{int(created * 1_000_000)}.json", launch)
    process = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__)),
            "--mode",
            "watchdog",
            "--root",
            str(root),
            "--controller-pid",
            str(os.getpid()),
            "--controller-created",
            str(created),
            "--window-id",
            window["window_id"],
        ],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=(directory / f"watchdog_{os.getpid()}.stderr.log").open("wb"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    watchdog_created = process_start(process.pid)
    watchdog_identity = native.identity(process.pid)
    if watchdog_created is None or watchdog_identity is None:
        raise NeedsHandoff("watchdog creation identity unavailable")
    write_once(
        directory / "watchdogs" / f"{process.pid}_{int(watchdog_created * 1_000_000)}.json",
        {
            "pid": process.pid,
            "created_at": watchdog_created,
            "controller_pid": os.getpid(),
            "created_ticks": watchdog_identity.created_ticks,
            "owner_created_ticks": controller_identity.created_ticks,
        },
    )
    return process


def ensure_window(root: Path, stop_at: float | None, resume: bool) -> None:
    if resume:
        from scripts.f41_resume import resume_same_window

        resume_same_window(root)
        return
    if not (root / "manifest.json").exists():
        bootstrap = read_json(root / "implementation_window.json")
        started, deadline = float(bootstrap["T0"]), float(bootstrap["deadline_at"])
        if deadline != DEADLINE_AT or (stop_at is not None and stop_at != deadline):
            raise ProtocolViolation("immutable absolute deadline differs")
        write_once(root / "engineering_started.json", {"started_at": started})
        write_once(root / "manifest.json", {**experiment_spec(), "started_at": started})
        write_once(
            root / "windows/0001/window.json",
            {
                **execution_window(started, deadline),
                "window_id": "0001",
                "manifest_hash": file_sha256(root / "manifest.json"),
                "previous_closure_sha256": None,
                "authorization": "explicit independent diagnostic restart Prompt84",
            },
        )
        write_once(root / "active_window.json", {"window_id": "0001"})
    window = active_window(root)
    if stop_at is not None and stop_at != window["stop_at"]:
        raise ProtocolViolation("cannot change deadline")
    state = (
        read_json(root / "execution_status.json")
        if (root / "execution_status.json").exists()
        else {}
    )
    if (
        state.get("status") in {"INVALID", "NEEDS_HANDOFF", "PAUSED", "ENGINEERING_CHECKPOINT"}
        or (root / "windows/0001/closure.json").exists()
    ):
        raise NeedsHandoff("closed F36-F38 execution cannot relaunch")


def freeze_plan_and_ready(root: Path, pilot: Mapping[str, Any]) -> dict[str, Any]:
    path = root / "budget.json"
    if path.exists():
        saved = read_json(path)
        if saved["pilot_summary_sha256"] != file_sha256(root / "pilot_summary.json"):
            raise ProtocolViolation("budget input changed")
        validate_ready(root)
        return saved
    estimates = pilot["evaluation_estimates"]["DEV"]
    history = read_json(root / "historical_selection.json")
    train = max(float(pilot["pilot_cycle_seconds"]) * 8, history["historical_training_seconds"])
    g1 = sum(float(r["seconds"]) for r in read_json(root / "validation_g1.json")["results"])
    from scripts.stage_f39_f41 import required_seconds

    required = (
        required_seconds(
            float(pilot["pilot_cycle_seconds"]),
            history["historical_training_seconds"],
            estimates,
            [],
            g1,
        )
        if not pilot.get("training_trial_skipped")
        else active_window(root)["production_finish_at"] - time.time() + 1
    )
    fits = (
        not pilot.get("training_trial_skipped")
        and time.time() + required <= active_window(root)["production_finish_at"]
    )
    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "decision": {
            "estimated_train_seconds": train,
            "estimated_dev_seconds": max(estimates),
            "g5_seconds": max(9000, 1.25 * g1),
            "safety_factor": 1.25,
        },
        "branch": "TRAIN_DEV_EXPLORATORY" if fits else "DIAGNOSTIC_ONLY",
        "fits": bool(fits),
        "required_seconds": required,
        "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
        "decided_at": time.time(),
    }
    write_once(path, value)
    plan = {
        "protocol": PROTOCOL,
        "run_kind": "FORMAL",
        "target_samples": TARGET_SAMPLES,
        "manifest_hash": file_sha256(root / "manifest.json"),
        "pilot_summary_sha256": value["pilot_summary_sha256"],
        "budget_sha256": file_sha256(path),
        "diagnostic_result_sha256": file_sha256(root / "diagnostic_result.json"),
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "runs": list(RUN_IDS),
        "waves": [list(w) for w in WAVES],
        "segment_samples": SEGMENT_SAMPLES,
        "branch": value["branch"],
    }
    write_once(root / "frozen_plan.json", plan)
    write_once(
        root / "READY_FOR_EXECUTION.json",
        {
            "status": "PASS",
            "protocol": PROTOCOL,
            "manifest_hash": plan["manifest_hash"],
            "target_samples": TARGET_SAMPLES,
            "source_hash": plan["source_hash"],
            "input_hash": plan["input_hash"],
            "seed_hash": plan["seed_hash"],
            "plan_hash": file_sha256(root / "frozen_plan.json"),
            "missing": [],
        },
    )
    validate_ready(root)
    return value


def run_pilot_and_calibration(root: Path, workers: int) -> dict[str, Any]:
    from scripts.f41_restart import guard_root_stage

    guard_root_stage(root, "PILOT")
    from scripts import evaluate_stage_f41 as evaluation

    summary = root / "pilot_summary.json"
    if summary.exists():
        value = read_json(summary)
        if value["source_hash"] != verify_source(root):
            raise ProtocolViolation("Pilot source changed")
        if not value["training_trial_skipped"]:
            evaluation.verify_finished_evaluation(root, "CALIBRATION")
        return value
    g1 = sum(float(r["seconds"]) for r in read_json(root / "validation_g1.json")["results"])
    from scripts.stage_f39_f41 import required_seconds

    provisional = (
        required_seconds(1195.714316368103, 9565.714530944825, [25445.180819200352] * 3, [], g1)
        + 3600
        + 5400
    )
    if time.time() + provisional > active_window(root)["production_finish_at"]:
        write_once(
            root / "pilot_admission.json",
            {
                "decision": "SKIP_TRAINING",
                "reason": "COMPLETE_CHAIN_PROVISIONAL_BUDGET",
                "at": time.time(),
                "required_seconds": provisional,
            },
        )
        value = {
            "status": "PASS",
            "training_trial_skipped": True,
            "pilot_cycle_seconds": 0.0,
            "waves": [],
            "calibration": None,
            "evaluation_estimates": {"DEV": [25445.180819200352] * 3},
            "source_hash": verify_source(root),
            "seed_hash": file_sha256(root / "seed_manifest.json"),
        }
        write_once(summary, value)
        return value
    write_once(
        root / "pilot_admission.json",
        {"decision": "RUN_PILOT", "at": time.time(), "required_seconds": provisional},
    )
    now = time.time()
    pilot_finish = min(now + 3600, frozen_phase_schedule(root)["evaluation_finish_at"])
    write_once(
        root / "pilot_schedule.json",
        {
            "pilot_started_at": now,
            "pilot_finish_at": pilot_finish,
            "finish_at": min(
                pilot_finish + 5400, frozen_phase_schedule(root)["evaluation_finish_at"]
            ),
            "dispatch_stop_at": pilot_finish - 900,
        },
    )
    mark_phase(root, "PILOT")
    write_once(
        root / "pilot_spec.json",
        {
            "protocol": PROTOCOL,
            "run_kind": "PILOT",
            "target_samples": PILOT_SAMPLES,
            "diagnostic_result_sha256": file_sha256(root / "diagnostic_result.json"),
            "source_hash": verify_source(root),
            "input_hash": file_sha256(root / "input_manifest.json"),
            "seed_hash": file_sha256(root / "seed_manifest.json"),
        },
    )
    waves = []
    for wave in WAVES:
        value = run_training_wave(root, wave, PILOT_SAMPLES, "PILOT", pilot_finish)
        waves.append(value)
        if value["status"] != "PASS":
            raise WindowPause("Pilot incomplete after bounded drain")
    cycle = pilot_cycle_seconds(waves)
    mark_phase(root, "CALIBRATION")
    evaluation.freeze_tasks(root, "CALIBRATION")
    cal_finish = min(time.time() + 5400, read_json(root / "pilot_schedule.json")["finish_at"])
    result = evaluation.run_evaluation(root, "CALIBRATION", workers, cal_finish)
    if result["status"] != "PASS":
        raise WindowPause("CAL incomplete after bounded drain")
    value = {
        "status": "PASS",
        "training_trial_skipped": False,
        "pilot_cycle_seconds": cycle,
        "waves": waves,
        "calibration": result,
        "evaluation_estimates": evaluation.calibration_estimates(root),
        "source_hash": verify_source(root),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
    }
    write_once(summary, value)
    return value


def freeze_training_schedule(root: Path) -> dict[str, Any]:
    path = root / "windows/0001/training_schedule.json"
    budget = read_json(root / "budget.json")
    if path.exists():
        value = read_json(path)
        if value["budget_hash"] != file_sha256(root / "budget.json") or value[
            "window_hash"
        ] != window_hash(root):
            raise ProtocolViolation("frozen schedule binding changed")
        return value
    decision = budget["decision"]
    start = budget["decided_at"]
    train_finish = start + 1.25 * decision["estimated_train_seconds"] + 900
    dev_finish = train_finish + 1.25 * decision["estimated_dev_seconds"] + 900
    validation_finish = dev_finish + decision["g5_seconds"]
    statistics_finish = validation_finish + 3600
    audit_finish = statistics_finish + 5400
    value = {
        "window_hash": window_hash(root),
        "budget_hash": file_sha256(root / "budget.json"),
        "training_finish_at": train_finish,
        "training_dispatch_stop_at": train_finish - 900,
        "dev_finish_at": dev_finish,
        "dev_dispatch_stop_at": dev_finish - 900,
        "validation_finish_at": min(
            validation_finish, active_window(root)["production_finish_at"] - 3600
        ),
        "statistics_finish_at": min(statistics_finish, active_window(root)["production_finish_at"]),
        "independent_audit_finish_at": min(audit_finish, active_window(root)["compute_finish_at"]),
        "fits": budget["fits"],
        "branch": budget["branch"],
    }
    if budget["fits"] and audit_finish + 900 > active_window(root)["production_finish_at"]:
        raise ProtocolViolation("full forward schedule does not fit")
    write_once(path, value)
    return value


def run_formal_training(root: Path) -> dict[str, Any]:
    from scripts.f41_restart import guard_root_stage

    guard_root_stage(root, "FORMAL_TRAINING")
    validate_ready(root)
    if not freeze_training_schedule(root)["fits"]:
        raise WindowPause("fixed complete experiment does not fit frozen window")
    mark_phase(root, "FORMAL_TRAINING")
    plan_hash = file_sha256(root / "frozen_plan.json")
    stores = {
        r: GenerationStore(root / "formal" / r, recovery_identity(root, r, "FORMAL"))
        for r in RUN_IDS
    }
    levels = []
    for level in range(SEGMENT_SAMPLES, TARGET_SAMPLES + 1, SEGMENT_SAMPLES):
        path = root / "barriers" / f"segment_{level:09d}.json"
        cursors = {r: s.committed_samples() for r, s in stores.items()}
        hashes = {
            r: file_sha256(s.receipt_path(level // 2048))
            for r, s in stores.items()
            if cursors[r] >= level
        }
        if path.exists():
            saved = read_json(path)
            if (
                saved.get("protocol") != PROTOCOL
                or saved.get("plan_sha256") != plan_hash
                or saved.get("cursors") != dict.fromkeys(RUN_IDS, level)
                or saved.get("receipt_hashes") != hashes
            ):
                raise ProtocolViolation("historical fairness barrier differs")
            levels.append(level)
            continue
        if next_barrier(TARGET_SAMPLES, cursors, levels) != level:
            raise ProtocolViolation("incorrect next fairness barrier")
        for wave in WAVES:
            if (
                time.time()
                >= read_json(
                    root / "windows" / active_window(root)["window_id"] / "training_schedule.json"
                )["training_dispatch_stop_at"]
            ):
                raise WindowPause("formal dispatch cutoff")
            require_dispatch(root)
            result = run_training_wave(
                root,
                wave,
                level,
                "FORMAL",
                read_json(
                    root / "windows" / active_window(root)["window_id"] / "training_schedule.json"
                )["training_finish_at"],
            )
            if result["status"] != "PASS":
                raise WindowPause("formal training paused after safe drain")
        cursors = {r: s.committed_samples() for r, s in stores.items()}
        if set(cursors.values()) != {level}:
            raise ProtocolViolation("ten-run exact barrier failed")
        write_once(
            path,
            {
                "status": "PASS",
                "protocol": PROTOCOL,
                "plan_sha256": plan_hash,
                "cursors": cursors,
                "receipt_hashes": {
                    r: file_sha256(s.receipt_path(level // 2048)) for r, s in stores.items()
                },
                "committed_at": time.time(),
            },
        )
        levels.append(level)
    endpoints = {}
    for run_id, store in stores.items():
        store.reconcile()
        pointer = store.pointer()
        if pointer is None or pointer["current"]["added_samples"] != TARGET_SAMPLES:
            raise ProtocolViolation("endpoint incomplete")
        path = store.run_dir / f"milestone_{TARGET_SAMPLES:09d}.pt"
        if file_sha256(path) != pointer["current"]["sha256"]:
            raise ProtocolViolation("endpoint milestone differs")
        stage = require_torch().load(path, map_location="cpu", weights_only=False)[
            "stage_f24_state"
        ]
        distribution = stage["collector_state"]["distribution"]
        samples = {k: v["sample_count"] for k, v in distribution["buckets"].items()}
        evidence = validate_distribution(samples, str(RUN_SPEC[run_id]["arm"]))
        endpoints[run_id] = {
            "path": str(path),
            "sha256": file_sha256(path),
            "added_samples": TARGET_SAMPLES,
            "updates": TARGET_SAMPLES // SAMPLES_PER_UPDATE,
            "curriculum": evidence,
            "completed_games": stage["telemetry"]["completed_games"],
            "role_samples": stage["telemetry"]["role_samples"],
        }
    write_once(root / "endpoint_models.json", endpoints)
    value = {"status": "PASS", "target_samples": TARGET_SAMPLES, "endpoints": endpoints}
    write_once(root / "training_summary.json", value)
    return value


def progress_snapshot(root: Path) -> dict[str, Any]:
    cursors: dict[str, dict[str, int]] = {kind: {} for kind in ("PILOT", "FORMAL")}
    for kind in cursors:
        for run_id in RUN_IDS:
            path = root / kind.lower() / run_id / "latest.json"
            if path.exists():
                store = GenerationStore(path.parent, recovery_identity(root, run_id, kind))
                store.reconcile()
                cursors[kind][run_id] = store.committed_samples()
            else:
                cursors[kind][run_id] = 0
    return {
        "cursors": cursors,
        "calibration": read_json(root / "calibration_progress.json")
        if (root / "calibration_progress.json").exists()
        else {"complete": 0, "total": 840},
        "evaluation": read_json(root / "evaluation_progress.json")
        if (root / "evaluation_progress.json").exists()
        else {"complete": 0, "total": 28224},
        "barriers": [p.name for p in (root / "barriers").glob("*.json")],
    }


def finish_pause(root: Path, reason: str) -> dict[str, Any]:
    window = active_window(root)
    directory = root / "windows" / window["window_id"]
    previous = directory / "pause_result.json"
    if previous.exists():
        saved = read_json(previous)
        if saved["reason"] != reason or saved["window_id"] != window["window_id"]:
            raise ProtocolViolation("pause identity/reason changed")
        if reap_registered(root, window["stop_at"], os.getpid()):
            raise NeedsHandoff("repeat close still has owned survivors")
        return saved
    write_once(directory / "closing.json", {"window_id": window["window_id"], "reason": reason})
    atomic_json(
        root / "execution_status.json", {"status": "CLOSING", "window_id": window["window_id"]}
    )

    def cleanup(deadline: float) -> list[safety.ProcessIdentity]:
        return [
            safety.ProcessIdentity(r["pid"], r["created_ticks"])
            for r in reap_registered(root, deadline, os.getpid())
        ]

    def release() -> None:
        lock = root / "controller.lock"
        if lock.exists():
            saved = read_json(lock)
            current = native.identity(os.getpid())
            if (
                current is None
                or saved["pid"] != os.getpid()
                or saved.get("created_ticks") != current.created_ticks
            ):
                raise NeedsHandoff("lock belongs to another controller")
            lock.unlink()

    value = safety.finalize_pause(
        directory / "drain_result.json",
        window_identity={
            "manifest_hash": file_sha256(root / "manifest.json"),
            "window_hash": window_hash(root),
            "window_id": window["window_id"],
        },
        reason=reason,
        deadline_at=window["stop_at"],
        cleanup=cleanup,
        snapshot=lambda deadline: progress_snapshot(root),
        release_lock=release,
        verify_closed=lambda: (
            not reap_registered(root, time.time(), os.getpid())
            and not (root / "controller.lock").exists()
        ),
    )
    # Controller is still alive: only an independent post-exit supervisor can
    # publish whole-window safe_to_sleep. Rename the component's local result.
    value["children_drained"] = value.pop("safe_to_sleep")
    value.update(
        window_id=window["window_id"],
        at=time.time(),
        learning_evidence_status="NOT_ASSESSED",
        promotion_status="NOT_AUTHORIZED",
    )
    if value["status"] == "PAUSED" and not (root / "PREPARATION_READY.json").exists():
        value["status"] = "ENGINEERING_CHECKPOINT"
    write_once(directory / "pause_result.json", value)
    atomic_json(root / "execution_status.json", value)
    if pause_requested(root):
        request = read_json(directory / "pause_request.json")
        write_once(
            root / "pause_consumed" / f"{request['request_id']}.json",
            {"request_id": request["request_id"], "window_id": window["window_id"]},
        )
    return value


def save_window_budget(root: Path) -> dict[str, Any]:
    frozen_phase_schedule(root)
    value = {
        "window_hash": window_hash(root),
        "deadline_at": active_window(root)["stop_at"],
        "phase_schedule_sha256": file_sha256(root / "windows/0001/phase_schedule.json"),
    }
    path = root / "windows/0001/budget.json"
    write_once(path, value)
    return value


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    if not (root / "manifest.json").exists():
        return {"status": "NOT_STARTED", "protocol": PROTOCOL}
    manifest = validate_manifest(root)
    value = (
        read_json(root / "execution_status.json")
        if (root / "execution_status.json").exists()
        else {"status": "ENGINEERING"}
    )
    return {
        **value,
        "protocol": PROTOCOL,
        "started_at": manifest["started_at"],
        "window": active_window(root),
        "controller": read_json(root / "controller.lock")
        if (root / "controller.lock").exists()
        else None,
    }


def mark_phase(root: Path, phase: str) -> None:
    from scripts.f41_restart import guard_root_stage

    guard_root_stage(root, phase)
    began = time.time()
    write_once(
        root / "phase_history" / f"{uuid.uuid4().hex}.json", {"phase": phase, "started_at": began}
    )
    atomic_json(
        root / "execution_status.json",
        {
            "status": "RUNNING",
            "phase": phase,
            "window_id": active_window(root)["window_id"],
            "at": began,
        },
    )


def request_pause(root: Path) -> dict[str, Any]:
    validate_manifest(root)
    value = {"request_id": uuid.uuid4().hex, "requested_at": time.time()}
    path = root / "windows" / active_window(root)["window_id"] / "pause_request.json"
    if path.exists():
        return {"status": "REQUESTED", **read_json(path)}
    try:
        write_once(path, value)
    except ProtocolViolation:
        value = read_json(path)
    return {
        "status": "REQUESTED",
        **value,
        "message": "等待当前完整任务及进程回收；尚未确认可合盖。",
    }


def guard_execution_mode(root: Path, mode: str) -> None:
    if mode == "preflight":
        return
    verify_preflight(root)
    verify_local_commit(root)
    if mode != "all":
        raise ProtocolViolation("production is only dispatched through the complete all chain")


def run_all(root: Path, workers: int) -> dict[str, Any]:
    from scripts.f41_restart import execute

    return execute(root, workers)


def verify_complete_delivery(root: Path) -> dict[str, Any]:
    from scripts.f41_restart_delivery import verify_scientific_delivery

    return verify_scientific_delivery(root)


def wait_previous_controller_cleanup(root: Path) -> None:
    """A normal phase handoff waits for the previous independent supervisor."""
    launch_path = root / "controller_launch.json"
    if not launch_path.exists():
        return
    launch = read_json(launch_path)
    if launch.get("window_id") != active_window(root)["window_id"]:
        return
    pid, created = int(launch["pid"]), float(launch["created_at"])
    if process_running(pid, created):
        raise NeedsHandoff("another controller remains alive")
    cleanup = (
        root
        / "windows"
        / launch["window_id"]
        / "cleanups"
        / f"{pid}_{int(created * 1_000_000)}.json"
    )
    finish = min(time.time() + 10, float(active_window(root)["compute_finish_at"]))
    while not cleanup.exists() and time.time() < finish:
        time.sleep(0.1)
    if not cleanup.exists() or not read_json(cleanup).get("verified_normal_exit"):
        raise NeedsHandoff("previous controller lacks a verified normal exit")
    if read_json(cleanup).get("survivors"):
        raise NeedsHandoff("previous controller cleanup has survivors")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        required=True,
        choices=(
            "preflight",
            "pause",
            "status",
            "all",
            "watchdog",
            "deliver",
        ),
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--root", type=Path, default=RUN_ROOT)
    parser.add_argument("--stop-at")
    parser.add_argument("--resume-paused", action="store_true")
    parser.add_argument("--preflight-attempt", type=int, choices=(1, 2), default=1)
    parser.add_argument("--controller-pid", type=int)
    parser.add_argument("--controller-created", type=float)
    parser.add_argument("--window-id")
    args = parser.parse_args()
    root = args.root.resolve()
    from scripts.f42_context import active, guard_instrument

    if (
        os.getenv("F44_CONTEXT") is not None
        or os.getenv("F43_CONTEXT") is not None
        or os.getenv("F42_CONTEXT") is not None
        or active() is not None
        or (
            ROOT
            / (
                "runs/evaluation/stage_f44_fresh_seed_retention_replication/"
                "implementation_window.json"
            )
        ).exists()
        or (
            ROOT
            / (
                "runs/evaluation/stage_f43_fresh_seed_retention_replication/"
                "implementation_window.json"
            )
        ).exists()
        or (
            ROOT
            / "runs/offline_analysis/stage_f42_offline_retention_audit/implementation_window.json"
        ).exists()
    ):
        if args.mode != "watchdog":
            raise ProtocolViolation("F42 refuses inherited production/controller entrypoints")
        guard_instrument(root, "INSTRUMENT")
    if args.mode == "deliver":
        from scripts.f41_delivery import deliver

        print(json.dumps(deliver(root), ensure_ascii=False))
        return 0
    if args.mode == "status":
        print(json.dumps(status(root), ensure_ascii=False))
        return 0
    if args.mode == "pause":
        print(json.dumps(request_pause(root), ensure_ascii=False))
        return 0
    if args.mode == "watchdog":
        watchdog(root, args.controller_pid, args.controller_created, args.window_id)
        return 0
    verify_agent_configuration()
    if args.workers != 4:
        parser.error("F34 requires exactly four workers")
    if (root / "final.json").exists():
        if args.mode != "all":
            raise NeedsHandoff("completed experiment only allows read-only all verification")
        print(json.dumps(verify_complete_delivery(root), ensure_ascii=False))
        return 0
    from datetime import datetime

    parsed = datetime.fromisoformat(args.stop_at) if args.stop_at else None
    if parsed is not None and parsed.tzinfo is None:
        parser.error("--stop-at requires an explicit UTC offset")
    stop = parsed.timestamp() if parsed else None
    root.mkdir(parents=True, exist_ok=True)
    ensure_window(root, stop, args.resume_paused)
    wait_previous_controller_cleanup(root)
    if root == RUN_ROOT:
        from scripts.training_window_safety import (
            bind_window,
            claim_launch,
            claim_preflight_attempt,
        )

        binding = bind_window(root)
        if args.mode == "preflight" and not (root / "PREPARATION_READY.json").exists():
            retry_path = binding.directory / "retry_admission.json"
            retry = read_json(retry_path) if args.preflight_attempt == 2 else None
            claim_preflight_attempt(binding, args.preflight_attempt, retry)
        elif args.mode == "all" and not args.resume_paused:
            claim_launch(binding, "all")
    with exclusive_controller_lock(root):
        start_watchdog(root)
        try:
            guard_execution_mode(root, args.mode)
            atomic_json(
                root / "execution_status.json",
                {
                    "status": "ENGINEERING" if args.mode == "preflight" else "RUNNING",
                    "phase": args.mode.upper(),
                    "window_id": active_window(root)["window_id"],
                    "at": time.time(),
                },
            )
            if args.mode != "preflight":
                from scripts.f41_restart import freeze_budget

                freeze_budget(root)
                save_window_budget(root)
            if args.mode == "preflight":
                result = preflight(root)
            elif args.mode == "all":
                result = run_all(root, args.workers)
            elif args.mode == "pilot":
                result = run_pilot_and_calibration(root, args.workers)
                freeze_plan_and_ready(root, result)
            elif args.mode == "train":
                result = run_formal_training(root)
            else:
                from scripts import evaluate_stage_f41 as evaluation

                if args.mode == "evaluate":
                    require_dispatch(root)
                    evaluation.freeze_tasks(root, "EVALUATION")
                    result = evaluation.run_evaluation(
                        root, "EVALUATION", args.workers, evaluation_finish_at(root, "EVALUATION")
                    )
                    if result["status"] != "PASS":
                        raise WindowPause("evaluation safely drained")
                else:
                    run_validation(root, "G5")
                    result = evaluation.summarize_complete(root)
                    write_once(root / "summary.json", result)
            artifact = {
                "preflight": "PREPARATION_READY.json",
                "pilot": "READY_FOR_EXECUTION.json",
                "train": "training_summary.json",
                "evaluate": "evaluation_status.json",
                "summarize": "summary.json",
                "all": "final.json",
            }[args.mode]
            record_controller_exit(
                root,
                args.mode,
                ("COMPLETE" if result.get("status") == "COMPLETE" else "CHECKPOINT")
                if args.mode == "all"
                else "PASS_STAGE",
                result,
                [root / artifact],
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0
        except WindowPause:
            try:
                result = finish_pause(
                    root, "USER_REQUEST" if pause_requested(root) else "WINDOW_END"
                )
            except BaseException as error:
                failed = {
                    "status": "NEEDS_HANDOFF",
                    "window_id": active_window(root)["window_id"],
                    "at": time.time(),
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "traceback": traceback.format_exc(),
                    "learning_evidence_status": "NOT_ASSESSED",
                }
                failure_path = root / "failures" / f"pause_{uuid.uuid4().hex}.json"
                write_once(failure_path, failed)
                atomic_json(root / "execution_status.json", failed)
                record_controller_exit(root, args.mode, "ERROR", failed, [failure_path])
                raise
            record_controller_exit(
                root,
                args.mode,
                "PAUSED",
                result,
                [root / "windows" / active_window(root)["window_id"] / "pause_result.json"],
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0
        except BaseException as error:
            category = (
                "INVALID"
                if isinstance(error, (ProtocolViolation, FloatingPointError, ValueError))
                else "NEEDS_HANDOFF"
            )
            record = {
                "status": "ENGINEERING"
                if args.mode == "preflight" and isinstance(error, EngineeringValidationFailure)
                else category,
                "at": time.time(),
                "window_id": active_window(root)["window_id"],
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
                "learning_evidence_status": "NOT_ASSESSED",
            }
            failure_path = root / "failures" / f"{uuid.uuid4().hex}.json"
            write_once(failure_path, record)
            atomic_json(root / "execution_status.json", record)
            record_controller_exit(root, args.mode, "ERROR", record, [failure_path])
            raise


def verify_agent_configuration() -> dict[str, Any]:
    thread = os.environ.get("CODEX_THREAD_ID")
    if not thread:
        raise ProtocolViolation("actual thread identity unavailable")
    files = sorted(
        Path("C:/Users/Lenovo/.codex/sessions").glob(f"*/*/*/*{thread}*.jsonl"),
        key=lambda p: p.stat().st_mtime,
    )
    if not files:
        raise ProtocolViolation("actual turn_context unavailable")
    context = None
    for line in files[-1].open(encoding="utf-8"):
        item = json.loads(line)
        if item.get("type") == "turn_context":
            context = item
    if (
        context is None
        or context["payload"].get("model") != "gpt-6.1-sol"
        or context["payload"].get("effort") != "xhigh"
    ):
        raise ProtocolViolation("required GPT-6.1 Sol/xhigh configuration differs")
    return {
        "model": context["payload"]["model"],
        "reasoning_effort": context["payload"]["effort"],
        "turn_id": context["payload"]["turn_id"],
        "timestamp": context["timestamp"],
        "source": str(files[-1]),
    }


def run_diagnostic(root: Path, workers: int) -> dict[str, Any]:
    from scripts import evaluate_stage_f41 as evaluation
    from scripts.f39_assets import DIAGNOSTIC_TABLES, F38_ROOT

    path = root / "diagnostic_result.json"
    if path.exists():
        value = read_json(path)
        evaluation.verify_finished_evaluation(root, "DIAGNOSTIC")
        return value
    mark_phase(root, "DIAGNOSTIC")
    now = time.time()
    finish = min(now + 5400, frozen_phase_schedule(root)["evaluation_finish_at"])
    write_once(
        root / "diagnostic_schedule.json",
        {
            "started_at": now,
            "finish_at": finish,
            "dispatch_stop_at": finish - 900,
            "window_hash": window_hash(root),
            "source_hash": verify_source(root),
        },
    )
    evaluation.freeze_tasks(root, "DIAGNOSTIC")
    status = evaluation.run_evaluation(root, "DIAGNOSTIC", workers, finish)
    if status["status"] != "PASS":
        raise WindowPause("diagnostic incomplete; no formal training")
    traced = evaluation.analyze_traces(root, "DIAGNOSTIC", finish)
    arrays = {m: np.full((4, 16, 4), np.nan) for m in ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")}
    first = {m: np.full((4, 16, 4), np.nan) for m in arrays}
    for spec in evaluation.verify_tasks(root, "DIAGNOSTIC"):
        for row in read_json(evaluation.shard_dir(root, spec) / "shard.json")["rows"]:
            idx = (DIAGNOSTIC_TABLES.index(spec["table_id"]), spec["seed_index"], row["focal"])
            if np.isfinite(arrays[spec["model_id"]][idx]):
                raise ProtocolViolation("duplicate diagnostic cell")
            arrays[spec["model_id"]][idx] = row["terminal_rank"]
            first[spec["model_id"]][idx] = row["first_place"]
    if any(not np.isfinite(v).all() for v in (*arrays.values(), *first.values())):
        raise ProtocolViolation("diagnostic cells incomplete")
    behavior: dict[str, Any] = {}
    for spec in evaluation.verify_tasks(root, "DIAGNOSTIC"):
        key = f"{spec['model_id']}|{spec['table_id']}"
        cell = behavior.setdefault(key, {"games": 0, "sums": {}, "end_conditions": {}})
        for row in read_json(evaluation.shard_dir(root, spec) / "shard.json")["rows"]:
            cell["games"] += 1
            metrics = {**row["behavior"], "rounds": row["rounds"]}
            metrics.pop("role_frequencies", None)
            metrics.update({f"role_{k}": v for k, v in row["role_counts"].items()})
            for name, value in metrics.items():
                cell["sums"][name] = cell["sums"].get(name, 0.0) + float(value)
            for condition in row["trace"]["end_conditions"]:
                cell["end_conditions"][condition] = cell["end_conditions"].get(condition, 0) + 1
    for cell in behavior.values():
        cell["means"] = {k: v / cell["games"] for k, v in cell["sums"].items()}
    comparisons = {
        m: {
            t: {
                "rank_gain": float((arrays["H"][j] - arrays[m][j]).mean()),
                "first_gain": float((first[m][j] - first["H"][j]).mean()),
            }
            for j, t in enumerate(DIAGNOSTIC_TABLES)
        }
        for m in arrays
        if m != "H"
    }
    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "games": 1024,
        "tasks": 256,
        "comparisons_vs_H": comparisons,
        "visible_behavior": behavior,
        "trace_summary_sha256": file_sha256(root / "diagnostic_trace_summary.json"),
        "old_complete_dev_selection_sha256": file_sha256(F38_ROOT / "new_candidate_selection.json"),
        "interpretation": "DESCRIPTIVE_VISIBLE_INFORMATION_ASSOCIATION_NO_ACTION_CAUSALITY",
        "sampled_states": traced["sampled_states"],
        "wall_seconds": time.time() - now,
    }
    check_deadline(finish)
    write_once(path, value)
    return value


if __name__ == "__main__":
    raise SystemExit(main())
