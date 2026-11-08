"""Seal the actual fixed-budget G0 learnability failure; never dispatch science."""

# ruff: noqa: E402 -- standalone delivery bootstrap.
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import checked, copy_verified, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_student_rev02_ops as ops

SCOPE = ops.CONTROL.parent / "e6_student_rev02_seal_20261108"
OUTER = ops.CONTROL.parent / "e6_student_rev02_seal_outer00"
REPORT = ROOT / "reports/report243_E6_REV02_G0_PRIVATE_LEARNABILITY_RESULT.md"


def seal() -> None:
    register(SCOPE)
    with controller_lock(SCOPE):
        ops.freeze_check()
        failed = ops.get("qualification/overfit.json")
        if failed["status"] != "FAIL" or failed["updates"] != 300:
            raise ValueError("closeout is bound to the actual fixed-budget private failure")
        if (ops.PRIMARY / "qualification/G0_complete.json").exists():
            raise ValueError("a qualified G0 cannot use this failure closeout")
        for name in (
            "qualification/parity_complete_attempt06.json",
            "qualification/student_complete.json",
            "qualification/coverage.json",
            "qualification/probes.json",
            "qualification/boundary_acceptance.json",
            "qualification/entry_safety.json",
            "delivery/component_tests.json",
        ):
            if ops.get(name)["status"] != "PASS":
                raise ValueError("independent G0/check prerequisite incomplete: " + name)
        if any(ops.get(f"qualification/resume/{i:02}.json")["status"] != "PASS" for i in range(8)):
            raise ValueError("eight real cold recoveries are incomplete")
        updates = [ops.get(f"qualification/updates/{i}.json") for i in range(6)]
        if any(r["status"] != "PASS" for r in updates) or sum(r["updates"] for r in updates) != 48:
            raise ValueError("paired private update qualification incomplete")
        if ops.get("qualification/overfit_diagnosis.json")["optimizer_updates"] != 0:
            raise ValueError("diagnosis must not add optimizer updates")
        if ops.git("diff", "--name-only") or ops.git("diff", "--cached", "--name-only"):
            raise ValueError("all task-owned tracked changes must be committed before seal")
        for p in (REPORT, ROOT / "prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md"):
            for root in (ops.PRIMARY, ops.BACKUP):
                copy_verified(p, root / "delivery/source" / p.name)
        entries = []
        for path in sorted((ops.PRIMARY / "qualification/parity").rglob("*.json")):
            name = path.relative_to(ops.PRIMARY).as_posix()
            row = ops.get(name)
            entries.append(
                dict(
                    receipt=name,
                    status=row["status"],
                    completed_games=row.get("completed_games", 0),
                    semantic_decisions=row.get("semantic_decisions", 0),
                    error=row.get("error"),
                )
            )
        ledger = dict(
            parity_receipts=entries,
            parity_statuses=dict(Counter(r["status"] for r in entries)),
            parity_completed_games=sum(r["completed_games"] for r in entries),
            selected_final_parity_games=32,
            student_completed_games=24,
            complete_games_total=sum(r["completed_games"] for r in entries) + 24,
            extra_completed_parity_games=sum(r["completed_games"] for r in entries) - 32,
            real_cold_continuations=8,
            recovery_qualification_updates=48,
            failed_private_overfit_updates=300,
            total_private_updates=348,
            diagnostic_optimizer_updates=0,
            g1_games=0,
            imitation_games=0,
            formal_updates=0,
            dev_games=0,
            test_games=0,
            ppo_updates=0,
            inherited_failure=ops.get("control/inherited_history.json"),
            synthetic_queries=16,
            synthetic_sampled_games=0,
        )
        ops.put("delivery/execution_ledger.json", ledger)
        ops.put(
            "delivery/git.json",
            dict(
                commit=ops.git("rev-parse", "HEAD"),
                branch=ops.git("branch", "--show-current"),
                origin=ops.git("remote", "get-url", "origin"),
                main=ops.git("rev-parse", "main"),
                ahead_behind=ops.git(
                    "rev-list", "--left-right", "--count", "HEAD...origin/codex/next-generation-ai"
                ),
                untracked=ops.git("ls-files", "--others", "--exclude-standard").splitlines(),
                task_commits=ops.git("log", "--format=%h %s", "a32bc61..HEAD").splitlines(),
            ),
        )
        status = dict(
            stage="G0_PRIVATE_LEARNABILITY_NOT_QUALIFIED",
            dispatch_allowed=False,
            ENGINEERING="G0_NOT_QUALIFIED",
            TEACHER_TRANSACTIONS="PASS",
            PRIVATE_OVERFIT="FAIL",
            GUIDANCE="NOT_RUN_G0_NOT_QUALIFIED",
            IMITATION="NOT_RUN",
            DEV_ADMISSION="NOT_RUN",
            TEST_CONFIRMATION="NOT_RUN",
            BACKUP="PENDING_FINAL_INVENTORY",
            EXIT="PENDING_EXTERNAL_WITNESS",
            private_updates=348,
            formal_updates=0,
            ppo_updates=0,
            ce=failed["metrics"]["ce"],
            top1=failed["metrics"]["top1"],
            report=REPORT.relative_to(ROOT).as_posix(),
            report_sha256=sha(REPORT),
            next_action="Manual review of the fixed private learnability gate; no automatic rerun",
        )
        ops.put("control/status.json", status)
        ops.put(
            "handoff/private_learnability_gate.json",
            dict(
                kind="MANUAL_PROTOCOL_REVIEW_REQUIRED",
                dispatch_allowed=False,
                automatic_extra_updates_allowed=False,
                scientific_thresholds_unchanged=True,
                actual=failed,
                diagnosis="qualification/overfit_diagnosis.json",
                limitation="Private endpoint not saved; no extra training recreated it.",
            ),
        )
        from scripts import role_learn_delivery as original
        from scripts.critic_binding import bind

        bound = bind(original, guard=ops.guard)
        archive = ops.PRIMARY / "delivery/control_evidence.tar.gz"
        manifest = ops.PRIMARY / "delivery/control_evidence_manifest.jsonl.gz"
        packed = bound.pack(ops.CONTROL, archive, manifest)
        for path in (archive, manifest):
            copy_verified(path, ops.BACKUP / "delivery" / path.name)
        verified = bound.verify_archive(
            ops.BACKUP / "delivery" / archive.name, ops.BACKUP / "delivery" / manifest.name
        )
        ops.put(
            "delivery/control_archive.json",
            dict(
                packed=packed,
                verified=verified,
                archive_sha256=sha(archive),
                manifest_sha256=sha(manifest),
            ),
        )
        inventory = []
        for path in sorted(ops.PRIMARY.rglob("*")):
            if not path.is_file():
                continue
            ops.guard()
            if path.is_symlink() or path.is_junction():
                raise ValueError("artifact link refused")
            other = ops.BACKUP / path.relative_to(ops.PRIMARY)
            digest = sha(path)
            checked(other, digest)
            if os.path.samestat(path.stat(), other.stat()):
                raise ValueError("artifact backup aliases primary")
            inventory.append(
                dict(
                    path=path.relative_to(ops.PRIMARY).as_posix(),
                    sha256=digest,
                    bytes=path.stat().st_size,
                )
            )
        ops.put(
            "delivery/final_inventory.json",
            dict(
                files=inventory,
                count=len(inventory),
                bytes=sum(r["bytes"] for r in inventory),
                excludes=["delivery/final_inventory.json", "control/seal.json"],
                backup_actual_drive="F",
                independent_files=True,
                per_file_sha256="PASS",
            ),
        )
        ops.put(
            "control/seal.json",
            dict(
                status="SEALED_G0_PRIVATE_LEARNABILITY_NOT_QUALIFIED",
                at=time.time(),
                dispatch_allowed=False,
                scientific_objective_complete=False,
                authority={k: ops.authority_sha(k) for k in ("manifest", "freeze", "status")},
                inventory_sha256=sha(ops.PRIMARY / "delivery/final_inventory.json"),
                writer_exit_claimed=False,
                scopes=[str(ops.CONTROL), str(SCOPE), str(OUTER)],
            ),
        )
        print(
            json.dumps(
                dict(
                    status="SEALED_G0_PRIVATE_LEARNABILITY_NOT_QUALIFIED",
                    files=len(inventory),
                    bytes=sum(r["bytes"] for r in inventory),
                )
            ),
            flush=True,
        )


def witness() -> None:
    roots = [ops.CONTROL, SCOPE, OUTER]
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in roots for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(roots, locks)
    checked(ops.BACKUP / "control/seal.json", sha(ops.PRIMARY / "control/seal.json"))
    proof["seal_sha256"] = sha(ops.PRIMARY / "control/seal.json")
    print(json.dumps(proof), flush=True)
    if proof["status"] != "PASS":
        raise ValueError("registered task process still lives")


if __name__ == "__main__":
    {"seal": seal, "witness": witness}[sys.argv[1]]()
