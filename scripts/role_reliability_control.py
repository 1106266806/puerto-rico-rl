"""Committed execution identities, native qualification and conservative dispatch gates."""

# ruff: noqa: E402
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil  # type: ignore[import-untyped]
from experiment_ops.core import Refused, checked, read, sha
from experiment_ops.native import controller_lock, register
from f21_mixed_repair_continuation import native_bound

from scripts import role_ident_control as machinery
from scripts import role_reliability_ops as ops
from scripts import role_value_ops as parent


def prepare() -> None:
    if time.time() >= ops.cutoff("07:00"):
        raise TimeoutError("engineering cutoff")
    thread = os.environ["CODEX_THREAD_ID"]
    paths = list(Path("C:/Users/Lenovo/.codex/sessions/2026/11/02").glob(f"*{thread}*.jsonl"))
    if len(paths) != 1:
        raise ValueError("unique current conversation required")
    context, authorization = None, None
    for line in paths[0].open(encoding="utf8"):
        event = json.loads(line)
        p = event.get("payload", {})
        if event.get("type") == "turn_context":
            context = p
        if event.get("type") == "response_item" and p.get("role") == "user":
            text = "\n".join(c.get("text", "") for c in p.get("content", []))
            if "PLEASE IMPLEMENT THIS PLAN" in text and ops.ID in text:
                authorization = text
    if not context or (context.get("model"), context.get("effort")) != ("gpt-6.1-sol", "xhigh"):
        raise ValueError("actual Sol/xhigh required")
    if not authorization:
        raise ValueError("approved plan missing")
    parent.check_freeze()
    for folder in ("prompts", "reports"):
        (ROOT / folder).mkdir(exist_ok=True)
    prompt = ROOT / "prompts/prompt153_EXPERT_POOL_ROLE_RELIABILITY_IMPLEMENTATION.md"
    if prompt.exists():
        raise ValueError("occupied prompt number")
    prompt.write_text(authorization, encoding="utf8")
    for base in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        base.mkdir(parents=True, exist_ok=False)
    ops.put(
        "control/manifest.json",
        dict(
            task=ops.ID,
            context=context,
            context_source=str(paths[0]),
            authorization_sha256=sha(prompt),
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            source=str(ops.source.SOURCE),
            created=time.time(),
            heartbeat="automation",
            source_games=0,
            supervised_updates=0,
            ppo_updates=0,
            target_continuations=1028,
        ),
    )
    inventory = ops.source.source_inventory()
    ops.put("control/input_inventory.json", inventory)
    previous = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_IDENTIFIABILITY_01")
    backup = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_IDENTIFIABILITY_01")
    seal = read(previous / "control/delivery_seal.json")
    checked(backup / "control/delivery_seal.json", sha(previous / "control/delivery_seal.json"))
    if seal["status"] != "SEALED":
        raise ValueError("identifiability source not sealed")
    history = []
    for base in (ops.source.SOURCE, previous):
        for p in sorted((base / "control").rglob("*history*.json")):
            history.append(dict(path=str(p), sha256=sha(p), content=read(p)))
    ops.put("control/inherited_history.json", dict(sources=history, reset=False))
    evidence = []
    for name in [
        "control/revision02/qualification.json",
        "control/contracts.json",
        "control/additional_contracts.json",
        "control/commands/micro_Q.json",
        "control/commands/audit_Q.json",
        *[f"control/commands/branch_Q_{t}_0_{s}.json" for t in ops.TABLES for s in range(4)],
    ]:
        data = parent.get(name)
        if "result" in data and data["result"]["exit_code"] != 0:
            raise ValueError("failed inheritance source")
        if "status" in data and data["status"] != "PASS":
            raise ValueError("failed qualification inheritance")
        evidence.append(dict(path=name, sha256=sha(ops.source.SOURCE / name), content=data))
    ops.put(
        "control/qualification_inheritance.json",
        dict(
            status="PASS",
            evidence=evidence,
            covers=[
                "four seats",
                "Mayor/storage micro-decisions",
                "typed experts",
                "isolation",
                "hidden information boundary",
                "original semantic replay",
                "unchanged source SHA",
            ],
            excludes=["new RNG domain", "new dispatcher", "new candidate/statistics path"],
        ),
    )
    rows, seed_rows = [], []
    totals = dict.fromkeys(ops.TABLES, 0)
    for t, i, s in ops.selected():
        root = ops.load_root("A", t, i, s)
        old = ops.source.payload(f"branches/A/{t}/{i:02}_{s}.json")["records"]
        c = ops.candidates(root, old)
        rows.append(
            dict(
                table=t,
                index=i,
                seat=s,
                legal=root["legal"],
                greedy=root["greedy"],
                input_sha256=root["input_sha256"],
                candidates=c,
            )
        )
        totals[t] += len(root["legal"])
        for r in range(4):
            seed_rows.append(dict(labels=["A", t, i, s, r], seed=ops.seed("A", t, i, s, r)))
    if list(totals.values()) != [45, 42, 41, 40, 44, 45]:
        raise ValueError("fixed legal combination counts differ")
    for t in ops.TABLES:
        for r in range(4):
            seed_rows.append(dict(labels=["Q", t, 0, 0, r], seed=ops.seed("Q", t, 0, 0, r)))
    for name in ("statistics", "independent"):
        seed_rows.append(dict(labels=["bootstrap", name], seed=ops.seed("bootstrap", name)))
    if len({r["seed"] for r in seed_rows}) != len(seed_rows):
        raise ValueError("seed collision")
    ops.put("control/seeds.json", seed_rows)
    ops.put("control/candidates.json", dict(states=rows, totals=totals, continuations=1028))
    # Preserve the previous timing profile; future costs may only increase.
    cost = read(ops.source.SOURCE / "analysis/final_cost.json")
    profile = {
        t: max(
            r["seconds"]
            for r in cost["units_detail"]
            if r["table"] == t and r["kind"] == "branches"
        )
        for t in ops.TABLES
    }
    ops.put("control/historical_profile.json", profile)


