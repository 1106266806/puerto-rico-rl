"""Isolated JSON-boundary validation repair; cannot collect or update a learner."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_01"

from experiment_ops.core import checked, encoded, publish, read, sha  # noqa: E402


def json_spec(factory: Any, *args: Any) -> dict[str, Any]:
    """Represent the frozen opponent tuple as its JSON array, and nothing else."""
    expected = factory(*args)
    if type(expected["opponents"]) is not tuple or any(
        type(item) is not str for item in expected["opponents"]
    ):
        raise ValueError("unexpected frozen schedule representation")
    return {**expected, "opponents": list(expected["opponents"])}


def install_validation() -> None:
    """Keep the original auditor and add exact JSON-type/specification checks."""
    from scripts import p2_domain_audit as audit

    factory = audit.evaluation_episode
    original = audit.audit_evaluation

    def expected(split: str, table: str, index: int, seat: int) -> dict[str, Any]:
        return json_spec(factory, split, table, index, seat)

    def evaluate(run: str, split: str, getter: Any) -> dict[str, Any]:
        def strict_get(key: str) -> Any:
            row = getter(key)
            if row is not None:
                for seat, game in enumerate(row["games"]):
                    target = expected(split, row["table"], row["index"], seat)
                    if encoded(game["spec"]) != encoded(target):
                        raise ValueError("evaluation JSON schedule/type substitution")
            return row

        return original(run, split, strict_get)

    audit.evaluation_episode = expected
    audit.audit_evaluation = evaluate


def child(operation: str) -> None:
    """Dispatch only frozen validation, budget or a nonformal final summary."""
    source = read(CONTROL / "execution.json")
    for name, fingerprint in source["files"].items():
        checked(ROOT / name, fingerprint)
    install_validation()
    from scripts import expert_pool_p2 as domain

    if operation == "validate":
        if os.environ["NIGHT_STAGE"] not in {"pilot", "summary"}:
            raise ValueError("unsupported closure validation stage")
        role = "validate"
    else:
        if os.environ["NIGHT_STAGE"] != operation or operation not in {"budget", "summary"}:
            raise ValueError("closure cannot dispatch training/evaluation")
        if operation == "summary":
            manifest = domain.context("read")
            gate = domain.get(manifest, "control/budget_gate.json")
            if gate is None or gate["enter_formal"] is not False:
                raise ValueError("formal continuation needs its own qualified controller")
        role = "task"
    sys.argv = ["scripts/expert_pool_p2.py", role]
    domain.main()


def durable_monitor(directory: Path, stop: threading.Event) -> dict[str, Any]:
    """Flush each observed sample before shutdown; never infer missing intervals."""
    import psutil

    maximum, minimum, count, errors = 0, None, 0, []
    process = psutil.Process(os.getpid())
    try:
        with (directory / "resources.jsonl").open("xb", buffering=0) as stream:
            while not stop.is_set():
                rss = process.memory_info().rss
                for descendant in process.children(recursive=True):
                    try:
                        rss += descendant.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                available = psutil.virtual_memory().available
                row = {"at": time.time(), "tree_rss": rss, "system_free": available}
                stream.write(encoded(row))
                os.fsync(stream.fileno())
                count += 1
                maximum = max(maximum, rss)
                minimum = available if minimum is None else min(minimum, available)
                if rss > 6 * 2**30 or available < 6 * 2**30:
                    errors.append("closure resource envelope exceeded")
                    break
                stop.wait(0.1)
    except BaseException as error:
        errors.append(repr(error))
    return {
        "status": "PASS" if count and not errors else "FAIL",
        "samples": count,
        "maximum_tree_rss": maximum,
        "minimum_system_free": minimum,
        "errors": errors,
        "raw_sha256": sha(directory / "resources.jsonl")
        if (directory / "resources.jsonl").exists()
        else None,
        "scope": "closure host, native launcher and all descendants; not revision04 history",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "_child"))
    parser.add_argument("operation", choices=("validate", "budget", "summary"))
    parser.add_argument("directory", type=Path, nargs="?")
    args = parser.parse_args()
    if args.mode == "_child":
        child(args.operation)
        return
    from experiment_ops.native import register

    from scripts import p2_native

    binding = read(CONTROL / "revision05/closure_binding05.json")
    if binding["status"] != "AUDIT_ONLY_FROZEN":
        raise ValueError("closure is not frozen")
    for name, fingerprint in binding["files"].items():
        checked(ROOT / name, fingerprint)
    if args.directory is None:
        raise ValueError("closure evidence directory is required")
    directory = args.directory.resolve()
    if not directory.is_relative_to(CONTROL / "revision05"):
        raise ValueError("closure evidence must be under revision05")
    manifest = read(CONTROL / "manifest.json")
    deadline = min(float(os.environ["NIGHT_DEADLINE"]), manifest["window"]["compute_end"])
    if time.time() + 720 >= deadline:
        raise TimeoutError("closure plus reclaim margin cannot fit")
    directory.mkdir(parents=True, exist_ok=False)
    register(directory)
    stop = threading.Event()
    failed = threading.Event()
    resources: list[dict[str, Any]] = []

    def record_resources() -> None:
        row = durable_monitor(directory, stop)
        resources.append(row)
        if row["status"] != "PASS":
            failed.set()

    class ClosureBudget(p2_native.WindowBudget):
        def check(self) -> None:
            super().check()
            if failed.is_set():
                raise MemoryError("closure resource monitor requested native Job closure")

    monitor = threading.Thread(target=record_resources, daemon=True)
    monitor.start()
    original_budget = p2_native.WindowBudget
    p2_native.WindowBudget = ClosureBudget
    try:
        result = p2_native.run(
            [sys.executable, str(Path(__file__).resolve()), "_child", args.operation],
            ROOT,
            directory,
            deadline - 120,
            600,
        )
        publish(directory / "result.json", result)
    finally:
        p2_native.WindowBudget = original_budget
        stop.set()
        monitor.join(timeout=3)
        if monitor.is_alive() or len(resources) != 1:
            raise RuntimeError("closure resource witness did not finish")
        publish(directory / "resources.json", resources[0])
    if result["exit_code"] or resources[0]["status"] != "PASS":
        raise RuntimeError("closure validation/resource check failed")


if __name__ == "__main__":
    main()
