"""F20 G1 preflight and bounded, disposable PPO/recovery validation.

Formal pilot, training and evaluation are intentionally unavailable until G1
passes and the remaining F20 scheduler/evaluator is implemented.
"""

from __future__ import annotations

import argparse
import dataclasses
import enum
import hashlib
import json
import multiprocessing as mp
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    seed_everything,
)
from puerto_rico.rl.stage_f4 import (  # noqa: E402
    F4PPORollout,
    f4_compositions_from_config,
    validate_f4_sample_floors,
    verify_frozen_opponents,
)
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    PARENT_STEP,
    PILOT_SAMPLES,
    PROTOCOL,
    ROOT_NAME,
    SAMPLES_PER_ROLLOUT,
    F20PPOUpdater,
    RoleSidecar,
    active_unit_deadline,
    atomic_json,
    can_dispatch,
    check_deadline,
    choose_target,
    clock_seconds,
    collector_decision_deadline,
    expected_game_counts,
    file_sha256,
    load_f20_checkpoint,
    make_seed_plan,
    read_json,
    restore_f20_collector,
    save_f20_checkpoint,
    update_extra,
    utc_now,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

G1_ROOT = ROOT / "runs" / "ppo_baseline" / "stage_f20_role_exploration" / "g1"
G1_SEED = 910_000_019
FORMAL_ROOT = ROOT / "runs" / "ppo_baseline" / ROOT_NAME
_LITERAL_SEED = re.compile(r'"(?:seed|game_seed|continuation_seed|cf_seed)"\s*:\s*([0-9]+)')
_SEED_LIST = re.compile(r'"(?:seeds|eval_seeds|game_seeds)"\s*:\s*\[([^\]]*)\]', re.S)
_CURSOR = re.compile(r'"episode_cursor"\s*:\s*([0-9]+)')


def _history_seed_audit() -> dict[str, Any]:
    """Scan archived seed results and bound every observed training progression."""
    values: set[int] = {G1_SEED}
    intervals: set[tuple[int, int]] = set()
    reservations: set[tuple[int, int]] = set()
    progressions: set[tuple[int, int, int]] = set()
    provenance: list[dict[str, Any]] = []
    formulas: list[tuple[Path, int, int]] = []
    cursor_sources: list[tuple[Path, int]] = []
    for path in (ROOT / "runs").rglob("*.json"):
        if FORMAL_ROOT == path or FORMAL_ROOT in path.parents:
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        found = {int(item) for item in _LITERAL_SEED.findall(raw)}
        for block in _SEED_LIST.findall(raw):
            found.update(int(item) for item in re.findall(r"(?<![0-9])[0-9]+(?![0-9])", block))
        values.update(found)
        cursors = [int(item) for item in _CURSOR.findall(raw)]
        if cursors:
            cursor_sources.append((path, max(cursors)))
        if any(
            token in raw
            for token in ('"seed_namespaces"', '"training_seed_base"', '"training_seed_namespace"')
        ):
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError as error:
                raise ValueError(f"historical seed metadata malformed: {path}") from error
            if isinstance(payload, dict):
                namespaces = payload.get("seed_namespaces", {})
                if isinstance(namespaces, dict):
                    for namespace in namespaces.values():
                        if (
                            isinstance(namespace, dict)
                            and "start" in namespace
                            and "count" in namespace
                        ):
                            # A namespace reservation is not evidence that every
                            # value in its interval was actually used. The F20
                            # protocol excludes observed seeds and bounded runs.
                            reservations.add((int(namespace["start"]), int(namespace["count"])))
                base = payload.get("training_seed_base")
                stride = payload.get("training_seed_stride")
                nested = payload.get("training_seed_namespace")
                if isinstance(nested, dict) and "base" in nested and "stride" in nested:
                    base, stride = nested["base"], nested["stride"]
                if base is not None and stride is not None:
                    formulas.append((path, int(base), int(stride)))
        if found or cursors or '"seed_namespaces"' in raw or '"training_seed_base"' in raw:
            provenance.append({"path": str(path.relative_to(ROOT)), "sha256": file_sha256(path)})
    # Training formulas are bounded by completed checkpoint/log episode cursors.
    for path, base, stride in formulas:
        family = path.parent
        matching = [
            cursor
            for source, cursor in cursor_sources
            if family == source.parent or family in source.parents
        ]
        if not matching:
            # A nested run often stores its cursor one level above the metadata.
            matching = [
                cursor for source, cursor in cursor_sources if family.parent == source.parent
            ]
        if not matching:
            raise ValueError(f"historical training episode upper bound missing: {path}")
        progressions.add((base, stride, max(matching) + 4))
    return {
        "values": values,
        "intervals": intervals,
        "progressions": progressions,
        "reservations": reservations,
        "provenance": provenance,
        "formula_sources": len(formulas),
        "cursor_sources": len(cursor_sources),
    }


