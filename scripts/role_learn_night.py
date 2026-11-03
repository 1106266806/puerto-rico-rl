"""Schema-2 night adapters bound to real learning loaders and committed cursors."""

# ruff: noqa: E402
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, verify_exit

from scripts import role_learn_ops as ops
from scripts.night_resume import consume_resume, verify_resume
from scripts.qualify_expert_pool_p2 import equal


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


def mirror(source: Path, artifacts: Any, materialize: bool = True) -> str:
    digest = sha(source)
    target = ops.CONTROL / "resume_views" / (digest + source.suffix)
    if materialize:
        copy_verified(source, target)
    elif not target.exists():
        return str(source)
    else:
        checked(target, digest)
    name = target.relative_to(ROOT).as_posix()
    artifacts[name] = digest
    return name


def work_exit() -> Any:
    scopes = [p for p in (ops.CONTROL / "native", ops.CONTROL / "commands") if p.exists()]
    scopes += list(ops.CONTROL.glob("outer_*"))
    with controller_lock(ops.CONTROL):
        if scopes:
            proof = verify_exit(scopes, [])
            if proof["status"] != "PASS":
                raise ValueError("learning work population still live")
            return proof
        return dict(
            status="PASS", fresh_factory=True, registered=0, exclusive_controller_lock_verified=True
        )


def inspect_state(materialize: bool = True) -> Any:
    """Cold-load actual backup states, not boolean placeholders or guessed cursors."""
    from puerto_rico.rl.expert_pool_credit_train import Trainer, configure, cpu_state
    from scripts.role_confirm_work import model as mother
    from scripts.role_learn_work import framework_rng, load_state, new_bc, restore_framework

    ops.freeze_check()
    ops.input_check()
    configure()
    work_exit()
    m = ops.manifest()
    artifacts: dict[str, str] = {}
    cursor: dict[str, Any] = {}
    original = mother()
    if not all(p.isfinite().all() for p in original.state_dict().values()):
        raise ValueError("source model nonfinite")
    source = Path(m["source"]["paths"]["backup"])
    checked(source, m["source"]["sha256"])
    source_name = mirror(source, artifacts, materialize)
    cursor["fresh_factory"] = dict(
        updates=0,
        added_samples=0,
        source_checkpoint=source_name,
        checkpoint_sha256=m["source"]["sha256"],
        source_updates=128,
        optimizer_inherited=False,
    )
    del original
    for arm in m["arms"]:
        for index in range(3):
            run = f"{arm}/s{index}"
            for stage in ("bc", "ppo") if arm != "P" else ("ppo",):
                rows = ops.chain(run, stage)
                if not rows:
                    continue
                row = rows[-1]
                state = load_state(row)
                mirror(ops.BACKUP / row["payload"], artifacts, materialize)
                mirror(ops.BACKUP / ops.receipt(run, stage, row["update"]), artifacts, materialize)
                if stage == "ppo":
                    trainer = Trainer(
                        "A",
                        ops.run_seed(index),
                        Path(m["expert_backup"]),
                        saved=state,
                        group="C1M",
                        diagnostics=False,
                    )
                    try:
                        equal(state, trainer.snapshot())
                    finally:
                        trainer.close()
                    if state["updates"] != row["update"] or state["partial"]:
                        raise ValueError("committed PPO cursor is not a complete update")
                else:
                    model, optimizer, rng, _ = new_bc(arm, index)
                    model.load_state_dict(state["model"], strict=True)
                    optimizer.load_state_dict(state["optimizer"])
                    rng.bit_generator.state = state["rng"]
                    restore_framework(state["framework_rng"])
                    restored = dict(
                        arm=arm,
                        seed_index=index,
                        update=row["update"],
                        model=cpu_state(model.state_dict()),
                        optimizer=cpu_state(optimizer.state_dict()),
                        rng=rng.bit_generator.state,
                        framework_rng=framework_rng(),
                    )
                    equal(state, restored)
                    del model, optimizer
                cursor[run + "/" + stage] = dict(
                    updates=row["update"] if stage == "ppo" else 0,
                    added_samples=row["update"] * 2048 if stage == "ppo" else 0,
                    bc_updates=row["update"] if stage == "bc" else 0,
                    checkpoint_sha256=row["sha256"],
                    receipt_sha256=sha(ops.BACKUP / ops.receipt(run, stage, row["update"])),
                    state_fingerprint=row["state_fingerprint"],
                )
    for name in ("control/manifest.json", "control/seeds.json"):
        mirror(ops.BACKUP / name, artifacts, materialize)
    # The original execution window is always an immutable local anchor, including
    # diagnosis of a failed first restore before any optional mirror was written.
    window = Path(os.environ["NIGHT_PLAN"]).parent / "window.json"
    artifacts[window.relative_to(ROOT).as_posix()] = sha(window)
    resume = dict(artifacts=artifacts, cursor=cursor)
    verify_resume(ROOT, resume)
    return resume


