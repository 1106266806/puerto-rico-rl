"""F55 explicit runtime adapter over the established PPO updater and transaction store."""

from __future__ import annotations

import dataclasses
import math
import os
import time
import traceback
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    seed_everything,
)
from puerto_rico.rl.ppo import (
    require_torch as require_torch,
)
from puerto_rico.rl.stage_f4 import f4_compositions_from_config, restore_f4_rng_state
from scripts import training_process_safety as native
from scripts.f39_assets import ASSET_ROOT, F21_ROOT, pool_source
from scripts.f39_assets import H_PATH as PARENT
from scripts.f40_update import validate_update_metrics as validate_base_metrics
from scripts.f44_evaluation import OperationDeadline
from scripts.f55_context import ENGINEERING, PROTOCOL, RUN_ROOT, ExecutionContext
from scripts.f55_context import WORKSPACE as ROOT
from scripts.f55_context import read as read_json
from scripts.f55_lease_clock import UnitDeadline, clock_diagnostic, validate_clock_shape
from scripts.f55_lease_clock import clock as update_clock
from scripts.f55_native import register
from scripts.f55_protocol import publish, sha
from scripts.f55_protocol import verify_source as check_source
from scripts.f55_spec import (
    RUN_IDS as RUN_IDS,
)
from scripts.f55_spec import (
    RUN_SPEC as RUN_SPEC,
)
from scripts.f55_spec import (
    WAVES as WAVES,
)
from scripts.f55_spec import (
    config_for_model as config_for_model,
)
from scripts.f55_spec import (
    curriculum as curriculum,
)
from scripts.f55_spec import (
    curriculum_identity as curriculum_identity,
)
from scripts.f55_spec import (
    objective as objective,
)
from scripts.f55_update import F55PPOUpdater
from scripts.stage_f20 import (
    RoleSidecar,
    collector_decision_deadline,
    file_sha256,
    restore_opponents,
    snapshot_opponents,
)
from scripts.stage_f21 import ProtocolViolation, check_deadline
from scripts.stage_f21 import sha256_json as sha256_json
from scripts.stage_f24 import F24PPORollout
from scripts.stage_f39_f41 import (
    INITIAL_UPDATES,
    LEARNING_RATE,
    OPTIMIZER_TRANSITION,
    PARENT_GLOBAL_STEPS,
    PILOT_SAMPLES,
    SAMPLES_PER_UPDATE,
    SEED_STRIDE,
    SEGMENT_SAMPLES,
    TARGET_SAMPLES,
    TEACHER_GLOBAL_STEPS,
    TEACHER_UPDATES,
)
from scripts.stage_f39_f41 import (
    PARENT_SHA256 as PARENT_SHA256,
)
from scripts.stage_f40 import GenerationStore as GenerationStore
from scripts.stage_f40 import RecoveryIdentity as BaseRecoveryIdentity
from scripts.stage_f40 import validate_core_config
from scripts.train_stage_f11 import _load_frozen_policies
from scripts.train_stage_f20 import _digest
from scripts.train_stage_f40 import save_checkpoint, write_once


