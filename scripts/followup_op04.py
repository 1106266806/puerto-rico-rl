"""Qualification source-registry correction, with strict provenance and independent owner."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import ast
import inspect
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import register, verify_exit

from scripts import followup_op02 as dispatching
from scripts import followup_op03 as previous
from scripts import followup_ready as readiness
from scripts import followup_supervisor as original
from scripts.followup_ops import CONTROL, manifest, put
from scripts.p2_native import WindowBudget

OP = CONTROL / "operational/revision04"


def check_operation() -> Any:
    previous.check_operation()
    p = read(OP / "plan.json")
    for name, digest in p["files"].items():
        checked(ROOT / name, digest)
    checked(OP / "operator_stop01.json", p["stop_sha256"])
    if p["status"] != "QUALIFIED_METADATA_REVISION":
        raise ValueError("metadata revision unqualified")
    return p


def ready_function() -> Any:
    tree = ast.parse(inspect.getsource(readiness.ready))
    seen = 0

    class Labels(ast.NodeTransformer):
        def visit_JoinedStr(self, node: Any) -> Any:
            nonlocal seen
            if [x.value for x in node.values if isinstance(x, ast.Constant)] == [
                "equivalence_",
                "_",
            ]:
                seen += 1
                return ast.BinOp(
                    left=node,
                    op=ast.Add(),
                    right=ast.parse(
                        "'02' if group=='C0S' and mode=='argmax' else ''", mode="eval"
                    ).body,
                )
            return self.generic_visit(node)

    tree = Labels().visit(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == "evaluation":
            node.value = "evaluation02"
            seen += 1
    if seen != 2:
        raise ValueError("unexpected ready path differences")
    ns = dict(vars(readiness))
    exec(compile(ast.fix_missing_locations(tree), "<followup-ready04>", "exec"), ns)
    return ns["ready"]


def setup() -> None:
    previous.check_operation()
    import xml.etree.ElementTree as ET

    tree = ET.parse(CONTROL / "op04_contracts01.xml").getroot()
    if any(
        int(s.get("failures", "0")) or int(s.get("errors", "0")) for s in tree.iter("testsuite")
    ):
        raise ValueError("metadata contract failed")
    names = ["scripts/followup_op04.py", "scripts/followup_equivalence.py"]
    v = dict(
        status="QUALIFIED_METADATA_REVISION",
        files={n: sha(ROOT / n) for n in names},
        stop_sha256=sha(OP / "operator_stop01.json"),
        tests_sha256=sha(CONTROL / "op04_contracts01.xml"),
        parent_plan_sha256=sha(CONTROL / "operational/revision03/plan.json"),
        compute_changed=False,
        at=time.time(),
    )
    publish(OP / "plan.json", v)
    put("control/operational04_plan.json", v)


def qualify() -> None:
    check_operation()
    scope = CONTROL / "qualify04"
    if scope.exists():
        raise ValueError("qualification owner already exists")
    own = register(scope)
    publish(scope / "identity.json", own)
    status = "RUNNING"
    try:
        for group in ("C0S", "C1S", "C0M", "C1M"):
            for mode in ("argmax", "sample"):
                label = f"equivalence_{group}_{mode}" + (
                    "02" if (group, mode) == ("C0S", "argmax") else ""
                )
                original.dispatch(
                    label, ["scripts/followup_equivalence.py", group, mode], 24 * 300, 8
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
            CONTROL / "agent_requests/qualification04/request.json",
            dict(status=status, error=repr(e), at=time.time()),
        )
        raise
    finally:
        publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))


def prepare() -> None:
    check_operation()
    scope = CONTROL / "prepare04"
    if scope.exists():
        raise ValueError("prepare owner already exists")
    own = register(scope)
    publish(scope / "identity.json", own)
    status = "WAITING_QUALIFICATION"
    budget = WindowBudget(manifest()["window"]["compute_end"] - 420)
    try:
        while not (CONTROL / "qualification_commands_complete.json").exists():
            budget.check()
            p = CONTROL / "qualify04/closed.json"
            if p.exists() and read(p)["status"] == "NEEDS_DIAGNOSIS":
                raise RuntimeError("qualification04 failed; dependency stopped")
            time.sleep(5)
        while verify_exit([CONTROL / "commands"], [])["status"] != "PASS":
            budget.check()
            time.sleep(2)
        for mode in ("extra", "schedule", "ready"):
            r = subprocess.run(
                [sys.executable, __file__, mode], cwd=ROOT, creationflags=0x08000000, check=False
            )
            if r.returncode:
                raise RuntimeError("public preparation " + mode + " failed")
        status = "QUALIFIED_PRODUCTION_READY"
        publish(CONTROL / "prepared_public.json", dict(status=status, at=time.time()))
    except BaseException as e:
        status = "NEEDS_DIAGNOSIS"
        publish(
            CONTROL / "agent_requests/preparation04/request.json",
            dict(status=status, error=repr(e), at=time.time()),
        )
        raise
    finally:
        publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))
    subprocess.run(
        [sys.executable, __file__, "outer"], cwd=ROOT, creationflags=0x08000000, check=True
    )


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
        elif a.mode == "prepare":
            prepare()
        elif a.mode == "extra":
            readiness.extra()
        elif a.mode == "schedule":
            readiness.schedule()
        elif a.mode == "ready":
            ready_function()()
        elif a.mode == "controller":
            dispatching.isolated(
                original.controller,
                {"controller01": "controller04"},
                dict(check_freeze=check_operation, dispatch=dispatching.dispatch),
            )()
        else:
            dispatching.isolated(
                original.outer,
                {"outer01": "outer04"},
                dict(check_freeze=check_operation, __file__=__file__),
            )()
