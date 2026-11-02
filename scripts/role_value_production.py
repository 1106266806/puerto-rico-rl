"""Same frozen scientific workers; stratified worst-unit costs and bounded dispatch."""

# ruff: noqa: E402
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil  # type: ignore[import-untyped]
from experiment_ops.core import Refused, checked, publish, read, sha
from experiment_ops.native import controller_lock, register, run, verify_exit

from scripts import role_value_ops as ops
from scripts.credit_supervisor import wait_resources
from scripts.p2_diag_monitor import audit
from scripts.p2_diag_monitor import run as monitored
from scripts.p2_native import WindowBudget

CONTROL = ops.CONTROL / "production02"
PREFIX = "control/production02/"


def put(name: str, value: Any) -> Any:
    return ops.put(PREFIX + name, value)


def check() -> None:
    ops.check_freeze()
    rev = ops.get("control/revision02/execution.json")
    checked(ops.CONTROL / "revision02/plan.json", rev["plan_sha256"])
    for name, digest in rev["files"].items():
        checked(ROOT / name, digest)
    e = ops.get(PREFIX + "execution.json")
    for name, digest in e["files"].items():
        checked(ROOT / name, digest)


def freeze() -> None:
    if subprocess.check_output(["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True).strip():
        raise ValueError("uncommitted production assurance")
    names = [
        "scripts/role_value_production.py",
        "tests/training/test_role_value_production.py",
        "docs/expert-pool-role-value-operation02.md",
    ]
    put(
        "execution.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            files={n: sha(ROOT / n) for n in names},
            science_changed=False,
        ),
    )


def dispatch(label: str, arguments: list[str], maximum: float = 300) -> float:
    check()
    scope = CONTROL / "commands" / label
    if scope.exists():
        raise ValueError("used attempt; diagnose before a revision")
    # The recovery rule requires two 30-second health checks after a shortage,
    # not an unconditional 30-second delay before every healthy work unit.
    healthy = psutil.virtual_memory().available >= 6 * 2**30 and all(
        psutil.disk_usage(d).free >= reserve * 2**30 for d, reserve in [("C:/", 15), ("D:/", 30)]
    )
    if not healthy:
        wait_resources(WindowBudget(ops.cutoff("07:30") - maximum - 120), 6)
    WindowBudget(ops.cutoff("07:30") - maximum - 120).check()
    started = time.perf_counter()
    result = run([sys.executable, *arguments], ROOT, scope, ops.cutoff("07:30") - 120, maximum)
    elapsed = time.perf_counter() - started
    put("commands/" + label + ".json", dict(result=result, seconds_with_startup=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError("frozen work unit failed: " + str(scope))
    print("ACCEPTED", label, elapsed, flush=True)
    return elapsed


def profile() -> Any:
    q = ops.get("control/revision02/qualification.json")
    if q["status"] != "PASS":
        raise ValueError("full qualification missing")
    c, b, e = {}, {}, {}
    for t in ops.TABLES:
        c[t] = ops.get(f"control/commands/collect_Q_{t}_0.json")["seconds_with_startup"]
        b[t] = max(
            ops.get(f"control/commands/branch_Q_{t}_0_{s}.json")["seconds_with_startup"]
            for s in range(4)
        )
        e[t] = max(
            ops.get(f"control/revision02/commands/eval_Q_{m}_{t}.json")["seconds_with_startup"]
            for m in ("argmax", "H_role", "sample", "Bias_0", "Context_0")
        )
    return dict(
        collect=c,
        branches=b,
        evaluation=e,
        train=5 * max(q["times"]["training"]),
        qualification_sha256=sha(
            Path(ops.manifest()["primary"]) / "control/revision02/qualification.json"
        ),
    )


def risk_seconds(p: Any, todo: Any) -> float:
    raw = 1200.0 + todo["training"] * p["train"]
    for t in ops.TABLES:
        raw += todo["collect"][t] * p["collect"][t]
        raw += todo["branches"][t] * p["branches"][t]
        raw += todo["evaluation"][t] * p["evaluation"][t]
    return float(1.5 * raw + 3600)


def initial_todo() -> Any:
    return dict(
        collect=dict.fromkeys(ops.TABLES, 8),
        branches=dict.fromkeys(ops.TABLES, 32),
        evaluation=dict.fromkeys(ops.TABLES, 72),
        training=6,
    )


def gate(p: Any, todo: Any, label: str) -> bool:
    required = risk_seconds(p, todo)
    remaining = ops.cutoff("07:30") - time.time()
    put(
        "budget_" + label + ".json",
        dict(
            admitted=required < remaining,
            required_seconds=required,
            remaining_seconds=remaining,
            profile=p,
            todo=todo,
            coefficient=1.5,
            recovery_reserve=3600,
            maintenance_reserve=1200,
        ),
    )
    return bool(required < remaining)


def probes() -> None:
    check()
    with controller_lock(CONTROL):
        with_held = False
        try:
            with controller_lock(CONTROL):
                with_held = True
        except Refused:
            pass
        if with_held:
            raise ValueError("duplicate controller accepted")
        dispatch("healthy_entry_probe", ["-c", "print('bounded real dispatch')"], 10)
        try:
            run(
                [sys.executable, "-c", "import time;time.sleep(20)"],
                ROOT,
                CONTROL / "deadline_probe",
                time.time() + 0.5,
                0.5,
            )
        except Refused:
            closed = read(next((CONTROL / "deadline_probe").glob("command_*/closed.json")))
            if not closed["all_job_processes_exited"] or "TimeoutError" not in closed["error"]:
                raise ValueError("deadline did not clean up real job") from None
        else:
            raise ValueError("deadline accepted overrun")
    put(
        "probes.json",
        dict(
            status="PASS",
            healthy_real_dispatch=True,
            duplicate_lock_rejected=True,
            real_job_deadline_verified=True,
        ),
    )


def controller() -> None:
    status = "FAILED"
    with controller_lock(ops.CONTROL), controller_lock(CONTROL):
        register(CONTROL / "controller")
        try:
            check()
            if ops.get(PREFIX + "probes.json")["status"] != "PASS":
                raise ValueError("assurance probes not passed")
            trigger = ops.get("control/heartbeat_trigger.json")
            if (trigger["model"], trigger["effort"], trigger["origin"]) != (
                "gpt-6.1-sol",
                "xhigh",
                "scheduled_heartbeat",
            ):
                raise ValueError("wrong genuine heartbeat")
            checked(ops.CONTROL / "manifest.json", trigger["manifest_sha256"])
            matched_context = matched_message = False
            for line in Path(trigger["source"]).open(encoding="utf-8"):
                record = json.loads(line)
                item = record.get("payload", {})
                if (
                    record.get("type") == "turn_context"
                    and item.get("turn_id") == trigger["turn_id"]
                ):
                    matched_context = record["timestamp"] == trigger["context_timestamp"] and (
                        item.get("model"),
                        item.get("effort"),
                    ) == ("gpt-6.1-sol", "xhigh")
                if (
                    record.get("type") == "response_item"
                    and item.get("id") == trigger["trigger_record"]["payload"]["id"]
                ):
                    kinds = item.get("internal_chat_message_metadata_passthrough", {}).get(
                        "content_item_kinds", []
                    )
                    matched_message = item.get("role") == "user" and "user.heartbeat" in kinds
            if not matched_context or not matched_message:
                raise ValueError("actual heartbeat/context records not found")
            proof = verify_exit(
                [ops.CONTROL / "revision02"],
                [
                    dict(
                        path=str(ops.CONTROL / "revision02/controller.lock"),
                        sha256=sha(ops.CONTROL / "revision02/controller.lock"),
                    )
                ],
            )
            if proof["status"] != "PASS":
                raise ValueError("qualification process still alive")
            put("qualification_exit.json", proof)
            p, todo = profile(), initial_todo()
            if not gate(p, todo, "A_and_conditional_BC"):
                status = "A_NOT_ADMITTED_BUDGET"
                return
            for table in ops.TABLES:
                for i in range(8):
                    for kind, seats in (("collect", [None]), ("branches", range(4))):
                        for seat in seats:
                            label = f"{kind}_A_{table}_{i}" + ("" if seat is None else f"_{seat}")
                            if not gate(p, todo, "remaining_" + label):
                                status = "A_INCOMPLETE_REMAINING_BUDGET"
                                return
                            args = ["scripts/role_value_revision.py", kind, "A", table, str(i)]
                            if seat is not None:
                                args.append(str(seat))
                            seconds = dispatch(label, args)
                            p[kind][table] = max(p[kind][table], seconds)
                            todo[kind][table] -= 1
            dispatch("audit_A", ["scripts/role_value_analysis.py", "A"], 900)
            if not ops.get("analysis/A_summary.json")["training_screen"]:
                status = "A_COMPLETE_TRAINING_SCREEN_FAILED"
                return
            if not gate(p, todo, "BC"):
                status = "A_COMPLETE_BC_NOT_ADMITTED_BUDGET"
                return
            for arm in ops.ARMS:
                kind, s = arm.split("_")
                dispatch("fit_A_" + arm, ["scripts/role_value_revision.py", "train", kind, s], 600)
                todo["training"] -= 1
            for mode in ops.MODES:
                for table in ops.TABLES:
                    for i in range(8):
                        label = f"eval_C_{mode}_{table}_{i}"
                        if not gate(p, todo, "remaining_" + label):
                            status = "BC_INCOMPLETE_REMAINING_BUDGET"
                            return
                        seconds = dispatch(
                            label,
                            ["scripts/role_value_revision.py", "evaluate", mode, table, str(i)],
                        )
                        p["evaluation"][table] = max(p["evaluation"][table], seconds)
                        todo["evaluation"][table] -= 1
            dispatch("audit_C", ["scripts/role_value_analysis.py", "C"], 900)
            status = "COMPUTE_COMPLETE"
        except BaseException as error:
            put("failure.json", dict(error=repr(error), at=time.time(), requires_diagnosis=True))
            raise
        finally:
            put("status.json", dict(status=status, at=time.time()))
            publish(CONTROL / "controller/closed.json", dict(status=status, at=time.time()))


def outer() -> None:
    scope = CONTROL / "outer"
    if scope.exists():
        raise ValueError("production outer already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = monitored(
        [sys.executable, "scripts/role_value_production.py", "controller"],
        scope,
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    witness = audit(scope)
    put(
        "outer.json",
        dict(result=result, monitor=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("production failed; preserve native logs")


if __name__ == "__main__":
    {"freeze": freeze, "probes": probes, "outer": outer, "controller": controller}[sys.argv[1]]()
