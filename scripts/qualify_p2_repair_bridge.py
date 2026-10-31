"""Actual P2 request/claim/duplicate-repair/commit/cold-loader fault qualification."""

from __future__ import annotations

import gc
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha  # noqa: E402
from experiment_ops.native import register, verify_exit  # noqa: E402

from puerto_rico.rl.expert_pool_p2 import seed  # noqa: E402
from puerto_rico.rl.expert_pool_p2_train import Trainer  # noqa: E402
from scripts.expert_pool_p2 import context, latest, load, progress_latest, repair_duplicate  # noqa: E402
from scripts.qualify_expert_pool_p2 import equal  # noqa: E402

CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_01"
DIRECTORY = CONTROL / "revision03/repair_bridge04"
RUN = "A_qualification_0"


def fixture() -> dict:
    m = context("qualification")
    return {
        **m,
        "domain_namespace": "qualification/repair_bridge04",
        "primary": str(Path(m["primary"]) / "qualification/repair_bridge04"),
        "backup": str(Path(m["backup"]) / "qualification/repair_bridge04"),
    }


def actual_context() -> dict:
    path = Path(
        "C:/Users/Lenovo/.codex/sessions/2026/10/30/rollout-2026-10-30T20-19-54-01a18c8a-b7f9-7592-98f1-51228a2004f5_01a18cc0-9651-7f22-9e7d-525b30bb8a4f.jsonl"
    )
    row = None
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if '"type":"turn_context"' in line:
                row = json.loads(line)
    if row is None or (row["payload"]["model"], row["payload"]["effort"]) != (
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("actual Sol/xhigh context is required")
    return {
        "model": row["payload"]["model"],
        "effort": row["payload"]["effort"],
        "turn_id": row["payload"]["turn_id"],
        "timestamp": row["timestamp"],
        "source": str(path),
    }


class ControlledStop(MemoryError):
    """Stop at a real consistent sampling barrier, without any optimizer update."""


def main() -> None:
    phase = sys.argv[1]
    m = fixture()
    roots = [Path(m[k]) for k in ("primary", "backup")]
    if phase == "initialize":
        register(DIRECTORY / "initialize")
        original = Path(context("qualification")["primary"]) / "qualification/final_entry03"
        relative = f"runs/{RUN}/receipts/0000.json"
        row = read(original / relative)
        assert row["updates"] == row["samples"] == 0
        for root in roots:
            for name in (relative, row["checkpoint"]):
                copy_verified(original / name, root / name)
        publish(
            DIRECTORY / "plan.json",
            {
                "scope": "P2_G4_REAL_CHECKPOINT_FAULT_ONLY",
                "window": m["window"],
                "manifest_sha256": sha(CONTROL / "manifest.json"),
                "relative": row["checkpoint"],
                "expected_sha256": row["checkpoint_sha256"],
                "source_receipt_sha256": sha(original / relative),
                "fault_seed": seed("fault", "repair_bridge04"),
                "reference_engineering_seed": "rev02_full03",
                "checkpoint_copied_unchanged": True,
                "pilot": 0,
                "formal": 0,
            },
        )
        (roots[1] / row["checkpoint"]).write_bytes(
            b"controlled damaged P2 qualification checkpoint\n"
        )
        publish(
            DIRECTORY / "injected.json",
            {"damaged_sha256": sha(roots[1] / row["checkpoint"]), "at": time.time()},
        )
    elif phase in ("diagnose", "repair"):
        plan = read(DIRECTORY / "plan.json")
        directory = CONTROL / f"agent_requests/rev03_bridge04_{phase}_01"
        request = read(directory / "request.json")
        checked(DIRECTORY / "plan.json", request["plan_sha256"])
        assert request["role"] == phase and request["stage"] == "qualification_repair"
        publish(
            directory / "claim.json",
            {
                "request_sha256": sha(directory / "request.json"),
                "context": actual_context(),
                "at": time.time(),
            },
        )
        checked(roots[0] / plan["relative"], plan["expected_sha256"])
        if phase == "diagnose":
            try:
                latest(m, RUN)
            except Exception as error:
                assert (
                    sha(roots[1] / plan["relative"])
                    == read(DIRECTORY / "injected.json")["damaged_sha256"]
                )
                failure = repr(error)
            else:
                raise AssertionError("damaged checkpoint was accepted")
            exited = verify_exit([DIRECTORY / "initialize"], [])
            assert exited["status"] == "PASS"
            response = {
                "status": "DIAGNOSED",
                "issue_id": "recovery_evidence_serialization",
                "reason": (
                    "one registered qualification checkpoint duplicate is corrupt; "
                    "trusted primary is intact"
                ),
                "observed_failure": failure,
                "original_writer_exited": exited,
            }
        else:
            repair_duplicate(m, plan["relative"], plan["expected_sha256"])
            row = latest(m, RUN)
            assert row["updates"] == row["samples"] == 0
            payload = load(m, row, backup=True)
            assert len(payload["workers"]) == 2 and all(
                len(w["lanes"]) == 2 for w in payload["workers"]
            )
            del payload
            quarantine = (roots[1] / plan["relative"]).with_name(
                Path(plan["relative"]).name
                + ".damaged_"
                + read(DIRECTORY / "injected.json")["damaged_sha256"]
            )
            assert quarantine.is_file()
            response = {
                "status": "REPAIRED",
                "both_copies_verified": True,
                "damaged_evidence_retained": True,
                "updates": row["updates"],
                "samples": row["samples"],
                "checkpoint_sha256": row["checkpoint_sha256"],
                "commit_before_repair": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
            }
            publish(DIRECTORY / "verified_before_commit.json", response)
        publish(
            directory / "response.json",
            {
                **response,
                "request_sha256": sha(directory / "request.json"),
                "claim_sha256": sha(directory / "claim.json"),
                "context": actual_context(),
                "at": time.time(),
            },
        )
    elif phase == "restore":
        before = read(DIRECTORY / "verified_before_commit.json")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        assert commit != before["commit_before_repair"]
        assert not subprocess.check_output(["git", "diff", "HEAD", "--name-only"])
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", before["commit_before_repair"], commit],
            check=True,
        )
        row = latest(m, RUN)
        saved = load(m, row, backup=True)
        trainer = Trainer(
            "A", seed("engineering", "rev02_full03", "A"), Path(m["expert_backup"]), saved=saved
        )
        del saved
        gc.collect()

        def stop(location: str, index: int) -> None:
            if location == "collection" and index == 137:
                raise ControlledStop("actual repaired-checkpoint cold-loader barrier")

        try:
            try:
                trainer.unit(Deadline(m["window"]["compute_end"] - 120, 600), interrupt=stop)
            except ControlledStop:
                assert (
                    trainer.optimizer_step_calls == trainer.updates == 0
                    and len(trainer.partial) == 137
                )
            else:
                raise AssertionError("sampling-only barrier stop not reached")
            source = context("qualification")
            reference = {
                **source,
                "primary": str(Path(source["primary"]) / "qualification/rev03_full02/collection"),
                "backup": str(Path(source["backup"]) / "qualification/rev03_full02/collection"),
            }
            expected = load(reference, progress_latest(reference, "A"), backup=True)
            equal(trainer.snapshot(), expected)
            publish(
                DIRECTORY / "restored_after_commit.json",
                {
                    "status": "PASS",
                    "full_state_equal": True,
                    "partial_barriers": 137,
                    "learner_transitions": 548,
                    "optimizer_steps": 0,
                    "updates": 0,
                    "source_checkpoint_sha256": row["checkpoint_sha256"],
                    "commit": commit,
                    "verified_before_commit_sha256": sha(DIRECTORY / "verified_before_commit.json"),
                    "tolerance": {"atol": 1e-5, "rtol": 1e-5},
                    "resources": trainer.resources.check(),
                },
            )
        finally:
            trainer.close()
    else:
        raise ValueError("unknown repair bridge phase")


if __name__ == "__main__":
    main()