def formal_g0(root: Path = FORMAL_ROOT) -> dict[str, Any]:
    manifest = read_json(root / "manifest.json")
    started_at, deadline_at = clock_seconds(manifest)
    if time.time() >= deadline_at:
        raise TimeoutError("F20 formal budget has expired")
    verified = preflight()
    contract, _source, _config, parent = _inputs()
    expected_inputs = {
        "protocol": contract["protocol"],
        "parent_sha256": file_sha256(parent),
        "ppo_config_sha256": file_sha256(ROOT / str(contract["ppo_config"])),
        "f4_config_sha256": file_sha256(ROOT / str(contract["f4_source_config"])),
        "frozen_registry_hash": verified["frozen_registry_hash"],
        "f19_integrity_sha256": file_sha256(
            ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json"
        ),
        "game_counts": expected_game_counts(),
    }
    input_path = root / "input_manifest.json"
    if input_path.exists():
        if read_json(input_path) != expected_inputs:
            raise ValueError("F20 input manifest changed on resume")
    else:
        atomic_json(input_path, expected_inputs)
    seed_path = root / "seed_manifest.json"
    if seed_path.exists():
        frozen_seeds = read_json(seed_path)
    else:
        history = _history_seed_audit()
        namespaces = make_seed_plan(
            history["values"], sorted(history["intervals"]), sorted(history["progressions"])
        )
        frozen_seeds = {
            "protocol": contract["protocol"],
            "namespaces": namespaces,
            "historical_literal_count": len(history["values"]),
            "historical_intervals": [list(item) for item in sorted(history["intervals"])],
            "historical_reservations_not_counted_as_used": [
                list(item) for item in sorted(history["reservations"])
            ],
            "historical_progressions": [list(item) for item in sorted(history["progressions"])],
            "historical_sources": history["provenance"],
            "formula_sources": history["formula_sources"],
            "cursor_sources": history["cursor_sources"],
            "g1_excluded_seed": G1_SEED,
        }
        atomic_json(seed_path, frozen_seeds)
    if set(frozen_seeds["namespaces"]) != set(
        (
            "TRAIN_r0",
            "TRAIN_r1",
            "TRAIN_r2",
            "PILOT_TRAIN_r0",
            "PILOT_TRAIN_r1",
            "PILOT_TRAIN_r2",
            "PILOT_EVAL",
            "DEV",
            "HOLDOUT",
            "REPLAY",
        )
    ):
        raise ValueError("F20 seed namespace list differs")
    checkpoint = {
        "checkpoint": "G0",
        "status": "PASS",
        "started_at": started_at,
        "deadline_at": deadline_at,
        "completed_at_utc": utc_now(),
        "evidence_paths": [str(input_path), str(seed_path)],
        "missing": [],
        "next_command": "python scripts/train_stage_f20.py --mode all --workers 4",
    }
    atomic_json(root / "checkpoints/G0.json", checkpoint)
    return checkpoint


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _inputs() -> tuple[dict[str, Any], dict[str, Any], PPOConfig, Path]:
    contract = _read_json(ROOT / "configs" / "ppo_stage_f20_role_exploration.json")
    if contract.get("protocol") != PROTOCOL or contract.get("formal_training_enabled") is not True:
        raise ValueError("F20 G1 contract identity/authorization differs")
    parent = ROOT / str(contract["starting_champion"]["checkpoint"])
    if not parent.is_file() or _sha256(parent) != contract["starting_champion"]["sha256"]:
        raise ValueError("F20 D0 parent missing or SHA-256 differs")
    source = _read_json(ROOT / str(contract["f4_source_config"]))
    ppo_payload = _read_json(ROOT / str(contract["ppo_config"]))
    ppo_payload["hidden_dims"] = tuple(ppo_payload["hidden_dims"])
    ppo_payload["eval_seeds"] = tuple(ppo_payload["eval_seeds"])
    config = PPOConfig(**ppo_payload)
    config.validate()
    if (
        config.rollout_steps,
        config.num_envs,
        config.minibatch_size,
        config.update_epochs,
        config.hidden_dims,
        config.reward_type,
    ) != (512, 4, 512, 4, (128, 128), "terminal_rank"):
        raise ValueError("F20 PPO base configuration differs")
    return contract, source, config, parent


def preflight() -> dict[str, Any]:
    started = time.perf_counter()
    contract, source, config, parent = _inputs()
    checked = verify_frozen_opponents(source, ROOT)
    if checked["status"] != "PASS":
        raise ValueError(f"F20 frozen opponents differ: {checked['errors']}")
    f19 = _read_json(ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json")
    if f19.get("status") != "PASS" or f19.get("source_input_model_and_historical_hashes") != "PASS":
        raise ValueError("F19 integrity is incomplete")
    return {
        "status": "PASS",
        "protocol": PROTOCOL,
        "parent_sha256": _sha256(parent),
        "config": config.to_dict(),
        "frozen_registry_hash": checked["registry"]["registry_hash"],
        "curriculum_compositions": len(f4_compositions_from_config(source)),
        "seconds": time.perf_counter() - started,
    }


def _runtime(
    *, resume: Path | None = None
) -> tuple[Any, Any, F4PPORollout, F20PPOUpdater, PPOConfig, dict[str, str]]:
    torch = require_torch()
    contract, source, config, parent = _inputs()
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    identity = {
        "parent": str(contract["starting_champion"]["sha256"]),
        "ppo_config": _sha256(ROOT / str(contract["ppo_config"])),
        "f4_config": _sha256(ROOT / str(contract["f4_source_config"])),
        **{
            path.as_posix(): _sha256(ROOT / path)
            for path in (
                Path("src/puerto_rico/rl/ppo.py"),
                Path("src/puerto_rico/rl/stage_f4.py"),
                Path("scripts/stage_f20.py"),
                Path("src/puerto_rico/rl/action_codec.py"),
                Path("src/puerto_rico/rl/observation.py"),
                Path("src/puerto_rico/rl/crossplay.py"),
                Path("scripts/train_stage_f20.py"),
            )
        },
    }
    saved: dict[str, Any] | None = None
    if resume is None:
        parent_payload = load_checkpoint(parent, model, optimizer, config)
        if int(parent_payload["global_env_steps"]) != PARENT_STEP:
            raise ValueError("F20 parent global step differs")
    else:
        _payload, saved = load_f20_checkpoint(
            resume,
            model,
            optimizer,
            config,
            run_id="G1_A",
            target=524_288,
            source_hashes=identity,
        )
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    collector_state: Mapping[str, Any] | None = None
    if saved is None:
        seed_everything(G1_SEED)
    else:
        collector_state = saved["collector_state"]
    sidecar = RoleSidecar(4, config.num_envs)
    collector = F4PPORollout(
        model,
        config,
        f4_compositions_from_config(source),
        frozen,
        phase="stage_f20_g1",
        episode_start=int(collector_state["episode_cursor"]) if collector_state is not None else 0,
        distribution_state=collector_state["distribution"] if collector_state is not None else None,
        health_state=collector_state["health"] if collector_state is not None else None,
        training_seed_base=G1_SEED,
        training_seed_stride=1_000_003,
        scheduler_state=collector_state["sample_weighted_scheduler"]
        if collector_state is not None
        else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=sidecar.hook,
    )
    if saved is not None:
        restore_f20_collector(collector, saved)
    updater = F20PPOUpdater(model, config, optimizer)
    return model, optimizer, collector, updater, config, identity


def _one_update(
    collector: F4PPORollout, updater: F20PPOUpdater
) -> tuple[dict[str, Any], dict[str, float]]:
    sidecar = RoleSidecar(4, collector.config.num_envs)
    collector.sample_hook = sidecar.hook
    buffer, rollout_stats = collector.collect(steps=4)
    flags = sidecar.verify(buffer)
    update_stats = updater.update(buffer, flags, 0.0)
    if not all(np.isfinite(v) for v in update_stats.values()):
        raise FloatingPointError("F20 G1 update produced nonfinite metrics")
    return rollout_stats, update_stats


def _digest(value: Any) -> str:
    payload = json.dumps(_canonical(value), sort_keys=True, separators=(",", ":"))
    return _sha_bytes(payload.encode("utf-8"))


def _sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical(value: Any) -> Any:
    """Compare checkpoint state by values, excluding pickle storage addresses."""

    torch = require_torch()
    if isinstance(value, torch.Tensor):
        array = value.detach().cpu().contiguous().numpy()
        return {
            "tensor": str(array.dtype),
            "shape": list(array.shape),
            "sha256": _sha_bytes(array.tobytes()),
        }
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        return {
            "array": str(array.dtype),
            "shape": list(array.shape),
            "sha256": _sha_bytes(array.tobytes()),
        }
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, random.Random):
        return {"rng": _canonical(value.getstate())}
    if isinstance(value, enum.Enum):
        return {
            "enum": f"{type(value).__module__}.{type(value).__qualname__}",
            "value": _canonical(value.value),
        }
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "class": f"{type(value).__module__}.{type(value).__qualname__}",
            "fields": {
                field.name: _canonical(getattr(value, field.name))
                for field in dataclasses.fields(value)
            },
        }
    if isinstance(value, Mapping):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, (set, frozenset)):
        entries = [_canonical(item) for item in value]
        return sorted(entries, key=lambda item: json.dumps(item, sort_keys=True))
    if isinstance(value, bytes):
        return {"bytes_sha256": _sha_bytes(value)}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if hasattr(value, "__dict__"):
        return {
            "class": f"{type(value).__module__}.{type(value).__qualname__}",
            "fields": _canonical(vars(value)),
        }
    raise TypeError(f"unsupported G1 comparison value: {type(value)}")


