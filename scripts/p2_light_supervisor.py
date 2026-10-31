"""P2 operational bootstrap: unchanged supervisor/Win32 scope without F34 training imports."""

from __future__ import annotations

import argparse
import ast
import ctypes
import importlib
import os
import subprocess
import sys
import threading
import time
import types
from ctypes import wintypes
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import checked, publish, read, sha  # noqa: E402
from experiment_ops.native import register  # noqa: E402

from scripts import p2_native as supervision_runtime  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402

CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_01"
NATIVE_NAMES = {"_process_handle", "_Basic", "_Extended", "_Accounting", "_Thread", "JobScope"}


def load_controller() -> Any:
    """Execute only the exact native declarations from the frozen F35 source."""
    source = ROOT / "scripts/f35_maintenance.py"
    expected = read(CONTROL / "execution.json")["files"]["scripts/f35_maintenance.py"]
    checked(source, expected)
    name = "scripts.f35_maintenance"
    existing = sys.modules.get(name)
    if existing is None:
        tree = ast.parse(source.read_text(encoding="utf-8"))
        nodes = [
            n
            for n in tree.body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in NATIVE_NAMES
        ]
        if {n.name for n in nodes} != NATIVE_NAMES:
            raise RuntimeError("frozen native declarations differ")
        module = types.ModuleType(name)
        module.__dict__.update(
            ctypes=ctypes,
            wintypes=wintypes,
            subprocess=subprocess,
            time=time,
            Any=Any,
            native=native,
            __file__=str(source),
            __p2_native_subset_sha256__=expected,
        )
        future = [
            n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "__future__"
        ]
        exec(
            compile(ast.Module(body=[*future, *nodes], type_ignores=[]), str(source), "exec"),
            module.__dict__,
        )
        sys.modules[name] = module
    elif getattr(existing, "__p2_native_subset_sha256__", None) != expected:
        raise RuntimeError("unqualified native scope was already imported")
    controller = importlib.import_module("scripts.night_recovery")
    if "torch" in sys.modules or "scripts.train_stage_f34" in sys.modules:
        raise RuntimeError("operational supervisor imported an ML training dependency")
    return controller


def signal_running_tasks(plan: dict[str, Any], cause: dict[str, Any]) -> None:
    """Ask the frozen learner to checkpoint through its already qualified signal path."""
    if "p2_signal_root" not in plan:
        return  # The independent generic rehearsal has no P2 learner signal reader.
    repository = Path(plan["repository"]).resolve()
    signal_root = (repository / plan["p2_signal_root"]).resolve()
    if not signal_root.is_relative_to(repository):
        raise ValueError("P2 signal scope escaped its repository")
    for directory in (repository / plan["evidence"] / "commands").glob("task_*"):
        if not (directory / "launch.json").exists() or (directory / "closed.json").exists():
            continue
        signal = signal_root / directory.name / "task/resource_trip.json"
        if not signal.exists():
            publish(signal, cause)


