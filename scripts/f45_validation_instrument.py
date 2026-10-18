"""True legacy plus F45 six-route updates, recovery and independent exit instrument."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f45_context import ENGINEERING, PROTOCOL, RUN_ROOT, read
from scripts.f45_evaluation import OperationDeadline
from scripts.f45_native import exit_population, run_command
from scripts.f45_protocol import env, publish, sha, verify_source
from scripts.training_runtime_safety import ProcessIdentity


def compare_payload(left: Path, right: Path) -> None:
    from scripts.train_stage_f20 import _digest
    from scripts.validate_stage_f41 import semantic

    a, b = semantic(left), semantic(right)
    # Phase is provenance only; require the exact known adapter mapping before comparing state.
    pa, pb = a["collector_state"]["phase"], b["collector_state"]["phase"]
    if pa != pb:
        if not pa.startswith("stage_f45_instrument_") or pb != pa.replace(
            "stage_f45_", "stage_f40_", 1
        ):
            raise ValueError("unexpected collector provenance mapping")
        a["collector_state"] = {k: v for k, v in a["collector_state"].items() if k != "phase"}
        b["collector_state"] = {k: v for k, v in b["collector_state"].items() if k != "phase"}
    for key in a:
        if _digest(a[key]) != _digest(b[key]):
            raise ValueError(f"new/old or restored semantic payload differs: {key}")


def clone_first(source: Path, destination: Path, run: str) -> None:
    from scripts.f45_training import recovery_identity, sha256_json

    destination.mkdir(parents=True, exist_ok=False)
    for name in ("manifest.json", "seed_manifest.json", "instrument_spec.json"):
        shutil.copy2(source / name, destination / name)
    origin = source / "instrument" / run
    target = destination / "instrument" / run
    (target / "checkpoints").mkdir(parents=True)
    (target / "receipts").mkdir()
    shutil.copy2(origin / "checkpoints/update_000001.pt", target / "checkpoints/update_000001.pt")
    shutil.copy2(origin / "receipts/update_000001.json", target / "receipts/update_000001.json")
    receipt = read(target / "receipts/update_000001.json")
    publish(
        target / "latest.json",
        dict(
            identity_hash=sha256_json(
                dataclasses.asdict(recovery_identity(destination, run, "INSTRUMENT"))
            ),
            current=dict(
                relative_path="checkpoints/update_000001.pt",
                sha256=receipt["sha256"],
                task_id=receipt["task_id"],
                added_samples=2048,
                update_count=1,
            ),
            previous=None,
        ),
    )


def resume(root: Path, run: str, finish: float) -> None:
    from scripts import f45_training as r

    with OperationDeadline(min(time.time() + 300, finish)):
        runtime = r.build_runtime(root, run, "INSTRUMENT")
    lease = r.make_lease(root, run, "INSTRUMENT", 2048, finish)
    with OperationDeadline(lease["deadline_at"]):
        r.execute_one_update(runtime, lease)


def adapter(stage: str, legacy_root: Path, finish: float) -> dict[str, Any]:
    from scripts import f45_training as r

    root = ENGINEERING / f"adapter_{stage.lower()}_{time.time_ns()}"
    root.mkdir()
    publish(
        root / "manifest.json",
        dict(
            protocol=PROTOCOL,
            run_kind="INSTRUMENT",
            started_at=read(RUN_ROOT / "implementation_window.json")["started_at"],
        ),
    )
    publish(root / "instrument_spec.json", dict(protocol=PROTOCOL, target_samples=4096))
    publish(
        root / "seed_manifest.json",
        dict(
            protocol=PROTOCOL,
            namespaces=read(legacy_root / "seed_manifest.json")["namespaces"],
            purpose="SAME_ENGINEERING_SEEDS_FOR_EXACT_ADAPTER_COMPARISON",
            legacy_seed_manifest_sha256=sha(legacy_root / "seed_manifest.json"),
        ),
    )
    started = time.time()
    for wave in r.WAVES:
        r.run_training_wave(root, wave, 4096, "INSTRUMENT", finish)
    for run in r.RUN_IDS:
        compare_payload(
            root / "instrument" / run / "checkpoints/update_000002.pt",
            legacy_root / "instrument" / run / "checkpoints/update_000002.pt",
        )
    for run in ("s0C", "s0K"):
        same = root / "restores" / ("same_" + run)
        clone_first(root, same, run)
        resume(same, run, finish)
        compare_payload(
            root / "instrument" / run / "checkpoints/update_000002.pt",
            same / "instrument" / run / "checkpoints/update_000002.pt",
        )
        cross = root / "restores" / ("cross_" + run)
        clone_first(root, cross, run)
        run_command(
            [
                sys.executable,
                "-m",
                "scripts.f45_validation_instrument",
                "--resume",
                run,
                "--root",
                str(cross),
            ],
            f"{stage}_f45_restore_{run}_{time.time_ns()}",
            min(time.time() + 900, finish),
            env(),
        )
        compare_payload(
            root / "instrument" / run / "checkpoints/update_000002.pt",
            cross / "instrument" / run / "checkpoints/update_000002.pt",
        )
    replayed = evaluation_adapter(root, legacy_root, finish)
    value = dict(
        status="PASS",
        evaluation_adapter=replayed,
        root=str(root),
        legacy_root=str(legacy_root),
        adapter_updates=12,
        recovery_updates=4,
        model_Adam_RNG_active_game_exact=True,
        teacher_frozen=True,
        wall_seconds=time.time() - started,
        source_sha256=sha(RUN_ROOT / "source_manifest.json"),
    )
    publish(root / "adapter_result.json", value)
    publish(ENGINEERING / f"adapter_{stage.lower()}_result.json", value)
    return value


def evaluation_adapter(root: Path, legacy_root: Path, finish: float) -> dict[str, Any]:
    """Compare new action/semantic recorder against old engineering tasks using identical inputs."""
    from scripts import evaluate_stage_f41 as old
    from scripts import f45_evaluation as new
    from scripts.train_stage_f20 import _digest

    with new.OperationDeadline(min(time.time() + 300, finish)):
        policies = old.load_policies(legacy_root, "INSTRUMENT")
    tasks = old.verify_tasks(legacy_root, "INSTRUMENT")
    games = 0
    for original in tasks:
        model = original["model_id"]
        wrapped = {
            name: new.CountedPolicy(policy) if hasattr(policy, "model") else policy
            for name, policy in policies[model].items()
        }
        spec = {
            **original,
            "protocol": PROTOCOL,
            "kind": "INSTRUMENT",
            "scope": "ENGINEERING_ONLY",
            "source_hash": sha(RUN_ROOT / "source_manifest.json"),
        }
        task_finish = min(time.time() + 900, finish)
        with new.OperationDeadline(task_finish):
            rows = new.execute(spec, wrapped, task_finish)
        expected = read(old.shard_dir(legacy_root, original) / "shard.json")["rows"]
        for actual, reference in zip(rows, expected, strict=True):
            for key in ("players", "terminal_digest", "decisions"):
                if _digest(actual[key]) != _digest(reference[key]):
                    raise ValueError(f"evaluation adapter differs: {original['task_id']} {key}")
            for key in ("action_ids", "timeline", "terminal_digest"):
                if _digest(actual["trace"][key]) != _digest(reference["trace"][key]):
                    raise ValueError(f"recorded action/semantic/RNG path differs: {key}")
            games += 1
        publish(
            root / "evaluation_comparison" / f"{games:04d}.json",
            dict(task_id=original["task_id"], status="PASS", games=4),
        )
    if games != 224:
        raise ValueError("engineering adapter coverage incomplete")
    return dict(status="PASS", games=games, tasks=len(tasks), same_actions_terminal_RNG=True)


def run(stage: str, finish: float) -> dict[str, Any]:
    verify_source()
    run_command(
        [sys.executable, "scripts/validate_stage_f41.py", "--stage", stage],
        f"{stage}_legacy_instrument_{time.time_ns()}",
        finish,
        env(),
    )
    files = sorted(
        ENGINEERING.glob(f"instrument_{stage.lower()}_*/instrument_result.json"),
        key=lambda p: p.stat().st_mtime_ns,
    )
    if not files:
        raise ValueError("legacy complete instrument absent")
    return adapter(stage, files[-1].parent, finish)


def postcheck(stage: str, finish: float) -> dict[str, Any]:
    from scripts.validate_stage_f41 import postcheck_last

    legacy = postcheck_last(stage)
    adapted = read(ENGINEERING / f"adapter_{stage.lower()}_result.json")
    if adapted["status"] != "PASS":
        raise ValueError("F45 adapter incomplete")
    exit_file = ENGINEERING / "commands" / f"{stage}_09" / "exit.json"
    # The parent validation controller wrote this only after its held child and private Job exited.
    if stage in {"G1", "G5"} and not exit_file.exists():
        raise ValueError("instrument command exit evidence missing")
    if exit_file.exists():
        receipt = read(exit_file)
        if receipt["returncode"] != 0 or receipt["exit_kind"] != "NATIVE_NORMAL_EXIT":
            raise ValueError("instrument command exit failed")
        exit_population({ProcessIdentity(receipt["pid"], receipt["created_ticks"])})
    return dict(status="PASS", legacy=legacy, adapter=adapted)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--stage", choices=("G1", "G5", "TARGETED"))
    p.add_argument("--postcheck-last", choices=("G1", "G5", "TARGETED"))
    p.add_argument("--resume", choices=("s0C", "s0K"))
    p.add_argument("--root", type=Path)
    a = p.parse_args()
    finish = min(time.time() + 3600, float(os.environ["F45_PHASE_FINISH"]))
    if a.resume:
        if a.root is None:
            raise ValueError("resume root missing")
        resume(a.root, a.resume, finish)
    elif a.postcheck_last:
        print(json.dumps(postcheck(a.postcheck_last, finish)))
    elif a.stage:
        print(json.dumps(run(a.stage, finish)))
    else:
        p.error("instrument action required")


if __name__ == "__main__":
    main()