def _summary(
    model: Any,
    optimizer: Any,
    collector: F4PPORollout,
    rollout: Mapping[str, Any],
    update: Mapping[str, float],
) -> dict[str, Any]:
    collector_state = collector.state_snapshot()
    collector_state.pop("lanes")
    collector_state["active_game_states"] = [
        {
            "state": _canonical(lane.env.state),
            "opponents": {str(seat): _digest(policy) for seat, policy in lane.opponents.items()},
        }
        for lane in collector.lanes
    ]
    return {
        "model_digest": _digest(model.state_dict()),
        "optimizer_digest": _digest(optimizer.state_dict()),
        "collector_digest": _digest(collector_state),
        "rollout": {
            key: value
            for key, value in rollout.items()
            if key not in {"rollout_seconds", "env_steps_per_second"}
        },
        "update": dict(update),
    }


def g1_smoke(root: Path = G1_ROOT) -> dict[str, Any]:
    started = time.perf_counter()
    _contract, _source, _config, parent = _inputs()
    before = _sha256(parent)
    model, optimizer, collector, updater, config, identity = _runtime()
    first_rollout, first_update = _one_update(collector, updater)
    root.mkdir(parents=True, exist_ok=True)
    checkpoint = save_f20_checkpoint(
        root / "g1_recovery.pt",
        model,
        optimizer,
        config,
        collector,
        run_id="G1_A",
        target=524_288,
        global_steps=PARENT_STEP + 16,
        update_count=1,
        seed=G1_SEED,
        source_hashes=identity,
    )
    second_rollout, second_update = _one_update(collector, updater)
    expected = _summary(model, optimizer, collector, second_rollout, second_update)
    expected_path = root / "uninterrupted_second_update.json"
    expected_path.write_text(json.dumps(expected, sort_keys=True, default=str), encoding="utf-8")
    command = [
        sys.executable,
        str(ROOT / "scripts/train_stage_f20.py"),
        "--mode",
        "g1-child",
        "--root",
        str(root),
    ]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if completed.returncode:
        raise RuntimeError(f"F20 cross-process recovery failed: {completed.stderr[-3000:]}")
    actual = _read_json(root / "restored_second_update.json")
    if actual != expected:
        differences = sorted(key for key in expected if expected[key] != actual.get(key))
        raise RuntimeError(f"F20 cross-process recovery differs at {differences}")
    if _sha256(parent) != before:
        raise RuntimeError("F20 parent checkpoint changed during G1")
    return {
        "status": "PASS",
        "first_rollout": first_rollout["health"],
        "first_update": first_update,
        "second_update_equal": True,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": _sha256(checkpoint),
        "parent_sha256_unchanged": before,
        "seconds": time.perf_counter() - started,
    }


def _child(root: Path) -> None:
    model, optimizer, collector, updater, _config, _identity = _runtime(
        resume=root / "g1_recovery.pt"
    )
    rollout, update = _one_update(collector, updater)
    value = _summary(model, optimizer, collector, rollout, update)
    (root / "restored_second_update.json").write_text(
        json.dumps(value, sort_keys=True, default=str), encoding="utf-8"
    )


def formal_source_hashes() -> dict[str, str]:
    paths = (
        "scripts/stage_f20.py",
        "scripts/train_stage_f20.py",
        "scripts/evaluate_stage_f20.py",
        "src/puerto_rico/rl/ppo.py",
        "src/puerto_rico/rl/stage_f4.py",
        "src/puerto_rico/rl/stage_f4_eval.py",
        "src/puerto_rico/rl/crossplay.py",
        "src/puerto_rico/rl/env.py",
        "src/puerto_rico/rl/observation.py",
        "src/puerto_rico/rl/action_codec.py",
        "configs/ppo_stage_f20_role_exploration.json",
    )
    return {item: file_sha256(ROOT / item) for item in paths}