@dataclasses.dataclass(frozen=True)
class RecoveryIdentity(BaseRecoveryIdentity):
    protocol: str
    run_kind: str
    run_id: str
    arm: str
    replicate: int
    parent_checkpoint_sha256: str
    parent_global_steps: int
    parent_update_count: int
    target_samples: int
    training_seed: int
    curriculum_hash: str
    started_at: float
    manifest_hash: str
    source_hash: str
    input_hash: str
    seed_hash: str
    plan_hash: str
    learning_rate: float
    effective_config_hash: str
    optimizer_transition: str
    objective_config_hash: str
    reference_checkpoint_sha256: str
    reference_config_hash: str
    uniform_anchor_beta: float
    numpy_version: str
    bank_sha256: str
    replay_seed: int

    def validate(self) -> None:
        spec = RUN_SPEC.get(self.run_id)
        if (
            not spec
            or self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
        ):
            raise ProtocolViolation("invalid F55 recovery identity")
        if (self.arm, self.replicate) != (spec["arm"], spec["replicate"]):
            raise ProtocolViolation("F55 arm/replicate differs")
        if (
            self.parent_checkpoint_sha256 != PARENT_SHA256
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count != INITIAL_UPDATES
            or self.reference_checkpoint_sha256 != PARENT_SHA256
        ):
            raise ProtocolViolation("F55 F21 model/Adam/teacher identity differs")
        if (
            self.uniform_anchor_beta != 0.10
            or self.learning_rate != LEARNING_RATE
            or self.optimizer_transition != OPTIMIZER_TRANSITION
            or self.numpy_version != np.__version__
            or type(self.training_seed) is not int
            or self.training_seed < 0
            or not math.isfinite(self.started_at)
        ):
            raise ProtocolViolation("F55 optimizer/runtime/seed differs")
        target = {"PILOT": PILOT_SAMPLES, "FORMAL": TARGET_SAMPLES}.get(self.run_kind)
        if (
            self.target_samples <= 0
            or self.target_samples % 2048
            or (target is not None and target != self.target_samples)
        ):
            raise ProtocolViolation("F55 target differs")
        if self.curriculum_hash != sha256_json(
            curriculum_identity(self.arm)
        ) or self.objective_config_hash != sha256_json(objective(self.arm)):
            raise ProtocolViolation("F55 objective/curriculum differs")
        for value in (
            self.manifest_hash,
            self.source_hash,
            self.input_hash,
            self.seed_hash,
            self.plan_hash,
            self.effective_config_hash,
            self.reference_config_hash,
            self.bank_sha256,
        ):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ProtocolViolation("invalid F55 hash")


def verify_source(root: Path) -> str:
    guard_root(root)
    check_source()
    return sha(RUN_ROOT / "source_manifest.json")


def guard_root(root: Path) -> None:
    ExecutionContext().validate()
    if root.resolve() != RUN_ROOT.resolve() and not root.resolve().is_relative_to(
        ENGINEERING.resolve()
    ):
        raise ValueError("F55 runtime root outside explicit context")


def verify_preflight(root: Path) -> None:
    from scripts.f55_migration import enabled, verify_inheritance

    if enabled():
        check_source()
        verify_inheritance()
        return
    first = read_json(RUN_ROOT / "validation_v1.json")
    if first.get("status") != "PASS" or first.get("source_manifest_sha256") != sha(
        RUN_ROOT / "source_manifest.json"
    ):
        raise ValueError("F55 science requires current full Q1")
    bank = read_json(RUN_ROOT / "bank/bank_manifest.json")
    if bank.get("status") != "FROZEN_VERIFIED":
        raise ValueError("F55 role bank not frozen")


def verify_local_commit(root: Path) -> None:
    value = read_json(ENGINEERING / "local_source_receipt.json")
    if value["status"] != "VERIFIED" or value["source_manifest_sha256"] != sha(
        RUN_ROOT / "source_manifest.json"
    ):
        raise ValueError("F55 source admission missing")


def validate_ready(root: Path) -> None:
    verify_preflight(root)
    if not read_json(RUN_ROOT / "budget.json")["fits"]:
        raise ValueError("formal budget refused")


def runtime_inputs(root: Path) -> tuple[dict[str, Any], PPOConfig, int]:
    from puerto_rico.rl.ppo import _config_from_payload

    guard_root(root)
    inputs = read_json(RUN_ROOT / "input_manifest.json")
    context = read_json(RUN_ROOT / "runtime_context.json")
    if context["input_hash"] != sha(RUN_ROOT / "input_manifest.json"):
        raise ValueError("runtime input identity differs")
    for text, digest in inputs["runtime_asset_hashes"].items():
        if sha(Path(text)) != digest:
            raise ValueError(f"runtime asset changed: {text}")
    if sha(PARENT) != PARENT_SHA256:
        raise ValueError("H weight changed")
    parent = _config_from_payload(context["parent_config"])
    if sha256_json(parent.to_dict()) != inputs["reference_config_hash"]:
        raise ValueError("H config differs")
    return inputs, parent, INITIAL_UPDATES


