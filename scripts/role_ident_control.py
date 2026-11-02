"""Single-worker CPU analysis controller with native ownership and fixed deadlines."""

# ruff: noqa: E402
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil  # type: ignore[import-untyped]
from experiment_ops.core import Deadline, read, sha
from experiment_ops.native import controller_lock, register, verify_exit
from f21_mixed_repair_continuation import native_bound

from scripts import p2_diag_monitor, p2_native
from scripts import role_ident_ops as ops
from scripts.role_ident_stats import TABLES


def prepare() -> None:
    if time.time() >= ops.cutoff("07:00"):
        raise TimeoutError("engineering cutoff")
    thread = os.environ["CODEX_THREAD_ID"]
    candidates = list(Path("C:/Users/Lenovo/.codex/sessions/2026/11/02").glob(f"*{thread}*.jsonl"))
    if len(candidates) != 1:
        raise ValueError("unique actual conversation evidence required")
    context, authorization = None, None
    for line in candidates[0].open(encoding="utf8"):
        if '"type":"turn_context"' in line or '"type": "turn_context"' in line:
            context = json.loads(line)["payload"]
        if "PLEASE IMPLEMENT THIS PLAN" in line:
            event = json.loads(line)
            value = event.get("payload", {})
            if event.get("type") == "response_item" and value.get("role") == "user":
                authorization = "\n".join(c.get("text", "") for c in value.get("content", []))
    if not context or context.get("model") != "gpt-6.1-sol" or context.get("effort") != "xhigh":
        raise ValueError("actual Sol/xhigh turn context required")
    if not authorization or "EXPERT_POOL_ROLE_IDENTIFIABILITY_01" not in authorization:
        raise ValueError("explicit plan approval missing")
    for folder in ("prompts", "reports"):
        (ROOT / folder).mkdir(exist_ok=True)
    prompt = ROOT / "prompts/prompt152_EXPERT_POOL_ROLE_IDENTIFIABILITY_IMPLEMENTATION.md"
    if prompt.exists():
        raise ValueError("prompt slot already used; resolve numbering")
    prompt.write_text(authorization, encoding="utf8")
    for root in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        root.mkdir(parents=True, exist_ok=False)
    ops.put(
        "control/manifest.json",
        dict(
            task=ops.ID,
            created=time.time(),
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            source=str(ops.SOURCE),
            prompt=str(prompt),
            authorization_sha256=sha(prompt),
            thread=thread,
            actual_context={k: context.get(k) for k in ("model", "effort", "turn_id")},
            context_source=str(candidates[0]),
            heartbeat_id="automation",
            new_games=0,
            new_continuations=0,
            policy_inferences=0,
            supervised_updates=0,
            ppo_updates=0,
        ),
    )
    ops.put("control/input_inventory.json", ops.source_inventory())
    ops.put(
        "control/inherited_history.json",
        dict(
            source_control=str(ops.SOURCE / "control"),
            roots=[
                dict(path=str(p.relative_to(ops.SOURCE)), sha256=sha(p))
                for p in (ops.SOURCE / "control").glob("*history*.json")
            ],
            policy="same-root failures retain counts and elapsed; no reset",
        ),
    )


def freeze() -> None:
    files = [
        *ROOT.glob("scripts/role_ident_*.py"),
        ROOT / "tests/training/test_role_identifiability.py",
        ROOT / "docs/expert-pool-role-identifiability-protocol.md",
        ROOT / "prompts/prompt152_EXPERT_POOL_ROLE_IDENTIFIABILITY_IMPLEMENTATION.md",
        ROOT / "f21_mixed_repair_continuation/native_bound.py",
        ROOT / "scripts/p2_diag_monitor.py",
        ROOT / "scripts/p2_native.py",
        *ROOT.glob("experiment_ops/*.py"),
    ]
    commit = ops.git("rev-parse", "HEAD")
    for p in files:
        relative = p.relative_to(ROOT).as_posix()
        blob = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=ROOT)
        if ops.digest(blob.replace(b"\r\n", b"\n")) != ops.digest(
            p.read_bytes().replace(b"\r\n", b"\n")
        ):
            raise ValueError("uncommitted execution input " + relative)
    ops.put(
        "control/freeze.json",
        dict(commit=commit, files={p.relative_to(ROOT).as_posix(): sha(p) for p in files}),
    )


