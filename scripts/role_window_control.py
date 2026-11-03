"""Explicit new authorization, frozen inputs and native confirmation dispatch."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, io, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import p2_diag_monitor, p2_native
from scripts import role_confirm_runtime as ops
from scripts import role_economy_confirm as science

PROMPT = ROOT / "prompts/prompt157_ROLE_ECONOMY_CONFIRM_AND_CONDITIONAL_LEARNING.md"


def actual_context() -> Any:
    latest = None
    thread = os.environ["CODEX_THREAD_ID"]
    for path in Path("C:/Users/Lenovo/.codex/sessions").rglob(f"*{thread}*.jsonl"):
        for line in path.open(encoding="utf8"):
            if '"turn_context"' not in line:
                continue
            row = json.loads(line)
            if row.get("type") == "turn_context" and (
                latest is None or row.get("timestamp", "") > latest[0]
            ):
                latest = row.get("timestamp", ""), row["payload"]
    if latest is None or tuple(latest[1].get(k) for k in ("model", "effort")) != (
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("actual Sol/xhigh context required")
    return {k: latest[1].get(k) for k in ("model", "effort", "turn_id")}


def prepare() -> None:
    context = actual_context()
    if time.time() >= ops.cutoff("07:00") or ops.PRIMARY.exists() or ops.BACKUP.exists():
        raise ValueError("new identity already used or preparation cutoff")
    science.verify_baseline(ops.SPEC)
    old = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_ECONOMY_PROBE_01/control")
    previous = read(old / "manifest.json")
    inventory = read(old / "input_inventory.json")
    for row in inventory["files"]:
        for path in row["paths"]:
            checked(Path(path), row["sha256"])
        if os.path.samestat(io(Path(row["paths"][0])).stat(), io(Path(row["paths"][1])).stat()):
            raise ValueError("input replicas alias")
    from puerto_rico.bots.expert_pool.assets import verify

    verify(Path(previous["experts"]))
    verify(Path(previous["expert_backup"]))
    for base in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        base.mkdir(parents=True, exist_ok=False)
    (ops.CONTROL / "requests").mkdir()
    ops.put(
        "control/manifest.json",
        dict(
            task=ops.ID,
            window_id=ops.WINDOW,
            status="AUTHORIZED",
            actual_context=context,
            thread=os.environ["CODEX_THREAD_ID"],
            authorization=str(PROMPT),
            authorization_sha256=sha(PROMPT),
            source=previous["source"],
            experts=previous["experts"],
            expert_backup=previous["expert_backup"],
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            control=str(ops.CONTROL),
            pending=str(ops.CONTROL / "requests"),
            created=time.time(),
            window={
                k: ops.cutoff(v)
                for k, v in dict(
                    repair_end="07:00",
                    compute_end="07:30",
                    report_end="08:00",
                    writer_end="08:10",
                    verify_end="08:20",
                    hard_end="08:30",
                ).items()
            },
            target_roots=192,
            target_continuations=960,
            learning_task="EXPERT_POOL_ROLE_ECONOMY_LEARN_01",
            learning_admission="CONDITIONAL",
            supervised_updates=0,
            ppo_updates=0,
        ),
    )
    ops.put("control/input_inventory.json", inventory)
    ops.put("control/scenarios.json", science.build_plan(ops.SPEC))
    history = read(old / "inherited_history.json")
    ops.put(
        "control/inherited_history.json",
        dict(
            parent=str(old / "inherited_history.json"),
            parent_sha256=sha(old / "inherited_history.json"),
            content=history,
            reset=False,
            source_failures_preserved=True,
        ),
    )
    ops.put(
        "control/qualification_requirements.json",
        dict(
            five_arm=30,
            cold_J=6,
            baseline_equivalent=6,
            real_qualification="PENDING",
            hidden_isolation=True,
            typed_restore=True,
            semantic_replay=True,
        ),
    )
    print(
        "PREPARED",
        context,
        "inputs",
        len(inventory["files"]),
        "manifest",
        sha(ops.PRIMARY / "control/manifest.json"),
        flush=True,
    )


def frozen_names() -> list[str]:
    # Conservative source closure: all existing src and the imported script helpers.
    names = ops.git(
        "ls-files", "src", "experiment_ops", "f21_mixed_repair_continuation"
    ).splitlines()
    names = [n for n in names if n.endswith(".py")]
    pending = [
        "scripts/role_confirm_runtime.py",
        "scripts/role_confirm_work.py",
        "scripts/role_window_control.py",
        "scripts/role_confirm_analysis.py",
    ]
    seen = set(names)
    import ast

    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        tree = ast.parse((ROOT / name).read_text(encoding="utf8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith("scripts."):
                    candidate = node.module.replace(".", "/") + ".py"
                    if (ROOT / candidate).is_file():
                        pending.append(candidate)
                elif node.module == "scripts":
                    pending.extend(
                        "scripts/" + a.name + ".py"
                        for a in node.names
                        if (ROOT / "scripts" / (a.name + ".py")).is_file()
                    )
    return sorted(
        seen
        | {
            PROMPT.relative_to(ROOT).as_posix(),
            "configs/expert_pool_role_economy_confirm_01.json",
            "docs/role-economy-learning-window-protocol.md",
            "tests/training/test_role_confirm_runtime.py",
        }
    )


def freeze() -> None:
    actual_context()
    names = frozen_names()
    tracked = set(ops.git("ls-files").splitlines())
    if not set(names) <= tracked:
        raise ValueError("execution dependencies not tracked")
    if subprocess.run(["git", "diff", "HEAD", "--quiet", "--", *names], cwd=ROOT).returncode:
        raise ValueError("uncommitted execution dependencies")
    blobs = {
        n: hashlib.sha256(
            subprocess.check_output(["git", "show", "HEAD:" + n], cwd=ROOT)
        ).hexdigest()
        for n in names
    }
    ops.put(
        os.environ.get("ROLE_CONFIRM_FREEZE", "control/freeze01.json"),
        dict(
            task=ops.ID,
            window=ops.WINDOW,
            commit=ops.git("rev-parse", "HEAD"),
            files={n: sha(ROOT / n) for n in names},
            blobs=blobs,
            inputs={
                n: sha(ops.PRIMARY / n)
                for n in (
                    "control/manifest.json",
                    "control/scenarios.json",
                    "control/input_inventory.json",
                )
            },
        ),
    )
    print("FROZEN", ops.git("rev-parse", "HEAD"), len(names), flush=True)


def dispatch(label: str, args: list[str], maximum: int = 300) -> float:
    ops.freeze_check()
    scope = ops.CONTROL / "commands" / (label + "_" + uuid.uuid4().hex[:8])
    start = time.perf_counter()
    result = p2_native.run(
        [sys.executable, "-X", "utf8", *args], ROOT, scope, ops.cutoff("07:30") - 120, maximum
    )
    elapsed = time.perf_counter() - start
    ops.put("control/commands/" + scope.name + ".json", dict(result=result, seconds=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError("native task failure: " + str(scope))
    return elapsed


def controller() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        try:
            costs = {}
            for table in ops.TABLES:
                name = "receipts/" + ops.relative("Q", table, 0) + ".json"
                if not (ops.PRIMARY / name).exists():
                    dispatch("Q_" + table, ["scripts/role_confirm_work.py", "Q", table, "0"])
                q = ops.unit("Q", table, 0)
                if (
                    not q["qualification"]["cold_repeat"]
                    or not q["qualification"]["baseline_equivalent"]
                ):
                    raise ValueError("real qualification incomplete")
                costs[table] = ops.get(name)["seconds"]
            if not (ops.PRIMARY / "control/qualification.json").exists():
                ops.put(
                    "control/qualification.json",
                    dict(status="PASS", costs=costs, five_arm=30, cold_J=6, baseline_equivalent=6),
                )
            if sys.argv[1] == "qualify":
                print("QUALIFICATION PASS", costs, flush=True)
                return
            # Registration alone never establishes actual scheduled triggering.
            if ops.get("control/heartbeat_trigger.json")["origin"] != "scheduled_heartbeat":
                raise ValueError("actual heartbeat not verified")
            for table, index in ops.schedule():
                name = "receipts/" + ops.relative("P", table, index) + ".json"
                if (ops.PRIMARY / name).exists():
                    ops.unit("P", table, index)
                    continue
                if not ops.dispatch_allowed(time.time()):
                    ops.put("control/compute_status.json", dict(status="PARTIAL_TIME_LIMIT"))
                    return
                elapsed = dispatch(
                    f"P_{table}_{index}", ["scripts/role_confirm_work.py", "P", table, str(index)]
                )
                print("ROOT", table, index, elapsed, flush=True)
            dispatch("analysis", ["scripts/role_confirm_analysis.py"], 900)
            ops.put("control/compute_status.json", dict(status="COMPLETE", at=time.time()))
        except BaseException as error:
            ops.put(
                "control/failures/" + uuid.uuid4().hex + ".json",
                dict(error=repr(error), at=time.time()),
            )
            raise


def outer() -> None:
    result = p2_diag_monitor.run(  # type: ignore[no-untyped-call]
        [sys.executable, "scripts/role_window_control.py", sys.argv[2]],
        ops.CONTROL / ("outer_" + uuid.uuid4().hex[:8]),
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    ops.put("control/outer/" + uuid.uuid4().hex + ".json", result)
    if result["exit_code"] != 0:
        raise RuntimeError("confirmation controller failed")


def external_exit() -> None:
    roots = [ops.CONTROL]
    locks = [dict(path=str(p), sha256=sha(p)) for p in ops.CONTROL.rglob("controller.lock")]
    proof = verify_exit(roots, locks)
    if proof["status"] != "PASS":
        raise ValueError("owned processes remain")
    ops.put("control/external_exit.json", proof)
    print("EXTERNAL EXIT PASS", flush=True)


if __name__ == "__main__":
    dict(
        prepare=prepare,
        freeze=freeze,
        qualify=controller,
        run=controller,
        outer=outer,
        exit=external_exit,
    )[sys.argv[1]]()
