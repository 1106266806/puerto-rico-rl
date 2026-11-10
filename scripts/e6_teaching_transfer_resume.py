"""Resume transfer after a pre-production keyword-default binding error."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, verify_exit

from scripts import e6_teaching_transfer as original
from scripts.critic_binding import bind

ops, control = original.ops, original.control
MODULE = "scripts.e6_teaching_transfer_resume"
SOURCE = "scripts/e6_teaching_transfer_resume.py"
FAULT = "509e3c3960534023bb61173340277e52"
REPAIR = "control/repairs/terminal_default.json"
_admit = ops.admit


def register():
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Transfer repair cutoff")
    from scripts.role_window_control import actual_context

    context = actual_context()
    scopes = (ops.CONTROL, ops.OWNER)
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in scopes for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(list(scopes), locks)
    if proof["status"] != "PASS":
        raise ValueError("Previous transfer owner is not closed")
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(original.WORKER_LOCK),
    ):
        ops.check_sources()
        fault = ops.get(f"control/faults/{FAULT}.json")
        if (
            fault["type"] != "TypeError"
            or fault["phase"] != "qual"
            or "missing 1 required keyword-only argument" not in fault["error"]
            or ops.get("control/status.json")["stage"] != "DEPENDENCY_STOP"
            or ops.exists(REPAIR)
            or ops.exists(original.QUAL)
            or ops.exists("control/seal.json")
            or ops.budget_used("qualification") != 2
            or ops.budget_used("continuation") != 0
        ):
            raise ValueError("No matching pre-production terminal binding failure")
        result = read(ops.CONTROL / "units" / FAULT / "monitor_result.json")["result"]
        location = Path(result["directory"])
        checked(location / "closed.json", result["closed_sha256"])
        checked(location / "stderr.log", result["stderr_sha256"])
        if result["exit_code"] != 1:
            raise ValueError("The failed qualification did not exit as expected")
        ops.git("ls-files", "--error-unmatch", SOURCE)
        if ops.git("branch", "--show-current") != "codex/next-generation-ai" or ops.git(
            "diff", "--name-only", "HEAD", "--", SOURCE
        ):
            raise ValueError("Uncommitted transfer repair")
        receipt = ops.get(original.FROZEN)
        if receipt["roots"] != 96 or len(receipt["receipts"]) != 96:
            raise ValueError("Cannot inherit incomplete root actions")
        for i, digest in enumerate(receipt["receipts"]):
            name = original.root_name(i)
            data = ops.get(name)
            for root in (ops.PRIMARY, ops.BACKUP):
                checked(root / name, digest)
                checked(root / data["payload"], data["sha256"])
        digest = ops.put(
            REPAIR,
            dict(
                manifest=ops.authority_sha("manifest"),
                fault=FAULT,
                context=context,
                exit=proof,
                source_sha=sha(ops.ROOT / SOURCE),
                commit=ops.git("rev-parse", "HEAD"),
                inherited_roots=96,
                prior_qualification_attempts=2,
                prior_formal_attempts=0,
            ),
        )
        print(dict(transfer_repair=digest, inherited_roots=96), flush=True)


def admit(*, sources=False):
    _admit(sources=sources)
    receipt = ops.get(REPAIR)
    if receipt["manifest"] != ops.authority_sha("manifest") or receipt["fault"] != FAULT:
        raise ValueError("Wrong transfer repair authority")
    checked(ops.ROOT / SOURCE, receipt["source_sha"])


def terminal_for(legacy, storage):
    # Use the binder that preserves keyword-only defaults on the frozen function.
    terminal = bind(legacy, ops=storage).terminal
    if terminal.__kwdefaults__ != {"interrupt": False}:
        raise ValueError("Frozen terminal defaults changed")
    return terminal


def worker(token, stage, indices):
    from scripts import e6_coverage_g1 as legacy
    from scripts import e6_teaching_transfer_work as work

    work.terminal = terminal_for(legacy, ops)
    original.worker(token, stage, indices)


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "register" and not args:
        register()
    else:
        ops.MODULE, ops.admit = MODULE, admit
        if mode == "worker" and len(args) >= 2:
            worker(args[0], args[1], [int(i) for i in args[2:]])
        elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
            getattr(control, mode)()
        else:
            raise SystemExit("Invalid transfer repair command")
