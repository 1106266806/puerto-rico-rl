"""F21 v3 28-hour resumable six-run PPO controller. No PPO or rule changes."""

from __future__ import annotations

import argparse
import dataclasses
import json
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
    NeedsHandoff,
    ProtocolViolation,
    RecoveryIdentity,
    WorkerJob,
    allocate_seeds,
    check_deadline,
    commit_update,
    freeze_budget,
    make_update_lease,
    read_json,
    supervise_workers,
    validate_ready,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3"
ENGINEERING_ROOT = ROOT / "runs/engineering_validation/stage_f21_v3"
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
    validate_preparation()
    preparation_hash = file_sha256(ENGINEERING_ROOT / "preparation_manifest.json")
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
            "preparation_manifest_hash": preparation_hash,
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
        }
        with path.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
    if (
        manifest.get("protocol") != PROTOCOL
        or manifest.get("preparation_manifest_hash") != preparation_hash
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
    paths.extend(
        path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "scripts").glob("*.py"))
    )
    paths.extend(
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "tests/training").glob("test_stage_f2*.py"))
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


def create_instrument_context(root: Path, target_samples: int = 4096) -> Path:
    """Build self-contained test metadata without opening an experiment manifest."""
    if root.resolve() == RUN_ROOT.resolve() or root.resolve().is_relative_to(RUN_ROOT.resolve()):
        raise ProtocolViolation("instrument cannot use experiment directory")
    if target_samples <= 0 or target_samples > PILOT_SAMPLES or target_samples % SAMPLES_PER_UPDATE:
        raise ValueError("instrument target must be a bounded full-update count")
    if (root / "manifest.json").exists():
        raise ProtocolViolation("instrument context already exists")
    now = time.time()
    atomic_json(
        root / "manifest.json",
        {
            "protocol": PROTOCOL,
            "run_kind": "INSTRUMENT",
            "started_at": now,
            "deadline_at": now + 1800,
            "target_samples": target_samples,
            "workers": 4,
            "torch_threads": 1,
        },
    )
    atomic_json(
        root / "instrument_spec.json", {"kind": "INSTRUMENT", "target_samples": target_samples}
    )
    atomic_json(root / "input_manifest.json", input_snapshot())
    namespaces = {
        f"INSTRUMENT_r{i}": {
            "base": 940_000_041 + i,
            "stride": SEED_STRIDE,
            "count": target_samples + 4,
        }
        for i in range(3)
    }
    # These evaluation namespaces test inventory generation, never a formal split.
    namespaces.update(
        {
            name: {"base": 940_100_041 + offset, "count": count, "stride": 1}
            for name, count, offset in (("PILOT_EVAL", 6, 0), ("DEV", 12, 20), ("HOLDOUT", 96, 40))
        }
    )
    atomic_json(
        root / "seed_manifest.json",
        {"protocol": PROTOCOL, "run_kind": "INSTRUMENT", "namespaces": namespaces},
    )
    atomic_json(root / "source_manifest.json", source_identity())
    return root


def verify_historical_baseline(root: Path) -> None:
    path = root / "historical_baseline.json"
    if not path.exists():
        paths: list[Path] = []
        for name in (
            "runs/strategy_diagnostics/stage_f19",
            "runs/ppo_baseline/stage_f20_role_exploration",
            "runs/ppo_baseline/stage_f21_role_exploration",
            "runs/ppo_baseline/stage_f21_role_exploration_v2",
            "runs/engineering_validation/stage_f21_v2",
        ):
            paths.extend(p for p in (ROOT / name).rglob("*") if p.is_file())
        paths.extend((ROOT / "src").rglob("*.py"))
        paths.extend((ROOT / "scripts").glob("*f20*.py"))
        paths.append(inputs()[3])
        atomic_json(path, {p.relative_to(ROOT).as_posix(): file_sha256(p) for p in paths})
    for relative, expected in read_json(path).items():
        file = ROOT / relative
        if not file.is_file() or file_sha256(file) != expected:
            raise ProtocolViolation(f"protected historical file changed: {relative}")


