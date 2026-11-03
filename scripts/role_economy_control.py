"""Actual-context preparation and single-owner native execution."""

# ruff: noqa: E402
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, io, read, sha
from experiment_ops.native import controller_lock, register, verify_exit
from f21_mixed_repair_continuation import native_bound

from scripts import p2_diag_monitor, p2_native
from scripts import role_economy_ops as ops


def prepare() -> None:
    if time.time() >= ops.cutoff("11:10") or ops.CONTROL.exists():
        raise ValueError("used identity or engineering cutoff")
    thread = os.environ["CODEX_THREAD_ID"]
    context, authorization, source = None, None, None
    for path in Path("C:/Users/Lenovo/.codex/sessions").rglob(f"*{thread}*.jsonl"):
        for line in path.open(encoding="utf8"):
            if "turn_context" not in line and "PLEASE IMPLEMENT THIS PLAN" not in line:
                continue
            row = json.loads(line)
            p = row.get("payload", {})
            if row.get("type") == "turn_context" and (
                context is None or row.get("timestamp", "") > context[0]
            ):
                context = (row.get("timestamp", ""), p)
                source = str(path)
            if row.get("type") == "response_item" and p.get("role") == "user":
                text = "\n".join(c.get("text", "") for c in p.get("content", []))
                if "PLEASE IMPLEMENT THIS PLAN" in text and ops.ID in text:
                    authorization = text
    if context is None or (context[1].get("model"), context[1].get("effort")) != (
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("actual Sol/xhigh required")
    if not authorization:
        raise ValueError("approved plan missing")
    for folder in ("prompts", "reports"):
        (ROOT / folder).mkdir(exist_ok=True)
    for folder, prefix, expected in (("prompts", "prompt", 154), ("reports", "report", 214)):
        import re

        numbers = [
            int(m.group(1))
            for p in (ROOT / folder).iterdir()
            if (m := re.match(rf"(?:{prefix})?(\d+)_", p.name))
        ]
        if max(numbers) + 1 != expected:
            raise ValueError("archive number changed")
    ops.PROMPT.write_text(authorization, encoding="utf8")
    for base in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        base.mkdir(parents=True, exist_ok=False)
    parent = read(ROOT / "runs/engineering_validation/expert_pool_role_value_01/manifest.json")
    source_row = parent["source"]
    if source_row["sha256"] != "daf4a65e0ee20095045dd8ac44d5e830cbe8c1f25cb0c1aa1188102b047d2460":
        raise ValueError("unexpected mother identity")
    old = read(ROOT / "runs/engineering_validation/expert_pool_credit_followup_01/manifest.json")
    ops.put(
        "control/manifest.json",
        dict(
            task=ops.ID,
            created=time.time(),
            actual_context={k: context[1].get(k) for k in ("model", "effort", "turn_id")},
            context_source=source,
            authorization_sha256=sha(ops.PROMPT),
            source=source_row,
            experts=old["experts"],
            expert_backup=old["expert_backup"],
            thread=thread,
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            target_roots=48,
            target_continuations=240,
            supervised_updates=0,
            ppo_updates=0,
            window={
                k: ops.cutoff(t)
                for k, t in dict(
                    repair_end="11:10",
                    compute_end="11:25",
                    report_end="11:40",
                    writer_end="11:45",
                    verify_end="11:50",
                    hard_end="12:00",
                ).items()
            },
        ),
    )
    files = [dict(paths=list(source_row["paths"].values()), sha256=source_row["sha256"])]
    from puerto_rico.bots.expert_pool.assets import verify

    a, b = Path(old["experts"]), Path(old["expert_backup"])
    expert = verify(a)
    verify(b)
    for name, digest in {
        **expert["files"],
        "control/expert_manifest.json": sha(a / "control/expert_manifest.json"),
    }.items():
        files.append(dict(paths=[str(a / name), str(b / name)], sha256=digest))
    for row in files:
        for p in row["paths"]:
            checked(Path(p), row["sha256"])
        if os.path.samestat(io(Path(row["paths"][0])).stat(), io(Path(row["paths"][1])).stat()):
            raise ValueError("input backup aliases primary")
    ops.put("control/input_inventory.json", dict(files=files))
    from puerto_rico.rl.expert_pool_credit import seed as opponent_seed

    scenarios, seeds = [], []
    for domain in ("Q", "P"):
        for table, index in [(t, 0) for t in ops.TABLES] if domain == "Q" else ops.schedule():
            s = ops.spec(domain, table, index)
            scenarios.append(dict(domain=domain, **s))
            seeds.extend([s["seed"], ops.seed(domain, "focal", table, index, s["seat"])])
            seeds.extend(
                opponent_seed("opponent", s["stream"], table, index, seat)
                for seat in range(4)
                if seat != s["seat"]
            )
    seeds.append(ops.seed("bootstrap"))
    if len(seeds) != len(set(seeds)):
        raise ValueError("RNG domain collision")
    ops.put("control/scenarios.json", dict(scenarios=scenarios, seeds=seeds, arms=ops.ARMS))
    history = []
    base = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_RELIABILITY_01/control")
    for p in base.rglob("*history*.json"):
        history.append(dict(path=str(p), sha256=sha(p), content=read(p)))
    ops.put("control/inherited_history.json", dict(sources=history, reset=False))
    ops.put(
        "control/heartbeat.json",
        dict(id="automation", configured=True, actual_trigger="UNVERIFIED"),
    )
    print("PREPARED", ops.manifest()["actual_context"], "inputs", len(files), flush=True)


def freeze() -> None:
    names = subprocess.check_output(
        ["git", "ls-files", "src", "scripts", "experiment_ops", "f21_mixed_repair_continuation"],
        cwd=ROOT,
        text=True,
    ).splitlines()
    names = [n for n in names if n.endswith(".py")]
    required_scripts = {
        p.relative_to(ROOT).as_posix() for p in ROOT.glob("scripts/role_economy_*.py")
    }
    if not required_scripts.issubset(set(names)):
        raise ValueError("new execution modules are not committed/tracked")
    names += [
        str(p.relative_to(ROOT).as_posix())
        for p in [
            ops.PROMPT,
            ROOT / "docs/expert-pool-role-economy-probe-protocol.md",
            ROOT / "tests/training/test_role_economy.py",
        ]
    ]
    if subprocess.run(["git", "diff", "HEAD", "--quiet", "--", *names], cwd=ROOT).returncode:
        raise ValueError("uncommitted execution dependencies")
    ops.put(
        "control/freeze02.json",
        dict(
            commit=ops.git("rev-parse", "HEAD"),
            files={n: sha(ROOT / n) for n in names},
            manifest_sha256=sha(ops.PRIMARY / "control/manifest.json"),
            scenarios_sha256=sha(ops.PRIMARY / "control/scenarios.json"),
        ),
    )


def dispatch(label: str, args: list[str], maximum: int = 300) -> float:
    ops.freeze_check()
    start = time.perf_counter()
    scope = ops.CONTROL / "commands" / label
    if scope.exists():
        raise ValueError("attempt identity occupied")
    result = native_bound.run(
        [sys.executable, "-X", "utf8", *args], ROOT, scope, ops.cutoff("11:25") - 120, maximum
    )
    elapsed = time.perf_counter() - start
    ops.put(f"control/commands/{label}.json", dict(result=result, seconds=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError("native unit failed: " + label)
    return elapsed


def controller() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        status = "FAILED"
        try:
            costs = {}
            for table in ops.TABLES:
                name = "receipts/" + ops.relative("Q", table, 0) + ".json"
                if not (ops.PRIMARY / name).exists():
                    dispatch(f"Q_{table}", ["scripts/role_economy_work.py", "Q", table, "0"])
                q = ops.unit("Q", table, 0)
                if (
                    not q["qualification"]["baseline_equivalent"]
                    or not q["qualification"]["cold_repeat"]
                ):
                    raise ValueError("qualification incomplete")
                costs[table] = ops.get(name)["seconds"]
            ops.put(
                "control/qualification.json",
                dict(
                    status="PASS",
                    five_arm_continuations=30,
                    cold_repeat_continuations=6,
                    baseline_equivalence_continuations=6,
                    costs=costs,
                ),
            )
            for table, index in ops.schedule():
                name = "receipts/" + ops.relative("P", table, index) + ".json"
                if (ops.PRIMARY / name).exists():
                    ops.unit("P", table, index)
                    continue
                if not ops.dispatch_allowed(time.time()):
                    status = "PARTIAL_TIME_LIMIT"
                    break
                elapsed = dispatch(
                    f"P_{table}_{index}", ["scripts/role_economy_work.py", "P", table, str(index)]
                )
                costs[table] = max(costs[table], elapsed)
                print("PROGRESS", table, index, round(elapsed, 2), flush=True)
            else:
                status = "COMPUTE_COMPLETE"
            dispatch("analysis", ["scripts/role_economy_analysis.py"], 600)
        finally:
            ops.put("control/status.json", dict(status=status, at=time.time()))


def outer() -> None:
    from scripts.role_ident_control import clone

    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    proxy = types.SimpleNamespace(WindowBudget=p2_native.WindowBudget)
    proxy.run = lambda *args: clone(
        p2_native.run, Job=native_bound.CompleteJob, WindowBudget=proxy.WindowBudget
    )(*args)
    scope = ops.CONTROL / "outer"
    result = clone(p2_diag_monitor.run, p2_native=proxy)(
        [sys.executable, "-X", "utf8", "scripts/role_economy_control.py", "controller"],
        scope,
        ops.cutoff("11:25"),
        ops.cutoff("11:25") - time.time(),
    )
    witness = p2_diag_monitor.audit(scope)  # type: ignore[no-untyped-call]
    ops.put(
        "control/outer.json",
        dict(result=result, witness=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("controller failed; original evidence preserved")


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
        raise ValueError("owned processes remain")
    ops.put("control/external_exit.json", proof)


if __name__ == "__main__":
    dict(prepare=prepare, freeze=freeze, controller=controller, outer=outer, exit=external_exit)[
        sys.argv[1]
    ]()