def freeze_source(root: Path = FORMAL_ROOT) -> dict[str, Any]:
    payload = {"protocol": "stage_f20_role_exploration_v1", "files": formal_source_hashes()}
    path = root / "source_manifest.json"
    if path.exists():
        if read_json(path) != payload:
            raise ValueError("F20 source changed after G1 freeze")
    else:
        atomic_json(path, payload)
    return payload


def _formal_recovery_identity(
    root: Path,
    run_id: str,
    target: int,
    seed: int,
    *,
    pilot: bool,
) -> dict[str, Any]:
    manifest = read_json(root / "manifest.json")
    return {
        "protocol": manifest["protocol"],
        "run_id": run_id,
        "arm": run_id[-1],
        "replicate": int(run_id[-2]),
        "target_samples": PILOT_SAMPLES if pilot else target,
        "training_seed": seed,
        "started_at": manifest["started_at_utc"],
        "deadline_at": manifest["deadline_at_utc"],
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "input_manifest_hash": file_sha256(root / "input_manifest.json"),
        "seed_manifest_hash": file_sha256(root / "seed_manifest.json"),
        "frozen_plan_hash": "PILOT" if pilot else file_sha256(root / "frozen_plan.json"),
    }


def formal_runtime(
    root: Path,
    run_id: str,
    target: int,
    seed: int,
    *,
    pilot: bool,
) -> tuple[
    Any,
    Any,
    F4PPORollout,
    F20PPOUpdater,
    PPOConfig,
    dict[str, str],
    dict[str, Any],
    int,
    int,
    dict[str, float],
]:
    if read_json(root / "source_manifest.json")["files"] != formal_source_hashes():
        raise ValueError("F20 executable source identity changed")
    if not pilot:
        ready = read_json(root / "READY_FOR_FORMAL.json")
        manifest = read_json(root / "manifest.json")
        if (
            ready.get("status") != "PASS"
            or ready.get("target") != target
            or ready.get("started_at_utc") != manifest["started_at_utc"]
            or ready.get("deadline_at_utc") != manifest["deadline_at_utc"]
        ):
            raise ValueError("F20 formal readiness gate is not PASS")
    contract, source, config, parent = _inputs()
    if (config.rollout_steps, config.num_envs) != (512, 4):
        raise ValueError("F20 formal rollout shape differs")
    torch = require_torch()
    configure_torch_threads(1)
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    source_hashes = formal_source_hashes()
    source_hashes["input_manifest"] = file_sha256(root / "input_manifest.json")
    source_hashes["seed_manifest"] = file_sha256(root / "seed_manifest.json")
    source_hashes["source_manifest"] = file_sha256(root / "source_manifest.json")
    if not pilot:
        source_hashes["frozen_plan"] = file_sha256(root / "frozen_plan.json")
    recovery_identity = _formal_recovery_identity(root, run_id, target, seed, pilot=pilot)
    run_dir = root / ("pilot" if pilot else "formal") / run_id
    latest = run_dir / "latest.pt"
    saved: dict[str, Any] | None = None
    if latest.exists():
        payload, saved = load_f20_checkpoint(
            latest,
            model,
            optimizer,
            config,
            run_id=run_id,
            target=524_288 if pilot else target,
            source_hashes=source_hashes,
            recovery_identity=recovery_identity,
        )
    else:
        payload = load_checkpoint(parent, model, optimizer, config)
        if int(payload["global_env_steps"]) != PARENT_STEP:
            raise ValueError("F20 D0 parent global step differs")
    frozen, registry, hashes, _pool = _load_frozen_policies(ROOT, source)
    collector_state: Mapping[str, Any] | None = saved["collector_state"] if saved else None
    if collector_state is None:
        seed_everything(seed)
    collector = F4PPORollout(
        model,
        config,
        f4_compositions_from_config(source),
        frozen,
        phase=f"stage_f20_{run_id}",
        episode_start=int(collector_state["episode_cursor"]) if collector_state else 0,
        distribution_state=collector_state["distribution"] if collector_state else None,
        health_state=collector_state["health"] if collector_state else None,
        training_seed_base=seed,
        training_seed_stride=1_000_003,
        scheduler_state=collector_state["sample_weighted_scheduler"] if collector_state else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=hashes,
        learner_seat_formula="episode_id_mod_4",
        sample_hook=None,
    )
    if saved:
        restore_f20_collector(collector, saved)
    updater = F20PPOUpdater(model, config, optimizer)
    added = int(payload["global_env_steps"]) - PARENT_STEP
    parent_updates = int(torch.load(parent, map_location="cpu", weights_only=False)["update_count"])
    updates = added // SAMPLES_PER_ROLLOUT
    if int(payload["update_count"]) != parent_updates + updates:
        raise ValueError("F20 resumed PPO update count differs")
    if added < 0 or added % SAMPLES_PER_ROLLOUT or added > (PILOT_SAMPLES if pilot else target):
        raise ValueError("F20 resumed sample count differs")
    telemetry = (
        dict(saved["telemetry_state"])
        if saved and isinstance(saved.get("telemetry_state"), dict)
        else {"role_samples": 0.0, "rollout_seconds": 0.0, "update_seconds": 0.0}
    )
    if saved and saved.get("telemetry_state") is None and not pilot:
        raise ValueError("F20 formal checkpoint lacks cumulative telemetry")
    return (
        model,
        optimizer,
        collector,
        updater,
        config,
        source_hashes,
        recovery_identity,
        added,
        updates,
        telemetry,
    )


