"""Seal completed critic artifacts; final writer exit is witnessed in a separate command."""

from __future__ import annotations

import gzip
import json
import os
import sys
import time
import types
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, copy_verified, encoded, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import critic_ops as ops

SCOPE = ops.CONTROL.parent / "critic_seal_20261108"


def scopes() -> list[Path]:
    """Include all scientific, qualification, maintenance, monitor and seal identities."""
    return [ops.CONTROL, SCOPE]


def git_identity() -> dict[str, str]:
    """Require the authorized branch and a committed worktree before sealing."""
    branch = ops.git("branch", "--show-current")
    remote = ops.git("remote", "get-url", "origin")
    if (
        branch != "codex/next-generation-ai"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ValueError("branch or remote identity changed")
    if ops.git("diff", "--name-only") or ops.git("diff", "--cached", "--name-only"):
        raise ValueError("tracked or staged work must be reviewed and committed first")
    return dict(
        branch=branch,
        remote=remote,
        commit=ops.git("rev-parse", "HEAD"),
        upstream=ops.git("rev-parse", "--abbrev-ref", "@{upstream}"),
        ahead_behind=ops.git("rev-list", "--left-right", "--count", "HEAD...@{upstream}"),
        status=ops.git("status", "--short"),
    )


def inventory() -> dict[str, Any]:
    """Hash every current artifact and its independent F replica, excluding this index."""
    relative = "delivery/final_inventory.jsonl.gz"
    target = ops.PRIMARY / relative
    if target.exists() or (ops.BACKUP / relative).exists():
        raise ValueError("preserve earlier final inventory")
    count = size = 0
    with gzip.open(target, "xb", compresslevel=1) as stream:
        for path in sorted(ops.PRIMARY.rglob("*")):
            if path.is_symlink() or path.is_junction():
                raise ValueError("artifact link refused")
            if not path.is_file() or path == target:
                continue
            ops.guard()
            other = ops.BACKUP / path.relative_to(ops.PRIMARY)
            before = path.stat()
            digest = sha(path)
            checked(other, digest)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("artifact changed during final inventory")
            if os.path.samestat(after, other.stat()):
                raise ValueError("artifact backup aliases primary")
            stream.write(
                encoded(
                    dict(
                        path=path.relative_to(ops.PRIMARY).as_posix(),
                        bytes=after.st_size,
                        sha256=digest,
                    )
                )
            )
            count += 1
            size += after.st_size
    copy_verified(target, ops.BACKUP / relative)
    result = dict(
        status="PASS",
        files=count,
        bytes=size,
        path=relative,
        sha256=sha(target),
        independent_files=True,
        physical_media_independence_claimed=False,
        excluded="this index, its following summary and final seal; index/summary hashes in seal",
    )
    ops.put("delivery/final_inventory_summary.json", result)
    return result


def seal() -> None:
    """Archive quiescent controls, bind late evidence and leave exit explicitly unclaimed."""
    register(SCOPE / "writer")
    with controller_lock(SCOPE):
        ops.guard()
        ops.freeze_check()
        if (ops.PRIMARY / "control/seal.json").exists():
            raise ValueError("already sealed")
        status = ops.get("control/status.json")
        if status["status"] != "DELIVERY_READY_FOR_EXTERNAL_WITNESS":
            raise ValueError("unexpected science/delivery phase")
        if (status["completed_updates"], status["dev_games"], status["new_samples"]) != (
            768,
            5408,
            1572864,
        ):
            raise ValueError("scientific budget mismatch")
        if ops.get("analysis/selection.json")["eligible"]:
            raise ValueError("unexpected TEST candidate")
        review = ops.get("delivery/saved_record_review.json")
        if review["status"] != "PASS" or review["new_games"] or review["new_updates"]:
            raise ValueError("independent saved-record review incomplete")
        for name in ("report_identity", "supplement_identity"):
            identity = ops.get(f"delivery/{name}.json")
            path = ops.ROOT / identity["path"]
            checked(path, identity["sha256"])
            for root in (ops.PRIMARY, ops.BACKUP):
                copy_verified(path, root / "delivery" / path.name)
        for relative in (
            "scripts/saved_large_bonus_audit.py",
            "scripts/saved_study_review.py",
            "scripts/seal_saved_study.py",
            "tests/training/test_saved_large_bonus_audit.py",
        ):
            for root in (ops.PRIMARY, ops.BACKUP):
                copy_verified(ops.ROOT / relative, root / "delivery/maintenance_source" / relative)
        git = git_identity()
        ops.put("delivery/final_git.json", git)
        ops.put(
            "control/status.json",
            {
                **status,
                "status": "SEALED_CONTENT_PENDING_EXTERNAL_EXIT",
                "supplement": ops.get("delivery/supplement_identity.json")["path"],
                "final_writer_self_exit_not_claimed": True,
            },
        )
        # Only CONTROL is archived. This writer and its live monitor use separate SCOPE.
        from scripts import role_learn_delivery as original

        def adapted(function: Any) -> Any:
            return types.FunctionType(function.__code__, {**vars(original), "guard": ops.guard})

        archive = ops.PRIMARY / "delivery/control_evidence.tar.gz"
        manifest = ops.PRIMARY / "delivery/control_evidence_manifest.jsonl.gz"
        packed = adapted(original.pack)(ops.CONTROL, archive, manifest)
        for path in (archive, manifest):
            copy_verified(path, ops.BACKUP / "delivery" / path.name)
        verified = adapted(original.verify_archive)(
            ops.BACKUP / "delivery" / archive.name, ops.BACKUP / "delivery" / manifest.name
        )
        ops.put(
            "delivery/control_archive.json",
            dict(
                status="PASS",
                packed=packed,
                verified=verified,
                archive_sha256=sha(archive),
                manifest_sha256=sha(manifest),
                scope=str(ops.CONTROL),
                live_seal_scope=str(SCOPE),
                seal_scope_and_final_writer_require_external_witness=True,
            ),
        )
        result = inventory()
        ops.freeze_check()
        ops.put(
            "control/seal.json",
            dict(
                status="SEALED",
                at=time.time(),
                task="EXPERT_POOL_CRITIC_SEPARATION_01",
                science_complete=True,
                content_verified=True,
                final_writer_exit_claimed=False,
                inventory=result,
                inventory_summary_sha256=sha(ops.PRIMARY / "delivery/final_inventory_summary.json"),
                git_sha256=sha(ops.PRIMARY / "delivery/final_git.json"),
                authority={
                    label: ops.authority_sha(label)
                    for label in ("manifest", "freeze", "night_plan", "status")
                },
                scopes=[str(path) for path in scopes()],
                external_proof="separate read-only witness command and host process exit receipt",
            ),
        )
        print(
            json.dumps(
                dict(
                    status="SEALED",
                    inventory=result,
                    commit=git["commit"],
                    final_writer_exit_claimed=False,
                )
            ),
            flush=True,
        )


def witness() -> None:
    """Write nothing; an exact registered surviving writer makes this check fail."""
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in scopes() for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(scopes(), locks)
    proof["seal_sha256"] = sha(ops.PRIMARY / "control/seal.json")
    checked(ops.BACKUP / "control/seal.json", proof["seal_sha256"])
    print(json.dumps(proof), flush=True)
    if proof["status"] != "PASS":
        raise ValueError("registered writer population still live")


if __name__ == "__main__":
    {"seal": seal, "witness": witness}[sys.argv[1]]()