def validate_manifest(root: Path) -> dict[str, Any]:
    guard_root(root)
    value = read_json(root / "manifest.json")
    if value["protocol"] != PROTOCOL:
        raise ValueError("wrong runtime protocol")
    return dict(value)


def guard_root_stage(root: Path, kind: str) -> None:
    guard_root(root)
    if kind not in {"INSTRUMENT", "PILOT", "FORMAL"}:
        raise ValueError("stage outside F55 training")
    if (kind == "INSTRUMENT") != root.resolve().is_relative_to(ENGINEERING.resolve()):
        raise ValueError("instrument/science root mismatch")


def validate_lease(root: Path, lease: Mapping[str, Any]) -> None:
    guard_root(root)
    from scripts.f55_context import DEADLINE

    if lease["window_id"] != "0003" or lease["window_hash"] != sha(
        RUN_ROOT / "implementation_window.json"
    ):
        raise ValueError("foreign lease window")
    update_clock().validate(lease, DEADLINE)
    record = ENGINEERING / lease["issued_lease_record"]
    if not record.resolve().is_relative_to((ENGINEERING / "training_leases").resolve()):
        raise ValueError("issued lease record escaped engineering evidence")
    if read_json(record) != dict(lease):
        raise ValueError("issued lease evidence differs")
    if not lease["deadline_at"] <= lease["phase_finish_at"]:
        raise ValueError("update exceeds frozen phase lease")
    if lease["kind"] != "INSTRUMENT":
        schedule_name = (
            "pilot_cal_schedule.json" if lease["kind"] == "PILOT" else "phase_schedule.json"
        )
        key = "pilot_finish_at" if lease["kind"] == "PILOT" else "train_finish_at"
        if lease["phase_finish_at"] != read_json(RUN_ROOT / schedule_name)[key]:
            raise ValueError("phase lease identity differs")
    check_source()


def start_checkpoint(replicate: int) -> tuple[Path, str]:
    if not 0 <= replicate < 3:
        raise ProtocolViolation("invalid replicate")
    return PARENT, PARENT_SHA256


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
        input_hash=file_sha256(RUN_ROOT / "input_manifest.json"),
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
        bank_sha256=sha(RUN_ROOT / "bank/bank_manifest.json"),
        replay_seed=int(
            read_json(root / "seed_manifest.json")["namespaces"][
                f"REPLAY_{prefix}_s{spec['replicate']}"
            ]["base"]
        ),
    )
    identity.validate()
    return identity


