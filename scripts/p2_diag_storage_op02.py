"""Read-only resource waiting outside compute Jobs; same frozen diagnostic controller."""

# ruff: noqa: E402 -- repository bootstrap.
from __future__ import annotations

import argparse
import ast
import copy
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts.p2_diag import put
from scripts.p2_diag_storage_eval import manifest
from scripts.p2_diag_storage_ops import CONTROL, check_freeze
from scripts.p2_native import WindowBudget

OP = CONTROL / "op02"
REPLACEMENTS = {
    "controller01": "controller02",
    "agent_requests/failure01/request.json": "agent_requests/failure02/request.json",
}


def controller_ast() -> ast.Module:
    source = ROOT / "scripts/p2_diag_storage_run.py"
    execution = read(CONTROL / "execution.json")
    checked(source, execution["files"][source.relative_to(ROOT).as_posix()])
    tree = ast.parse(source.read_text(encoding="utf-8"))
    node = copy.deepcopy(
        next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "controller")
    )
    changed = []
    for item in ast.walk(node):
        if (
            isinstance(item, ast.Constant)
            and type(item.value) is str
            and item.value in REPLACEMENTS
        ):
            changed.append(item.value)
            item.value = REPLACEMENTS[item.value]
    if set(changed) != set(REPLACEMENTS) or len(changed) != 2:
        raise ValueError("operational namespace delta differs from qualified controller")
    return ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))


def ready(free: int, c_free: int, d_free: int) -> bool:
    return free >= 8 * 2**30 and c_free >= 15 * 2**30 and d_free >= 30 * 2**30


def prepare() -> None:
    m = manifest()
    if time.time() >= m["window"]["network_end"]:
        raise TimeoutError("engineering cutoff")
    check_freeze(admitted=True)
    diagnosis = read(CONTROL / "external_pressure_diagnosis01.json")
    if diagnosis["external_exit"]["survivors"] or diagnosis["new_committed_blocks"]:
        raise ValueError("unexpected parent recovery point")
    controller_ast()
    value = dict(
        status="QUALIFIED_OPERATIONAL_NAMESPACE_PENDING_RESOURCE_GATE",
        parent_diagnosis_sha256=sha(CONTROL / "external_pressure_diagnosis01.json"),
        parent_outer_result_sha256=sha(CONTROL / "outer01/monitor_result.json"),
        execution_sha256=sha(CONTROL / "execution.json"),
        admission_sha256=sha(CONTROL / "production_admission.json"),
        files={
            "scripts/p2_diag_storage_op02.py": sha(Path(__file__)),
            "tests/training/test_p2_storage_op02.py": sha(
                ROOT / "tests/training/test_p2_storage_op02.py"
            ),
        },
        scope="controller02",
        delta=REPLACEMENTS,
        window=m["window"],
        compute_changes=False,
        operational_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        tests_sha256=sha(OP / "contracts02.xml"),
        native_qualification_sha256=sha(OP / "native_qualification.json"),
        user_resume="2026-11-01 user explicitly said memory is sufficient; continue",
        counter_policy="old10 preserved; external1; aggregate11; no reset",
    )
    publish(OP / "plan.json", value)
    put(m, "control/op02_plan.json", value)


def check_plan() -> dict[str, Any]:
    p = read(OP / "plan.json")
    checked(CONTROL / "execution.json", p["execution_sha256"])
    checked(CONTROL / "production_admission.json", p["admission_sha256"])
    checked(OP / "contracts02.xml", p["tests_sha256"])
    checked(OP / "native_qualification.json", p["native_qualification_sha256"])
    for name, digest in p["files"].items():
        checked(ROOT / name, digest)
    return p


def controller() -> None:
    check_plan()
    from scripts import p2_diag_storage_run as original

    namespace = dict(vars(original))
    exec(compile(controller_ast(), str(Path(__file__)), "exec"), namespace)
    namespace["controller"]()


def smoke() -> None:
    from scripts.p2_diag_monitor import audit, run

    m = manifest()
    r = run(
        [sys.executable, "-c", "import time; time.sleep(.5); print('OP02_NATIVE_PASS')"],
        OP / "native_smoke",
        m["window"]["compute_end"] - 120,
        10,
    )
    if r["exit_code"] != 0:
        raise ValueError("operational native smoke failed")
    publish(
        OP / "native_qualification.json",
        dict(status="PASS", result=r, witness=audit(OP / "native_smoke")),
    )


def watch() -> None:
    from scripts.p2_diag_monitor import run

    m = manifest()
    check_plan()
    if read(OP / "native_qualification.json")["status"] != "PASS":
        raise ValueError("operational qualification incomplete")
    if (OP / "closed.json").exists():
        raise ValueError("terminal observer must not restart")
    budget = WindowBudget(m["window"]["compute_end"] - 420)
    with controller_lock(OP):
        own = register(OP / "observer_scope")
        publish(OP / "identity.json", own)
        status = "READONLY_WAIT_NO_COMPUTE"
        try:
            healthy = 0
            sequence = 0
            while healthy < 2:
                budget.check()
                free = psutil.virtual_memory().available
                disks = [psutil.disk_usage(d).free for d in ("C:/", "D:/")]
                healthy = healthy + 1 if ready(free, *disks) else 0
                publish(
                    OP / "waits" / f"{sequence:06}.json",
                    dict(
                        status=status,
                        at=time.time(),
                        monotonic=time.monotonic(),
                        identity=own,
                        free=free,
                        disks=disks,
                        healthy=healthy,
                    ),
                )
                sequence += 1
                if healthy < 2:
                    time.sleep(30)
            check_freeze(admitted=True)
            budget.check()
            publish(
                OP / "dispatch01.json",
                dict(at=time.time(), identity=own, plan_sha256=sha(OP / "plan.json")),
            )
            os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
            remaining = min(
                m["window"]["compute_end"] - time.time(), budget.monotonic_end - time.monotonic()
            )
            r = run(
                [sys.executable, "scripts/p2_diag_storage_op02.py", "controller"],
                OP / "compute_scope",
                m["window"]["compute_end"],
                remaining,
            )
            status = "COMPUTE_EXITED" if r["exit_code"] == 0 else "NEEDS_DIAGNOSIS"
            publish(OP / "result.json", dict(status=status, result=r, at=time.time()))
        except BaseException as error:
            status = "NEEDS_DIAGNOSIS"
            publish(OP / "failure.json", dict(status=status, error=repr(error), at=time.time()))
            raise
        finally:
            publish(OP / "closed.json", dict(status=status, at=time.time(), identity=own))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "smoke", "watch", "controller"])
    args = parser.parse_args()
    globals()[args.mode]()
