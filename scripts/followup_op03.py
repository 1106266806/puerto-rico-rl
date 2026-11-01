"""Resume uncompleted qualification with the original bounded fixture allowance."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import ast
import inspect
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import register

from scripts import followup_op02 as previous
from scripts import followup_prepare as preparation
from scripts import followup_ready as readiness
from scripts import followup_supervisor as original
from scripts.followup_ops import CONTROL, check_freeze, put

OP = CONTROL / "operational/revision03"


def check_operation() -> Any:
    previous.check_operation()
    plan = read(OP / "plan.json")
    checked(Path(__file__), plan["source_sha256"])
    checked(OP / "operator_stop01.json", plan["stop_sha256"])
    if plan["status"] != "QUALIFIED_OPERATIONAL_CORRECTION":
        raise ValueError("qualification continuation not qualified")
    return plan


def setup() -> None:
    check_freeze()
    import xml.etree.ElementTree as ET

    tree = ET.parse(CONTROL / "op03_contracts01.xml").getroot()
    if any(
        int(s.get("failures", "0")) or int(s.get("errors", "0")) for s in tree.iter("testsuite")
    ):
        raise ValueError("operation03 contracts failed")
    r = dict(
        status="QUALIFIED_OPERATIONAL_CORRECTION",
        source_sha256=sha(Path(__file__)),
        stop_sha256=sha(OP / "operator_stop01.json"),
        contract_sha256=sha(CONTROL / "op03_contracts01.xml"),
        parent_plan_sha256=sha(CONTROL / "operational/revision02/plan.json"),
        fixture_maximum_seconds=420,
        compute_changed=False,
        at=time.time(),
    )
    publish(OP / "plan.json", r)
    put("control/operational03_plan.json", r)


def qualify() -> None:
    check_operation()
    scope = CONTROL / "qualify03"
    if scope.exists():
        raise ValueError("qualification continuation already launched")
    own = register(scope)
    publish(scope / "identity.json", own)
    status = "RUNNING"
    try:
        original.dispatch("fault_evaluation02", ["scripts/followup_faults.py", "evaluation"], 420)
        for group in ("C0S", "C1S", "C0M", "C1M"):
            for mode in ("argmax", "sample"):
                original.dispatch(
                    f"equivalence_{group}_{mode}",
                    [
                        "scripts/followup_work.py",
                        "qual_eval",
                        group,
                        "--policy",
                        mode,
                        "--stage",
                        "equivalence",
                    ],
                    24 * 300,
                    8,
                )
        for mode in ("H_role", "H_other"):
            original.dispatch(
                f"qual_hybrid_{mode}",
                [
                    "scripts/followup_work.py",
                    "qual_eval",
                    "C1M",
                    "--policy",
                    mode,
                    "--stage",
                    "qualification",
                ],
                8 * 300,
                8,
            )
        status = "COMMANDS_COMPLETE_REQUIRES_DOMAIN_VALIDATION"
        publish(
            CONTROL / "qualification_commands_complete.json",
            dict(status=status, operational_plan_sha256=sha(OP / "plan.json"), at=time.time()),
        )
    except BaseException as e:
        status = "NEEDS_DIAGNOSIS"
        publish(
            CONTROL / "agent_requests/qualification03/request.json",
            dict(status=status, error=repr(e), at=time.time()),
        )
        raise
    finally:
        publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))


def ready_function() -> Any:
    tree = ast.parse(inspect.getsource(readiness.ready))
    seen = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == "evaluation":
            node.value = "evaluation02"
            seen += 1
    if seen != 1:
        raise ValueError("unexpected qualification label delta")
    namespace = dict(vars(readiness))
    exec(compile(ast.fix_missing_locations(tree), "<ready-operation03>", "exec"), namespace)
    return namespace["ready"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        choices=[
            "setup",
            "qualify",
            "prepare",
            "extra",
            "schedule",
            "ready",
            "controller",
            "outer",
        ],
    )
    a = p.parse_args()
    if a.mode == "setup":
        setup()
    else:
        check_operation()
        if a.mode == "qualify":
            qualify()
        elif a.mode == "extra":
            readiness.extra()
        elif a.mode == "schedule":
            readiness.schedule()
        elif a.mode == "ready":
            ready_function()()
        elif a.mode == "prepare":
            previous.isolated(
                preparation.main,
                {
                    "prepare01": "prepare03",
                    "scripts/followup_ready.py": "scripts/followup_op03.py",
                    "scripts/followup_controller.py": "scripts/followup_op03.py",
                },
                dict(check_freeze=check_operation),
            )()
        elif a.mode == "controller":
            previous.isolated(
                original.controller,
                {"controller01": "controller03"},
                dict(check_freeze=check_operation, dispatch=previous.dispatch),
            )()
        else:
            previous.isolated(
                original.outer,
                {"outer01": "outer03"},
                dict(check_freeze=check_operation, __file__=__file__),
            )()