def restore() -> None:
    try:
        resume = inspect_state()
    except BaseException as error:
        response(status="FAILED", failure_kind="UNCLASSIFIED", reason=repr(error), checks={})
        raise
    response(
        status="PASS",
        resume=resume,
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
    from scripts.role_learn_control import outer

    restored_from, resume = consume_resume(ROOT)
    # The actual worker loaders also consume this binding before accepting state.
    os.environ["ROLE_LEARN_RESUME_SHA"] = restored_from
    try:
        if os.environ["NIGHT_STAGE"] == "qualification":
            outer("qualify")
        elif os.environ["NIGHT_STAGE"] == "pipeline":
            outer()
        else:
            raise ValueError("unregistered night stage")
    except BaseException as error:
        response(
            status="FAILED",
            failure_kind="UNCLASSIFIED",
            reason=repr(error),
            restored_from=restored_from,
        )
        raise
    response(
        status="COMPLETE",
        restored_from=restored_from,
        resume=resume,
        scientific_status=ops.get("control/status.json")["status"]
        if (ops.PRIMARY / "control/status.json").exists()
        else "STAGE_COMPLETE",
    )


def validate() -> None:
    ops.freeze_check()
    ops.input_check()
    evidence = ops.get("control/component_acceptance.json")
    for row in evidence["files"]:
        checked(ROOT / row["path"], row["sha256"])
    inspect_state(materialize=False)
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


def agent_exchange(role: str) -> Any:
    """Wait for an actual Sol response; never synthesize an agent repair decision."""
    token = os.environ["NIGHT_TOKEN"]
    directory = ops.parent.CONTROL / "requests" / "learning" / token
    request = directory / "request.json"
    context = os.environ.get("NIGHT_DIAGNOSIS_CONTEXT")
    if time.time() >= ops.parent.cutoff("07:00"):
        raise TimeoutError("new repair/model requests closed")
    publish(
        request,
        dict(
            task=ops.ID,
            window=ops.WINDOW,
            kind=role,
            night_token=token,
            night_plan_sha256=os.environ["NIGHT_PLAN_SHA256"],
            stage=os.environ["NIGHT_STAGE"],
            diagnosis_context=context,
            deadline=min(float(os.environ["NIGHT_DEADLINE"]), ops.parent.cutoff("07:00")),
            context_sha256=sha(Path(context)) if context else None,
            response_contract=[
                "status",
                "reason",
                "issue_id",
                "checks",
                "night_token",
                "night_plan_sha256",
                "model",
                "effort",
                "turn_id",
                "context_source",
                "context_record_sha256",
                "context_sha256",
            ],
            at=time.time(),
        ),
    )
    deadline = min(float(os.environ["NIGHT_DEADLINE"]), ops.parent.cutoff("07:00"))
    while time.time() < deadline:
        path = directory / "response.json"
        if path.exists():
            row = read(path)
            if (
                row.get("night_token"),
                row.get("night_plan_sha256"),
                row.get("model"),
                row.get("effort"),
            ) != (token, os.environ["NIGHT_PLAN_SHA256"], "gpt-6.1-sol", "xhigh"):
                raise ValueError("agent response identity mismatch")
            verified = False
            context_source = Path(row["context_source"])
            if not context_source.resolve().is_relative_to(
                Path("C:/Users/Lenovo/.codex/sessions").resolve()
            ):
                raise ValueError("unregistered agent context source")
            import hashlib

            for line in context_source.open(encoding="utf8"):
                if row["turn_id"] not in line or '"turn_context"' not in line:
                    continue
                event = json.loads(line)
                if event.get("type") == "turn_context":
                    payload = event["payload"]
                    verified = (
                        payload.get("turn_id") == row["turn_id"]
                        and payload.get("model") == "gpt-6.1-sol"
                        and payload.get("effort") == "xhigh"
                        and hashlib.sha256(line.encode()).hexdigest()
                        == row["context_record_sha256"]
                    )
            if not verified:
                raise ValueError("actual Sol/xhigh response context not verified")
            return row
        time.sleep(1)
    raise TimeoutError("no agent response inside repair window")


def diagnose() -> None:
    row = agent_exchange("DIAGNOSE_STOPPED_LEARNING_TASK")
    context = Path(os.environ["NIGHT_DIAGNOSIS_CONTEXT"])
    if row.get("context_sha256") != sha(context):
        raise ValueError("diagnosis context changed")
    resume = inspect_state(materialize=False)
    response(
        status=row["status"],
        issue_id=row.get("issue_id"),
        reason=row.get("reason"),
        context_sha256=sha(context),
        checks=row.get("checks", {}),
        resume=resume,
    )


def repair() -> None:
    row = agent_exchange("REPAIR_STOPPED_LEARNING_TASK")
    if row.get("status") == "ENGINEERING_REVISION_REQUIRED":
        inspect_state(materialize=False)
        response(status=row["status"], reason=row["reason"], checks=row.get("checks", {}))
        return
    if row.get("action") != "NO_SOURCE_CHANGE_VERIFIED":
        raise ValueError("source repair requires a reviewed engineering revision, not a hot edit")
    inspect_state()
    response(status="REPAIRED", reason=row["reason"], checks=row.get("checks", {}))


if __name__ == "__main__":
    dict(task=task, restore=restore, validate=validate, diagnose=diagnose, repair=repair)[
        sys.argv[1]
    ]()