def audit_prior_f21_pilot(
    history: dict[str, Any], prior_root: Path, version: str, *, require_complete_eval: bool
) -> dict[str, Any]:
    """Exclude starts evidenced by committed v1/v2 pilot state and actual eval shards."""
    manifest_path = prior_root / "manifest.json"
    seeds_path = prior_root / "seed_manifest.json"
    manifest = read_json(manifest_path)
    seeds = read_json(seeds_path)
    prior_protocol = f"stage_f21_role_exploration_{version}"
    if manifest.get("protocol") != prior_protocol or seeds.get("protocol") != prior_protocol:
        raise ProtocolViolation(f"{version} manifest/seed protocol differs")
    namespaces = seeds["namespaces"]
    provenance = history["provenance"]
    for source in (manifest_path, seeds_path):
        provenance.append(
            {"path": source.relative_to(ROOT).as_posix(), "sha256": file_sha256(source)}
        )

    torch = require_torch()
    cursors: dict[str, int] = {}
    checkpoint_sources: list[dict[str, Any]] = []
    for run_id in RUN_IDS:
        directory = prior_root / "pilot" / run_id
        pointer_path = directory / "latest.json"
        pointer = read_json(pointer_path)
        current = pointer["current"]
        checkpoint_path = directory / current["relative_path"]
        digest = file_sha256(checkpoint_path)
        if digest != current["sha256"]:
            raise ProtocolViolation(f"{version} pilot checkpoint hash differs: {run_id}")
        payload = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        state = payload["stage_f21_state"]
        identity = state["recovery_identity"]
        namespace = namespaces[f"PILOT_TRAIN_r{run_id[1]}"]
        expected_seed = int(namespace["base"])
        if (
            identity.get("protocol") != prior_protocol
            or identity.get("run_kind") != "PILOT"
            or identity.get("run_id") != run_id
            or identity.get("arm") != run_id[-1]
            or identity.get("replicate") != int(run_id[1])
            or identity.get("training_seed") != expected_seed
            or identity.get("started_at") != manifest["started_at"]
            or identity.get("deadline_at") != manifest["deadline_at"]
            or identity.get("seed_manifest_hash") != file_sha256(seeds_path)
            or int(state["added_samples"]) != PILOT_SAMPLES
            or int(state["added_updates"]) != PILOT_SAMPLES // SAMPLES_PER_UPDATE
            or int(current["added_samples"]) != PILOT_SAMPLES
            or int(current["update_count"]) != PILOT_SAMPLES // SAMPLES_PER_UPDATE
        ):
            raise ProtocolViolation(f"{version} pilot identity/count differs: {run_id}")
        cursor = int(state["collector_state"]["episode_cursor"])
        if not 4 <= cursor <= int(namespace["count"]):
            raise ProtocolViolation(f"{version} pilot episode bound differs: {run_id}")
        cursors[run_id] = cursor
        provenance.append(
            {"path": pointer_path.relative_to(ROOT).as_posix(), "sha256": file_sha256(pointer_path)}
        )
        checkpoint_sources.append(
            {
                "path": checkpoint_path.relative_to(ROOT).as_posix(),
                "sha256": digest,
                "cursor": cursor,
            }
        )
    for replicate in range(3):
        namespace = namespaces[f"PILOT_TRAIN_r{replicate}"]
        history["progressions"].add(
            (
                int(namespace["base"]),
                SEED_STRIDE,
                max(cursors[f"r{replicate}A"], cursors[f"r{replicate}B"]),
            )
        )

    eval_base = int(namespaces["PILOT_EVAL"]["base"])
    eval_files = sorted((prior_root / "evaluation" / "PILOT_EVAL").glob("*/*/seed_*.json"))
    summary_path = prior_root / "pilot_summary.json"
    if require_complete_eval:
        summary = read_json(summary_path)
        hashes = summary["evaluation"]["artifact_hashes"]
        if (
            summary["evaluation"].get("complete_shards") != EXPECTED_SHARDS["PILOT_EVAL"]
            or summary["evaluation"].get("games") != EXPECTED_SHARDS["PILOT_EVAL"] * 4
            or len(hashes) != EXPECTED_SHARDS["PILOT_EVAL"]
            or len(eval_files) != EXPECTED_SHARDS["PILOT_EVAL"]
        ):
            raise ProtocolViolation(f"{version} pilot evaluation incomplete")
        provenance.append(
            {"path": summary_path.relative_to(ROOT).as_posix(), "sha256": file_sha256(summary_path)}
        )
    else:
        hashes = {}
        # v1 workers started additional shards before the stop. Conservatively
        # exclude the full six-seed pilot evaluation reservation.
        history["values"].update(range(eval_base, eval_base + 6))
    seen: set[str] = set()
    for file in eval_files:
        item = read_json(file)
        relative = file.relative_to(prior_root / "evaluation").as_posix()
        task_id = "eval/" + relative.removesuffix(".json").replace("/seed_", "/")
        index = int(file.stem.removeprefix("seed_"))
        seed = eval_base + index
        if (
            item.get("identity") != task_id
            or len(item.get("rows", [])) != 4
            or {int(row["focal"]) for row in item["rows"]} != {0, 1, 2, 3}
            or any(
                row.get("terminal") is not True or int(row["seed"]) != seed for row in item["rows"]
            )
        ):
            raise ProtocolViolation(f"{version} pilot shard differs: {relative}")
        digest = file_sha256(file)
        if require_complete_eval and hashes.get(task_id) != digest:
            raise ProtocolViolation(f"{version} pilot shard hash differs: {relative}")
        if task_id in seen:
            raise ProtocolViolation(f"{version} duplicate pilot shard: {task_id}")
        seen.add(task_id)
        history["values"].add(seed)
        provenance.append({"path": file.relative_to(ROOT).as_posix(), "sha256": digest})
    if require_complete_eval and len(seen) != EXPECTED_SHARDS["PILOT_EVAL"]:
        raise ProtocolViolation(f"{version} pilot shard count differs")
    # These namespaces were allocated but never started in either stopped run.
    reservations = []
    for name in ("TRAIN_r0", "TRAIN_r1", "TRAIN_r2", "DEV", "HOLDOUT", "REPLAY"):
        spec = namespaces[name]
        reservations.append({"name": name, "base": int(spec["base"]), "count": int(spec["count"])})
    return {
        "version": version,
        "pilot_cursors": cursors,
        "pilot_eval_shards": len(seen),
        "pilot_eval_seed_count": 6
        if not require_complete_eval
        else len({eval_base + i for i in range(6)}),
        "checkpoint_sources": checkpoint_sources,
        "reserved_not_used": reservations,
        "evaluation_evidence": "conservative full namespace"
        if not require_complete_eval
        else "complete committed shards",
    }


