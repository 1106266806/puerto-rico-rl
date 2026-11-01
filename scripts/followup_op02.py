"""Operational-only reservation correction; all frozen computational bytes unchanged."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import ast
import inspect
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish, read, sha

from scripts import followup_controller as routing
from scripts import followup_prepare as preparation
from scripts import followup_supervisor as original
from scripts.followup_ops import CONTROL, check_freeze, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.p2_native import WindowBudget

OP = CONTROL / "operational/revision02"


def reservation(arguments: list[str], maximum: float) -> float:
    return 720.0 if len(arguments) > 1 and arguments[1] == "train" else maximum + 120


def check_operation() -> Any:
    check_freeze()
    p = read(OP / "plan.json")
    checked(Path(__file__), p["operational_sha256"])
    checked(CONTROL / "execution.json", p["execution_sha256"])
    checked(OP / "operator_stop01.json", p["parent_stop_sha256"])
    if p["status"] != "QUALIFIED_OPERATIONAL_CORRECTION":
        raise ValueError("operation not qualified")
    return p


def dispatch(label: Any, args: Any, maximum: Any, minimum: Any = 10.2) -> Any:
    if not (args[0] == "scripts/followup_work.py" and args[1] == "train"):
        return routing.dispatch(label, args, maximum, minimum)
    check_operation()
    m = manifest()
    scope = CONTROL / "commands" / label
    if (scope / "accepted.json").exists():
        audit(scope)
        return read(scope / "accepted.json")
    if scope.exists():
        raise ValueError("prior training attempt requires diagnosis")
    row = m["sources"][args[2]]
    old = read(Path(m["parent"]) / "manifest.json")
    args = [
        *args,
        "--checkpoint",
        str(Path(old["primary"]) / row["checkpoint"]),
        "--sha256",
        row["checkpoint_sha256"],
        "--output",
        m["primary"],
    ]
    original.wait_resources(
        WindowBudget(m["window"]["compute_end"] - reservation(args, maximum)), minimum
    )
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = run([sys.executable, *args], scope, m["window"]["compute_end"] - 120, maximum)
    if result["exit_code"] != 0:
        raise RuntimeError("production native failure " + str(scope))
    value = dict(
        status="PASS",
        result=result,
        resources=audit(scope),
        operational_plan_sha256=sha(OP / "plan.json"),
        at=time.time(),
    )
    publish(scope / "accepted.json", value)
    return value


def isolated(function: Any, replacements: dict[str, str], namespace: dict[str, Any]) -> Any:
    tree = ast.parse(inspect.getsource(function))
    seen = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and type(node.value) is str
            and node.value in replacements
        ):
            seen.append(node.value)
            node.value = replacements[node.value]
    if sorted(seen) != sorted(replacements):
        raise ValueError("unexpected operation AST delta")
    result = dict(function.__globals__, **namespace)
    exec(compile(ast.fix_missing_locations(tree), "<followup-operation02>", "exec"), result)
    return result[function.__name__]


def setup() -> None:
    check_freeze()
    stop = read(OP / "operator_stop01.json")
    if stop["preparation_children_before_stop"] != 0:
        raise ValueError("invalid pre-production stop")
    value = dict(
        status="QUALIFIED_OPERATIONAL_CORRECTION",
        execution_sha256=sha(CONTROL / "execution.json"),
        operational_sha256=sha(Path(__file__)),
        parent_stop_sha256=sha(OP / "operator_stop01.json"),
        qualification_sha256=sha(CONTROL / "op02_contracts01.xml"),
        training_reservation_seconds=720,
        compute_changed=False,
        controller="controller02",
        outer="outer02",
        prepare="prepare02",
        at=time.time(),
    )
    import xml.etree.ElementTree as ET

    tree = ET.parse(CONTROL / "op02_contracts01.xml").getroot()
    if any(
        int(s.get("failures", "0")) or int(s.get("errors", "0")) for s in tree.iter("testsuite")
    ):
        raise ValueError("operation contracts failed")
    publish(OP / "plan.json", value)
    put("control/operational02_plan.json", value)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["setup", "prepare", "controller", "outer"])
    a = p.parse_args()
    if a.mode == "setup":
        setup()
    else:
        check_operation()
        if a.mode == "prepare":
            f = isolated(
                preparation.main,
                {
                    "prepare01": "prepare02",
                    "scripts/followup_controller.py": "scripts/followup_op02.py",
                },
                dict(check_freeze=check_operation),
            )
        elif a.mode == "controller":
            f = isolated(
                original.controller,
                {"controller01": "controller02"},
                dict(check_freeze=check_operation, dispatch=dispatch),
            )
        else:
            f = isolated(
                original.outer,
                {"outer01": "outer02"},
                dict(check_freeze=check_operation, __file__=__file__),
            )
        f()