def stoppable_budget(base: Any, requested: threading.Event) -> Any:
    """Only add a stop condition; preserve the original absolute/monotonic checks."""

    class Budget(base):
        def check(self) -> None:
            super().check()
            if requested.is_set():
                raise RuntimeError("outer monitor requested safe Job closure")

    return Budget


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("check", "run", "qualify", "_qualify", "_supervise"))
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    controller = load_controller()
    plan = controller.load_plan(args.plan)
    repository = Path(plan["repository"]).resolve()
    for name, expected in plan["protected_files"].items():
        checked(controller.relative(repository, name), expected)
    if args.mode == "check":
        print(
            {
                "status": "STRUCTURE_VALID",
                "torch_imported": False,
                "rss_bytes": psutil.Process().memory_info().rss,
            }
        )
        return 0
    if args.mode == "_supervise":
        return controller.Supervisor(args.plan).execute()
    if args.mode == "_qualify":
        command = plan.get("qualification_command")
        if (
            plan["workload"] != "ENGINEERING"
            or plan["phase"] != "PREPRODUCTION"
            or command
            != [
                str(ROOT / ".venv/gpu/Scripts/python.exe"),
                "scripts/p2_revision_entry.py",
                "cold",
                "B",
                "ops04_cold",
                "--attempt",
                "attempt01",
            ]
        ):
            raise ValueError("only the registered engineering cold-replay fixture is allowed")
        return subprocess.run(command, cwd=repository, check=False).returncode
    scope = repository / plan["evidence"] / "outer_scope"
    own = register(scope)
    publish(
        scope / "outer_identity.json",
        {
            **own,
            "plan_sha256": sha(args.plan),
            "hard_deadline": plan["hard_deadline"],
            "torch_imported": False,
        },
    )
    stop = threading.Event()
    requested = threading.Event()
    samples: list[dict[str, Any]] = []
    errors: list[str] = []
    trip = [False]

    def monitor() -> None:
        process = psutil.Process(os.getpid())
        reclaim_at = None
        try:
            while not stop.is_set():
                rss = process.memory_info().rss
                for child in process.children(recursive=True):
                    try:
                        rss += child.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                value = {
                    "at": time.time(),
                    "tree_rss": rss,
                    "system_free": psutil.virtual_memory().available,
                }
                samples.append(value)
                if rss > 6 * 2**30 or value["system_free"] < 6 * 2**30:
                    trip[0] = True
                    signal_running_tasks(plan, {"status": "OUTER_RESOURCE_TRIPPED", **value})
                    if reclaim_at is None:
                        reclaim_at = time.monotonic() + 120
                if reclaim_at is not None:
                    active = [
                        p
                        for p in (repository / plan["evidence"] / "commands").glob("task_*")
                        if (p / "launch.json").exists() and not (p / "closed.json").exists()
                    ]
                    if not active or time.monotonic() >= reclaim_at:
                        requested.set()
                        break
                stop.wait(0.1)
        except BaseException as error:
            errors.append(repr(error))
            try:
                signal_running_tasks(plan, {"status": "OUTER_MONITOR_FAILED", "error": repr(error)})
            except BaseException as signal_error:
                errors.append(repr(signal_error))
            # The qualified inner monitor still protects the learner during this
            # bounded checkpoint allowance. Failure never permits another task.
            until = time.monotonic() + 120
            try:
                while not stop.is_set() and time.monotonic() < until:
                    active = [
                        p
                        for p in (repository / plan["evidence"] / "commands").glob("task_*")
                        if (p / "launch.json").exists() and not (p / "closed.json").exists()
                    ]
                    if not active:
                        break
                    stop.wait(0.1)
            finally:
                requested.set()

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    original_budget = supervision_runtime.WindowBudget
    supervision_runtime.WindowBudget = stoppable_budget(original_budget, requested)
    try:
        result = supervision_runtime.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "_qualify" if args.mode == "qualify" else "_supervise",
                str(args.plan.resolve()),
            ],
            repository,
            scope,
            min(plan["work_deadline"], plan["hard_deadline"] - 5),
            max(1, min(plan["work_deadline"], plan["hard_deadline"] - 5) - time.time()),
        )
        publish(scope / "result.json", result)
    finally:
        supervision_runtime.WindowBudget = original_budget
        stop.set()
        thread.join(timeout=2)
        publish(
            scope / "whole_tree_resources.json",
            {
                "scope": "entire outer controller, supervisor, launchers, commands and all workers",
                "status": "PASS"
                if samples and not errors and not trip[0] and not thread.is_alive()
                else "FAIL",
                "minimum_system_free": min((v["system_free"] for v in samples), default=None),
                "maximum_tree_rss": max((v["tree_rss"] for v in samples), default=None),
                "samples": samples,
                "errors": errors,
                "resource_trip": trip[0],
            },
        )
    return result["exit_code"] if not errors and not trip[0] else 2


if __name__ == "__main__":
    raise SystemExit(main())
