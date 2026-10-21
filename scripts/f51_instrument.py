"""F51 qualifications: inherited true engineering instrument in a new explicit context."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts import stage_f39_f41 as protocol  # noqa: E402
from scripts import train_stage_f40 as runner  # noqa: E402
from scripts.stage_f20 import file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, read_json  # noqa: E402


def create_instrument(root: Path, seconds: float = 14400) -> None:
    from scripts.f39_inputs import select_history
    from scripts.f42_context import instrument_stop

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
            **protocol.execution_window(
                now,
                instrument_stop(protocol.DEADLINE_AT),
            ),
            "window_id": "0001",
            "manifest_hash": file_sha256(root / "manifest.json"),
            "previous_closure_sha256": None,
            "authorization": "F51 engineering INSTRUMENT only; command privately bounded",
        },
    )
    runner.write_once(root / "active_window.json", {"window_id": "0001"})
    select_history(root)
    runner.freeze_input_and_source(root)
    runner.allocate_seeds(root)
    runner.write_once(
        root / "instrument_spec.json",
        {"protocol": protocol.PROTOCOL, "run_kind": "INSTRUMENT", "target_samples": 4096},
    )


def lease(root: Path, run: str, before: int) -> dict[str, Any]:
    now = time.time()
    identity = runner.recovery_identity(root, run, "INSTRUMENT")
    return {
        "task_id": f"train/INSTRUMENT/{run}/{before + 2048:09d}",
        "run_id": run,
        "from_samples": before,
        "to_samples": before + 2048,
        "dispatched_at": now,
        "deadline_at": min(
            now + 900,
            runner.active_window(root)["compute_finish_at"],
            float(os.getenv("F42_PHASE_FINISH", "inf")),
        ),
        "window_id": "0001",
        "window_hash": runner.window_hash(root),
        **runner.training_lease_bindings(root, identity, before),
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
        "historical_selection.json",
    ):
        shutil.copy2(root / name, destination / name)
    (destination / "windows/0001").mkdir(parents=True)
    shutil.copy2(root / "windows/0001/window.json", destination / "windows/0001/window.json")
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

    from scripts import evaluate_stage_f41 as evaluation
    from scripts.f41_audit import compare, independent_method
    from scripts.f41_statistics import summarize
    from scripts.stage_f20 import RoleSidecar, collector_decision_deadline
    from scripts.stage_f24 import F24PPORollout
    from scripts.stage_f31 import F31PPOUpdater
    from scripts.train_stage_f20 import _digest

    deadline = min(
        time.time() + 3600,
        runner.active_window(root)["compute_finish_at"],
        float(os.getenv("F42_PHASE_FINISH", "inf")),
    )
    for wave in protocol.WAVES:
        result = runner.run_training_wave(root, wave, 4096, "INSTRUMENT", deadline)
        if result["status"] != "PASS":
            raise ProtocolViolation("instrument training incomplete")
    restored = []
    for arm in ("C", "K"):
        run = f"s0{arm}"
        same = root / "restore_trials" / f"same_{arm}"
        clone_first_update(root, same, run)
        runtime = runner.build_runtime(same, run, "INSTRUMENT")
        runner.execute_one_update(runtime, lease(same, run, 2048))
        direct = semantic(root / "instrument" / run / "checkpoints/update_000002.pt")
        resumed = semantic(same / "instrument" / run / "checkpoints/update_000002.pt")
        if any(_digest(direct[k]) != _digest(resumed[k]) for k in direct):
            raise ProtocolViolation(f"same-process recovery differs: {run}")
        trial = root / "restore_trials" / f"cross_{arm}"
        clone_first_update(root, trial, run)
        command = [
            sys.executable,
            str(Path(__file__)),
            "--resume-one",
            run,
            "--root",
            str(trial),
            "--stage",
            os.environ["F51_VALIDATION_STAGE"],
        ]
        from scripts.f51_native import run_command
        from scripts.f51_protocol import env

        run_command(
            command,
            "instrument_resume_" + uuid.uuid4().hex,
            min(deadline, float(os.getenv("F51_PHASE_FINISH", "inf"))),
            env(),
        )
        resumed = semantic(trial / "instrument" / run / "checkpoints/update_000002.pt")
        if any(_digest(direct[k]) != _digest(resumed[k]) for k in direct):
            raise ProtocolViolation(f"cross-process recovery differs: {run}")
        restored.append(run)
    # Invoke the frozen U collector/updater directly in this new instrument namespace.
    reference_root = root / "legacy_u_reference"
    clone_first_update(root, reference_root, "s0C")
    legacy = runner.build_runtime(reference_root, "s0C", "INSTRUMENT")
    if type(legacy["collector"]) is not F24PPORollout:
        raise ProtocolViolation("C did not retain the old U collector")
    sidecar = RoleSidecar(512, 4)
    legacy["collector"].sample_hook = sidecar.hook
    with collector_decision_deadline(legacy["collector"], deadline):
        buffer, _rollout = legacy["collector"].collect()
    flags = sidecar.verify(buffer)
    updater = F31PPOUpdater(
        legacy["model"], legacy["config"], legacy["optimizer"], legacy["reference"], 0.10, 0.10
    )
    metrics = updater.update(buffer, flags, 0.0, deadline_at=deadline)
    expected = semantic(root / "instrument/s0C/checkpoints/update_000002.pt")
    if (
        _digest(legacy["model"].state_dict()) != _digest(expected["model_state"])
        or _digest(legacy["optimizer"].state_dict()) != _digest(expected["optimizer_state"])
        or _digest(metrics) != _digest(expected["last_update"])
    ):
        raise ProtocolViolation("C numerical result differs from old U reference")
    evaluation.freeze_tasks(root, "INSTRUMENT")
    evaluated = evaluation.run_evaluation(root, "INSTRUMENT", 4, deadline)
    if evaluated["complete"] != 56:
        raise ProtocolViolation("real instrument evaluation incomplete")
    spec = evaluation.verify_tasks(root, "INSTRUMENT")[0]
    rows = read_json(evaluation.shard_dir(root, spec) / "shard.json")["rows"]
    rejected = []
    for name, bad_rows, bad_spec in (
        ("missing", rows[:3], spec),
        ("duplicate", [rows[0], rows[0], rows[2], rows[3]], spec),
        ("identity", rows, {**spec, "checkpoint_sha256": "0" * 64}),
    ):
        try:
            evaluation.validate_shard(bad_rows, bad_spec)
        except ProtocolViolation:
            rejected.append(name)
        else:
            raise ProtocolViolation("invalid real shard was not rejected")
    ranks, first = evaluation.summary_tensors(root, "INSTRUMENT")
    if len(ranks) != 7 or any(v.shape != (4, 2, 4) for v in ranks.values()):
        raise ProtocolViolation("real instrument tensor differs")
    rng = np.random.default_rng(9541)
    model_ids = ("P", "H", *protocol.RUN_IDS)
    rank_arrays = {m: rng.integers(1, 5, (28, 32, 4)).astype(float) for m in model_ids}
    first_arrays = {m: (v == 1).astype(float) for m, v in rank_arrays.items()}
    summary = summarize(rank_arrays, first_arrays)
    counts = {"values": 0}
    compare(independent_method(rank_arrays, first_arrays), summary["method"], counts)
    from puerto_rico.rl.crossplay import load_model_policies
    from scripts.f39_trace import shadow_samples, verify_replay

    h = load_model_policies(
        [
            {
                "id": "H",
                "checkpoint": str(runner.PARENT),
                "config": str(runner.ASSET_ROOT / "configs/ppo_stage_f32.json"),
            }
        ]
    )["H"]
    contexts = evaluation.load_policies(root, "INSTRUMENT")
    trace_games = 0
    for item in evaluation.verify_tasks(root, "INSTRUMENT"):
        for row in read_json(evaluation.shard_dir(root, item) / "shard.json")["rows"]:
            verify_replay(row["trace"], deadline)
            trace_games += 1
    shadow = shadow_samples(
        rows[0]["trace"], {"H": h, "C": contexts["s0C"]["E"], "K": contexts["s0K"]["E"]}, deadline
    )
    if not shadow or trace_games != 224:
        raise ProtocolViolation("real trace instrumentation incomplete")
    runner.write_once(root / "synthetic_summary.json", summary)
    audit = {
        "status": "PASS",
        "scope": "ENGINEERING_SYNTHETIC_ONLY",
        "values_checked": counts["values"],
        "tolerance": 1e-12,
    }
    runner.write_once(root / "synthetic_audit.json", audit)
    for run in protocol.RUN_IDS:
        store = runner.GenerationStore(
            root / "instrument" / run, runner.recovery_identity(root, run, "INSTRUMENT")
        )
        payload = runner.require_torch().load(
            store.committed_checkpoint(), map_location="cpu", weights_only=False
        )
        if (
            payload["global_env_steps"] != protocol.PARENT_GLOBAL_STEPS + 4096
            or payload["update_count"] != 1539
        ):
            raise ProtocolViolation("instrument cumulative counters differ")
    result = {
        "status": "PASS",
        "run_kind": "INSTRUMENT",
        "production_samples": 0,
        "production_games": 0,
        "instrument_training_samples": 24576,
        "instrument_updates": 12,
        "recovery_validation_samples": 8192,
        "recovery_validation_updates": 4,
        "legacy_reference_samples": 2048,
        "legacy_reference_updates": 1,
        "C_old_U_numeric_equivalence": "PASS",
        "recorded_replay_games": trace_games,
        "shadow_comparisons": len(shadow),
        "real_shard_rejections": rejected,
        "evaluation_shards": 56,
        "evaluation_games": 224,
        "restore_trials": restored,
        "audit": audit,
        "source_hash": runner.verify_source(root),
        "at": time.time(),
    }
    runner.write_once(root / "instrument_result.json", result)
    return result


def postcheck_last(stage: str) -> dict[str, Any]:
    from scripts.f41_delivery import stopped
    from scripts.f42_context import engineering_root

    parent = engineering_root(ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart")
    candidates = sorted(
        parent.glob(f"instrument_{stage.lower()}_*/instrument_result.json"),
        key=lambda p: p.stat().st_mtime_ns,
    )
    if not candidates:
        raise ProtocolViolation("no completed F35 instrument run")
    root = candidates[-1].parent
    runner.verify_source(root)
    stopped(root)
    if not (root / "instrument_delivery.json").exists():
        command = [
            sys.executable,
            "scripts/f41_maintenance.py",
            "--root",
            str(root),
            "--purpose",
            "delivery",
            "--seconds",
            "120",
            "--",
            sys.executable,
            "scripts/f41_delivery.py",
            "instrument",
            "--root",
            str(root),
        ]
        from scripts.f51_native import run_command
        from scripts.f51_protocol import env

        run_command(
            command,
            "instrument_delivery_" + uuid.uuid4().hex,
            min(time.time() + 130, float(os.getenv("F51_PHASE_FINISH", "inf"))),
            env(),
        )
    if not (root / "instrument_delivery_postcheck.json").exists():
        from scripts.f51_native import run_command
        from scripts.f51_protocol import env

        run_command(
            [
                sys.executable,
                "scripts/f41_delivery.py",
                "instrument-postcheck",
                "--root",
                str(root),
            ],
            "instrument_postcheck_" + uuid.uuid4().hex,
            min(time.time() + 120, float(os.getenv("F51_PHASE_FINISH", "inf"))),
            env(),
        )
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
    parser.add_argument("--stage", choices=("V1", "V2", "TARGETED"), default="TARGETED")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--resume-one", choices=("s0C", "s0K"))
    parser.add_argument("--postcheck-last", choices=("V1", "V2", "TARGETED"))
    args = parser.parse_args()
    from scripts import training_process_safety as native
    from scripts.f38_native_deadline import arm_native_deadline
    from scripts.f51_context import DEVELOPMENT_END
    from scripts.f51_native import register

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("instrument identity unavailable")
    register(own, "engineering_instrument")
    finish = float(os.getenv("F51_PHASE_FINISH", str(DEVELOPMENT_END)))
    arm_native_deadline(min(finish, time.time() + 3600))
    os.environ["F51_VALIDATION_STAGE"] = args.postcheck_last or args.stage
    if args.postcheck_last:
        print(json.dumps(postcheck_last(args.postcheck_last)))
        return 0
    if args.resume_one:
        if args.root is None:
            parser.error("--resume-one requires --root")
        runtime = runner.build_runtime(args.root, args.resume_one, "INSTRUMENT")
        runner.execute_one_update(runtime, lease(args.root, args.resume_one, 2048))
        return 0
    from scripts.f42_context import engineering_root

    root = (
        args.root
        or engineering_root(ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart")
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