def formal_run_segment(
    root_text: str,
    run_id: str,
    target: int,
    segment_end: int,
    seed: int,
    pilot: bool,
    deadline_at: float,
) -> dict[str, Any]:
    root = Path(root_text)
    started = time.perf_counter()
    model, optimizer, collector, updater, config, hashes, identity, added, updates, telemetry = (
        formal_runtime(root, run_id, target, seed, pilot=pilot)
    )
    if segment_end > (PILOT_SAMPLES if pilot else target) or segment_end % SAMPLES_PER_ROLLOUT:
        raise ValueError("F20 segment endpoint differs")
    run_dir = root / ("pilot" if pilot else "formal") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    parent_updates = int(
        require_torch().load(_inputs()[3], map_location="cpu", weights_only=False)["update_count"]
    )
    if added == 0:
        atomic_json(
            run_dir / "initial.json",
            {
                "run_id": run_id,
                "model_digest": _digest(model.state_dict()),
                "adam_digest": _digest(optimizer.state_dict()),
                "seed": seed,
            },
        )
    while added < segment_end:
        check_deadline(deadline_at)
        sidecar = RoleSidecar(config.rollout_steps, config.num_envs)
        collector.sample_hook = sidecar.hook
        rollout_started = time.perf_counter()
        with collector_decision_deadline(collector, deadline_at):
            buffer, rollout = collector.collect()
        rollout_seconds = time.perf_counter() - rollout_started
        flags = sidecar.verify(buffer)
        if len(flags) != SAMPLES_PER_ROLLOUT:
            raise ValueError("F20 formal rollout has wrong learner sample count")
        extra = update_extra(run_id[-1], added, 524_288 if pilot else target)
        update_started = time.perf_counter()
        update = updater.update(buffer, flags, extra, deadline_at=deadline_at)
        update_seconds = time.perf_counter() - update_started
        if not all(np.isfinite(value) for value in update.values()):
            raise FloatingPointError("F20 update metrics are nonfinite")
        added += SAMPLES_PER_ROLLOUT
        updates += 1
        telemetry["role_samples"] += float(flags.sum())
        telemetry["rollout_seconds"] += rollout_seconds
        telemetry["update_seconds"] += update_seconds
        latest = run_dir / "latest.pt"
        previous = run_dir / "previous.pt"
        if latest.exists():
            shutil.copy2(latest, previous)
        save_f20_checkpoint(
            latest,
            model,
            optimizer,
            config,
            collector,
            run_id=run_id,
            target=524_288 if pilot else target,
            global_steps=PARENT_STEP + added,
            update_count=parent_updates + updates,
            seed=seed,
            source_hashes=hashes,
            recovery_identity=identity,
            telemetry_state=telemetry,
        )
        atomic_json(
            run_dir / "progress.json",
            {
                "run_id": run_id,
                "added_samples": added,
                "updates": updates,
                "episode_cursor": collector.next_episode_id,
                "checkpoint_sha256": file_sha256(latest),
                "role_samples_in_last_rollout": int(flags.sum()),
                "telemetry": telemetry,
                "completed_games": collector.episodes_completed,
                "last_extra": extra,
                "rollout": rollout,
                "update": update,
                "active_seconds": time.perf_counter() - started,
            },
        )
        if not pilot and added in {target // 4, target // 2, target}:
            milestone = run_dir / f"milestone_{added:09d}.pt"
            if milestone.exists() and file_sha256(milestone) != file_sha256(latest):
                raise ValueError("F20 immutable milestone checkpoint differs")
            if not milestone.exists():
                shutil.copy2(latest, milestone)
    distribution = collector.distribution_snapshot()
    sample_floors = (
        validate_f4_sample_floors(
            {
                bucket: float(data["percentage_training"])
                for bucket, data in distribution["buckets"].items()
            },
            require_target_deviation=False,
        )
        if added == target and not pilot
        else None
    )
    if sample_floors is not None and sample_floors["status"] != "PASS":
        raise ValueError(f"F20 final curriculum sample floor failed: {sample_floors}")
    return {
        "run_id": run_id,
        "added_samples": added,
        "updates": updates,
        "episode_cursor": collector.next_episode_id,
        "completed_games": collector.episodes_completed,
        "telemetry": telemetry,
        "distribution": distribution,
        "sample_floors": sample_floors,
        "seconds": time.perf_counter() - started,
    }


def _segment_child(
    result_path: str,
    root: str,
    run_id: str,
    target: int,
    segment_end: int,
    seed: int,
    pilot: bool,
    deadline_at: float,
) -> None:
    try:
        value = formal_run_segment(root, run_id, target, segment_end, seed, pilot, deadline_at)
        value["status"] = "PASS"
    except TimeoutError as error:
        progress_path = Path(root) / ("pilot" if pilot else "formal") / run_id / "progress.json"
        value = {
            "status": "PAUSED",
            "error": str(error),
            "progress": read_json(progress_path) if progress_path.exists() else None,
        }
    except BaseException as error:
        value = {
            "status": "FAIL",
            "error": str(error),
            "traceback": traceback.format_exc()[-6000:],
        }
    atomic_json(result_path, value)


def run_wave(
    root: Path,
    run_ids: tuple[str, ...],
    target: int,
    segment_end: int,
    *,
    pilot: bool,
) -> dict[str, Any]:
    if len(run_ids) > 4:
        raise ValueError("F20 wave has more than four workers")
    started_at, _end = clock_seconds(read_json(root / "manifest.json"))
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    began = time.perf_counter()
    results: dict[str, Any] = {}
    remaining = list(run_ids)
    attempts: Counter[str] = Counter()
    while remaining:
        if not can_dispatch("train", started_at, time.time()):
            raise TimeoutError("F20 stopped dispatching training units at eight hours")
        ctx = mp.get_context("spawn")
        active: list[tuple[str, Any, Path, float]] = []
        for run_id in remaining:
            attempts[run_id] += 1
            seed_key = ("PILOT_TRAIN" if pilot else "TRAIN") + "_r" + run_id[-2]
            seed = int(seeds[seed_key]["base"])
            dispatched = time.time()
            deadline = active_unit_deadline("train", started_at, dispatched)
            output = (
                root / ("pilot" if pilot else "formal") / run_id / f"segment_{segment_end:09d}.json"
            )
            if output.exists():
                output.unlink()
            process = ctx.Process(
                target=_segment_child,
                args=(str(output), str(root), run_id, target, segment_end, seed, pilot, deadline),
            )
            process.start()
            active.append((run_id, process, output, deadline))
        next_remaining: list[str] = []
        try:
            while active:
                for run_id, process, output, deadline in list(active):
                    process.join(timeout=0)
                    if process.is_alive():
                        if time.time() >= deadline:
                            process.terminate()
                            process.join(timeout=5)
                            next_remaining.append(run_id)
                            active.remove((run_id, process, output, deadline))
                        continue
                    if process.exitcode != 0 or not output.exists():
                        raise RuntimeError(f"F20 {run_id} worker exited without a complete status")
                    value = read_json(output)
                    if value["status"] == "PASS" and value["added_samples"] >= segment_end:
                        results[run_id] = value
                    elif value["status"] == "PAUSED":
                        next_remaining.append(run_id)
                    else:
                        raise RuntimeError(f"F20 {run_id} worker failed: {value}")
                    active.remove((run_id, process, output, deadline))
                if active:
                    time.sleep(1)
        finally:
            for _run_id, process, _output, _deadline in active:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=5)
        remaining = next_remaining
    return {
        "status": "PASS",
        "segment_end": segment_end,
        "runs": results,
        "attempts": dict(attempts),
        "wall_seconds": time.perf_counter() - began,
    }