def dispatch(label: str, arguments: list[str], maximum: int = 300) -> float:
    ops.freeze_check()
    if psutil.virtual_memory().available < 6 * 2**30:
        lease = Deadline(ops.cutoff("07:30") - maximum - 120, 3600)
        healthy = 0
        while healthy < 2:
            lease.check()
            time.sleep(30)
            healthy = healthy + 1 if psutil.virtual_memory().available >= 6 * 2**30 else 0
    start = time.perf_counter()
    scope = ops.CONTROL / "commands" / label
    result = native_bound.run(
        [sys.executable, "-X", "utf8", "scripts/role_ident_work.py", *arguments],
        ROOT,
        scope,
        ops.cutoff("07:30") - 120,
        maximum,
    )
    elapsed = time.perf_counter() - start
    ops.put(f"control/commands/{label}.json", dict(result=result, seconds=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError("analysis unit failed; preserve attempt: " + label)
    return elapsed


def controller() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        for drive, minimum in (("C:/", 15), ("D:/", 30)):
            if psutil.disk_usage(drive).free < minimum * 2**30:
                raise OSError("disk reserve")
        times = []
        for table in TABLES:
            relative = f"units/{table}/00_0.json.gz"
            if (ops.PRIMARY / ("receipts/" + relative + ".json")).exists():
                ops.unit(relative)
                # Preserve dispatch overhead from the committed command receipt on resume.
                command = f"control/commands/{table}_0_0.json"
                times.append(
                    ops.get(command)["seconds"] if (ops.PRIMARY / command).exists() else 300
                )
            else:
                times.append(dispatch(f"{table}_0_0", ["extract", table, "0", "0"]))
        for table, index, seat in itertools.product(TABLES, range(8), range(4)):
            relative = f"units/{table}/{index:02}_{seat}.json.gz"
            if (ops.PRIMARY / ("receipts/" + relative + ".json")).exists():
                ops.unit(relative)
                continue
            remaining = sum(
                not (ops.PRIMARY / f"receipts/units/{t}/{i:02}_{s}.json.gz.json").exists()
                for t, i, s in itertools.product(TABLES, range(8), range(4))
            )
            required = 1.5 * (remaining * max(times) + 600 + 1200) + 3600
            if time.time() + required >= ops.cutoff("07:30"):
                ops.put(
                    "control/budget_insufficient.json",
                    dict(
                        remaining=remaining,
                        required=required,
                        available=ops.cutoff("07:30") - time.time(),
                    ),
                )
                raise TimeoutError("remaining complete analysis does not fit original deadline")
            times.append(
                dispatch(f"{table}_{index}_{seat}", ["extract", table, str(index), str(seat)])
            )
        dispatch("statistics", ["statistics"], 600)
        dispatch("audit", ["audit"], 600)
        ops.put(
            "control/completed.json",
            dict(
                status="COMPUTE_COMPLETE",
                at=time.time(),
                units=192,
                worst_unit_seconds=max(times),
                completed_dispatch_seconds=sum(times),
            ),
        )


def clone(fn: Any, **replacements: Any) -> Any:
    return types.FunctionType(
        fn.__code__,
        {**fn.__globals__, **replacements},
        fn.__name__,
        fn.__defaults__,
        fn.__closure__,
    )


def outer() -> None:
    ops.freeze_check()
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    proxy = types.SimpleNamespace(WindowBudget=p2_native.WindowBudget)
    proxy.run = lambda *args: clone(
        p2_native.run, Job=native_bound.CompleteJob, WindowBudget=proxy.WindowBudget
    )(*args)
    scope = ops.CONTROL / "outer"
    result = clone(p2_diag_monitor.run, p2_native=proxy)(
        [sys.executable, "-X", "utf8", "scripts/role_ident_control.py", "controller"],
        scope,
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    witness = p2_diag_monitor.audit(scope)  # type: ignore[no-untyped-call]
    ops.put(
        "control/outer.json",
        dict(result=result, monitor=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("controller failed; inspect original failure")


def external_exit() -> None:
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
        raise ValueError("analysis population still active")
    ops.put("control/external_exit.json", proof)


if __name__ == "__main__":
    {
        "prepare": prepare,
        "freeze": freeze,
        "controller": controller,
        "outer": outer,
        "exit": external_exit,
    }[sys.argv[1]]()
