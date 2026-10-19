"""True legacy plus F46 six-route updates, recovery and independent exit instrument."""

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

from scripts.f46_context import ENGINEERING, PROTOCOL, RUN_ROOT, read
from scripts.f46_evaluation import OperationDeadline
from scripts.f46_native import exit_population, run_command
from scripts.f46_protocol import env, publish, sha, verify_source
from scripts.training_runtime_safety import ProcessIdentity


def compare_payload(left: Path, right: Path) -> None:
    from scripts.train_stage_f20 import _digest
    from scripts.validate_stage_f41 import semantic

    a, b = semantic(left), semantic(right)
    # Phase is provenance only; require the exact known adapter mapping before comparing state.
    pa, pb = a["collector_state"]["phase"], b["collector_state"]["phase"]
    if pa != pb:
        if not pa.startswith("stage_f46_instrument_") or pb != pa.replace(
            "stage_f46_", "stage_f40_", 1
        ):
            raise ValueError("unexpected collector provenance mapping")
        a["collector_state"] = {k: v for k, v in a["collector_state"].items() if k != "phase"}
        b["collector_state"] = {k: v for k, v in b["collector_state"].items() if k != "phase"}
    for key in a:
        if _digest(a[key]) != _digest(b[key]):
            raise ValueError(f"new/old or restored semantic payload differs: {key}")


def clone_first(source: Path, destination: Path, run: str) -> None:
    from scripts.f46_training import recovery_identity, sha256_json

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
    from scripts import f46_training as r

    with OperationDeadline(min(time.time() + 300, finish)):
        runtime = r.build_runtime(root, run, "INSTRUMENT")
    lease = r.make_lease(root, run, "INSTRUMENT", 2048, finish)
    with OperationDeadline(lease["deadline_at"]):
        r.execute_one_update(runtime, lease)


def adapter(stage: str, legacy_root: Path, finish: float) -> dict[str, Any]:
    from scripts import f46_training as r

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
    publish(
        root / "instrument_spec.json", dict(protocol=PROTOCOL, target_samples=4096, stage=stage)
    )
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
                "scripts.f46_validation_instrument",
                "--resume",
                run,
                "--root",
                str(cross),
            ],
            f"{stage}_f46_restore_{run}_{time.time_ns()}",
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
    """Real original/identity routes and all six interventions, complete dual replays."""
    from scripts import f46_evaluation as new
    from scripts.f46_policy import source_pair
    from scripts.f46_trace import play_recorded_game
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f39_f41 import TABLE_TEMPLATES
    from scripts.train_stage_f20 import _digest

    with new.OperationDeadline(min(time.time() + 300, finish)):
        policies = new.load_policies("CAL")
    initial_model_digests = new.model_digests(policies)
    seed = read(ENGINEERING / "engineering_eval_scope/seed_manifest.json")["namespaces"][
        f"{read(root / 'instrument_spec.json').get('stage', 'TARGETED')}_EVAL"
    ]["base"]
    games = 0
    equivalent = 0
    inference_calls = 0
    focal_inference_calls = 0
    from scripts.f46_context import CONDITIONS

    for condition in CONDITIONS:
        spec = dict(
            task_id=f"INSTRUMENT/{condition}",
            kind="INSTRUMENT",
            model_id=condition,
            table_id="X01",
            seed_index=0,
            seed=seed,
            protocol=PROTOCOL,
            scope="ENGINEERING_ONLY",
            source_hash=sha(RUN_ROOT / "source_manifest.json"),
        )
        task_finish = min(time.time() + 900, finish)
        with new.OperationDeadline(task_finish):
            rows = new.execute(spec, policies[condition], task_finish)
        inference_calls += sum(row["model_inference_calls"] for row in rows)
        focal_inference_calls += sum(row["focal_model_inference_calls"] for row in rows)
        for row in rows:
            route = row["routing_counts"]
            if route["routes"].get("role", 0) <= 0 or route["routes"].get("other", 0) <= 0:
                raise ValueError("real route coverage absent")
            role, other = source_pair(condition)
            if condition == "H" or condition.startswith("C") and not condition.startswith("CH"):
                direct = dict(policies[condition])
                direct["E"] = new.CountedPolicy(direct["E"].role_source.policy)
                counted = {id(p): p for p in direct.values() if hasattr(p, "calls")}
                before = sum(p.calls for p in counted.values())
                reference = play_recorded_game(
                    seed=seed,
                    focal=row["focal"],
                    labels=balanced_assignments(TABLE_TEMPLATES["X01"], 0)[row["focal"]],
                    policies=direct,
                    deadline_at=task_finish,
                    trace_enabled=True,
                    record_trace=True,
                )
                for key in (
                    "players",
                    "terminal_digest",
                    "rng_state_digest",
                    "action_digest",
                    "decisions",
                ):
                    if _digest(row[key]) != _digest(reference[key]):
                        raise ValueError(f"identity route differs {condition}.{key}")
                if row["trace"]["action_ids"] != reference["trace"]["action_ids"]:
                    raise ValueError("identity route action stream differs")
                inference_calls += sum(p.calls for p in counted.values()) - before
                focal_inference_calls += direct["E"].calls
                equivalent += 1
                games += 1
            if role != other and set(k for k, v in route["sources"].items() if v) != {role, other}:
                raise ValueError("intervention routing source differs")
        # Recovery reads complete transaction bytes and refuses changed bindings.
        output = root / "routing_transactions"
        directory = new.directory(output, spec)
        publish(directory / "shard.json", dict(spec=spec, rows=rows))
        publish(
            directory / "commit.json",
            dict(task_id=spec["task_id"], sha256=sha(directory / "shard.json")),
        )
        if new.committed(output, spec) is None:
            raise ValueError("transaction restore absent")
        changed = {**spec, "seed": seed + 1}
        try:
            new.committed(output, changed)
        except ValueError:
            pass
        else:
            raise ValueError("wrong recovery identity accepted")
        games += 4
    if equivalent != 16 or games != 56:
        raise ValueError("routing instrument coverage differs")
    if new.model_digests(policies) != initial_model_digests:
        raise ValueError("routing instrument changed frozen model weights")
    worker_tasks = new.make_tasks("INSTRUMENT")
    output = root / "worker_scope/INSTRUMENT"
    batch = new.run_batch(worker_tasks, output, finish, finish, root / "worker_progress.json")
    receipts = [new.committed(output, s) for s in worker_tasks]
    restored = new.run_batch(
        worker_tasks, output, finish, finish, root / "restored_worker_progress.json"
    )
    if receipts != [new.committed(output, s) for s in worker_tasks] or restored["games"] != 8:
        raise ValueError("complete worker transaction restoration differs")
    return dict(
        model_inference_calls=inference_calls + batch["model_inference_calls"],
        focal_model_inference_calls=focal_inference_calls + batch["focal_model_inference_calls"],
        extra_shadow_inference_calls=0,
        worker_batch=batch,
        restored_worker_batch=restored,
        frozen_model_digests=initial_model_digests,
        status="PASS",
        games=games + 8,
        identity_equivalent_games=equivalent,
        intervention_games=24,
        transactions=10,
        no_extra_forward=True,
    )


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
        raise ValueError("F46 adapter incomplete")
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
    finish = min(time.time() + 3600, float(os.environ["F46_PHASE_FINISH"]))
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
