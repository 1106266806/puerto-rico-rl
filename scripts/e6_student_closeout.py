"""Seal a stopped E6 G0 gate and prepare explicit manual scientific handoff."""

# ruff: noqa: E402 -- explicit repository bootstrap.
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import checked, copy_verified, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_student_ops as ops

SCOPE = ops.CONTROL.parent / "e6_student_seal_20261108"


def seal():
    register(SCOPE)
    with controller_lock(SCOPE):
        ops.freeze_check()
        result = ops.get("qualification/parity/00.json")
        diagnosis = ops.get("diagnosis/intent_state_reproduction.json")
        if result["status"] != "TEACHER_STATE_SEMANTICS_UNRESOLVED":
            raise ValueError("this closeout only handles the actual failed first gate")
        if diagnosis["source_sha256"] != result["sha256"]:
            raise ValueError("diagnosis source differs")
        if ops.git("diff", "--name-only") or ops.git("diff", "--cached", "--name-only"):
            raise ValueError("tracked changes must be committed before sealing")
        report = ROOT / "reports/report241_E6_G0_INTENT_STATE_HANDOFF.md"
        for p in [report, ROOT / "scripts/e6_student_diagnose.py", Path(__file__)]:
            for root in [ops.PRIMARY, ops.BACKUP]:
                copy_verified(p, root / "delivery/source" / p.name)
        ops.put(
            "delivery/git.json",
            dict(
                commit=ops.git("rev-parse", "HEAD"),
                branch=ops.git("branch", "--show-current"),
                remote=ops.git("remote", "get-url", "origin"),
                ahead_behind=ops.git(
                    "rev-list", "--left-right", "--count", "HEAD...origin/codex/next-generation-ai"
                ),
            ),
        )
        ops.put(
            "control/status.json",
            dict(
                stage="SCIENTIFIC_REVIEW_REQUIRED",
                reason="TEACHER_CROSS_DECISION_INTENT",
                first_gate="FAIL",
                qualification_games_started=1,
                qualification_games_completed=0,
                qualification_semantic_comparisons=3,
                diagnostic_legacy_procedure_calls=4,
                g1_games=0,
                imitation_games=0,
                supervised_updates=0,
                ppo_updates=0,
                dev_games=0,
                test_games=0,
                dispatch_allowed=False,
                next_action="Manual Astra review of intent propagation; no auto restart",
                diagnosis="diagnosis/intent_state_reproduction.json",
                report="reports/" + report.name,
                report_sha256=sha(report),
            ),
        )
        request = dict(
            task=ops.TASK,
            kind="SCIENTIFIC_REVIEW_REQUIRED",
            issue="teacher_cross_decision_intent",
            original_failure_sha256=result["sha256"],
            report="reports/" + report.name,
            report_sha256=sha(report),
            dispatch_allowed=False,
            automatic_sol_repair_allowed=False,
            request="Review accepted/rejected teacher advice intent propagation before any restart.",
        )
        ops.put("handoff/astra_request.json", request)
        copy_verified(
            ops.PRIMARY / "handoff/astra_request.json",
            ops.CONTROL / "requests/teacher_cross_decision_intent/request.json",
        )
        # CONTROL is no longer being mutated by qualification/diagnostic writers.
        archive = ops.PRIMARY / "delivery/control_evidence.tar.gz"
        manifest = ops.PRIMARY / "delivery/control_evidence_manifest.jsonl.gz"
        from scripts import role_learn_delivery as old
        from scripts.critic_binding import bind

        bound = bind(old, guard=ops.guard)
        packed = bound.pack(ops.CONTROL, archive, manifest)
        for p in [archive, manifest]:
            copy_verified(p, ops.BACKUP / "delivery" / p.name)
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
        rows = []
        for path in sorted(ops.PRIMARY.rglob("*")):
            if not path.is_file():
                continue
            if path.is_symlink() or path.is_junction():
                raise ValueError("artifact link refused")
            name = path.relative_to(ops.PRIMARY)
            other = ops.BACKUP / name
            digest = sha(path)
            checked(other, digest)
            if os.path.samestat(path.stat(), other.stat()):
                raise ValueError("backup aliases source")
            rows.append(dict(path=name.as_posix(), sha256=digest, bytes=path.stat().st_size))
        ops.put(
            "delivery/final_inventory.json",
            dict(
                files=rows,
                count=len(rows),
                bytes=sum(x["bytes"] for x in rows),
                excludes=["delivery/final_inventory.json", "control/seal.json"],
            ),
        )
        ops.put(
            "control/seal.json",
            dict(
                status="SEALED_FOR_MANUAL_REVIEW",
                at=time.time(),
                scientific_objective_complete=False,
                dispatch_allowed=False,
                authority={k: ops.authority_sha(k) for k in ["manifest", "freeze", "status"]},
                inventory_sha256=sha(ops.PRIMARY / "delivery/final_inventory.json"),
                writer_exit_claimed=False,
                scopes=[str(ops.CONTROL), str(SCOPE)],
            ),
        )
        print(
            json.dumps(
                dict(
                    status="SEALED_FOR_MANUAL_REVIEW",
                    files=len(rows),
                    bytes=sum(x["bytes"] for x in rows),
                ),
                ensure_ascii=False,
            ),
            flush=True,
        )


def witness():
    """External caller must be unregistered and must exit after this read-only proof."""
    roots = [ops.CONTROL, SCOPE]
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in roots for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(roots, locks)
    checked(ops.BACKUP / "control/seal.json", sha(ops.PRIMARY / "control/seal.json"))
    proof["seal_sha256"] = sha(ops.PRIMARY / "control/seal.json")
    print(json.dumps(proof), flush=True)
    if proof["status"] != "PASS":
        raise ValueError("registered process still live")


if __name__ == "__main__":
    {"seal": seal, "witness": witness}[sys.argv[1]]()