def freeze() -> None:
    if ops.REVISION:
        authorization = ops.get("control/authorization.json")
        checked(ops.PRIMARY / "control/freeze.json", authorization["parent_freeze_sha256"])
        checked(
            ops.PRIMARY / "control/failed_attempt01.json", authorization["parent_failure_sha256"]
        )
        if authorization["science_changed"] or authorization["exit"]["status"] != "PASS":
            raise ValueError("engineering revision lacks safe parent closure")
    files = [
        *ROOT.glob("scripts/role_reliability_*.py"),
        ROOT / "tests/training/test_role_reliability.py",
        ROOT / "docs/expert-pool-role-reliability-protocol.md",
        ROOT / "prompts/prompt153_EXPERT_POOL_ROLE_RELIABILITY_IMPLEMENTATION.md",
    ]
    # All transitive science inputs were frozen by the source task.
    names = set(read(ops.source.SOURCE / "control/execution.json")["files"])
    names.update(read(ops.source.SOURCE / "control/production03/execution.json")["files"])
    names.update(read(ops.source.SOURCE / "control/revision02/execution.json")["files"])
    names.update(p.relative_to(ROOT).as_posix() for p in files)
    names.update(
        [
            "scripts/role_ident_ops.py",
            "scripts/role_ident_stats.py",
            "scripts/role_ident_replay.py",
            "scripts/role_ident_control.py",
            "f21_mixed_repair_continuation/native_bound.py",
        ]
    )
    commit = ops.git("rev-parse", "HEAD")
    for name in sorted(names):
        data = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT)
        if data.replace(b"\r\n", b"\n") != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("uncommitted execution input: " + name)
    ops.put(
        "control/freeze.json",
        dict(
            commit=commit,
            files={n: sha(ROOT / n) for n in sorted(names)},
            candidates_sha256=sha(ops.PRIMARY / "control/candidates.json"),
            manifest_sha256=sha(ops.PRIMARY / "control/manifest.json"),
        ),
    )


def dispatch(label: str, args: list[str], maximum: float = 300) -> float:
    ops.freeze_check()
    if psutil.virtual_memory().available < 6 * 2**30:
        from scripts.credit_supervisor import wait_resources
        from scripts.p2_native import WindowBudget

        wait_resources(WindowBudget(ops.cutoff("07:30") - maximum - 120), 6)  # type: ignore[no-untyped-call]
    for drive, minimum in (("C:/", 15), ("D:/", 30)):
        if psutil.disk_usage(drive).free < minimum * 2**30:
            raise OSError("disk reserve")
    start = time.perf_counter()
    scope = ops.CONTROL / "commands" / label
    if scope.exists():
        raise ValueError("used attempt: diagnose before revision")
    result = native_bound.run(
        [sys.executable, "-X", "utf8", *args], ROOT, scope, ops.cutoff("07:30") - 120, maximum
    )
    seconds = time.perf_counter() - start
    ops.put("control/commands/" + label + ".json", dict(result=result, seconds=seconds))
    if result["exit_code"] != 0:
        raise RuntimeError("native work failed: " + label)
    return seconds


