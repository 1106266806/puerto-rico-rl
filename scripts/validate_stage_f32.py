"""Real F32 INSTRUMENT pipeline; never creates or runs a production window."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts import stage_f32 as protocol  # noqa: E402
from scripts import train_stage_f32 as runner  # noqa: E402
from scripts.stage_f20 import file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, read_json  # noqa: E402


def create_instrument(root: Path, seconds: float = 14400) -> None:
    if root.exists():
        raise ProtocolViolation("new instrument directory already exists")
    root.mkdir(parents=True)
    now = time.time()
    runner.write_once(
        root / "manifest.json",
        {**protocol.experiment_spec(), "run_kind": "INSTRUMENT", "started_at": now},
    )
    runner.write_once(
        root / "windows/0001/window.json",
        {
            **protocol.execution_window(now, now + seconds),
            "window_id": "0001",
            "manifest_hash": file_sha256(root / "manifest.json"),
            "previous_closure_sha256": None,
            "authorization": "F32 engineering INSTRUMENT only",
        },
    )
    runner.write_once(root / "active_window.json", {"window_id": "0001"})
    runner.freeze_input_and_source(root)
    runner.allocate_seeds(root)
    runner.write_once(
        root / "instrument_spec.json",
        {"protocol": protocol.PROTOCOL, "run_kind": "INSTRUMENT", "target_samples": 4096},
    )


def lease(root: Path, run: str, before: int) -> dict[str, Any]:
    now = time.time()
    return {
        "task_id": f"train/INSTRUMENT/{run}/{before + 2048:09d}",
        "run_id": run,
        "from_samples": before,
        "to_samples": before + 2048,
        "dispatched_at": now,
        "deadline_at": min(now + 900, runner.active_window(root)["compute_finish_at"]),
        "window_id": "0001",
        "window_hash": runner.window_hash(root),
    }


def semantic(path: Path) -> dict[str, Any]:
    from tests.training.test_stage_f31_training import semantic_payload

    return semantic_payload(path)


def clone_first_update(root: Path, destination: Path, run: str) -> None:
    destination.mkdir(parents=True)
    for name in (
        "manifest.json",
        "active_window.json",
        "input_manifest.json",
        "source_manifest.json",
        "runtime_context.json",
        "seed_manifest.json",
        "instrument_spec.json",
    ):
        shutil.copy2(root / name, destination / name)
    (destination / "windows/0001").mkdir(parents=True)
    shutil.copy2(root / "windows/0001/window.json", destination / "windows/0001/window.json")
    replicate = int(protocol.RUN_SPEC[run]["replicate"])
    shutil.copytree(
        root / "banks/instrument" / f"s{replicate}",
        destination / "banks/instrument" / f"s{replicate}",
    )
    directory = destination / "instrument" / run
    (directory / "checkpoints").mkdir(parents=True)
    origin = root / "instrument" / run
    shutil.copy2(
        origin / "checkpoints/update_000001.pt", directory / "checkpoints/update_000001.pt"
    )
    receipt = read_json(origin / "receipts/update_000001.json")
    current = {
        "relative_path": "checkpoints/update_000001.pt",
        "sha256": receipt["sha256"],
        "task_id": receipt["task_id"],
        "added_samples": 2048,
        "update_count": 1,
    }
    identity = runner.recovery_identity(destination, run, "INSTRUMENT")
    runner.write_once(
        directory / "latest.json",
        {
            "identity_hash": runner.sha256_json(__import__("dataclasses").asdict(identity)),
            "current": current,
            "previous": None,
        },
    )


def pipeline(root: Path) -> dict[str, Any]:
    import numpy as np

    from scripts import evaluate_stage_f32 as evaluation
    from scripts.collect_stage_f32 import run_collection
    from scripts.f32_statistics import independent_audit, summarize_arrays
    from scripts.train_stage_f20 import _digest

    deadline = runner.active_window(root)["compute_finish_at"]
    banks = run_collection(root, ("INSTRUMENT",), 4, deadline)
    for wave in protocol.WAVES:
        result = runner.run_training_wave(root, wave, 4096, "INSTRUMENT", deadline)
        if result["status"] != "PASS":
            raise ProtocolViolation("F32 instrument training incomplete")
    restored = []
    for arm in ("U", "K", "T"):
        run = f"s0{arm}"
        trial = root / "restore_trials" / arm
        clone_first_update(root, trial, run)
        command = [sys.executable, str(Path(__file__)), "--resume-one", run, "--root", str(trial)]
        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=900,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode:
            raise ProtocolViolation(completed.stdout + completed.stderr)
        direct = semantic(root / "instrument" / run / "checkpoints/update_000002.pt")
        resumed = semantic(trial / "instrument" / run / "checkpoints/update_000002.pt")
        if any(_digest(direct[k]) != _digest(resumed[k]) for k in direct):
            raise ProtocolViolation(f"F32 cross-process recovery differs: {run}")
        restored.append(run)
    evaluation.freeze_tasks(root, "INSTRUMENT")
    evaluated = evaluation.run_evaluation(root, "INSTRUMENT", 4, deadline)
    if evaluated["complete"] != 168:
        raise ProtocolViolation("F32 real instrument evaluation incomplete")
    mechanism = evaluation.same_state_mechanism(root, instrument=True)
    rng = np.random.default_rng(9232)
    ranks = rng.integers(1, 5, (21, 28, 48, 4)).astype(float)
    first = (ranks == 1).astype(float)
    scores = rng.normal(size=ranks.shape)
    margins = rng.normal(size=ranks.shape)
    summary = summarize_arrays(ranks, first, scores, margins, deadline)
    audit = independent_audit(ranks, first, scores, margins, summary, deadline)
    runner.write_once(root / "synthetic_summary.json", summary)
    runner.write_once(root / "synthetic_audit.json", audit)
    for run in protocol.RUN_IDS:
        identity = runner.recovery_identity(root, run, "INSTRUMENT")
        store = runner.GenerationStore(root / "instrument" / run, identity)
        if store.committed_samples() != 4096:
            raise ProtocolViolation("F32 instrument pointer differs")
        payload = runner.require_torch().load(
            store.committed_checkpoint(), map_location="cpu", weights_only=False
        )
        if payload["global_env_steps"] != 2_876_960 or payload["update_count"] != 1411:
            raise ProtocolViolation("F32 instrument cumulative counters differ")
    result = {
        "status": "PASS",
        "run_kind": "INSTRUMENT",
        "production_samples": 0,
        "production_games": 0,
        "instrument_training_samples": 61440,
        "instrument_updates": 30,
        "recovery_validation_samples": 6144,
        "recovery_validation_updates": 3,
        "total_instrument_samples": 67584,
        "total_instrument_updates": 33,
        "bank_games": banks["games"],
        "evaluation_shards": 168,
        "evaluation_games": 672,
        "restore_trials": restored,
        "mechanism_status": mechanism["status"],
        "audit": audit,
        "source_hash": runner.verify_source(root),
        "at": time.time(),
    }
    runner.write_once(root / "instrument_result.json", result)
    return result


def postcheck_last(stage: str) -> dict[str, Any]:
    from scripts.f32_delivery import stopped

    parent = ROOT / "runs/engineering_validation/stage_f32"
    candidates = sorted(
        parent.glob(f"instrument_{stage.lower()}_*/instrument_result.json"),
        key=lambda p: p.stat().st_mtime_ns,
    )
    if not candidates:
        raise ProtocolViolation("no completed F32 instrument run")
    root = candidates[-1].parent
    runner.verify_source(root)
    stopped(root)
    if not (root / "instrument_delivery.json").exists():
        command = [
            sys.executable,
            "scripts/f32_maintenance.py",
            "--root",
            str(root),
            "--purpose",
            "delivery",
            "--seconds",
            "120",
            "--",
            sys.executable,
            "scripts/f32_delivery.py",
            "instrument",
            "--root",
            str(root),
        ]
        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=130,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode:
            raise ProtocolViolation(completed.stdout + completed.stderr)
    if not (root / "instrument_delivery_postcheck.json").exists():
        completed = subprocess.run(
            [
                sys.executable,
                "scripts/f32_delivery.py",
                "instrument-postcheck",
                "--root",
                str(root),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode:
            raise ProtocolViolation(completed.stdout + completed.stderr)
    result = {
        **stopped(root),
        "source_hash": runner.verify_source(root),
        "instrument_result_sha256": file_sha256(root / "instrument_result.json"),
        "delivery_postcheck_sha256": file_sha256(root / "instrument_delivery_postcheck.json"),
        "root": str(root),
        "at": time.time(),
    }
    runner.write_once(root / "instrument_postcheck.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("G1", "G5", "TARGETED"), default="TARGETED")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--resume-one", choices=("s0U", "s0K", "s0T"))
    parser.add_argument("--postcheck-last", choices=("G1", "G5", "TARGETED"))
    args = parser.parse_args()
    if args.postcheck_last:
        print(json.dumps(postcheck_last(args.postcheck_last)))
        return 0
    if args.resume_one:
        if args.root is None:
            parser.error("--resume-one requires --root")
        runtime = runner.build_runtime(args.root, args.resume_one, "INSTRUMENT")
        runner.execute_one_update(runtime, lease(args.root, args.resume_one, 2048))
        return 0
    root = (
        args.root
        or ROOT
        / "runs/engineering_validation/stage_f32"
        / f"instrument_{args.stage.lower()}_{uuid.uuid4().hex[:8]}"
    )
    create_instrument(root)
    with runner.exclusive_controller_lock(root):
        runner.start_watchdog(root)
        try:
            result = pipeline(root)
            runner.atomic_json(
                root / "execution_status.json",
                {"status": "COMPLETE", "run_kind": "INSTRUMENT", "at": time.time()},
            )
            runner.record_controller_exit(
                root, "instrument", "PASS_STAGE", result, [root / "instrument_result.json"]
            )
            print(json.dumps(result))
            return 0
        except BaseException as error:
            failure = {
                "status": "NEEDS_HANDOFF",
                "error_type": type(error).__name__,
                "error": str(error),
                "at": time.time(),
            }
            runner.write_once(root / "failures/instrument.json", failure)
            runner.atomic_json(root / "execution_status.json", failure)
            runner.record_controller_exit(
                root, "instrument", "ERROR", failure, [root / "failures/instrument.json"]
            )
            raise


if __name__ == "__main__":
    raise SystemExit(main())