def build_runtime(root: Path, run_id: str, kind: str) -> dict[str, Any]:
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
            raise ProtocolViolation("F55 Adam changed beyond learning rate")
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
            raise ProtocolViolation("F55 parent Adam/update identity differs")
        seed_everything(identity.training_seed)
    else:
        preview = torch.load(committed, map_location="cpu", weights_only=False)
        saved = preview.get("stage_f24_state")
        if not isinstance(saved, dict) or saved.get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ProtocolViolation("F55 checkpoint identity differs before weight loading")
        validate_core_config(preview, config)
        parent_preview = torch.load(PARENT, map_location="cpu", weights_only=False)
        if saved.get("objective") != objective(identity.arm) or saved.get(
            "reference_model_digest"
        ) != _digest(parent_preview["model_state"]):
            raise ProtocolViolation(
                "F55 checkpoint reference/objective differs before weight loading"
            )
        payload = load_checkpoint(committed, model, optimizer, config)
        if any(group["lr"] != config.learning_rate for group in optimizer.param_groups):
            raise ProtocolViolation("F55 restored Adam learning rate differs")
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
        raise ProtocolViolation("F55 reference counters differ")
    reference.eval()
    reference.requires_grad_(False)
    reference_digest = _digest(reference.state_dict())
    if reference_digest != _digest(reference_payload["model_state"]):
        raise ProtocolViolation("F55 loaded reference parameters differ")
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
        phase=f"stage_f55_{kind.lower()}_{run_id}",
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
        raise ProtocolViolation("F55 saved model/Adam counters differ")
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
    replay = None
    if identity.arm == "R":
        from scripts.f55_replay import RoleReplay

        replay = RoleReplay.load(RUN_ROOT / "bank/bank_manifest.json", identity.replay_seed)
        if saved is not None:
            replay.restore(saved["role_replay"])
            if replay.exposures != (added // 2048) * 8192:
                raise ProtocolViolation("F55 replay exposure/update counters differ")
    elif saved is not None and saved.get("role_replay") is not None:
        raise ProtocolViolation("F55 control unexpectedly consumed replay")
    updater = F55PPOUpdater(model, config, optimizer, reference, 0.10, 0.10)
    updater.configure_replay(identity.arm, replay)
    runtime = {
        "root": root,
        "model": model,
        "optimizer": optimizer,
        "collector": collector,
        "updater": updater,
        "role_replay": replay,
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

    from scripts.f55_migration import enabled

    if enabled():
        from scripts.f55_migration_rehearsal import verify_restored_runtime

        verify_restored_runtime(runtime)
    return runtime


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
    validate_lease(runtime["root"], lease)
    with UnitDeadline(float(lease["deadline_at"]), lease["lease_clock"]["deadline_monotonic_ns"]):
        return _execute_one_update(runtime, lease)


def _execute_one_update(runtime: dict[str, Any], lease: Mapping[str, Any]) -> dict[str, Any]:
    store: GenerationStore = runtime["store"]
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
        raise ProtocolViolation("F55 stale or oversized update lease")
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
        raise ProtocolViolation("F55 rollout/sidecar shape differs")
    started = time.perf_counter()
    update = runtime["updater"].update(buffer, flags, 0.0, deadline_at=deadline)
    update_seconds = time.perf_counter() - started
    validate_update_metrics(update)
    if _digest(runtime["reference"].state_dict()) != runtime["reference_digest"] or any(
        p.grad is not None for p in runtime["reference"].parameters()
    ):
        raise ValueError("frozen teacher changed or acquired gradients")
    torch = require_torch()
    for tensor in runtime["model"].state_dict().values():
        if not torch.isfinite(tensor).all():
            raise FloatingPointError("F55 model parameter nonfinite")
    for state in runtime["optimizer"].state.values():
        for value in state.values():
            if isinstance(value, torch.Tensor) and not torch.isfinite(value).all():
                raise FloatingPointError("F55 Adam state nonfinite")
    if any(int(value) != 0 for value in collector.health.values()):
        raise ProtocolViolation("F55 collector health violation")
    if collector.next_episode_id > runtime["namespace_count"]:
        raise ProtocolViolation("F55 episode seed bound exceeded")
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
        "role_replay": runtime["role_replay"].snapshot()
        if runtime["role_replay"] is not None
        else None,
        "last_role_samples": int(flags.sum()),
    }
    receipt = {
        **bindings,
        "task_id": lease["task_id"],
        "window_id": lease["window_id"],
        "window_hash": lease["window_hash"],
        "deadline_at": lease["deadline_at"],
        "dispatched_at": lease["dispatched_at"],
        "phase_finish_at": lease["phase_finish_at"],
        "lease_clock": dict(lease["lease_clock"]),
        "issued_lease_record": lease["issued_lease_record"],
        "kind": lease["kind"],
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
    validate_lease(runtime["root"], lease)
    committed = store.commit(
        payload,
        receipt,
        deadline,
        commit_guard=lambda: validate_lease(runtime["root"], lease),
    )
    runtime["added"] = after
    runtime["telemetry"] = telemetry
    return committed


def make_lease(root: Path, run: str, kind: str, before: int, finish: float) -> dict[str, Any]:
    from scripts.f55_context import DEADLINE

    timing = update_clock().issue(min(finish, DEADLINE))
    identity = recovery_identity(root, run, kind)
    stamp = timing["lease_clock"]
    relative = (
        Path("training_leases")
        / kind
        / run
        / f"{before + 2048}_{stamp['owner_created_ticks']}_{stamp['dispatched_monotonic_ns']}.json"
    )
    value = dict(
        task_id=f"{kind}/{run}/{before + 2048}",
        kind=kind,
        phase_finish_at=finish,
        run_id=run,
        from_samples=before,
        to_samples=before + 2048,
        **timing,
        issued_lease_record=relative.as_posix(),
        window_id="0003",
        window_hash=sha(RUN_ROOT / "implementation_window.json"),
        **training_lease_bindings(root, identity, before),
    )
    publish(ENGINEERING / relative, value)
    return value


def worker(channel: Any, root_text: str, run: str, kind: str, target: int, finish: float) -> None:
    from scripts.f55_deadline import arm_native_deadline

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("training worker identity unavailable")
    register(own, "f55_training_worker", native.identity(os.getppid()))
    arm_native_deadline(finish)
    root = Path(root_text)
    lease = None
    try:
        with OperationDeadline(min(time.time() + 300, finish)):
            runtime = build_runtime(root, run, kind)
        channel.send(dict(status="READY", run_id=run))
        while runtime["added"] < target:
            if update_clock().sample()["at"] >= finish - 900:
                raise TimeoutError("training stop-dispatch reached")
            lease = make_lease(root, run, kind, runtime["added"], finish)
            receipt = execute_one_update(runtime, lease)
            channel.send(dict(status="UPDATE", run_id=run, added=runtime["added"], receipt=receipt))
        channel.send(dict(status="COMPLETE", run_id=run, added=runtime["added"]))
    except BaseException as error:
        value = dict(
            status="ERROR_OR_UNKNOWN",
            run_id=run,
            kind=kind,
            error=str(error),
            traceback=traceback.format_exc(),
            at=time.time_ns() / 1_000_000_000,
            issued_lease=lease,
            clock_observation=clock_diagnostic(),
            clock_rejection=getattr(error, "reason", None),
            rejection_observation=getattr(error, "observation", None),
        )
        publish(ENGINEERING / "training_failures" / f"{run}_{time.time_ns()}.json", value)
        channel.send(value)
        raise
    finally:
        channel.close()


def run_training_wave(
    root: Path, wave: Any, target: int, kind: str, finish: float
) -> dict[str, Any]:
    import sys
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from scripts.f55_native import run_command
    from scripts.f55_protocol import env

    guard_root_stage(root, kind)
    if tuple(wave) not in tuple(tuple(w) for w in WAVES):
        raise ValueError("noncanonical paired wave")
    started = time.time()
    receipts = []
    abort = ENGINEERING / "training_abort" / f"{kind}_{target}.json"
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(
                run_command,
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.f55_training",
                    str(root),
                    run,
                    kind,
                    str(target),
                    str(finish),
                ],
                f"training_{kind}_{run}_{target}",
                finish,
                env(),
                ready_record=ENGINEERING
                / "training_progress"
                / f"{kind}_{run}_{target}.ready.json",
                abort_record=abort,
            )
            for run in wave
        ]
        try:
            for future in as_completed(futures):
                receipts.append(future.result())
        except BaseException as error:
            if not abort.exists():
                publish(abort, dict(error=str(error), at=time.time()))
            raise
    return dict(
        status="PASS",
        wave=list(wave),
        target=target,
        wall_seconds=time.time() - started,
        commands=receipts,
    )