def _task_keys(root: Path, target: int) -> dict[str, Any]:
    namespaces = read_json(root / "seed_manifest.json")["namespaces"]
    protocols = tuple(F4_PROTOCOL_TEMPLATES)
    dev: list[list[Any]] = []
    for checkpoint_samples in (target // 4, target // 2, target):
        candidates = (
            ("D0", "r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
            if checkpoint_samples == target // 4
            else ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
        )
        for candidate in candidates:
            for protocol in protocols:
                for index in range(12):
                    dev.append(
                        [
                            candidate,
                            0 if candidate == "D0" else checkpoint_samples,
                            protocol,
                            index,
                            int(namespaces["DEV"]["base"]) + index,
                        ]
                    )
    holdout = [
        [
            candidate,
            0 if candidate == "D0" else target,
            protocol,
            index,
            int(namespaces["HOLDOUT"]["base"]) + index,
        ]
        for candidate in ("D0", "r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
        for protocol in protocols
        for index in range(96)
    ]
    if (len(dev), len(holdout)) != (2964, 8736):
        raise AssertionError("F20 task manifest counts differ")
    return {
        "dev_shards": dev,
        "holdout_shards": holdout,
        "dev_games": len(dev) * 4,
        "holdout_games": len(holdout) * 4,
    }


def formal_pilot(root: Path = FORMAL_ROOT, workers: int = 4) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("F20 worker count must be 1..4")
    existing = root / "pilot_summary.json"
    if existing.exists():
        result = read_json(existing)
        if result.get("status") == "BUDGET_INSUFFICIENT":
            return result
        if result.get("status") == "PASS":
            if (
                not (root / "frozen_plan.json").is_file()
                or not (root / "READY_FOR_FORMAL.json").is_file()
            ):
                raise ValueError("F20 pilot PASS lacks frozen plan/readiness")
            return result
        raise ValueError("F20 pilot summary is incomplete; inspect before resume")
    from scripts import evaluate_stage_f20 as evaluator

    first = run_wave(root, ("r0A", "r0B", "r1A", "r1B"), 524_288, PILOT_SAMPLES, pilot=True)
    second = run_wave(root, ("r2A", "r2B"), 524_288, PILOT_SAMPLES, pilot=True)
    evaluation = evaluator.run_evaluation(root, "PILOT_EVAL", PILOT_SAMPLES, workers)
    if evaluation["missing"] or evaluation["games"] != 624:
        raise ValueError("F20 pilot evaluation is incomplete")
    cycle_seconds = float(first["wall_seconds"]) + float(second["wall_seconds"])
    per_game = max(
        evaluation["worker_seconds"] / (624 * workers),
        evaluation["wall_seconds"] / 624,
    )
    by_protocol = evaluation["per_protocol_game_seconds"]
    if set(by_protocol) != set(F4_PROTOCOL_TEMPLATES):
        raise ValueError("F20 pilot lacks timing for an opponent protocol")
    protocol_dev = sum(float(value) / workers * (912 / 48) for value in by_protocol.values())
    protocol_holdout = sum(float(value) / workers * (2688 / 48) for value in by_protocol.values())
    dev_seconds = max(per_game * 11_856, protocol_dev)
    holdout_seconds = max(per_game * 34_944, protocol_holdout)
    started_at, _deadline = clock_seconds(read_json(root / "manifest.json"))
    target = choose_target(time.time(), started_at, cycle_seconds, dev_seconds, holdout_seconds)
    result = {
        "status": "PASS" if target is not None else "BUDGET_INSUFFICIENT",
        "cycle_seconds": cycle_seconds,
        "pilot_samples_per_run": PILOT_SAMPLES,
        "pilot_eval": evaluation,
        "dev_seconds_estimate": dev_seconds,
        "holdout_seconds_estimate": holdout_seconds,
        "target": target,
        "selection_time_utc": utc_now(),
        "waves": [first, second],
    }
    atomic_json(existing, result)
    if target is None:
        return result
    frozen_plan = {
        "protocol": "stage_f20_role_exploration_v1",
        "target": target,
        "pilot_summary_sha256": file_sha256(existing),
        "seed_manifest_sha256": file_sha256(root / "seed_manifest.json"),
        "source_manifest_sha256": file_sha256(root / "source_manifest.json"),
        "tasks": _task_keys(root, target),
    }
    atomic_json(root / "frozen_plan.json", frozen_plan)
    atomic_json(
        root / "READY_FOR_FORMAL.json",
        {
            "status": "PASS",
            "target": target,
            "all_g1_pass": True,
            "source_manifest_sha256": file_sha256(root / "source_manifest.json"),
            "input_manifest_sha256": file_sha256(root / "input_manifest.json"),
            "seed_manifest_sha256": file_sha256(root / "seed_manifest.json"),
            "frozen_plan_sha256": file_sha256(root / "frozen_plan.json"),
            "started_at_utc": read_json(root / "manifest.json")["started_at_utc"],
            "deadline_at_utc": read_json(root / "manifest.json")["deadline_at_utc"],
            "missing": [],
            "command": "python scripts/train_stage_f20.py --mode all --workers 4",
        },
    )
    atomic_json(
        root / "checkpoints/G2.json",
        {
            "checkpoint": "G2",
            "status": "PASS",
            "target": target,
            "completed_at_utc": utc_now(),
            "evidence_paths": [
                str(existing),
                str(root / "frozen_plan.json"),
                str(root / "READY_FOR_FORMAL.json"),
            ],
            "missing": [],
            "next_command": "python scripts/train_stage_f20.py --mode all --workers 4",
        },
    )
    return result


def formal_train(root: Path = FORMAL_ROOT, workers: int = 4) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("F20 worker count must be 1..4")
    ready = read_json(root / "READY_FOR_FORMAL.json")
    plan = read_json(root / "frozen_plan.json")
    target = int(plan["target"])
    if (
        ready.get("status") != "PASS"
        or ready.get("target") != target
        or ready.get("source_manifest_sha256") != file_sha256(root / "source_manifest.json")
        or ready.get("input_manifest_sha256") != file_sha256(root / "input_manifest.json")
        or ready.get("seed_manifest_sha256") != file_sha256(root / "seed_manifest.json")
        or ready.get("frozen_plan_sha256") != file_sha256(root / "frozen_plan.json")
        or ready.get("started_at_utc") != read_json(root / "manifest.json")["started_at_utc"]
        or ready.get("deadline_at_utc") != read_json(root / "manifest.json")["deadline_at_utc"]
        or ready.get("missing") != []
    ):
        raise ValueError("F20 formal readiness identity differs")
    existing_summary = root / "training_summary.json"
    if existing_summary.exists():
        previous = read_json(existing_summary)
        if previous.get("status") == "PASS" and previous.get("target") == target:
            return previous
    from scripts import evaluate_stage_f20 as evaluator

    began = time.perf_counter()
    wave_log: list[dict[str, Any]] = []
    eval_log: list[dict[str, Any]] = []
    for segment_end in range(65_536, target + 1, 65_536):
        first = run_wave(root, ("r0A", "r0B", "r1A", "r1B"), target, segment_end, pilot=False)
        second = run_wave(root, ("r2A", "r2B"), target, segment_end, pilot=False)
        wave_log.extend((first, second))
        for run_id in ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B"):
            progress = read_json(root / "formal" / run_id / "progress.json")
            if progress["added_samples"] < segment_end:
                raise RuntimeError("F20 six-run segment barrier is incomplete")
        if segment_end in {target // 4, target // 2, target}:
            evaluation = evaluator.run_evaluation(root, "DEV", segment_end, workers)
            eval_log.append(evaluation)
            if evaluation["missing"]:
                raise TimeoutError("F20 development evaluation is incomplete")
        atomic_json(
            root / "checkpoints/G3.json",
            {
                "checkpoint": "G3",
                "status": "PASS" if segment_end == target else "IN_PROGRESS",
                "segment_end": segment_end,
                "target": target,
                "completed_at_utc": utc_now(),
                "evidence_paths": [
                    str(root / "formal" / run_id / "progress.json")
                    for run_id in ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
                ],
                "missing": [],
                "next_command": "python scripts/train_stage_f20.py --mode all --workers 4",
            },
        )
        print(
            json.dumps(
                {
                    "phase": "G3",
                    "segment_end": segment_end,
                    "target": target,
                    "elapsed_seconds": time.perf_counter() - began,
                }
            ),
            flush=True,
        )
    result = {
        "status": "PASS",
        "target": target,
        "wave_log": wave_log,
        "dev_log": eval_log,
        "wall_seconds": time.perf_counter() - began,
    }
    atomic_json(root / "training_summary.json", result)
    return result


def formal_g1(root: Path = FORMAL_ROOT) -> dict[str, Any]:
    existing = root / "checkpoints/G1.json"
    if existing.exists() and read_json(existing).get("status") == "PASS":
        freeze_source(root)
        return read_json(existing)
    tests = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/training/test_stage_f20_training.py",
            "tests/training/test_stage_f20_evaluation.py",
            "--basetemp",
            "runs/f20_formal_g1_pytest_tmp",
            "-o",
            "cache_dir=runs/f20_formal_g1_pytest_cache",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if tests.returncode:
        raise RuntimeError(
            f"F20 G1 instrument tests failed: {tests.stdout[-3000:]} {tests.stderr[-1000:]}"
        )
    smoke_result = g1_smoke(root / "g1")
    from scripts.evaluate_stage_f20 import smoke

    game_result = smoke(root / "g1/g1_recovery.pt")
    freeze_source(root)
    result = {
        "checkpoint": "G1",
        "status": "PASS",
        "tests_tail": tests.stdout[-500:],
        "recovery_equal": smoke_result["second_update_equal"],
        "game_status": game_result["status"],
        "source_manifest_sha256": file_sha256(root / "source_manifest.json"),
        "completed_at_utc": utc_now(),
        "missing": [],
        "evidence_paths": [str(root / "g1/g1_recovery.pt"), str(root / "source_manifest.json")],
        "next_command": "python scripts/train_stage_f20.py --mode all --workers 4",
    }
    atomic_json(existing, result)
    return result


def formal_g5(root: Path = FORMAL_ROOT) -> dict[str, Any]:
    manifest = read_json(root / "manifest.json")
    _started, deadline = clock_seconds(manifest)
    commands = [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            "runs/f20_pytest_tmp",
            "-o",
            "cache_dir=runs/f20_pytest_cache",
        ],
        [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f20.py",
            "scripts/train_stage_f20.py",
            "scripts/evaluate_stage_f20.py",
            "tests/training/test_stage_f20_training.py",
            "tests/training/test_stage_f20_evaluation.py",
        ],
        [sys.executable, "-m", "mypy", "src", "--cache-dir", "runs/f20_mypy_cache"],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/stage_f20.py",
            "scripts/train_stage_f20.py",
            "scripts/evaluate_stage_f20.py",
            "--follow-imports=silent",
            "--cache-dir",
            "runs/f20_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]
    prior = root / "checkpoints/G5.json"
    if prior.exists() and read_json(prior).get("status") == "PASS":
        return read_json(prior)
    results: list[dict[str, Any]] = []
    for index, command in enumerate(commands):
        remaining = deadline - time.time()
        if remaining <= 0:
            raise TimeoutError("F20 twelve-hour G5 validation deadline reached")
        started = time.perf_counter()
        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=max(1, remaining),
        )
        item = {
            "command": command,
            "exit_code": completed.returncode,
            "seconds": time.perf_counter() - started,
            "stdout_tail": completed.stdout[-2500:],
            "stderr_tail": completed.stderr[-1000:],
        }
        results.append(item)
        atomic_json(root / "validation_progress.json", {"completed": results})
        if completed.returncode:
            raise RuntimeError(f"F20 G5 validation command {index} failed: {item}")
    if read_json(root / "source_manifest.json")["files"] != formal_source_hashes():
        raise ValueError("F20 source hash changed after formal training")
    if file_sha256(_inputs()[3]) != read_json(root / "input_manifest.json")["parent_sha256"]:
        raise ValueError("F20 D0 parent hash changed")
    if (
        file_sha256(ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json")
        != (read_json(root / "input_manifest.json")["f19_integrity_sha256"])
    ):
        raise ValueError("F20 historical F19 integrity artifact changed")
    result = {
        "checkpoint": "G5",
        "status": "PASS",
        "completed_at_utc": utc_now(),
        "commands": results,
        "evidence_paths": [str(root / "validation_progress.json")],
        "missing": [],
        "next_command": "summarize, archive, commit, push",
    }
    atomic_json(prior, result)
    return result


def formal_all(root: Path = FORMAL_ROOT, workers: int = 4) -> dict[str, Any]:
    begin = time.perf_counter()
    phases: dict[str, Any] = {}
    try:
        phases["G0"] = formal_g0(root)
        phases["G1"] = formal_g1(root)
        phases["G2"] = formal_pilot(root, workers)
        if phases["G2"]["status"] == "BUDGET_INSUFFICIENT":
            from scripts.evaluate_stage_f20 import summarize

            result = {
                "status": "BUDGET_INSUFFICIENT",
                "summary": summarize(root),
                "phases": phases,
                "wall_seconds": time.perf_counter() - begin,
            }
            atomic_json(root / "final_execution.json", result)
            return result
        phases["G3"] = formal_train(root, workers)
        from scripts.evaluate_stage_f20 import run_evaluation, summarize

        target = int(read_json(root / "frozen_plan.json")["target"])
        phases["G4"] = run_evaluation(root, "HOLDOUT", target, workers)
        if phases["G4"]["missing"] or phases["G4"]["games"] != 34_944:
            raise TimeoutError("F20 full paired evaluation did not complete")
        atomic_json(
            root / "checkpoints/G4.json",
            {
                "checkpoint": "G4",
                "status": "PASS",
                "completed_at_utc": utc_now(),
                "evidence_paths": [str(root / "evaluation/HOLDOUT")],
                "missing": [],
                "next_command": "run G5 validation and final summary",
            },
        )
        phases["G5"] = formal_g5(root)
        phases["summary"] = summarize(root)
        if phases["summary"]["execution_status"] != "COMPLETE":
            raise RuntimeError("F20 final summary lacks complete validation")
        result = {
            "status": "COMPLETE",
            "summary": phases["summary"],
            "phases": {key: value for key, value in phases.items() if key != "summary"},
            "wall_seconds": time.perf_counter() - begin,
        }
    except BaseException as error:
        is_timeout = isinstance(error, TimeoutError)
        result = {
            "status": "INCOMPLETE" if is_timeout else "INVALID",
            "error": str(error),
            "traceback": traceback.format_exc()[-8000:],
            "phases": phases,
            "wall_seconds": time.perf_counter() - begin,
        }
        if not is_timeout:
            atomic_json(
                root / "needs_astra.json",
                {
                    "checkpoint": next(
                        (name for name in ("G4", "G3", "G2", "G1", "G0") if name not in phases),
                        "G4",
                    ),
                    "reason_code": "UNCLASSIFIED_FORMAL_FAILURE",
                    "status": "INCOMPLETE",
                    "expected": "F20 gate completes exactly as frozen",
                    "actual": str(error),
                    "reproduce_command": "python scripts/train_stage_f20.py --mode all --workers 4",
                    "evidence_paths": [str(root / "manifest.json")],
                    "attempted_fixes": [],
                    "last_valid_checkpoint": None,
                    "source_commit": str(read_json(root / "manifest.json")["source_commit"]),
                    "remaining_wall_seconds": max(
                        0, clock_seconds(read_json(root / "manifest.json"))[1] - time.time()
                    ),
                    "decision_required": (
                        "inspect preserved evidence; no protocol change authorized"
                    ),
                },
            )
        try:
            from scripts.evaluate_stage_f20 import summarize

            result["summary"] = summarize(root)
        except BaseException as summary_error:
            result["summary_error"] = str(summary_error)
    atomic_json(root / "final_execution.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("preflight", "g1", "g1-child", "pilot", "train", "all"),
        default="preflight",
    )
    parser.add_argument("--root", type=Path, default=G1_ROOT)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.mode == "g1-child":
        _child(args.root)
        return 0
    if args.mode in {"pilot", "train", "all"}:
        root = FORMAL_ROOT if args.root == G1_ROOT else args.root
        if args.mode == "pilot":
            formal_g0(root)
            formal_g1(root)
            result = formal_pilot(root, args.workers)
        elif args.mode == "train":
            result = formal_train(root, args.workers)
        else:
            result = formal_all(root, args.workers)
        print(json.dumps(result, ensure_ascii=False, default=str))
        return 0 if result.get("status") not in {"INVALID", "INCOMPLETE"} else 1
    result = preflight()
    if args.mode == "g1":
        result["smoke"] = g1_smoke(args.root)
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