def freeze_seed_history(root: Path) -> None:
    """Snapshot transient historical evidence before a later pytest can replace it."""
    path = root / "seed_history.json"
    if path.exists():
        return
    history = seed_audit()
    prior_audits = [
        audit_prior_f21_pilot(
            history,
            ROOT / "runs/ppo_baseline/stage_f21_role_exploration",
            "v1",
            require_complete_eval=False,
        ),
        audit_prior_f21_pilot(
            history,
            ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v2",
            "v2",
            require_complete_eval=True,
        ),
    ]
    for source in (
        ROOT / "runs/engineering_validation/stage_f21_v2/seed_history.json",
        ROOT / "runs/engineering_validation/stage_f21_v2/PREPARATION_READY.json",
    ):
        history["provenance"].append(
            {"path": source.relative_to(ROOT).as_posix(), "sha256": file_sha256(source)}
        )
    history["values"].update({19, 41, *range(930_100_041, 930_100_057)})
    history["progressions"].update(
        (930_000_041 + i, SEED_STRIDE, PILOT_SAMPLES + 4) for i in range(3)
    )
    history["values"].update(range(940_100_041, 940_100_057))
    history["progressions"].update(
        (940_000_041 + i, SEED_STRIDE, PILOT_SAMPLES + 4) for i in range(3)
    )
    evidence = []
    for item in history["provenance"]:
        original = ROOT / item["path"]
        sha = file_sha256(original)
        if sha != item["sha256"]:
            raise ProtocolViolation("seed evidence changed during audit")
        destination = root / "seed_evidence" / (sha + ".json")
        if not destination.exists():
            from scripts.stage_f21 import atomic_bytes

            atomic_bytes(destination, original.read_bytes())
        evidence.append(
            {
                "path": destination.relative_to(ROOT).as_posix(),
                "sha256": sha,
                "original_path": item["path"],
            }
        )
    atomic_json(
        path,
        {
            "values": sorted(history["values"]),
            "progressions": sorted(history["progressions"]),
            "reservations": sorted(history["reservations"]),
            "provenance": evidence,
            "formula_sources": history["formula_sources"],
            "cursor_sources": history["cursor_sources"],
            "prior_f21_audits": prior_audits,
        },
    )