def run_phase(kind: str, finish: float) -> dict[str, Any]:
    if kind not in {"PILOT", "FORMAL"}:
        raise ValueError("unknown scientific training phase")
    started = time.time()
    target = PILOT_SAMPLES if kind == "PILOT" else TARGET_SAMPLES
    levels = (
        [PILOT_SAMPLES]
        if kind == "PILOT"
        else list(range(SEGMENT_SAMPLES, TARGET_SAMPLES + 1, SEGMENT_SAMPLES))
    )
    for level in levels:
        for wave in WAVES:
            run_training_wave(RUN_ROOT, wave, level, kind, finish)
        for run in RUN_IDS:
            store = GenerationStore(
                RUN_ROOT / kind.lower() / run, recovery_identity(RUN_ROOT, run, kind)
            )
            if store.committed_samples() != level:
                raise ValueError("incomplete six-route barrier")
        publish(
            RUN_ROOT / kind.lower() / f"barrier_{level:09d}.json",
            dict(status="PASS", samples_per_route=level, at=time.time()),
        )
    from scripts.stage_f39_f41 import validate_distribution

    endpoints = {}
    for run in RUN_IDS:
        store = GenerationStore(
            RUN_ROOT / kind.lower() / run, recovery_identity(RUN_ROOT, run, kind)
        )
        checkpoint = store.committed_checkpoint()
        if checkpoint is None:
            raise ValueError("missing completed endpoint")
        payload = require_torch().load(checkpoint, map_location="cpu", weights_only=False)
        saved = payload["stage_f24_state"]
        samples = {
            k: v["sample_count"]
            for k, v in saved["collector_state"]["distribution"]["buckets"].items()
        }
        distribution = validate_distribution(samples, "C", target)
        endpoints[run] = dict(
            path=str(checkpoint),
            sha256=sha(checkpoint),
            curriculum=distribution,
            completed_games=saved["telemetry"]["completed_games"],
            role_samples=saved["telemetry"]["role_samples"],
        )
    value = dict(
        status="PASS",
        routes=6,
        endpoints=endpoints,
        samples=6 * target,
        updates=6 * target // 2048,
        wall_seconds=time.time() - started,
        ended_at=time.time(),
    )
    publish(RUN_ROOT / f"{kind.lower()}_result.json", value)
    return value


