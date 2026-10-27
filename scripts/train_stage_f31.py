"""F31 paired pool curricula with explicitly authorized resumable execution windows."""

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
    require_torch,
    seed_everything,
)
from puerto_rico.rl.stage_f4 import f4_compositions_from_config, restore_f4_rng_state  # noqa: E402
from scripts import evaluate_stage_f23 as f23  # noqa: E402
from scripts import evaluate_stage_f26 as f26  # noqa: E402
from scripts import stage_f24 as legacy_component  # noqa: E402
from scripts import stage_f26 as f26_protocol  # noqa: E402
from scripts import train_stage_f21 as f21_train  # noqa: E402
from scripts import train_stage_f24 as f24_runner  # noqa: E402
from scripts import train_stage_f25 as origin  # noqa: E402
from scripts import train_stage_f27 as f27_prior  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402
from scripts import training_runtime_safety as safety  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    RoleSidecar,
    collector_decision_deadline,
    file_sha256,
    progression_intersects,
    restore_opponents,
    snapshot_opponents,
)
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    sha256_json,
    supervise_workers,
)
from scripts.stage_f31 import (  # noqa: E402
    FIRST_STOP_AT,
    INSTRUMENT_BASE,
    INSTRUMENT_COUNT,
    LEARNING_RATE,
    OPTIMIZER_TRANSITION,
    PARENT_GLOBAL_STEPS,
    PARENT_SHA256,
    PILOT_SAMPLES,
    PROTOCOL,
    RUN_IDS,
    RUN_SPEC,
    SAMPLES_PER_UPDATE,
    SEED_STRIDE,
    SEGMENT_SAMPLES,
    TARGET_SAMPLES,
    WAVES,
    F31PPOUpdater,
    GenerationStore,
    RecoveryIdentity,
    budget_estimate,
    config_for_model,
    curriculum,
    curriculum_identity,
    execution_window,
    experiment_spec,
    next_barrier,
    objective,
    phase_schedule,
    validate_core_config,
    validate_distribution,
    validate_update_metrics,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402
from scripts.train_stage_f20 import _digest  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f31_role_only_parent_anchor"
PARENT = origin.PARENT
F24PPORollout = legacy_component.F24PPORollout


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

    The original saver probes Git worktree metadata. In F31 that optional probe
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
    "scripts/stage_f31.py",
    "scripts/stage_f30.py",
    "scripts/train_stage_f31.py",
    "scripts/evaluate_stage_f31.py",
    "scripts/training_runtime_safety.py",
    "scripts/training_process_safety.py",
    "scripts/training_window_safety.py",
    "tests/training/test_stage_f31_training.py",
    "tests/training/test_stage_f31_evaluation.py",
    "tests/training/test_stage_f31_runtime.py",
    "tests/training/test_stage_f31_weighting.py",
    "tests/training/f25_legacy_compat.py",
    "tests/training/f27_legacy_web_compat.py",
    "docs/stage-f31-role-only-anchor.md",
    "configs/ppo_stage_f31.json",
    "configs/stage_f31_objective.json",
    "prompts/77_STAGE_F31_ROLE_ONLY_ANCHOR_PROMPT.md",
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
        raise NeedsHandoff("F31 own process creation time cannot be verified")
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
            raise NeedsHandoff("F31 controller lock remains occupied or unverified") from error
        raise NeedsHandoff("F31 stale lock requires documented recovery") from error
    try:
        yield
    finally:
        if path.exists() and read_json(path) == identity:
            path.unlink()


def build_runtime(root: Path, run_id: str, kind: str) -> dict[str, Any]:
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
        {"base": INSTRUMENT_BASE, "stride": SEED_STRIDE, "count": INSTRUMENT_COUNT}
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
        payload = load_checkpoint(PARENT, model, optimizer, parent_config)
        common_initial = {
            "parent_sha256": PARENT_SHA256,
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
            raise ProtocolViolation("F31 Adam changed beyond learning rate")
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
            raise ProtocolViolation("F31 parent Adam/update identity differs")
        seed_everything(identity.training_seed)
    else:
        preview = torch.load(committed, map_location="cpu", weights_only=False)
        saved = preview.get("stage_f24_state")
        if not isinstance(saved, dict) or saved.get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ProtocolViolation("F31 checkpoint identity differs before weight loading")
        validate_core_config(preview, config)
        parent_preview = torch.load(PARENT, map_location="cpu", weights_only=False)
        if saved.get("objective") != objective(identity.arm) or saved.get(
            "reference_model_digest"
        ) != _digest(parent_preview["model_state"]):
            raise ProtocolViolation(
                "F31 checkpoint reference/objective differs before weight loading"
            )
        payload = load_checkpoint(committed, model, optimizer, config)
        if any(group["lr"] != config.learning_rate for group in optimizer.param_groups):
            raise ProtocolViolation("F31 restored Adam learning rate differs")
    with torch.random.fork_rng(devices=[]):
        reference = build_policy(parent_config).to(config.device)
        reference_optimizer = torch.optim.Adam(
            reference.parameters(), lr=parent_config.learning_rate
        )
        reference_payload = load_checkpoint(PARENT, reference, reference_optimizer, parent_config)
        del reference_optimizer
    if (
        int(reference_payload["update_count"]) != parent_updates
        or int(reference_payload["global_env_steps"]) != PARENT_GLOBAL_STEPS
    ):
        raise ProtocolViolation("F31 reference counters differ")
    reference.eval()
    reference.requires_grad_(False)
    reference_digest = _digest(reference.state_dict())
    if reference_digest != _digest(reference_payload["model_state"]):
        raise ProtocolViolation("F31 loaded reference parameters differ")
    source = f21_train.inputs()[1]
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    from puerto_rico.rl.crossplay import load_model_policies

    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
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
        phase=f"stage_f31_{kind.lower()}_{run_id}",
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
    collector = F24PPORollout(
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
        raise ProtocolViolation("F31 saved model/Adam counters differ")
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
        "updater": F31PPOUpdater(
            model,
            config,
            optimizer,
            reference,
            identity.role_coefficient,
            identity.other_coefficient,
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


def execute_one_update(runtime: dict[str, Any], lease: Mapping[str, Any]) -> dict[str, Any]:
    store: GenerationStore = runtime["store"]
    validate_lease(runtime["root"], lease)
    store.reconcile()
    before = int(runtime["added"])
    if (
        lease["run_id"] != runtime["run_id"]
        or int(lease["from_samples"]) != before
        or int(lease["to_samples"]) != before + SAMPLES_PER_UPDATE
        or int(lease["to_samples"]) > runtime["target"]
    ):
        raise ProtocolViolation("F31 stale or oversized update lease")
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
        raise ProtocolViolation("F31 rollout/sidecar shape differs")
    started = time.perf_counter()
    update = runtime["updater"].update(buffer, flags, 0.0, deadline_at=deadline)
    update_seconds = time.perf_counter() - started
    validate_update_metrics(update)
    torch = require_torch()
    for tensor in runtime["model"].state_dict().values():
        if not torch.isfinite(tensor).all():
            raise FloatingPointError("F31 model parameter nonfinite")
    for state in runtime["optimizer"].state.values():
        for value in state.values():
            if isinstance(value, torch.Tensor) and not torch.isfinite(value).all():
                raise FloatingPointError("F31 Adam state nonfinite")
    if any(int(value) != 0 for value in collector.health.values()):
        raise ProtocolViolation("F31 collector health violation")
    if collector.next_episode_id > runtime["namespace_count"]:
        raise ProtocolViolation("F31 episode seed bound exceeded")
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
                raise ProtocolViolation("F31 worker received unknown command")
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
    if not run_ids or len(run_ids) > 4 or any(run_id not in RUN_IDS for run_id in run_ids):
        raise ValueError("invalid F31 training wave")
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
            raise ProtocolViolation("F31 run crossed an unfinished sample barrier")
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
        raise ProtocolViolation("F31 wave journal identity differs")
    if prior is not None and prior.get("status") == "PASS":
        if not all(value == until_samples for value in cursors.values()):
            raise ProtocolViolation("F31 saved wave PASS differs from committed pointers")
        for run_id in run_ids:
            first_update = max(0, until_samples - SEGMENT_SAMPLES) // SAMPLES_PER_UPDATE + 1
            for update in range(first_update, until_samples // SAMPLES_PER_UPDATE + 1):
                receipt = read_json(stores[run_id].receipt_path(update))
                if receipt.get(
                    "added_samples"
                ) != update * SAMPLES_PER_UPDATE or f23.canonical_json_bytes(
                    receipt
                ) != f23.canonical_json_bytes(prior["acks"][run_id][update - first_update]):
                    raise ProtocolViolation("F31 saved wave receipt differs")
        if kind == "PILOT" and (
            prior.get("unknown_activity_seconds") or prior.get("unknown_checkpoint_seconds")
        ):
            raise NeedsHandoff("F31 saved pilot wave has unknown timing")
        return prior
    if prior is not None and prior.get("status") not in {"STARTED", "INCOMPLETE"}:
        raise ProtocolViolation("F31 saved wave status differs")
    intervals = list(prior.get("activity_intervals", [])) if prior else []
    if prior and not intervals:
        raise NeedsHandoff("F31 wave has no persisted activity interval")
    unknown_activity = bool(prior.get("unknown_activity_seconds", False)) if prior else False
    if intervals and intervals[-1].get("ended_at") is None:
        if kind == "PILOT":
            raise NeedsHandoff("F31 interrupted pilot activity timing is unknown")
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
        active.add(task_id)
        return WorkerJob(task_id, {"op": "UPDATE", "lease": lease}, deadline)

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        run_id = job.request["lease"]["run_id"]
        store = stores[run_id]
        receipt = store.reconcile()
        if receipt is None or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]:
            return None
        if receipt["task_id"] != job.task_id:
            raise ProtocolViolation("F31 committed training task differs")
        return receipt

    def on_commit(index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        run_id = run_ids[index]
        if (
            job.task_id not in active
            or int(receipt["added_samples"]) != job.request["lease"]["to_samples"]
        ):
            raise ProtocolViolation("F31 training ACK differs")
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
    if len(waves) != 3 or any(wave["status"] != "PASS" for wave in waves):
        raise ProtocolViolation("F31 pilot lacks two complete training waves")
    if any(wave["unknown_checkpoint_seconds"] for wave in waves):
        raise NeedsHandoff("F31 pilot has unknown checkpoint timing")
    actual = sum(float(wave["wall_seconds"]) for wave in waves)
    conservative = 0.0
    for wave in waves:
        final_four = []
        for receipts in wave["acks"].values():
            if len(receipts) != PILOT_SAMPLES // SAMPLES_PER_UPDATE:
                raise ProtocolViolation("F31 pilot per-run update count differs")
            values = [
                float(row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"])
                for row in receipts
            ]
            final_four.append(sum(values[-8:]) / 8)
        worker_active = max(
            sum(
                float(row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"])
                for row in receipts
            )
            for receipts in wave["acks"].values()
        )
        fixed = max(0.0, float(wave["wall_seconds"]) - worker_active)
        conservative += fixed + (PILOT_SAMPLES // SAMPLES_PER_UPDATE) * max(final_four)
    return max(actual, conservative)


def validation_commands(stage: str) -> list[list[str]]:
    suffix = f"f31_{stage.lower()}"
    py = sys.executable
    return [
        [
            py,
            "-m",
            "pytest",
            "--maxfail=1",
            "-p",
            "tests.training.f25_legacy_compat",
            "-p",
            "tests.training.f27_legacy_web_compat",
            "-q",
            "--basetemp",
            f"runs/f27_{suffix}_pytest_tmp",
            "-o",
            f"cache_dir=runs/{suffix}_pytest_cache",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f31.py",
            "scripts/train_stage_f31.py",
            "scripts/evaluate_stage_f31.py",
            "tests/training/test_stage_f31_training.py",
            "tests/training/test_stage_f31_evaluation.py",
            "tests/training/f25_legacy_compat.py",
            "tests/training/f27_legacy_web_compat.py",
            "tests/training/test_stage_f31_weighting.py",
            "tests/training/test_stage_f31_runtime.py",
            "scripts/training_process_safety.py",
            "scripts/training_runtime_safety.py",
            "scripts/training_window_safety.py",
            "tests/training/test_training_runtime_safety.py",
            "tests/training/test_training_window_safety.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", f"runs/{suffix}_mypy_cache"],
        [
            py,
            "-m",
            "mypy",
            "scripts/stage_f31.py",
            "scripts/train_stage_f31.py",
            "scripts/evaluate_stage_f31.py",
            "scripts/training_runtime_safety.py",
            "scripts/training_process_safety.py",
            "scripts/training_window_safety.py",
            "--follow-imports=silent",
            "--cache-dir",
            f"runs/{suffix}_mypy_cache",
        ],
        [py, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [py, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [py, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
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
        raise ProtocolViolation("F31 requires a development branch")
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
        raise ProtocolViolation("F31 manifest scientific identity changed")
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
        if task_id.startswith("eval/EVALUATION/"):
            schedule = frozen_phase_schedule(root)
            if (
                dispatched >= schedule["evaluation_dispatch_stop_at"]
                or deadline > schedule["evaluation_finish_at"]
            ):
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
        if task_id.startswith("eval/EVALUATION/"):
            phase = read_json(root / "windows" / identifier / "phase_schedule.json")
            if (
                dispatched >= phase["evaluation_dispatch_stop_at"]
                or deadline > phase["evaluation_finish_at"]
            ):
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

    old_f30 = ROOT / "runs/ppo_baseline/stage_f30_role_weighted_parent_anchor"
    if read_json(old_f30 / "execution_status.json")["status"] != "NEEDS_HANDOFF":
        raise ProtocolViolation("old F31 handoff provenance differs")
    closure = read_json(old_f30 / "windows/0001/closure.json")
    if (
        not closure.get("safe_to_sleep")
        or closure.get("survivors")
        or (old_f30 / "controller.lock").exists()
    ):
        raise ProtocolViolation("old F31 not safely closed")
    verify_historical_sources(old_f30)
    from scripts import stage_f28 as prior_protocol
    from scripts import train_stage_f28 as prior_runner

    prior, config, updates = prior_runner.verify_inputs()
    old_root = prior_runner.RUN_ROOT
    final = read_json(old_root / "final.json")
    if final.get("protocol") != prior_protocol.PROTOCOL or final.get("status") != "COMPLETE":
        raise ProtocolViolation("F28 completion differs")
    if (old_root / "controller.lock").exists():
        raise ProtocolViolation("F28 lock persists")
    prior_runner.verify_source(old_root)
    prior_runner.verify_local_commit(old_root)
    names = (
        "manifest.json",
        "final.json",
        "summary.json",
        "source_manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "local_backup.json",
        "validation_g1.json",
        "validation_g5.json",
        "endpoint_models.json",
        "windows/0002/closure.json",
        "windows/0002/delivery_receipt.json",
    )
    for stage in ("g1", "g5"):
        validation = read_json(old_root / f"validation_{stage}.json")
        if validation.get("status") != "PASS" or validation["source"] != read_json(
            old_root / "source_manifest.json"
        ):
            raise ProtocolViolation("F28 validation evidence differs")
        for row in validation["results"]:
            if row["exit_code"] != 0 or file_sha256(Path(row["log_path"])) != row["log_sha256"]:
                raise ProtocolViolation("F28 validation log differs")
    closure = read_json(old_root / "windows/0002/closure.json")
    delivery = read_json(old_root / "windows/0002/delivery_receipt.json")
    if (
        not closure.get("safe_to_sleep")
        or closure.get("survivors")
        or not delivery.get("lock_released")
    ):
        raise ProtocolViolation("F28 closure differs")
    endpoints = read_json(old_root / "endpoint_models.json")
    for run_id in prior_protocol.RUN_IDS:
        item = endpoints[run_id]
        if (
            item["added_samples"] != prior_protocol.TARGET_SAMPLES
            or item["updates"] != 64
            or file_sha256(Path(item["path"])) != item["sha256"]
        ):
            raise ProtocolViolation("F28 endpoint damaged")
    report = ROOT / "reports/71_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW2_REPORT.md"
    if file_sha256(report) != delivery["report_sha256_actual_bytes"]:
        raise ProtocolViolation("F28 report changed")
    diag = ROOT / "runs/strategy_diagnostics/stage_f29_frozen_retention_diagnostics"
    diag_delivery = read_json(diag / "windows/0001/delivery_receipt.json")
    diag_post = read_json(diag / "windows/0001/delivery_postcheck.json")
    if (
        (diag / "controller.lock").exists()
        or not diag_post.get("safe_to_sleep")
        or diag_post.get("registered_survivors")
        or diag_post.get("watchdog_survivors")
    ):
        raise ProtocolViolation("F29 unsafe closure")
    if (
        diag_delivery.get("execution_status") != "DIAGNOSTIC_COMPLETE"
        or diag_delivery.get("shards") != 56
        or diag_delivery.get("games") != 224
    ):
        raise ProtocolViolation("F29 completion differs")
    for relative, key in (
        ("summary.json", "summary_sha256"),
        ("terminal_audit.json", "terminal_audit_sha256"),
        ("windows/0001/closure.json", "closure_sha256"),
    ):
        if file_sha256(diag / relative) != diag_delivery[key]:
            raise ProtocolViolation("F29 delivered artifact changed")
    diag_report = ROOT / "reports/72_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_REPORT.md"
    if file_sha256(diag_report) != diag_delivery["report_sha256_actual_bytes"]:
        raise ProtocolViolation("F29 report changed")
    for name, digest in read_json(diag / "source_manifest.json")["files"].items():
        if file_sha256(ROOT / name) != digest:
            raise ProtocolViolation("F29 historical source changed")
    f30r_root = ROOT / "runs/ppo_baseline/stage_f30r_role_weighted_parent_anchor"
    f30r_final = read_json(f30r_root / "final.json")
    f30r_post = read_json(f30r_root / "windows/0004/delivery_postcheck.json")
    if (
        f30r_final.get("status") != "COMPLETE"
        or not f30r_post.get("safe_to_sleep")
        or f30r_post.get("registered_survivors")
        or f30r_post.get("watchdog_survivors")
        or (f30r_root / "controller.lock").exists()
    ):
        raise ProtocolViolation("F30R completion/closure differs")
    f30r_delivery = read_json(f30r_root / "windows/0004/delivery_receipt.json")
    if (
        file_sha256(f30r_root / "windows/0004/delivery_receipt.json") != f30r_post["receipt_sha256"]
        or file_sha256(Path(f30r_delivery["report_path"]))
        != f30r_delivery["report_sha256_actual_bytes"]
        or file_sha256(f30r_root / "windows/0004/terminal_audit.json")
        != f30r_delivery["terminal_audit_sha256"]
        or file_sha256(f30r_root / "summary.json") != f30r_final["summary_sha256"]
    ):
        raise ProtocolViolation("F30R delivered content changed")
    for folder in ("processes", "launches", "watchdogs"):
        for path in (f30r_root / "windows/0004" / folder).glob("*.json"):
            row = read_json(path)
            if row.get("created_ticks") and native.identity(row["pid"]) == safety.ProcessIdentity(
                row["pid"], row["created_ticks"]
            ):
                raise NeedsHandoff("F30R owned process is still alive")
    verify_historical_sources(f30r_root)
    pool_index = f21_train.RUN_ROOT / "endpoint_models.json"
    pool_endpoints = read_json(pool_index)
    runtime_assets = {str(pool_index): file_sha256(pool_index)}
    for index in range(3):
        endpoint = pool_endpoints[f"r{index}A"]
        path = Path(endpoint["path"])
        if file_sha256(path) != endpoint["sha256"]:
            raise ProtocolViolation("original frozen pool checkpoint changed")
        runtime_assets[str(path)] = endpoint["sha256"]
    expected = config_for_model("s0U", config).to_dict()
    if read_json(ROOT / "configs/ppo_stage_f31.json") != expected:
        raise ProtocolViolation("F31 effective configuration differs")
    objectives = {arm: objective(arm) for arm in ("U", "R")}
    if read_json(ROOT / "configs/stage_f31_objective.json") != objectives:
        raise ProtocolViolation("F31 objective configuration differs")
    observed = {}
    from scripts.stage_f29 import shard_directory, validated_commit

    for spec in read_json(diag / "task_manifest.json")["tasks"]:
        if spec["model_id"] != "PARENT":
            continue
        if validated_commit(diag, spec) is None:
            raise ProtocolViolation("F29 parent observation commit missing")
        directory = shard_directory(diag, spec)
        for name in ("commit.json", "shard.json", "rows.npz"):
            observed[str(directory / name)] = file_sha256(directory / name)
    if len(observed) != 24:
        raise ProtocolViolation("F29 parent diagnostic inventory differs")
    return (
        {
            "protocol": PROTOCOL,
            "historical_inputs": prior,
            "runtime_asset_hashes": runtime_assets,
            "f30r_artifacts": {
                name: file_sha256(f30r_root / name)
                for name in (
                    "final.json",
                    "summary.json",
                    "source_manifest.json",
                    "seed_manifest.json",
                    "windows/0004/closure.json",
                    "windows/0004/delivery_receipt.json",
                    "windows/0004/delivery_postcheck.json",
                )
            },
            "f28_artifacts": {name: file_sha256(old_root / name) for name in names},
            "f28_report_sha256": file_sha256(report),
            "f29_artifacts": {
                name: file_sha256(diag / name)
                for name in (
                    "manifest.json",
                    "input_manifest.json",
                    "source_manifest.json",
                    "task_manifest.json",
                    "summary.json",
                    "terminal_audit.json",
                    "windows/0001/delivery_receipt.json",
                    "windows/0001/delivery_postcheck.json",
                )
            },
            "f29_parent_commits": observed,
            "f29_report_sha256": file_sha256(diag_report),
            "config_sha256": file_sha256(ROOT / "configs/ppo_stage_f31.json"),
            "objective_file_sha256": file_sha256(ROOT / "configs/stage_f31_objective.json"),
            "reference_config_hash": sha256_json(config.to_dict()),
            "curricula": {arm: curriculum_identity(arm) for arm in ("U", "R")},
            "objectives": objectives,
        },
        config,
        updates,
    )


def source_identity() -> dict[str, Any]:
    old = read_json(ROOT / "runs/ppo_baseline/stage_f28_parent_policy_anchor/source_manifest.json")
    names = (
        set(
            read_json(
                ROOT
                / "runs/ppo_baseline/stage_f30r_role_weighted_parent_anchor/source_manifest.json"
            )["files"]
        )
        | set(old["files"])
        | set(
            read_json(
                ROOT
                / "runs/ppo_baseline/stage_f30_role_weighted_parent_anchor/source_manifest.json"
            )["files"]
        )
        | set(SOURCE_FILES)
        | set(
            read_json(
                ROOT
                / "runs/strategy_diagnostics/stage_f29_frozen_retention_diagnostics"
                / "source_manifest.json"
            )["files"]
        )
    )
    # Include later H1 dependencies without adding them to old source inventories.
    names.update(
        path.relative_to(ROOT).as_posix() for path in (ROOT / "src/puerto_rico").rglob("*.py")
    )
    return {
        "protocol": PROTOCOL,
        "files": {n: file_sha256(ROOT / n) for n in sorted(names)},
        "runtime": {
            "python": sys.version,
            "numpy": np.__version__,
            "torch": str(require_torch().__version__),
        },
        "origin_source_sha256": file_sha256(
            ROOT / "runs/ppo_baseline/stage_f28_parent_policy_anchor/source_manifest.json"
        ),
    }


def verify_source(root: Path) -> str:
    if read_json(root / "source_manifest.json") != source_identity():
        raise ProtocolViolation("F31 frozen execution source/runtime differs")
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
    if payload["update_count"] != updates or payload["global_env_steps"] != PARENT_GLOBAL_STEPS:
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


def verify_history_inventory(root: Path) -> dict[str, Any]:
    from scripts import evaluate_stage_f25 as old_eval

    origin.verify_history_inventory()
    files = {}
    for old_root, evaluator, splits in (
        (
            ROOT / "runs/ppo_baseline/stage_f30_role_weighted_parent_anchor",
            __import__("scripts.evaluate_stage_f30", fromlist=["*"]),
            (),
        ),
        (
            ROOT / "runs/ppo_baseline/stage_f30r_role_weighted_parent_anchor",
            __import__("scripts.evaluate_stage_f30r", fromlist=["*"]),
            ("CALIBRATION", "EVALUATION"),
        ),
        (origin.RUN_ROOT, old_eval, ("CALIBRATION", "EVALUATION")),
        (f26_protocol.RUN_ROOT, f26, ("CALIBRATION", "CONFIRM")),
        (
            f27_prior.RUN_ROOT,
            __import__("scripts.evaluate_stage_f27", fromlist=["*"]),
            ("CALIBRATION", "EVALUATION"),
        ),
        (
            ROOT / "runs/ppo_baseline/stage_f28_parent_policy_anchor",
            __import__("scripts.evaluate_stage_f28", fromlist=["*"]),
            ("CALIBRATION", "EVALUATION"),
        ),
    ):
        for split in splits:
            task = read_json(old_root / f"{split.lower()}_task_manifest.json")
            state = read_json(old_root / f"{split.lower()}_status.json")
            expected = evaluator.EXPECTED_SHARDS[split]
            if (
                len(task["tasks"]) != expected
                or state.get("status") != "PASS"
                or state.get("complete") != expected
            ):
                raise ProtocolViolation("protected historical task inventory incomplete")
            for spec in task["tasks"]:
                receipt = evaluator.validated_shard(old_root, spec)
                if receipt is None or receipt["seconds"] is None:
                    raise ProtocolViolation("protected committed result missing")
                for name in ("shard.json", "commit.json", "timing.json"):
                    path = evaluator.shard_dir(old_root, spec) / name
                    files[str(path)] = file_sha256(path)
    result = {"status": "PASS", "protocol": PROTOCOL, "files": files}
    write_once(root / "protected_inventory.json", result)
    return result


def allocate_seeds(root: Path) -> dict[str, Any]:
    progressions, values, provenance = f23._progressions_and_values()
    origin.verify_v2_seed_evidence()
    paths = (
        f23.RUN_ROOT,
        origin.LEGACY_ROOT,
        f24_runner.V2_ROOT,
        f24_runner.RUN_ROOT,
        origin.RUN_ROOT,
        f26_protocol.RUN_ROOT,
        f27_prior.RUN_ROOT,
        ROOT / "runs/ppo_baseline/stage_f28_parent_policy_anchor",
        ROOT / "runs/ppo_baseline/stage_f30_role_weighted_parent_anchor",
        ROOT / "runs/ppo_baseline/stage_f30r_role_weighted_parent_anchor",
    )
    hashes = {}
    for prior_root in paths:
        prior = read_json(prior_root / "seed_manifest.json")
        if prior["protocol"] != read_json(prior_root / "manifest.json")["protocol"]:
            raise ProtocolViolation("historical seed protocol differs")
        hashes[str(prior_root / "seed_manifest.json")] = file_sha256(
            prior_root / "seed_manifest.json"
        )
        for item in prior["namespaces"].values():
            triple = (int(item["base"]), int(item["stride"]), int(item["count"]))
            if triple[1] <= 0 or triple[2] <= 0:
                raise ProtocolViolation("unbounded historical seed source")
            progressions.append(triple)
    progressions.append((INSTRUMENT_BASE, SEED_STRIDE, INSTRUMENT_COUNT))
    specs = (
        [(f"TRAIN_s{i}", TARGET_SAMPLES + 4, SEED_STRIDE) for i in range(5)]
        + [(f"PILOT_s{i}", PILOT_SAMPLES + 4, SEED_STRIDE) for i in range(5)]
        + [("CALIBRATION", 6, 1), ("EVALUATION", 48, 1)]
    )
    allocated = {}
    for name, count, stride in specs:
        for base in range(440_000_000, 440_010_000):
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
            raise ProtocolViolation(f"seed namespace exhausted: {name}")
    result = {
        "protocol": PROTOCOL,
        "namespaces": allocated,
        "provenance": provenance,
        "historical_seed_hashes": hashes,
        "instrument_reservation": [INSTRUMENT_BASE, SEED_STRIDE, INSTRUMENT_COUNT],
    }
    write_once(root / "seed_manifest.json", result)
    return result


def recovery_identity(root: Path, run_id: str, kind: str) -> RecoveryIdentity:
    manifest = validate_manifest(root)
    if run_id not in RUN_SPEC or kind not in {"INSTRUMENT", "PILOT", "FORMAL"}:
        raise ProtocolViolation("invalid runtime identity")
    if (kind == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter experiment")
    plan_name = {
        "INSTRUMENT": "instrument_spec.json",
        "PILOT": "pilot_spec.json",
        "FORMAL": "frozen_plan.json",
    }[kind]
    plan = read_json(root / plan_name)
    _inputs, parent, updates = runtime_inputs(root)
    spec = RUN_SPEC[run_id]
    seed = (
        INSTRUMENT_BASE
        if kind == "INSTRUMENT"
        else read_json(root / "seed_manifest.json")["namespaces"][
            f"{'PILOT' if kind == 'PILOT' else 'TRAIN'}_s{spec['replicate']}"
        ]["base"]
    )
    identity = RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind=kind,
        run_id=run_id,
        arm=str(spec["arm"]),
        replicate=int(spec["replicate"]),
        parent_checkpoint_sha256=PARENT_SHA256,
        parent_global_steps=PARENT_GLOBAL_STEPS,
        parent_update_count=updates,
        target_samples=int(plan["target_samples"]),
        training_seed=int(seed),
        curriculum_hash=sha256_json(curriculum_identity(str(spec["arm"]))),
        started_at=float(manifest["started_at"]),
        manifest_hash=file_sha256(root / "manifest.json"),
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        plan_hash=file_sha256(root / plan_name),
        learning_rate=LEARNING_RATE,
        effective_config_hash=sha256_json(config_for_model(run_id, parent).to_dict()),
        optimizer_transition=OPTIMIZER_TRANSITION,
        anchor_beta=float(spec["anchor_beta"]),
        anchor_direction="PARENT_TO_LEARNER",
        anchor_temperature=1.0,
        anchor_scope="ALL_LEARNER_ROLLOUT_SAMPLES",
        reference_checkpoint_sha256=PARENT_SHA256,
        reference_config_hash=sha256_json(parent.to_dict()),
        objective_config_hash=sha256_json(objective(str(spec["arm"]))),
        role_coefficient=float(spec["role_coefficient"]),
        other_coefficient=float(spec["other_coefficient"]),
        normalization="NONE",
        role_definition="CHOOSE_ROLE_ONLY",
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
    if read_json(root / "READY_FOR_FORMAL.json") != expected or plan.get("runs") != list(RUN_IDS):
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
                env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")},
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
            raise ProtocolViolation(f"{stage} validation failed: {row['output_tail'][-1500:]}")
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
    validate_manifest(root)
    verify_inputs()
    verify_history_inventory(root)
    run_validation(root, "G1")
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
    g1 = run_validation(root, "G1")
    window = active_window(root)
    value = {
        **phase_schedule(window, [float(row["seconds"]) for row in g1["results"]]),
        "window_hash": window_hash(root),
        "manifest_hash": file_sha256(root / "manifest.json"),
        "validation_g1_sha256": file_sha256(root / "validation_g1.json"),
    }
    path = root / "windows" / window["window_id"] / "phase_schedule.json"
    write_once(path, value)
    return read_json(path)


def evaluation_finish_at(root: Path, split: str) -> float:
    window = active_window(root)
    if split != "EVALUATION":
        return float(window["compute_finish_at"])
    return float(frozen_phase_schedule(root)["evaluation_finish_at"])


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
        "pilot": "READY_FOR_FORMAL.json",
        "train": "training_summary.json",
        "evaluate": "evaluation_status.json",
        "summarize": "summary.json",
    }
    if outcome == "PASS_STAGE" and mode in required:
        name = required[mode]
        saved = read_json(root / name) if name in value["artifacts"] else {}
        return bool(saved) and (mode == "summarize" or saved.get("status") == "PASS")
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
        hard = alive and time.time() >= window["watchdog_reap_at"]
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
    if not (root / "manifest.json").exists():
        write_once(
            root / "manifest.json",
            {
                **experiment_spec(),
                "started_at": read_json(RUN_ROOT / "engineering_started.json")["started_at"]
                if root == RUN_ROOT
                else time.time(),
            },
        )
    validate_manifest(root)
    paths = sorted((root / "windows").glob("*/window.json"))
    if not paths:
        stop = FIRST_STOP_AT if stop_at is None else stop_at
        if stop != FIRST_STOP_AT or resume:
            raise ProtocolViolation("first window must match authorized 2026-10-12 13:00 stop")
        write_once(
            root / "windows/0001/window.json",
            {
                **execution_window(time.time(), stop),
                "window_id": "0001",
                "manifest_hash": file_sha256(root / "manifest.json"),
                "previous_closure_sha256": None,
                "authorization": "user F31 implementation: 2026-10-12 13:00 Asia/Shanghai",
            },
        )
        paths = [root / "windows/0001/window.json"]
    latest = read_json(paths[-1])
    closed = paths[-1].parent / "closure.json"
    state_path = root / "execution_status.json"
    state = read_json(state_path) if state_path.exists() else {}
    if state.get("status") in {"INVALID", "NEEDS_HANDOFF", "INCOMPLETE", "BUDGET_INSUFFICIENT"}:
        raise NeedsHandoff("terminal or unknown interruption cannot resume")
    if closed.exists():
        if (
            not resume
            or stop_at is None
            or state.get("status") not in {"PAUSED", "ENGINEERING_CHECKPOINT"}
        ):
            raise NeedsHandoff("closed window needs explicit resume and new stop time")
        receipt = read_json(closed)
        if (
            not receipt.get("safe_to_sleep")
            or receipt.get("survivors")
            or (root / "controller.lock").exists()
        ):
            raise NeedsHandoff("previous window was not safely closed")
        for entry in registered(root, latest["window_id"]):
            expected = safety.ProcessIdentity(entry["pid"], entry["created_ticks"])
            if native.identity(expected.pid) == expected:
                raise NeedsHandoff(
                    f"previous process still alive: pid={expected.pid} "
                    f"created_ticks={expected.created_ticks} owner_pid={entry['owner_pid']} "
                    f"owner_created_ticks={entry['owner_created_ticks']} "
                    f"purpose={entry['purpose']} window={latest['window_id']}"
                )
        if (root / "source_manifest.json").exists():
            verify_source(root)
        identifier = f"{len(paths) + 1:04d}"
        write_once(
            root / "windows" / identifier / "window.json",
            {
                **execution_window(time.time(), stop_at),
                "window_id": identifier,
                "manifest_hash": file_sha256(root / "manifest.json"),
                "previous_closure_sha256": file_sha256(closed),
                "authorization": "explicit --resume-paused --stop-at invocation",
            },
        )
        atomic_json(root / "active_window.json", {"window_id": identifier})
        atomic_json(
            state_path, {"status": "RUNNING", "window_id": identifier, "resumed_at": time.time()}
        )
    else:
        if resume:
            raise NeedsHandoff("pause closure not yet verified")
        if state.get("status") in {"PAUSED", "ENGINEERING_CHECKPOINT"}:
            raise NeedsHandoff("paused controller cleanup is pending")
        if stop_at is not None and stop_at != latest["stop_at"]:
            raise ProtocolViolation("cannot alter an existing window")
        atomic_json(root / "active_window.json", {"window_id": latest["window_id"]})
    active_window(root)


def freeze_plan_and_ready(root: Path, pilot: Mapping[str, Any]) -> dict[str, Any]:
    from scripts import evaluate_stage_f31 as evaluation

    if pilot.get("status") != "PASS":
        raise ProtocolViolation("pilot incomplete")
    expected = budget_estimate(float(pilot["pilot_cycle_seconds"]), pilot["evaluation_estimates"])
    budget_path = root / "budget.json"
    if budget_path.exists():
        budget = read_json(budget_path)
        if budget.get("decision") != expected or budget.get("pilot_summary_sha256") != file_sha256(
            root / "pilot_summary.json"
        ):
            raise ProtocolViolation("saved budget identity differs")
    else:
        budget = {
            "status": "PASS",
            "protocol": PROTOCOL,
            "decision": expected,
            "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
            "decided_at": time.time(),
        }
        write_once(budget_path, budget)
    plan = {
        "protocol": PROTOCOL,
        "run_kind": "FORMAL",
        "target_samples": TARGET_SAMPLES,
        "manifest_hash": file_sha256(root / "manifest.json"),
        "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
        "budget_sha256": file_sha256(budget_path),
        "source_hash": verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "runs": list(RUN_IDS),
        "waves": [list(w) for w in WAVES],
        "segment_samples": SEGMENT_SAMPLES,
        "evaluation_models": list(evaluation.EVAL_MODELS),
        "evaluation_tables": list(evaluation.TABLE_ORDER),
        "evaluation_shards": 14784,
    }
    write_once(root / "frozen_plan.json", plan)
    write_once(
        root / "READY_FOR_FORMAL.json",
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
    return budget


def run_pilot_and_calibration(root: Path, workers: int) -> dict[str, Any]:
    from scripts import evaluate_stage_f31 as evaluation

    summary = root / "pilot_summary.json"
    if summary.exists():
        value = read_json(summary)
        if value.get("status") != "PASS" or value.get("source_hash") != verify_source(root):
            raise ProtocolViolation("saved pilot identity differs")
        for run_id in RUN_IDS:
            store = GenerationStore(
                root / "pilot" / run_id, recovery_identity(root, run_id, "PILOT")
            )
            store.reconcile()
            if store.committed_samples() != PILOT_SAMPLES:
                raise ProtocolViolation("saved pilot endpoint missing")
        evaluation.verify_finished_evaluation(root, "CALIBRATION")
        return value
    mark_phase(root, "PILOT")
    write_once(
        root / "pilot_spec.json",
        {
            "protocol": PROTOCOL,
            "run_kind": "PILOT",
            "target_samples": PILOT_SAMPLES,
            "source_hash": verify_source(root),
            "input_hash": file_sha256(root / "input_manifest.json"),
            "seed_hash": file_sha256(root / "seed_manifest.json"),
        },
    )
    waves = []
    for wave in WAVES:
        require_dispatch(root)
        value = run_training_wave(
            root, wave, PILOT_SAMPLES, "PILOT", active_window(root)["compute_finish_at"]
        )
        waves.append(value)
        if value["status"] != "PASS":
            raise WindowPause("pilot paused after safe drain")
    cycle = pilot_cycle_seconds(waves)
    require_dispatch(root)
    mark_phase(root, "CALIBRATION")
    evaluation.freeze_tasks(root, "CALIBRATION")
    calibration = evaluation.run_evaluation(
        root, "CALIBRATION", workers, active_window(root)["compute_finish_at"]
    )
    if calibration["status"] != "PASS":
        raise WindowPause("calibration paused after safe drain")
    value = {
        "status": "PASS",
        "pilot_cycle_seconds": cycle,
        "waves": waves,
        "calibration": calibration,
        "evaluation_estimates": evaluation.calibration_estimates(root),
        "source_hash": verify_source(root),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
    }
    write_once(summary, value)
    return value


def freeze_training_schedule(root: Path) -> dict[str, Any]:
    """Bind training cutoffs and the once-only feasibility decision to the budget."""
    window = active_window(root)
    budget = read_json(root / "budget.json")["decision"]
    finish = (
        frozen_phase_schedule(root)["evaluation_finish_at"]
        - 1.25 * budget["estimated_evaluation_seconds"]
    )
    expected = {
        "window_hash": window_hash(root),
        "budget_hash": file_sha256(root / "budget.json"),
        "training_finish_at": finish,
        "training_dispatch_stop_at": finish - 900,
    }
    path = root / "windows" / window["window_id"] / "training_schedule.json"
    if path.exists():
        value = read_json(path)
        if {k: value.get(k) for k in expected} != expected or type(value.get("fits")) is not bool:
            raise ProtocolViolation("frozen training schedule changed")
        return value
    value = {
        **expected,
        "fits": time.time() + 1.25 * budget["estimated_train_seconds"] + 900 <= finish,
        "decided_at": time.time(),
    }
    write_once(path, value)
    return value


def run_formal_training(root: Path) -> dict[str, Any]:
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
        else {"complete": 0, "total": 504},
        "evaluation": read_json(root / "evaluation_progress.json")
        if (root / "evaluation_progress.json").exists()
        else {"complete": 0, "total": 14784},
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
    window = active_window(root)
    budget = root / "budget.json"
    path = (
        root
        / "windows"
        / window["window_id"]
        / ("remaining_budget.json" if budget.exists() else "provisional_budget.json")
    )
    if path.exists():
        value = read_json(path)
        if value["window_hash"] != window_hash(root) or value["manifest_hash"] != file_sha256(
            root / "manifest.json"
        ):
            raise ProtocolViolation("window budget identity differs")
        return value
    snapshot = progress_snapshot(root)
    remaining_train = len(RUN_IDS) * TARGET_SAMPLES - sum(snapshot["cursors"]["FORMAL"].values())
    remaining_eval = 14784 - int(snapshot["evaluation"]["complete"])
    decision = read_json(budget)["decision"] if budget.exists() else None
    schedule = frozen_phase_schedule(root)
    remaining_seconds = (
        None
        if decision is None
        else (
            remaining_train / (len(RUN_IDS) * TARGET_SAMPLES) * decision["estimated_train_seconds"]
            + remaining_eval / 14784 * decision["estimated_evaluation_seconds"]
        )
    )
    now = time.time()
    value = {
        "manifest_hash": file_sha256(root / "manifest.json"),
        "window_hash": window_hash(root),
        "window_id": window["window_id"],
        "observed_at": now,
        "remaining_train_samples": remaining_train,
        "remaining_evaluation_shards": remaining_eval,
        "remaining_seconds_estimate": remaining_seconds,
        "complete_experiment_fits_window": None
        if remaining_seconds is None
        else now + 1.25 * remaining_seconds + 1800 <= schedule["evaluation_finish_at"],
        "budget_sha256": file_sha256(budget) if budget.exists() else None,
        "dispatch_policy": "BOUNDED_UNITS_THEN_SAFE_PAUSE; fixed science is not reduced",
        "phase_schedule_sha256": file_sha256(
            root / "windows" / window["window_id"] / "phase_schedule.json"
        ),
    }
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
    atomic_json(
        root / "execution_status.json",
        {
            "status": "RUNNING",
            "phase": phase,
            "window_id": active_window(root)["window_id"],
            "at": time.time(),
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
    validate_manifest(root)
    final_path = root / "final.json"
    if final_path.exists():
        if mode != "all" or read_json(final_path).get("status") != "COMPLETE":
            raise NeedsHandoff("terminal state forbids computation")
        return
    if mode != "preflight":
        verify_preflight(root)
        verify_local_commit(root)
    if mode in {"train", "evaluate", "summarize"}:
        validate_ready(root)
    if (
        mode in {"evaluate", "summarize"}
        and read_json(root / "training_summary.json").get("status") != "PASS"
    ):
        raise ProtocolViolation("training not complete")
    if mode == "summarize":
        from scripts import evaluate_stage_f31 as evaluation

        evaluation.verify_finished_evaluation(root, "EVALUATION")


def run_all(root: Path, workers: int) -> dict[str, Any]:
    from scripts import evaluate_stage_f31 as evaluation

    guard_execution_mode(root, "all")
    if (root / "final.json").exists():
        evaluation.verify_finished_evaluation(root, "EVALUATION")
        run_validation(root, "G5")
        return read_json(root / "final.json")
    require_dispatch(root)
    pilot = run_pilot_and_calibration(root, workers)
    freeze_plan_and_ready(root, pilot)
    save_window_budget(root)
    freeze_training_schedule(root)
    run_formal_training(root)
    require_dispatch(root)
    mark_phase(root, "EVALUATION")
    evaluation.freeze_tasks(root, "EVALUATION")
    result = evaluation.run_evaluation(
        root, "EVALUATION", workers, evaluation_finish_at(root, "EVALUATION")
    )
    if result["status"] != "PASS":
        raise WindowPause("evaluation paused after safe drain")
    mark_phase(root, "G5")
    run_validation(root, "G5")
    verify_history_inventory(root)
    check_deadline(frozen_phase_schedule(root)["statistics_finish_at"])
    summary = evaluation.summarize_complete(root)
    check_deadline(frozen_phase_schedule(root)["statistics_finish_at"])
    write_once(root / "summary.json", summary)
    final = {
        "status": "COMPLETE",
        "protocol": PROTOCOL,
        "started_at": validate_manifest(root)["started_at"],
        "ended_at": time.time(),
        "learning_evidence_status": summary["learning_evidence_status"],
        "promotion_status": "NOT_AUTHORIZED",
        "summary_sha256": file_sha256(root / "summary.json"),
    }
    write_once(root / "final.json", final)
    atomic_json(root / "execution_status.json", final)
    return final


def verify_complete_delivery(root: Path) -> dict[str, Any]:
    """Re-entry after completion is read-only, including the closed window."""
    from scripts import evaluate_stage_f31 as evaluation

    final = read_json(root / "final.json")
    if final.get("status") != "COMPLETE" or final.get("protocol") != PROTOCOL:
        raise NeedsHandoff("terminal record is not a complete F31 experiment")
    validate_manifest(root)
    verify_preflight(root)
    verify_local_commit(root)
    validate_ready(root)
    if not (root / "validation_g5.json").exists():
        raise ProtocolViolation("COMPLETE missing G5")
    run_validation(root, "G5")
    evaluation.verify_finished_evaluation(root, "EVALUATION")
    verify_history_inventory(root)
    if final.get("summary_sha256") != file_sha256(root / "summary.json"):
        raise ProtocolViolation("COMPLETE summary changed")
    closure = root / "windows" / active_window(root)["window_id"] / "closure.json"
    if closure.exists():
        saved = read_json(closure)
        if (
            not saved.get("safe_to_sleep")
            or saved.get("survivors")
            or saved.get("window_hash") != window_hash(root)
            or (root / "controller.lock").exists()
            or any(
                process_running(e["pid"], e["created_at"])
                for e in registered(root, active_window(root)["window_id"])
            )
        ):
            raise NeedsHandoff("COMPLETE cleanup not safely verified")
    return final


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
            "pilot",
            "train",
            "evaluate",
            "pause",
            "status",
            "summarize",
            "all",
            "watchdog",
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
    if args.mode == "status":
        print(json.dumps(status(root), ensure_ascii=False))
        return 0
    if args.mode == "pause":
        print(json.dumps(request_pause(root), ensure_ascii=False))
        return 0
    if args.mode == "watchdog":
        watchdog(root, args.controller_pid, args.controller_created, args.window_id)
        return 0
    if args.workers != 4:
        parser.error("F31 requires exactly four workers")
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
        elif args.mode == "all":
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
                from scripts import evaluate_stage_f31 as evaluation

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
                "pilot": "READY_FOR_FORMAL.json",
                "train": "training_summary.json",
                "evaluate": "evaluation_status.json",
                "summarize": "summary.json",
                "all": "final.json",
            }[args.mode]
            record_controller_exit(
                root,
                args.mode,
                "COMPLETE" if args.mode == "all" else "PASS_STAGE",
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
                "status": "ENGINEERING" if args.mode == "preflight" else category,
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


if __name__ == "__main__":
    raise SystemExit(main())