def probes() -> None:
    with controller_lock(ops.CONTROL):
        try:
            with controller_lock(ops.CONTROL):
                raise AssertionError("duplicate controller accepted")
        except Refused:
            pass
        dispatch("healthy_probe", ["-c", "print('bounded dispatch')"], 10)
        try:
            native_bound.run(
                [sys.executable, "-c", "import time; time.sleep(20)"],
                ROOT,
                ops.CONTROL / "timeout_probe",
                time.time() + 0.5,
                0.5,
            )
        except Refused:
            closed = read(next((ops.CONTROL / "timeout_probe").glob("command_*/closed.json")))
            if not closed["all_job_processes_exited"] or "TimeoutError" not in closed["error"]:
                raise ValueError("timeout cleanup failed") from None
        else:
            raise ValueError("deadline not enforced")
    ops.put("control/probes.json", dict(status="PASS"))


def budget(profile: Any, remaining: list[tuple[str, int, int]]) -> bool:
    required = 1.5 * (sum(profile[t] for t, _, _ in remaining) + 1200) + 3600
    available = ops.cutoff("07:30") - time.time()
    sequence = len(list((ops.PRIMARY / ops.admin_path("control/budgets")).glob("*.json")))
    ops.put(
        f"control/budgets/{sequence:04}.json",
        dict(
            required_seconds=required,
            available_seconds=available,
            profile=profile,
            remaining=len(remaining),
            admitted=required < available,
            at=time.time(),
        ),
    )
    return bool(required < available)


def controller() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        ops.freeze_check()
        if ops.get("control/probes.json")["status"] != "PASS":
            raise ValueError("native probes missing")
        if ops.get("control/contracts.json")["status"] != "PASS":
            raise ValueError("new contract checks missing")
        profile = ops.get("control/historical_profile.json")
        qualification = []
        for t in ops.TABLES:
            label = f"Q_{t}_0_0"
            rel = ops.relative("Q", t, 0, 0)
            if (ops.PRIMARY / ("receipts/" + rel + ".json")).exists():
                ops.unit(rel)
                seconds = ops.get("control/commands/" + label + ".json")["seconds"]
            else:
                seconds = dispatch(label, ["scripts/role_reliability_work.py", "Q", t, "0", "0"])
            profile[t] = max(profile[t], seconds)
            qualification.append(dict(table=t, seconds=seconds))
        ops.put(
            "control/qualification.json",
            dict(
                status="PASS",
                units=qualification,
                contracts=ops.get("control/contracts.json"),
                inherited=ops.get("control/qualification_inheritance.json"),
            ),
        )
        remaining = []
        for t, i, s in ops.selected():
            rel = ops.relative("A", t, i, s)
            label = f"A_{t}_{i}_{s}"
            if (ops.PRIMARY / ("receipts/" + rel + ".json")).exists():
                ops.unit(rel)
                profile[t] = max(
                    profile[t], ops.get("control/commands/" + label + ".json")["seconds"]
                )
            else:
                remaining.append((t, i, s))
        while remaining:
            if not budget(profile, remaining):
                ops.put(
                    "control/status.json",
                    dict(
                        status="BUDGET_NOT_ADMITTED"
                        if len(remaining) == 48
                        else "PARTIAL_BUDGET_STOP",
                        completed_states=48 - len(remaining),
                    ),
                )
                return
            t, i, s = remaining[0]
            seconds = dispatch(
                f"A_{t}_{i}_{s}", ["scripts/role_reliability_work.py", "A", t, str(i), str(s)]
            )
            profile[t] = max(profile[t], seconds)
            remaining.pop(0)
        dispatch("analysis", ["scripts/role_reliability_analysis.py"], 600)
        ops.put("control/status.json", dict(status="COMPLETE", states=48, continuations=1028))


def outer() -> None:
    ops.freeze_check()
    import types

    from scripts import p2_diag_monitor, p2_native

    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    proxy = types.SimpleNamespace(WindowBudget=p2_native.WindowBudget)
    proxy.run = lambda *args: machinery.clone(
        p2_native.run, Job=native_bound.CompleteJob, WindowBudget=proxy.WindowBudget
    )(*args)
    scope = ops.CONTROL / "outer"
    if scope.exists():
        raise ValueError("outer already used")
    result = machinery.clone(p2_diag_monitor.run, p2_native=proxy)(
        [sys.executable, "-X", "utf8", "scripts/role_reliability_control.py", "controller"],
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
        raise RuntimeError("controller failed; preserve failed attempt")


if __name__ == "__main__":
    {
        "prepare": prepare,
        "freeze": freeze,
        "probes": probes,
        "outer": outer,
        "controller": controller,
    }[sys.argv[1]]()
