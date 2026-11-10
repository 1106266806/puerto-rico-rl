"""Finish the registered DEV inference using the revision's dual-backed payloads."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock

from scripts import e6_teaching_ops as parent
from scripts import e6_teaching_revision_resume as resume
from scripts.critic_binding import bind

ops, control = resume.ops, resume.control
MODULE = "scripts.e6_teaching_revision_finish"
SOURCE = "scripts/e6_teaching_revision_finish.py"
REPAIR = "control/repairs/score_payload_binding.json"
RETRY = "control/repairs/score_scene_binding.json"
FAILED_UNIT = "079ddbc469c745e992c9e22dd54a52e2"
SCENE_FAILURE = "94a7db25a3aa46c8ab523c26d9894cbb"


def register():
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Engineering revision cutoff")
    proof = resume.independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(control.WORKER_LOCK),
    ):
        ops.check_sources()
        parent = resume.signed_repair()
        fault = ops.get(f"control/faults/{FAILED_UNIT}.json")
        if (
            ops.get("control/status.json")["stage"] != "DEPENDENCY_STOP"
            or ops.exists(REPAIR)
            or ops.exists("dev/result.json")
            or ops.exists("control/seal.json")
            or fault["phase"] != "score"
            or fault["type"] != "Refused"
            or "E6_LIMITED_TEACHING_01" not in fault["error"]
        ):
            raise ValueError("No matching scoring-only path failure")
        native = read(ops.CONTROL / "units" / FAILED_UNIT / "monitor_result.json")["result"]
        location = Path(native["directory"])
        checked(location / "closed.json", native["closed_sha256"])
        stderr = checked(location / "stderr.log", native["stderr_sha256"]).read_text(
            encoding="utf8"
        )
        if native["exit_code"] != 1 or "games = restored(receipt)" not in stderr:
            raise ValueError("Scorer did not fail at the inherited payload loader")
        if ops.git("branch", "--show-current") != "codex/next-generation-ai" or ops.git(
            "diff", "--name-only", "HEAD", "--", SOURCE
        ):
            raise ValueError("Scoring repair source is not frozen")
        ops.git("ls-files", "--error-unmatch", SOURCE)
        receipts = {}
        for mode, table, start, p, taught in ops.schedule()["dev"]:
            for i in range(start, start + ops.EVAL_BLOCK):
                name = ops.dev_path(mode, table, i, p, taught)
                row = ops.get(name)
                if row["status"] != "PASS" or row["games"] != 4:
                    raise ValueError("Incomplete DEV receipt")
                for root in (ops.PRIMARY, ops.BACKUP):
                    checked(root / row["payload"], row["sha256"])
                receipts[name] = sha(ops.BACKUP / name)
        if (
            len(receipts) != 720
            or any(receipts.get(n) != h for n, h in parent["inherited"].items())
            or ops.budget_used("dev") != 2881
        ):
            raise ValueError("Scoring repair does not match the exact complete dataset")
        digest = ops.put(
            REPAIR,
            dict(
                manifest=ops.authority_sha("manifest"),
                failed_unit=FAILED_UNIT,
                exit=proof,
                commit=ops.git("rev-parse", "HEAD"),
                source_sha=sha(ops.ROOT / SOURCE),
                adapter_sha=parent["source_sha"],
                receipts=receipts,
                new_games=0,
                new_updates=0,
            ),
        )
        print(dict(scoring_repair=digest, game_receipts=len(receipts)), flush=True)


def register_retry():
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Engineering revision cutoff")
    proof = resume.independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(control.WORKER_LOCK),
    ):
        ops.check_sources()
        original = ops.get(REPAIR)
        fault = ops.get(f"control/faults/{SCENE_FAILURE}.json")
        if (
            ops.get("control/status.json")["stage"] != "DEPENDENCY_STOP"
            or ops.exists(RETRY)
            or ops.exists("dev/result.json")
            or fault["phase"] != "score"
            or "lost its paired scenario" not in fault["error"]
            or ops.budget_used("dev") != 2881
            or ops.git("diff", "--name-only", "HEAD", "--", SOURCE)
        ):
            raise ValueError("No matching frozen scenario lookup failure")
        for name, digest in original["receipts"].items():
            for root in (ops.PRIMARY, ops.BACKUP):
                checked(root / name, digest)
        digest = ops.put(
            RETRY,
            dict(
                parent=sha(ops.BACKUP / REPAIR),
                failed_unit=SCENE_FAILURE,
                exit=proof,
                commit=ops.git("rev-parse", "HEAD"),
                source_sha=sha(ops.ROOT / SOURCE),
                paired_games=2880,
                new_games=0,
                new_updates=0,
            ),
        )
        print(dict(scoring_retry=digest, paired_games=2880), flush=True)


def admit(*, sources=False):
    resume.dev_admit(sources=sources)
    row = ops.get(REPAIR)
    if row["manifest"] != ops.authority_sha("manifest") or row["failed_unit"] != FAILED_UNIT:
        raise ValueError("Scoring repair ancestry mismatch")
    if ops.exists(RETRY):
        retry = ops.get(RETRY)
        if retry["parent"] != sha(ops.BACKUP / REPAIR):
            raise ValueError("Scoring retry ancestry mismatch")
        row["source_sha"] = retry["source_sha"]
    checked(ops.ROOT / SOURCE, row["source_sha"])


def validity(stage, indices):
    if stage != "score" or indices:
        raise ValueError("Only the frozen scoring unit can dispatch")


def score(check):
    from scripts import e6_teaching_score

    receipts = ops.get(REPAIR)["receipts"]
    for name, digest in receipts.items():
        check()
        for root in (ops.PRIMARY, ops.BACKUP):
            checked(root / name, digest)

    def restored(row):
        return ops.load(row["payload"], row["sha256"])

    scoring_ops = bind(ops, seed=parent.seed, dev_scene=parent.dev_scene)
    if scoring_ops.dev_scene("H_role", "D1", 0, 0) != ops.schedule()["scenarios"][0]:
        raise ValueError("Scoring scene adapter changed the registered scenario")
    inference = bind(e6_teaching_score, ops=scoring_ops, restored=restored)
    inference.score(check)


def science():
    control.status("SCORING", games=2880, updates=1500)
    if not ops.exists("dev/result.json"):
        control.dispatch("score")
    result = ops.get("dev/result.json")
    control.status(result["status"], False, games=2880, updates=1500, gates=result["gates"])


def install():
    resume.install()
    ops.MODULE, ops.admit = MODULE, admit
    vars(control).update(validity=validity, science=science, score=score)


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "register" and not args:
        register()
    elif mode == "register-retry" and not args:
        register_retry()
    else:
        install()
        if mode == "worker" and len(args) >= 2:
            control.worker(args[0], args[1], [int(i) for i in args[2:]])
        elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
            getattr(control, mode)()
        else:
            raise SystemExit("Invalid scoring repair command")