def preparation_expected(root: Path) -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "input_manifest_hash": file_sha256(root / "input_manifest.json"),
        "seed_history_hash": file_sha256(root / "seed_history.json"),
        "historical_baseline_hash": file_sha256(root / "historical_baseline.json"),
        "validation_hash": file_sha256(root / "g1_validation.json"),
    }


def validate_preparation(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    ready = read_json(root / "PREPARATION_READY.json")
    expected = preparation_expected(root)
    if read_json(root / "preparation_manifest.json") != expected or ready.get(
        "preparation_manifest_hash"
    ) != file_sha256(root / "preparation_manifest.json"):
        raise ProtocolViolation("preparation manifest identity changed")
    if (
        ready.get("engineering_status") != "PASS"
        or ready.get("remaining_blockers") != []
        or any(ready.get(k) != v for k, v in expected.items())
    ):
        raise ProtocolViolation("engineering preparation not ready or identity changed")
    verify_sources(root)
    if read_json(root / "input_manifest.json") != input_snapshot():
        raise ProtocolViolation("prepared input identity changed")
    verify_historical_baseline(root)
    return ready


def preflight(root: Path = ENGINEERING_ROOT) -> dict[str, Any]:
    """Engineering only: no formal clock, no pilot, no frozen formal seed allocation."""
    with exclusive_controller_lock(root):
        manifest_path = root / "engineering_manifest.json"
        if not manifest_path.exists():
            atomic_json(
                manifest_path,
                {
                    "protocol": PROTOCOL,
                    "started_at": time.time(),
                    "formal_training_started": False,
                    "pilot_started": False,
                },
            )
        ready_path = root / "PREPARATION_READY.json"
        atomic_json(
            ready_path,
            {
                "engineering_status": "RUNNING",
                "formal_training_started": False,
                "pilot_started": False,
            },
        )
        try:
            verify_historical_baseline(root)
            atomic_json(root / "input_manifest.json", input_snapshot())
            run_g1(root)
            verify_historical_baseline(root)
            freeze_seed_history(root)
            atomic_json(root / "preparation_manifest.json", preparation_expected(root))
            result = {
                **preparation_expected(root),
                "engineering_status": "PASS",
                "formal_training_started": False,
                "pilot_started": False,
                "learning_evidence_status": "NOT_ASSESSED",
                "promotion_status": "NOT_AUTHORIZED",
                "remaining_blockers": [],
                "preparation_manifest_hash": file_sha256(root / "preparation_manifest.json"),
                "completed_at": time.time(),
                "next_command": "python scripts/train_stage_f21.py --mode all --workers 4",
            }
            atomic_json(ready_path, result)
            return result
        except BaseException as error:
            atomic_json(
                ready_path,
                {
                    "engineering_status": "FAIL",
                    "formal_training_started": False,
                    "pilot_started": False,
                    "remaining_blockers": [str(error)],
                    "completed_at": time.time(),
                },
            )
            raise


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


def input_snapshot() -> dict[str, Any]:
    contract, source, _config, parent = inputs()
    checked = verify_frozen_opponents(source, ROOT)
    if checked["status"] != "PASS":
        raise ValueError(f"F21 opponent registry differs: {checked['errors']}")
    f19_path = ROOT / "runs/strategy_diagnostics/stage_f19/final_integrity.json"
    f19 = read_json(f19_path)
    if f19.get("status") != "PASS" or f19.get("source_input_model_and_historical_hashes") != "PASS":
        raise ValueError("F19 integrity incomplete")
    return {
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


def run_g0(root: Path) -> dict[str, Any]:
    manifest = open_or_create_manifest(root)
    if time.time() >= float(manifest["deadline_at"]):
        raise TimeoutError("F21 manifest deadline expired")
    expected_inputs = input_snapshot()
    source_path = root / "source_manifest.json"
    if source_path.exists():
        verify_sources(root)
    else:
        atomic_json(source_path, source_identity())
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
        history = read_json(ENGINEERING_ROOT / "seed_history.json")
        plan = allocate_seeds(
            set(history["values"]),
            [tuple(item) for item in history["progressions"]],
            start=240_000_000,
        )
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
            "--basetemp",
            "runs/f21_v3_g1_pytest_tmp",
            "-o",
            "cache_dir=runs/f21_v3_g1_pytest_cache",
        ],
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "src",
            "tests",
            "scripts",
            "validation",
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
            "tests/training/test_stage_f20_training.py",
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
            "runs/f21_v3_g1_mypy_cache",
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
    commands.extend(
        [
            [sys.executable, "-m", "mypy", "src", "--cache-dir", "runs/f21_v3_g1_mypy_cache"],
            [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
            [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
            [
                sys.executable,
                "scripts/validate_cross_process_replay.py",
                "--games",
                "2",
                "--seed",
                "0",
            ],
        ]
    )
    results = []
    for command in commands:
        start = time.perf_counter()
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, check=False, timeout=1800
        )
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
    plan_path = (
        root
        / (
            {
                "PILOT": "pilot_spec.json",
                "FORMAL": "frozen_plan.json",
                "INSTRUMENT": "instrument_spec.json",
            }[kind]
        )
    )
    target = PILOT_SAMPLES if kind == "PILOT" else TARGET_SAMPLES
    if kind == "INSTRUMENT":
        if manifest.get("run_kind") != "INSTRUMENT":
            raise ProtocolViolation("instrument requires an isolated identity")
        target = int(read_json(plan_path)["target_samples"])
    elif manifest.get("run_kind") == "INSTRUMENT":
        raise ProtocolViolation("instrument cannot enter pilot/formal recovery")
    return RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind=kind,
        run_id=run_id,
        arm=run_id[-1],
        replicate=int(run_id[1]),
        target_samples=target,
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
    if kind not in {"PILOT", "FORMAL", "INSTRUMENT"}:
        raise ValueError("invalid F21 runtime kind")
    _contract, source, config, parent = inputs()
    seed_name = (
        {"PILOT": "PILOT_TRAIN", "FORMAL": "TRAIN", "INSTRUMENT": "INSTRUMENT"}[kind]
        + "_r"
        + run_id[1]
    )
    namespace = read_json(root / "seed_manifest.json")["namespaces"][seed_name]
    if int(namespace["count"]) < 4 or int(namespace["stride"]) != SEED_STRIDE:
        raise ProtocolViolation("episode namespace cannot initialize the four lanes")
    seed = int(namespace["base"])
    identity = recovery_identity(root, run_id, kind, seed)
    run_dir = root / kind.lower() / run_id
    store = GenerationStore(run_dir, identity)
    store.reconcile()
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
    target = identity.target_samples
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
    if saved:
        receipts = [read_json(store.receipt_path(count)) for count in range(1, updates + 1)]
        unknown = sum(row.get("checkpoint_seconds") is None for row in receipts)
        telemetry["checkpoint_seconds_unknown_count"] = unknown
        telemetry["checkpoint_seconds"] = (
            None if unknown else sum(float(row["checkpoint_seconds"]) for row in receipts)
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
    runtime["store"].reconcile()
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
    receipt = {
        "task_id": lease.task_id,
        "added_samples": after,
        "update_count": count,
        "role_samples": int(flags.sum()),
        "rollout_seconds": rollout_seconds,
        "update_seconds": update_seconds,
    }
    started = time.perf_counter()
    committed = commit_update(store, payload, receipt, lease.deadline_at)
    checkpoint_seconds = time.perf_counter() - started
    if telemetry["checkpoint_seconds"] is not None:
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
        "reconstructed": False,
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
                    "error_type": type(error).__name__,
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        conn.close()


def run_training_wave(
    root: Path, run_ids: tuple[str, ...], until_samples: int, kind: str, phase_finish: float
) -> dict[str, Any]:
    if not 1 <= len(run_ids) <= 4 or until_samples % SAMPLES_PER_UPDATE:
        raise ValueError("F21 invalid training wave")
    if kind not in {"PILOT", "FORMAL", "INSTRUMENT"}:
        raise ValueError("invalid training identity")
    seeds = read_json(root / "seed_manifest.json")["namespaces"]
    prefix = {"PILOT": "PILOT_TRAIN", "FORMAL": "TRAIN", "INSTRUMENT": "INSTRUMENT"}[kind]
    stores = {
        run_id: GenerationStore(
            root / kind.lower() / run_id,
            recovery_identity(root, run_id, kind, int(seeds[prefix + "_r" + run_id[1]]["base"])),
        )
        for run_id in run_ids
    }
    cursors = {}
    for run_id, store in stores.items():
        store.reconcile()
        cursors[run_id] = store.committed_samples()
        if cursors[run_id] > until_samples:
            raise ProtocolViolation("worker ahead of wave barrier")
    wave_dir = root / kind.lower() / "waves"
    wave_path = wave_dir / f"{until_samples:09d}_{'_'.join(run_ids)}.json"
    if wave_path.exists():
        old = read_json(wave_path)
        if old.get("run_ids") != list(run_ids) or old.get("until_samples") != until_samples:
            raise ProtocolViolation("wave identity differs")
        if old.get("status") == "PASS":
            if any(value != until_samples for value in cursors.values()):
                raise ProtocolViolation("wave journal disagrees with pointers")
            return old
        if old.get("status") != "STARTED":
            raise ProtocolViolation("wave timing journal malformed")
        began = float(old["started_at"])
    else:
        began = time.time()
        atomic_json(
            wave_path,
            {
                "status": "STARTED",
                "started_at": began,
                "run_ids": list(run_ids),
                "until_samples": until_samples,
            },
        )

    def done() -> bool:
        return all(value == until_samples for value in cursors.values())

    def next_job(index: int) -> WorkerJob | None:
        run_id = run_ids[index]
        if cursors[run_id] == until_samples:
            return None
        lease = make_update_lease(run_id, cursors[run_id], phase_finish, time.time())
        return WorkerJob(
            lease.task_id, {"op": "UPDATE", "lease": dataclasses.asdict(lease)}, lease.deadline_at
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        lease = job.request["lease"]
        store = stores[lease["run_id"]]
        receipt = store.reconcile()
        if receipt is None or receipt["added_samples"] != lease["to_samples"]:
            return None
        if receipt["task_id"] != job.task_id:
            raise ProtocolViolation("training pointer task differs")
        return receipt

    def committed(index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        run_id = run_ids[index]
        if receipt["added_samples"] != job.request["lease"]["to_samples"]:
            raise ProtocolViolation("training ACK count differs")
        cursors[run_id] = receipt["added_samples"]

    if not done():
        supervise_workers(
            root=root,
            targets=[(_training_worker, (str(root), run_id, kind)) for run_id in run_ids],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=committed,
            done=done,
            phase_finish=phase_finish,
            recovery_keys=[f"train/{kind}/{run_id}" for run_id in run_ids],
            journal_path=wave_path.with_suffix(".events.json"),
            instrument=kind == "INSTRUMENT",
        )
    first_update = max(0, until_samples - SEGMENT_SAMPLES) if kind == "FORMAL" else 0
    receipts = {}
    for run_id, store in stores.items():
        receipts[run_id] = [
            read_json(store.receipt_path(sample // SAMPLES_PER_UPDATE))
            for sample in range(
                first_update + SAMPLES_PER_UPDATE, until_samples + 1, SAMPLES_PER_UPDATE
            )
        ]
    events_path = wave_path.with_suffix(".events.json")
    events = read_json(events_path)["events"] if events_path.exists() else []
    load_seconds = sum(
        float(event.get("load_seconds") or 0) for event in events if event["kind"] == "READY"
    )
    unknown = any(
        row.get("checkpoint_seconds") is None for rows in receipts.values() for row in rows
    )
    result = {
        "status": "PASS",
        "run_ids": list(run_ids),
        "until_samples": until_samples,
        "started_at": began,
        "ended_at": time.time(),
        "wall_seconds": time.time() - began,
        "acks": receipts,
        "load_seconds": load_seconds,
        "unknown_checkpoint_seconds": unknown,
        "worker_active_seconds": None
        if unknown
        else load_seconds
        + sum(
            row["rollout_seconds"] + row["update_seconds"] + row["checkpoint_seconds"]
            for rows in receipts.values()
            for row in rows
        ),
    }
    atomic_json(wave_path, result)
    return result


def pilot_timing(waves: list[dict[str, Any]]) -> float:
    if len(waves) != 2:
        raise ValueError("F21 pilot needs two waves")
    if any(wave.get("unknown_checkpoint_seconds") for wave in waves):
        raise NeedsHandoff("pilot lacks trustworthy per-update checkpoint timing")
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


def write_once_verified(path: Path, value: dict[str, Any]) -> None:
    if path.exists():
        if read_json(path) != value:
            raise ProtocolViolation(f"immutable artifact differs: {path}")
    else:
        atomic_json(path, value)


def publish_pilot_plan(root: Path, result: dict[str, Any]) -> dict[str, Any]:
    if result.get("status") != (
        "PASS" if result.get("budget") is not None else "BUDGET_INSUFFICIENT"
    ):
        raise ProtocolViolation("pilot budget status differs")
    if result["budget"] is None:
        checkpoint(
            root,
            "G2",
            "BUDGET_INSUFFICIENT",
            [str(root / "pilot_summary.json")],
            [],
            "archive actual result",
        )
        return result
    plan = {
        "protocol": PROTOCOL,
        "target_samples": TARGET_SAMPLES,
        "pilot_summary_sha256": file_sha256(root / "pilot_summary.json"),
        "source_manifest_hash": file_sha256(root / "source_manifest.json"),
        "input_manifest_hash": file_sha256(root / "input_manifest.json"),
        "seed_manifest_hash": file_sha256(root / "seed_manifest.json"),
        "tasks": task_manifest(root),
        "budget": result["budget"],
    }
    write_once_verified(root / "frozen_plan.json", plan)
    ready = {
        "status": "PASS",
        "all_g1_pass": read_json(root / "checkpoints/G1.json")["status"] == "PASS",
        "missing": [],
        **ready_expected(root),
    }
    validate_ready(ready, ready_expected(root))
    write_once_verified(root / "READY_FOR_FORMAL.json", ready)
    checkpoint(
        root,
        "G2",
        "PASS",
        [
            str(root / "pilot_summary.json"),
            str(root / "frozen_plan.json"),
            str(root / "READY_FOR_FORMAL.json"),
        ],
        [],
        "python scripts/train_stage_f21.py --mode all --workers 4",
    )
    return result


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
        for relative, expected_hash in result["evidence_hashes"].items():
            file = root / relative
            if not file.is_file() or file_sha256(file) != expected_hash:
                raise ProtocolViolation(f"pilot committed evidence changed: {relative}")
        for run_id in RUN_IDS:
            seed = int(
                read_json(root / "seed_manifest.json")["namespaces"][f"PILOT_TRAIN_r{run_id[1]}"][
                    "base"
                ]
            )
            store = GenerationStore(
                root / "pilot" / run_id, recovery_identity(root, run_id, "PILOT", seed)
            )
            store.reconcile()
            if store.committed_samples() != PILOT_SAMPLES:
                raise ProtocolViolation("pilot endpoint incomplete")
        from scripts import evaluate_stage_f21 as evaluator

        for spec in evaluator.evaluation_specs(root, "PILOT_EVAL"):
            record = read_json(evaluator.shard_path(root, spec))
            if record.get("identity") != spec["task_id"]:
                raise ProtocolViolation("pilot shard identity differs")
            evaluator.validate_complete_shard(record["rows"], spec)
        if (
            evaluator.run_evaluation(
                root, "PILOT_EVAL", workers, float(read_json(root / "manifest.json")["deadline_at"])
            )
            != result["evaluation"]
        ):
            raise ProtocolViolation("pilot evaluation timing changed")
        return publish_pilot_plan(root, result)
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
    evidence_paths = [
        root / "evaluation/PILOT_EVAL/summary.json",
        root / "source_manifest.json",
        root / "input_manifest.json",
        root / "seed_manifest.json",
        spec_path,
    ]
    evidence_paths.extend((root / "pilot").glob("waves/*.json"))
    for run_id in RUN_IDS:
        evidence_paths.extend(
            [root / "pilot" / run_id / "latest.json", root / "pilot" / run_id / "initial.json"]
        )
        evidence_paths.extend((root / "pilot" / run_id / "receipts").glob("*.json"))
    result["evidence_hashes"] = {
        file.relative_to(root).as_posix(): file_sha256(file) for file in evidence_paths
    }
    atomic_json(existing, result)
    return publish_pilot_plan(root, result)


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
            "runs/f21_v3_g5_pytest_tmp",
            "-o",
            "cache_dir=runs/f21_v3_g5_pytest_cache",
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
        [sys.executable, "-m", "mypy", "src", "--cache-dir", "runs/f21_v3_g5_mypy_cache"],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/stage_f21.py",
            "scripts/train_stage_f21.py",
            "scripts/evaluate_stage_f21.py",
            "--follow-imports=silent",
            "--cache-dir",
            "runs/f21_v3_g5_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]
    results = []
    for command in commands:
        started = time.perf_counter()
        deadline = float(read_json(root / "manifest.json")["deadline_at"])
        check_deadline(deadline)
        run = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=max(0.001, deadline - time.time()),
        )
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


def validate_resume_status(root: Path) -> dict[str, Any] | None:
    path = root / "final_execution.json"
    if not path.exists():
        return None
    result = read_json(path)
    status = result.get("execution_status")
    if status == "INVALID" or result.get("resume_allowed") is False:
        raise ProtocolViolation("previous execution cannot resume; preserve its original evidence")
    verify_sources(root)
    if status == "COMPLETE":
        validate_formal_ready(root)
        if read_json(root / "checkpoints/G5.json").get("status") != "PASS":
            raise ProtocolViolation("completed experiment lacks G5")
        from scripts import evaluate_stage_f21 as evaluator

        for split in ("DEV", "HOLDOUT"):
            for spec in evaluator.evaluation_specs(root, split):
                record = read_json(evaluator.shard_path(root, spec))
                if record.get("identity") != spec["task_id"]:
                    raise ProtocolViolation("completed shard identity differs")
                evaluator.validate_complete_shard(record["rows"], spec)
        return result
    if status == "BUDGET_INSUFFICIENT":
        if read_json(root / "pilot_summary.json").get("budget") is not None:
            raise ProtocolViolation("budget stop identity differs")
        return result
    if status != "INCOMPLETE":
        raise ProtocolViolation("unknown prior execution status")
    check_deadline(float(read_json(root / "manifest.json")["deadline_at"]))
    return None


def reference_preparation(root: Path) -> None:
    validate_preparation()
    checkpoint(
        root,
        "G1",
        "PASS",
        [str(ENGINEERING_ROOT / "PREPARATION_READY.json")],
        [],
        "run frozen pilot",
    )


def run_all(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    if workers != 4:
        raise ValueError("F21 formal worker configuration must be four")
    validate_preparation()
    with exclusive_controller_lock(root):
        previous = validate_resume_status(root)
        if previous is not None:
            return previous
        manifest = open_or_create_manifest(root)
        phase = "G0"
        started = time.time()
        result: dict[str, Any]
        try:
            run_g0(root)
            _phase_ledger(root, phase, started, time.time(), "PASS")
            phase, started = "G1", time.time()
            reference_preparation(root)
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
            handoff = isinstance(error, NeedsHandoff)
            result = {
                "execution_status": "INCOMPLETE" if timed or handoff else "INVALID",
                "resume_allowed": timed,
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
    elif args.mode == "preflight":
        result = preflight()
    else:
        validate_preparation()
        with exclusive_controller_lock(RUN_ROOT):
            previous = validate_resume_status(RUN_ROOT)
            if previous is not None:
                result = previous
            elif args.mode == "pilot":
                run_g0(RUN_ROOT)
                reference_preparation(RUN_ROOT)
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
