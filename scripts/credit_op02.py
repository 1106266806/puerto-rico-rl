"""Independent operational continuation; frozen training and transaction code stay unchanged."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import ast
import copy
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, publish, read, sha
from experiment_ops.native import register, verify_exit

from scripts import credit_supervisor as original
from scripts.credit_ops import CONTROL, check_freeze, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.p2_native import WindowBudget

OP = CONTROL / "operational/revision02"
DELTA = {
    "controller01": "controller02",
    "budget_gate.json": "operational/revision02/remaining_budget.json",
    "agent_requests/failure01/request.json": "agent_requests/failure02/request.json",
}


def controller_ast():
    source = ROOT / "scripts/credit_supervisor.py"
    execution = read(CONTROL / "execution.json")
    checked(source, execution["files"]["scripts/credit_supervisor.py"])
    tree = ast.parse(source.read_text(encoding="utf-8"))
    node = copy.deepcopy(
        next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "controller")
    )
    imports = [
        n
        for n in node.body
        if isinstance(n, ast.ImportFrom)
        and n.module == "scripts.credit_ops"
        and [(a.name, a.asname) for a in n.names] == [("admit", None)]
    ]
    if len(imports) != 1:
        raise ValueError("existing admission import differs")
    node.body.remove(imports[0])
    changes = []
    for item in ast.walk(node):
        if isinstance(item, ast.Constant) and type(item.value) is str and item.value in DELTA:
            changes.append(item.value)
            item.value = DELTA[item.value]
    if sorted(changes) != sorted(DELTA):
        raise ValueError("operational AST delta differs")
    return ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))


def remaining_budget(diagnosis, old):
    remaining = {
        g: 64 - diagnosis["restore_points"].get(g, {}).get("updates", 0)
        for g in old["update_max_seconds"]
    }
    if any(not 0 <= n <= 64 for n in remaining.values()):
        raise ValueError("invalid committed update count")
    overhead = (sum(n > 0 for n in remaining.values()) + 13) * 90 + 600
    raw = sum(remaining[g] * old["update_max_seconds"][g] for g in remaining)
    raw += 384 * old["evaluation_max_seconds"] + overhead
    required = raw * 1.5 + 7200
    return dict(
        enter_production=time.time() + required < manifest()["window"]["compute_end"],
        remaining_updates=remaining,
        evaluation_blocks=384,
        update_max_seconds=old["update_max_seconds"],
        evaluation_max_seconds=old["evaluation_max_seconds"],
        startup_exit_resource_wait_maintenance_allowance=overhead,
        raw_seconds=raw,
        risk_multiplier=1.5,
        recovery_reserve_seconds=7200,
        required_seconds=required,
        at=time.time(),
    )


def check_plan():
    plan = read(OP / "plan.json")
    if plan["status"] != "QUALIFIED_OPERATIONAL_REVISION":
        raise ValueError("operation not qualified")
    for name, digest in plan["files"].items():
        checked(ROOT / name, digest)
    for name, digest in plan["bindings"].items():
        checked(CONTROL / name, digest)
    check_freeze()
    return plan


def existing_admission():
    check_plan()
    old = read(CONTROL / "production_admission.json")
    if old["status"] != "PASS" or old["execution_sha256"] != sha(CONTROL / "execution.json"):
        raise ValueError("original production admission differs")
    for name, key in [
        ("heartbeat_trigger.json", "heartbeat_sha256"),
        ("qualification_ready.json", "qualification_sha256"),
        ("budget_gate.json", "budget_sha256"),
    ]:
        checked(CONTROL / name, old[key])
    budget = read(OP / "remaining_budget.json")
    if (
        not budget["enter_production"]
        or time.time() + budget["required_seconds"] >= manifest()["window"]["compute_end"]
    ):
        raise TimeoutError("remaining complete budget no longer fits")


def resumed_dispatch(label, arguments, maximum, minimum=10.2):
    if label == "production_C1S":
        label = "production_C1S_op02"
    return original.dispatch(label, arguments, maximum, minimum)


def controller():
    existing_admission()
    namespace = dict(vars(original), admit=existing_admission, dispatch=resumed_dispatch)
    exec(compile(controller_ast(), "<credit-operational-controller02>", "exec"), namespace)
    namespace["controller"]()


def smoke():
    if "torch" in sys.modules:
        raise AssertionError("operational parent unexpectedly imports Torch")
    root = OP / "smoke01"
    if root.exists():
        raise ValueError("smoke namespace already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = run(
        [sys.executable, "-c", "print('CREDIT_OPERATIONAL_SMOKE_OK')"],
        root,
        manifest()["window"]["compute_end"] - 120,
        20,
    )
    if result["exit_code"] != 0:
        raise ValueError("native operational smoke failed")
    publish(
        OP / "native_qualification.json", dict(status="PASS", result=result, resources=audit(root))
    )


def prepare():
    m = manifest()
    if time.time() >= m["window"]["network_end"]:
        raise TimeoutError("engineering cutoff")
    check_freeze()
    controller_ast()
    diagnosis = read(CONTROL / "external_pressure_diagnosis01.json")
    if diagnosis["external_exit"]["status"] != "PASS":
        raise ValueError("parent process population not proven exited")
    import xml.etree.ElementTree as ET

    suites = list(ET.parse(OP / "contracts03.xml").iter("testsuite"))
    if not suites or any(
        int(s.get(k, 0)) for s in suites for k in ["failures", "errors", "skipped"]
    ):
        raise ValueError("operational contracts failed")
    if read(OP / "native_qualification.json")["status"] != "PASS":
        raise ValueError("actual native smoke missing")
    exit_proof = verify_exit([CONTROL], [])
    if exit_proof["status"] != "PASS":
        raise ValueError("unexpected live parent or qualification process")
    changed = subprocess.check_output(["git", "diff", "--name-only"], cwd=ROOT, text=True).strip()
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True
    ).strip()
    if changed or staged:
        raise ValueError("operational changes must be committed")
    names = ["scripts/credit_op02.py", "tests/training/test_credit_op02.py"]
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", *names], cwd=ROOT, text=True
    ).splitlines()
    if set(tracked) != set(names):
        raise ValueError("operational sources are not committed")
    budget = remaining_budget(diagnosis, read(CONTROL / "budget_gate.json"))
    publish(OP / "remaining_budget.json", budget)
    put("control/op02_remaining_budget.json", budget)
    bindings = {
        name: sha(CONTROL / name)
        for name in [
            "manifest.json",
            "execution.json",
            "night_plan.json",
            "production_admission.json",
            "heartbeat_trigger.json",
            "external_pressure_diagnosis01.json",
            "inherited_history04.json",
            "operational/revision02/remaining_budget.json",
            "operational/revision02/contracts03.xml",
            "operational/revision02/native_qualification.json",
        ]
    }
    plan = dict(
        status="QUALIFIED_OPERATIONAL_REVISION",
        files={name: sha(ROOT / name) for name in names},
        bindings=bindings,
        delta=DELTA,
        import_binding="validate immutable existing admission; never republish",
        dispatch_binding={"production_C1S": "production_C1S_op02"},
        compute_changes=False,
        original_controller_plan_preserved=True,
        parent_exit=exit_proof,
        window=m["window"],
        operational_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        recovery="same frozen train entry; full checkpoint21; two completed groups inherited",
        at=time.time(),
    )
    publish(OP / "plan.json", plan)
    put("control/op02_plan.json", plan)
    for name in names:
        for k in ["primary", "backup"]:
            copy_verified(ROOT / name, Path(m[k]) / "operational/revision02/sources" / name)
    print(budget)


def outer():
    check_plan()
    m = manifest()
    root = CONTROL / "outer02"
    if root.exists():
        raise ValueError("terminal operational namespace cannot restart")
    own = register(root)
    publish(root / "identity.json", own)
    status = "WAIT_RESOURCE"
    try:
        cost = read(OP / "remaining_budget.json")
        budget = WindowBudget(m["window"]["compute_end"] - cost["required_seconds"])
        original.wait_resources(budget)
        existing_admission()
        os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
        status = "RUNNING"
        result = run(
            [sys.executable, "scripts/credit_op02.py", "controller"],
            root / "compute_scope",
            m["window"]["compute_end"],
            m["window"]["compute_end"] - time.time(),
        )
        status = "EXITED" if result["exit_code"] == 0 else "FAILED"
        if result["exit_code"] != 0:
            raise RuntimeError("operational controller failed")
    except BaseException as error:
        status = "NEEDS_DIAGNOSIS"
        if time.time() < m["window"]["network_end"]:
            publish(
                CONTROL / "agent_requests/outer_failure02/request.json",
                dict(
                    status=status,
                    error=repr(error),
                    scope=str(root),
                    at=time.time(),
                ),
            )
        raise
    finally:
        if time.time() < m["window"]["writer_end"]:
            publish(root / "closed.json", dict(status=status, identity=own, at=time.time()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "smoke", "controller", "outer"])
    globals()[parser.parse_args().mode]()
