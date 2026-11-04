"""Schema-2 adapters: real backup loaders and explicit Sol repair requests."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, verify_exit

from puerto_rico.rl import generalist_spec as spec
from scripts import generalist_ops as ops
from scripts.night_resume import consume_resume, verify_resume


def response(**value: Any) -> None:
    publish(
        Path(os.environ["NIGHT_RECEIPT"]),
        dict(
            plan_sha256=os.environ["NIGHT_PLAN_SHA256"],
            token=os.environ["NIGHT_TOKEN"],
            stage=os.environ["NIGHT_STAGE"],
            **value,
        ),
    )


def inspect(materialize: bool = True) -> dict[str, Any]:
    from puerto_rico.rl.expert_pool_credit_train import configure
    from puerto_rico.rl.generalist_runtime import Neural, Trainer
    from scripts.qualify_expert_pool_p2 import equal

    ops.configure()
    configure()
    ops.freeze_check()
    with controller_lock(ops.CONTROL / "controller"):
        scopes = [p for p in (ops.CONTROL / "commands", ops.CONTROL / "workers") if p.exists()]
        if scopes:
            exit_proof = verify_exit(scopes, [])
            if exit_proof["status"] != "PASS":
                raise ValueError("factorial workers have not exited")
    artifacts = {}
    cursors = {}

    def mirror(path: Path) -> str:
        digest = str(sha(path))
        target = ops.CONTROL / "resume_views" / (digest + ".bin")
        if materialize:
            copy_verified(path, target)
        elif not target.exists():
            return str(path)
        checked(target, digest)
        key = target.relative_to(ROOT).as_posix()
        artifacts[key] = digest
        return key

    for name in ("control/manifest.json", "control/registry.json", "control/freeze.json"):
        mirror(
            ops.authority_path(Path(name).stem, ops.BACKUP)
            if name in ("control/manifest.json", "control/freeze.json")
            else ops.BACKUP / name
        )
    for p in ops.registry()["parents"].values():
        neural = Neural(p, spec.seed("restore", p["sha256"]), 0)
        del neural
    for arm in spec.ARMS:
        for s in range(3):
            row = ops.latest(arm, s)
            if not row:
                import torch

                from puerto_rico.rl.expert_pool_credit import ActorCritic
                from scripts.p2_transactions import fingerprint

                run_seed = spec.seed("train", "run", s)
                with torch.random.fork_rng(devices=[]):
                    torch.manual_seed(spec.seed("initialization", run_seed))
                    model = ActorCritic(spec.kind(arm))
                if not all(t.isfinite().all() for t in model.state_dict().values()):
                    raise ValueError("fresh factory nonfinite")
                cursors[f"{arm}/s{s}"] = dict(
                    updates=0,
                    added_samples=0,
                    fresh_factory=True,
                    kind=spec.kind(arm),
                    run_seed=run_seed,
                    initial_model_fingerprint=fingerprint(model.state_dict()),
                )
                del model
                continue
            state = ops.load(row["payload"], row["sha256"])
            trainer = Trainer(
                arm, s, Path(ops.get("control/manifest.json")["expert_backup"]), state
            )
            try:
                equal(state, trainer.snapshot())
            finally:
                trainer.close()
            if state["partial"] or state["updates"] != row["update"]:
                raise ValueError("committed cursor mismatch")
            name = mirror(ops.BACKUP / row["payload"])
            cursors[f"{arm}/s{s}"] = dict(
                updates=row["update"],
                added_samples=row["update"] * 2048,
                checkpoint=name,
                checkpoint_sha256=row["sha256"],
                state_fingerprint=row["state_fingerprint"],
                receipt_sha256=sha(ops.BACKUP / ops.receipt(arm, s, row["update"])),
            )
    window = Path(os.environ["NIGHT_PLAN"]).parent / "window.json"
    artifacts[window.relative_to(ROOT).as_posix()] = sha(window)
    result = dict(artifacts=artifacts, cursor=cursors)
    verify_resume(ROOT, result)
    return result


def restore() -> None:
    response(
        status="PASS",
        resume=inspect(),
        checks=dict(
            inputs_verified=True,
            complete_state_verified=True,
            source_compatible=True,
            counters_verified=True,
            no_duplicate_work=True,
            processes_stopped=True,
        ),
    )


def task() -> None:
    from scripts.generalist_monitor import run

    digest, resume = consume_resume(ROOT)
    stage = os.environ["NIGHT_STAGE"]
    command = [
        str(ops.PYTHON),
        "scripts/generalist_control.py",
        "qualify" if stage == "qualification" else "pipeline",
    ]
    result = run(
        command,
        ops.CONTROL / ("outer_" + stage + "_" + os.environ["NIGHT_TOKEN"]),
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    if result["exit_code"] != 0:
        response(
            status="FAILED", failure_kind="UNCLASSIFIED", reason=str(result), restored_from=digest
        )
        raise RuntimeError("factorial stage requires diagnosis")
    response(status="COMPLETE", restored_from=digest, resume=resume)


def exchange(role: str) -> Any:
    if time.time() >= ops.cutoff("07:00"):
        raise TimeoutError("repair requests closed")
    directory = ops.CONTROL / "requests" / os.environ["NIGHT_TOKEN"] / role
    context = os.environ.get("NIGHT_DIAGNOSIS_CONTEXT")
    publish(
        directory / "request.json",
        dict(
            task=spec.TASK,
            role=role,
            token=os.environ["NIGHT_TOKEN"],
            plan_sha256=os.environ["NIGHT_PLAN_SHA256"],
            diagnosis_context=context,
            context_sha256=sha(Path(context)) if context else None,
            at=time.time(),
            deadline=min(float(os.environ["NIGHT_DEADLINE"]), ops.cutoff("07:00")),
        ),
    )
    while time.time() < min(float(os.environ["NIGHT_DEADLINE"]), ops.cutoff("07:00")):
        if (directory / "response.json").exists():
            row = read(directory / "response.json")
            if (row.get("token"), row.get("plan_sha256")) != (
                os.environ["NIGHT_TOKEN"],
                os.environ["NIGHT_PLAN_SHA256"],
            ):
                raise ValueError("repair response identity")
            from scripts.role_window_control import actual_context

            actual = actual_context()
            if row.get("turn_id") != actual["turn_id"]:
                raise ValueError("repair context mismatch")
            return row
        time.sleep(1)
    raise TimeoutError("Sol response not received within repair window")


def diagnose() -> None:
    row = exchange("diagnose")
    response(
        status=row["status"],
        issue_id=row.get("issue_id"),
        reason=row["reason"],
        context_sha256=sha(Path(os.environ["NIGHT_DIAGNOSIS_CONTEXT"])),
        checks=row["checks"],
        resume=inspect(False),
    )


def repair() -> None:
    row = exchange("repair")
    if row.get("action") != "NO_SOURCE_CHANGE_VERIFIED":
        response(status="ENGINEERING_REVISION_REQUIRED", reason=row["reason"], checks=row["checks"])
        return
    inspect()
    response(status="REPAIRED", reason=row["reason"], checks=row["checks"])


def validate() -> None:
    inspect(False)
    checks = ops.get("control/component_acceptance.json")
    if checks["status"] != "PASS":
        raise ValueError("component qualification failed")
    for item in checks["files"]:
        checked(ROOT / item["path"], item["sha256"])
    response(
        status="PASS",
        checks=dict(
            regression=True,
            full_required_checks=True,
            scientific_semantics_unchanged=True,
            repair_outside_frozen_dependencies=True,
            scientific_state_unchanged=True,
        ),
    )


if __name__ == "__main__":
    {
        "restore": restore,
        "task": task,
        "diagnose": diagnose,
        "repair": repair,
        "validate": validate,
    }[sys.argv[1]]()
