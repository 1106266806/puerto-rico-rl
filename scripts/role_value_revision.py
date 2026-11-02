"""Pre-production FP32 data restoration; retain the original failed terminal and Q evidence."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import os
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import verify_exit

from scripts import role_value_control as controller_base
from scripts import role_value_ops as ops
from scripts import role_value_work as work
from scripts.p2_diag_monitor import audit
from scripts.p2_diag_monitor import run as monitored

REVISION = "revision02"
CONTROL = ops.CONTROL / REVISION


def fp32_data(data: Any) -> Any:
    """Recover the exact original FP32 values after JSON list expansion to Python float."""
    result = copy.deepcopy(data)
    for row in result["rows"]:
        for key in ("hidden", "logits"):
            original = np.asarray(row[key], dtype=np.float64)
            cast = original.astype(np.float32)
            if not np.array_equal(original, cast.astype(np.float64)):
                raise ValueError("source is not an exact FP32 round trip: " + key)
            row[key] = cast
        if np.asarray(row["q"]).dtype != np.float32:
            raise ValueError("target values must already be FP32")
    if any(np.asarray(result[k]).dtype != np.float32 for k in ("mean", "std")):
        raise ValueError("normalization statistics are not original FP32")
    return result


def dataset(domain: str) -> Any:
    return fp32_data(work.dataset(domain))


def blob(relative: str, value: Any) -> Any:
    return ops.save_blob(REVISION + "/" + relative, value)


def commit_fit(relative: str, value: Any, start: float) -> Any:
    return ops.commit_payload(REVISION + "/" + relative, value, start)


def training_payload(relative: str) -> Any:
    return ops.payload(REVISION + "/" + relative if relative.startswith("training/") else relative)


def cloned(function: Any, **replacements: Any) -> Any:
    return types.FunctionType(
        function.__code__,
        {**function.__globals__, **replacements},
        function.__name__,
        function.__defaults__,
    )


train = cloned(work.train, dataset=dataset, save_blob=blob, commit_payload=commit_fit)
load_module = cloned(work.load_module, payload=training_payload)
evaluate = cloned(work.evaluate, load_module=load_module)


def put(relative: str, value: Any) -> Any:
    if not relative.startswith("control/"):
        raise ValueError("revision controller output must be control metadata")
    return ops.put("control/" + REVISION + "/" + relative.removeprefix("control/"), value)


def get(relative: str) -> Any:
    if relative == "control/qualification.json":
        relative = "control/" + REVISION + "/qualification.json"
    return ops.get(relative)


def check_revision() -> None:
    ops.check_freeze()
    e = ops.get("control/" + REVISION + "/execution.json")
    checked(CONTROL / "plan.json", e["plan_sha256"])
    for name, digest in e["files"].items():
        checked(ROOT / name, digest)


def prepare() -> None:
    from scripts.followup_ops import context

    if CONTROL.exists() or time.time() >= ops.cutoff("07:00"):
        raise ValueError("revision used or engineering cutoff")
    ops.check_freeze()
    proof = verify_exit(
        [ops.CONTROL],
        [
            dict(
                path=str(ops.CONTROL / "controller.lock"),
                sha256=sha(ops.CONTROL / "controller.lock"),
            )
        ],
    )
    if proof["status"] != "PASS":
        raise ValueError("original failed population still alive")
    if ops.get("control/status_qualification.json")["status"] != "FAILED":
        raise ValueError("original terminal must remain failed")
    if ops.exists("control/status_production.json") or ops.exists("collection/A/T1/00.json"):
        raise ValueError("this repair is pre-production only")
    inherited = []
    for label in [
        "micro_Q",
        "audit_Q",
        *[f"collect_Q_{t}_0" for t in ops.TABLES],
        *[f"branch_Q_{t}_0_{s}" for t in ops.TABLES for s in range(4)],
    ]:
        receipt = ops.get(f"control/commands/{label}.json")
        if receipt["result"]["exit_code"] != 0:
            raise ValueError("cannot inherit failed Q evidence")
        directory = Path(receipt["result"]["directory"])
        closed = read(directory / "closed.json")
        if not closed["all_job_processes_exited"]:
            raise ValueError("inherited unit not exited")
        inherited.append(
            dict(
                label=label,
                receipt_sha256=sha(
                    Path(ops.manifest()["primary"]) / f"control/commands/{label}.json"
                ),
            )
        )
    plan = dict(
        context=context(ops.manifest()["context"]["source"]),
        revision=REVISION,
        root_cause="json_float_list_fp32_training_input",
        failed_attempts=1,
        parent_failure_sha256=sha(
            Path(ops.manifest()["primary"]) / "control/failure_qualification.json"
        ),
        parent_exit=proof,
        inherited=inherited,
        discarded_engineering_fit="original Q Bias was mixed precision; repeat both arms",
        repair="lossless exact-FP32 arrays at the existing dataset boundary",
        unchanged="all source collection/branches/replay/model/PPO/reward/seeds/thresholds",
        inherited_history_sha256=sha(
            Path(ops.manifest()["primary"]) / "control/inherited_history.json"
        ),
        authorization="user-approved Sol pre-production implementation correction",
        window=ops.manifest()["window"],
        created_at=time.time(),
    )
    publish(CONTROL / "plan.json", plan)
    put("control/plan.json", plan)


def freeze() -> None:
    if subprocess.check_output(["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True).strip():
        raise ValueError("uncommitted revision")
    names = ["scripts/role_value_revision.py", "tests/training/test_role_value_revision.py"]
    put(
        "control/execution.json",
        dict(
            plan_sha256=sha(CONTROL / "plan.json"),
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            files={n: sha(ROOT / n) for n in names},
        ),
    )


_dispatch = cloned(controller_base.dispatch, CONTROL=CONTROL, put=put)


def dispatch(label: str, arguments: list[str], maximum: float = 300) -> Any:
    check_revision()
    if arguments[0] == "scripts/role_value_work.py":
        arguments = ["scripts/role_value_revision.py", *arguments[1:]]
    return _dispatch(label, arguments, maximum)


collect = cloned(controller_base.collect, dispatch=dispatch)
branch = cloned(controller_base.branch, dispatch=dispatch)
budget = cloned(controller_base.budget, get=get, put=put)


def qualify() -> None:
    check_revision()
    times: dict[str, list[float]] = dict(
        collect=[], branches=[], training=[], evaluation=[], audit=[]
    )
    for table in ops.TABLES:
        times["collect"].append(
            ops.get(f"control/commands/collect_Q_{table}_0.json")["seconds_with_startup"]
        )
        for seat in range(4):
            times["branches"].append(
                ops.get(f"control/commands/branch_Q_{table}_0_{seat}.json")["seconds_with_startup"]
            )
    times["audit"].append(ops.get("control/commands/audit_Q.json")["seconds_with_startup"])
    for kind in ("Bias", "Context"):
        times["training"].append(
            dispatch("fit_Q_" + kind, ["scripts/role_value_work.py", "train", kind, "0", "Q"], 600)[
                "seconds_with_startup"
            ]
        )
    for mode in ("argmax", "H_role", "sample", "Bias_0", "Context_0"):
        for table in ops.TABLES:
            times["evaluation"].append(
                dispatch(
                    f"eval_Q_{mode}_{table}",
                    ["scripts/role_value_work.py", "evaluate", mode, table, "0", "Q"],
                )["seconds_with_startup"]
            )
    put(
        "control/qualification.json",
        dict(
            status="PASS",
            times=times,
            source_games=24,
            engineering_optimizer_updates=400,
            inherited_Q_plan_sha256=sha(CONTROL / "plan.json"),
            original_failed_terminal_preserved=True,
            fp32_roundtrip_verified=True,
            original_Bias_engineering_updates=200,
        ),
    )


controller = cloned(
    controller_base.controller,
    CONTROL=CONTROL,
    get=get,
    put=put,
    check_freeze=check_revision,
    qualify=qualify,
    budget=budget,
    collect=collect,
    branch=branch,
    dispatch=dispatch,
)


def outer(phase: str) -> None:
    scope = CONTROL / ("outer_" + phase)
    if scope.exists():
        raise ValueError("revision outer already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = monitored(
        [sys.executable, "scripts/role_value_revision.py", "controller", phase],
        scope,
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    witness = audit(scope)
    put(
        f"control/outer_{phase}.json",
        dict(result=result, monitor=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("revision controller failed; preserve raw logs")


if __name__ == "__main__":
    operation, args = sys.argv[1], sys.argv[2:]
    if operation == "prepare":
        prepare()
    elif operation == "freeze":
        freeze()
    elif operation == "outer":
        outer(args[0])
    elif operation == "controller":
        controller(args[0])
    else:
        check_revision()
        if operation == "collect":
            work.collect(args[0], args[1], int(args[2]))
        elif operation == "branches":
            work.branches(args[0], args[1], int(args[2]), int(args[3]))
        elif operation == "train":
            train(args[0], int(args[1]), len(args) > 2)
        elif operation == "evaluate":
            evaluate(args[0], args[1], int(args[2]), len(args) > 3)
        else:
            raise ValueError("unknown revision operation")