def verify_receipt_window(root: Path, receipt: Mapping[str, Any]) -> None:
    guard_root(root)
    from scripts.f55_context import DEADLINE

    validate_clock_shape(receipt, DEADLINE)
    if (
        receipt["window_id"] != "0003"
        or receipt["window_hash"] != sha(RUN_ROOT / "implementation_window.json")
        or not receipt["dispatched_at"] < receipt["deadline_at"] <= DEADLINE
        or receipt["deadline_at"] - receipt["dispatched_at"] > 900.01
    ):
        raise ValueError("training receipt window/lease differs")


def validate_update_metrics(value: Mapping[str, Any]) -> None:
    validate_base_metrics({k: v for k, v in value.items() if not k.startswith("replay_")})
    if value.get("replay_coefficient") not in (0.0, 0.10) or value.get("replay_exposures") not in (
        0,
        8192,
    ):
        raise ValueError("F55 replay telemetry differs")
    if (
        type(value.get("replay_loss")) not in (int, float)
        or not math.isfinite(value["replay_loss"])
        or value["replay_loss"] < -1e-5
    ):
        raise ValueError("F55 replay loss nonfinite or negative")
    if (value["replay_coefficient"] == 0.0) != (value["replay_exposures"] == 0):
        raise ValueError("F55 replay loss/exposure mismatch")


class FileChannel:
    def __init__(self, path: Path):
        self.path = path

    def send(self, value: dict[str, Any]) -> None:
        if value.get("status") == "READY":
            publish(self.path.with_suffix(".ready.json"), dict(value, at=time.time()))
        publish(self.path, dict(value, at=time.time()), mutable=True)

    def close(self) -> None:
        pass


def main() -> int:
    import sys

    if len(sys.argv) != 6:
        raise ValueError("explicit F55 worker arguments required")
    root_text, run, kind, target, finish = sys.argv[1:]
    channel = FileChannel(ENGINEERING / "training_progress" / f"{kind}_{run}_{target}.json")
    worker(channel, root_text, run, kind, int(target), float(finish))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
