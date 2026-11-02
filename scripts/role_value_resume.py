"""Bounded native re-observation and transaction-based continuation, no scientific edits."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import os
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, encoded, publish, read, sha
from experiment_ops.native import register, verify_exit
from f21_mixed_repair_continuation import native_bound

from scripts import p2_diag_monitor, p2_native
from scripts import role_value_ops as ops
from scripts import role_value_production as parent

CONTROL = ops.CONTROL / "production03"
PREFIX = "control/production03/"
VISITED: set[str] = set()


def cloned(function: Any, **replacements: Any) -> Any:
    return types.FunctionType(
        function.__code__,
        {**function.__globals__, **replacements},
        function.__name__,
        function.__defaults__,
    )


def put(name: str, value: Any) -> Any:
    return ops.put(PREFIX + name, value)


def plan() -> Any:
    return ops.get(PREFIX + "plan.json")


def check() -> None:
    parent.check()
    e = ops.get(PREFIX + "execution.json")
    checked(CONTROL / "plan.json", e["plan_sha256"])
    for name, digest in e["files"].items():
        checked(ROOT / name, digest)


def remaining(todo: Any, adopted: Any, visited: set[str]) -> Any:
    result = copy.deepcopy(todo)
    for label, row in adopted.items():
        if label not in visited:
            result[row["kind"]][row["table"]] -= 1
    if any(n < 0 for kind in ("collect", "branches", "evaluation") for n in result[kind].values()):
        raise ValueError("resume counted a unit twice")
    return result


def prepare() -> None:
    from puerto_rico.core.enums import Role
    from scripts.followup_ops import context
    from scripts.role_value_analysis import verify

    if CONTROL.exists() or time.time() >= ops.cutoff("07:00"):
        raise ValueError("used resume identity or cutoff")
    parent.check()
    proof = verify_exit(
        [parent.CONTROL],
        [
            dict(
                path=str(parent.CONTROL / "controller.lock"),
                sha256=sha(parent.CONTROL / "controller.lock"),
            )
        ],
    )
    if proof["status"] != "PASS":
        raise ValueError("failed native population still alive")
    if ops.get("control/production02/status.json")["status"] != "FAILED":
        raise ValueError("old failed terminal not preserved")
    accepted, gap, games, suffixes = {}, False, 0, 0
    root = Path(ops.manifest()["primary"])
    for table in ops.TABLES:
        for i in range(8):
            collection_name = f"collection/A/{table}/{i:02}.json"
            collection = None
            for kind, seats in (("collect", [None]), ("branches", range(4))):
                for seat in seats:
                    relative = (
                        collection_name
                        if seat is None
                        else f"branches/A/{table}/{i:02}_{seat}.json"
                    )
                    label = f"{kind}_A_{table}_{i}" + ("" if seat is None else f"_{seat}")
                    if not ops.exists("receipts/" + relative):
                        gap = True
                        continue
                    if gap:
                        raise ValueError("committed prefix contains a gap; cannot guess cursor")
                    data = ops.payload(relative)
                    if seat is None:
                        collection = data
                        if len(data["games"]) != 4 or len(data["roots"]) != 4:
                            raise ValueError("incomplete four-seat collection")
                        for game in data["games"]:
                            verify(game)
                            games += 1
                    else:
                        if collection is None:
                            collection = ops.payload(collection_name)
                        origin = collection["roots"][seat]
                        if data["root"] != origin["blob"]:
                            raise ValueError("branch root identity differs")
                        keys = [(r["repeat"], r["role"]) for r in data["records"]]
                        expected = {(rep, role) for rep in range(4) for role in origin["legal"]}
                        if len(keys) != len(set(keys)) or set(keys) != expected:
                            raise ValueError("incomplete/duplicate role continuation")
                        snapshot = ops.load_blob(origin["blob"])["snapshot"]
                        prefix = snapshot["actions"]
                        if encoded(prefix) != encoded(
                            collection["games"][seat]["actions"][: len(prefix)]
                        ):
                            raise ValueError("source semantic prefix differs")
                        for record in data["records"]:
                            game = record["game"]
                            if game["spec"] != collection["games"][seat]["spec"]:
                                raise ValueError("branch source specification differs")
                            if encoded(game["actions"][: len(prefix)]) != encoded(prefix):
                                raise ValueError("branch semantic prefix differs")
                            action = game["actions"][len(prefix)]
                            if (
                                action["action_type"] != "choose_role"
                                or action["role"] != list(Role)[record["role"]].value
                            ):
                                raise ValueError("branch intervention differs")
                            verify(game)
                            suffixes += 1
                    old_command = f"control/production02/commands/{label}.json"
                    if ops.exists(old_command):
                        command = ops.get(old_command)
                        if command["result"]["exit_code"] != 0:
                            raise ValueError("known failed command cannot be adopted as success")
                        seconds = command["seconds_with_startup"]
                        disposition = "prior_controller_accepted"
                    else:
                        # A durable worker receipt is not retroactively a successful old command.
                        directory = list((parent.CONTROL / "commands" / label).glob("command_*"))
                        if len(directory) != 1:
                            raise ValueError("ambiguous failed command")
                        closed, launch = (
                            read(directory[0] / "closed.json"),
                            read(directory[0] / "launch.json"),
                        )
                        if (
                            not closed["all_job_processes_exited"]
                            or "incomplete native Job population" not in closed["error"]
                        ):
                            raise ValueError("unclassified worker failure")
                        began = int(launch["created_ticks"]) / 10_000_000 - 11644473600
                        seconds = (directory[0] / "closed.json").stat().st_mtime - began
                        disposition = (
                            "durable_payload_adopted_after_independent_replay_"
                            "old_command_stays_failed"
                        )
                    accepted[label] = dict(
                        kind=kind,
                        table=table,
                        payload=relative,
                        receipt_sha256=sha(root / ("receipts/" + relative)),
                        seconds=seconds,
                        disposition=disposition,
                    )
                    if len(accepted) % 20 == 0:
                        print(
                            "AUDITED",
                            len(accepted),
                            "units",
                            games,
                            "source games",
                            suffixes,
                            "suffixes",
                            flush=True,
                        )
    if not accepted:
        raise ValueError("no committed production prefix")
    gates = sorted(
        (root / "control/production02").glob("budget_remaining_*.json"),
        key=lambda p: p.stat().st_mtime,
    )
    profile = read(gates[-1])["profile"]
    for row in accepted.values():
        profile[row["kind"]][row["table"]] = max(profile[row["kind"]][row["table"]], row["seconds"])
    history = ops.get("control/inherited_history.json")
    count = history["attempts_by_issue"].get("native_job_population_snapshot", 0) + 1
    value = dict(
        parent_failure_sha256=sha(root / "control/production02/failure.json"),
        parent_exit=proof,
        accepted=accepted,
        source_games=games,
        continuations=suffixes,
        profile=profile,
        root="native_job_population_snapshot",
        cumulative_attempts=count,
        original_counters_unrecorded=True,
        original_failure_cause_not_overclaimed=True,
        repair=(
            "reuse bounded complete re-observation for run AND close; never accept partial lists"
        ),
        context=context(ops.manifest()["context"]["source"]),
        window=ops.manifest()["window"],
        inherited_history_sha256=sha(root / "control/inherited_history.json"),
        created_at=time.time(),
    )
    publish(CONTROL / "plan.json", value)
    put("plan.json", value)
    register(CONTROL / "prefix_auditor")
    print("PREFIX_AUDIT_PASS", games, suffixes, "cumulative root attempts", count, flush=True)


def freeze() -> None:
    if subprocess.check_output(["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True).strip():
        raise ValueError("uncommitted resume assurance")
    files = [
        "scripts/role_value_resume.py",
        "tests/training/test_role_value_resume.py",
        "f21_mixed_repair_continuation/native_bound.py",
    ]
    put(
        "execution.json",
        dict(
            plan_sha256=sha(CONTROL / "plan.json"),
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            files={n: sha(ROOT / n) for n in files},
        ),
    )


_dispatch = cloned(parent.dispatch, CONTROL=CONTROL, put=put, check=check, run=native_bound.run)


def dispatch(label: str, arguments: list[str], maximum: float = 300) -> float:
    check()
    adopted = plan()["accepted"]
    if label in adopted:
        row = adopted[label]
        checked(
            Path(ops.manifest()["primary"]) / ("receipts/" + row["payload"]), row["receipt_sha256"]
        )
        put("adopted/" + label + ".json", row)
        VISITED.add(label)
        return float(row["seconds"])
    return float(_dispatch(label, arguments, maximum))


_gate = cloned(parent.gate, put=put)


def gate(profile: Any, todo: Any, label: str) -> bool:
    return bool(_gate(profile, remaining(todo, plan()["accepted"], VISITED), label))


def profile() -> Any:
    return copy.deepcopy(plan()["profile"])


probes = cloned(
    parent.probes, CONTROL=CONTROL, put=put, check=check, dispatch=dispatch, run=native_bound.run
)
controller = cloned(
    parent.controller,
    CONTROL=CONTROL,
    PREFIX=PREFIX,
    put=put,
    check=check,
    dispatch=dispatch,
    gate=gate,
    profile=profile,
)

# Keep the observer's Budget injection live in the cloned runner namespace.
proxy = types.SimpleNamespace(WindowBudget=p2_native.WindowBudget)


def observed_run(*args: Any) -> Any:
    return cloned(p2_native.run, Job=native_bound.CompleteJob, WindowBudget=proxy.WindowBudget)(
        *args
    )


proxy.run = observed_run
monitored = cloned(p2_diag_monitor.run, p2_native=proxy)


def outer() -> None:
    scope = CONTROL / "outer"
    if scope.exists():
        raise ValueError("resume outer already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = monitored(
        [sys.executable, "scripts/role_value_resume.py", "controller"],
        scope,
        ops.cutoff("07:30"),
        ops.cutoff("07:30") - time.time(),
    )
    witness = p2_diag_monitor.audit(scope)
    put(
        "outer.json",
        dict(result=result, monitor=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("continuation failed; preserve old terminals and raw logs")


if __name__ == "__main__":
    {
        "prepare": prepare,
        "freeze": freeze,
        "probes": probes,
        "outer": outer,
        "controller": controller,
    }[sys.argv[1]]()
