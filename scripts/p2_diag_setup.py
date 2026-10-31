"""Freeze qualified sources; admission requires a genuine scheduled heartbeat receipt."""

# ruff: noqa: E402 -- repository bootstrap.
from __future__ import annotations

import argparse
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, publish, read, sha

from scripts.p2_diag import CONTROL, manifest, put
from scripts.p2_diag_monitor import audit


def freeze():
    m = manifest()
    if subprocess.check_output(["git", "diff", "HEAD", "--name-only"], cwd=ROOT).strip():
        raise ValueError("tracked execution sources are not committed")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    parent = read(ROOT / "runs/engineering_validation/expert_pool_p2_01/execution.json")
    files = dict(parent["files"])
    for name, fingerprint in files.items():
        checked(ROOT / name, fingerprint)
    for pattern in (
        "scripts/p2_diag*.py",
        "tests/training/test_p2_diag.py",
        "docs/expert-pool-p2-diag-protocol.md",
        "prompts/prompt141*.md",
    ):
        for file in ROOT.glob(pattern):
            files[str(file.relative_to(ROOT)).replace("\\", "/")] = sha(file)
    tests = CONTROL / "qualification/contracts06.xml"
    suites = ET.parse(tests).getroot()
    if any(
        int(s.attrib.get(k, 0)) for s in suites.iter("testsuite") for k in ("failures", "errors")
    ):
        raise ValueError("contract qualification failed")
    passed = sum(int(s.attrib.get("tests", 0)) for s in suites.iter("testsuite"))
    if passed != 32:
        raise ValueError("contract count mismatch")
    rehearsal = Path(m["primary"]) / "qualification/native_rehearsal04.json"
    if read(rehearsal)["status"] != "PASS":
        raise ValueError("native rehearsal not passed")
    fault = Path(m["primary"]) / "qualification/monitor_failure_rehearsal01.json"
    if read(fault)["status"] != "PASS":
        raise ValueError("real monitor failure not passed")
    real_entries = {}
    for name in ("final_A", "final_B_init"):
        root = CONTROL / "qualification03" / name
        row = read(root / "monitor_result.json")
        if row["status"] != "PASS" or row["result"]["exit_code"] != 0:
            raise ValueError("final real diagnostic entry failed")
        real_entries[name] = dict(
            witness_sha256=sha(root / "monitor_result.json"), audit=audit(root)
        )
    experts = read(Path(m["experts"]) / "control/expert_manifest.json")
    expert_sha = sha(Path(m["experts"]) / "control/expert_manifest.json")
    if expert_sha != "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd":
        raise ValueError("expert identity changed")
    for root in (m["experts"], m["expert_backup"]):
        for name, fingerprint in experts["files"].items():
            checked(Path(root) / name, fingerprint)
    for arm in "AB":
        cold = Path(m["primary"]) / f"qualification03/cold_{arm}_restored.json"
        if read(cold)["status"] != "PASS":
            raise ValueError("cold restoration not passed")
        checked(Path(m["backup"]) / f"qualification03/cold_{arm}_restored.json", sha(cold))
    config_path = Path("C:/Users/Lenovo/.codex/automations/p2-960/automation.toml")
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if config["status"] != "ACTIVE" or config["target_thread_id"] != m["thread_id"]:
        raise ValueError("heartbeat is not active in this thread")
    put(
        m,
        "control/heartbeat_configuration.json",
        dict(
            id=config["id"],
            status=config["status"],
            target_thread_id=config["target_thread_id"],
            rrule=config["rrule"],
            sha256=sha(config_path),
            manual_readonly_check="PASS",
            scheduled_trigger="PENDING",
            notification_guarantee="UNVERIFIED",
        ),
    )
    inherited = read(
        ROOT / "runs/engineering_validation/expert_pool_p2_01/revision05/inherited_history13.json"
    )
    attempts = dict(inherited["attempts_by_issue"])
    attempts.update(
        windows_temp_access=attempts["windows_temp_access"] + 1,
        sandbox_hardlink_permission=1,
        dispatch_transport=attempts["dispatch_transport"] + 1,
        diagnostic_behavior_replay_adapter=2,
        qualification_namespace_binding=attempts["qualification_namespace_binding"] + 1,
        outer_monitor_final_flush_loss=attempts["outer_monitor_final_flush_loss"] + 1,
    )
    put(
        m,
        "control/inherited_history01.json",
        dict(
            parent=inherited,
            attempts_by_issue=attempts,
            status="INHERITED_NO_RESET",
            resource_envelope_remains=10,
            qualifications=(
                "Failed contexts and old raw receipts retained; no production attempts yet"
            ),
            repair_seconds_lower_bound=time.time() - m["created_at"],
        ),
    )
    execution = dict(
        protocol=m["protocol"],
        manifest_sha256=sha(CONTROL / "manifest.json"),
        commit=commit,
        files=files,
        phase="DIAGNOSTIC_ONLY",
        controller="scripts/p2_diag_controller.py",
        extension="requires genuine diagnostic gate, separate full-state qualification and budget",
    )
    publish(CONTROL / "execution.json", execution)
    put(m, "control/execution.json", execution)
    for name in files:
        if name.startswith("scripts/p2_diag") or name.startswith("tests/training/test_p2_diag"):
            for root in (m["primary"], m["backup"]):
                copy_verified(ROOT / name, Path(root) / "source" / name)
    ready = dict(
        status="ENGINEERING_QUALIFIED_WAITING_REAL_TRIGGER",
        execution_sha256=sha(CONTROL / "execution.json"),
        tests=passed,
        tests_sha256=sha(tests),
        native_rehearsal_sha256=sha(rehearsal),
        real_monitor_failure_sha256=sha(fault),
        real_entries=real_entries,
        frozen_parent_files_unchanged=len(parent["files"]),
        expert_manifest_sha256=expert_sha,
        qualification_inheritance=(
            "Unchanged P2 encoding/hidden-information/type fidelity "
            "and adapter behavior; original evidence retained"
        ),
        startup_diagnostic_available_bytes=8 * 2**30,
        training_requirement_unchanged=10.2 * 2**30,
    )
    publish(CONTROL / "qualification_ready.json", ready)
    put(m, "control/qualification_ready.json", ready)
    print(ready["status"], flush=True)


def admit():
    m = manifest()
    trigger = read(CONTROL / "heartbeat_trigger.json")
    if (
        trigger["manifest_sha256"],
        trigger["thread_id"],
        trigger["automation_id"],
        trigger["origin"],
        trigger["model"],
        trigger["effort"],
    ) != (
        sha(CONTROL / "manifest.json"),
        m["thread_id"],
        "p2-960",
        "scheduled_heartbeat",
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("invalid real heartbeat trigger")
    if not trigger.get("turn_id") or not trigger.get("context_timestamp"):
        raise ValueError("missing actual context evidence")
    if time.time() >= m["window"]["compute_end"] - 420:
        raise TimeoutError("admission too late")
    execution = read(CONTROL / "execution.json")
    for name, fingerprint in execution["files"].items():
        checked(ROOT / name, fingerprint)
    ready = read(CONTROL / "qualification_ready.json")
    if ready["execution_sha256"] != sha(CONTROL / "execution.json"):
        raise ValueError("qualification identity differs")
    value = dict(
        status="PASS",
        scope="960 fixed diagnostic games only",
        execution_sha256=sha(CONTROL / "execution.json"),
        qualification_sha256=sha(CONTROL / "qualification_ready.json"),
        heartbeat_sha256=sha(CONTROL / "heartbeat_trigger.json"),
        at=time.time(),
        training_admitted=False,
    )
    publish(CONTROL / "production_admission.json", value)
    put(m, "control/production_admission.json", value)
    print("DIAGNOSTIC_ADMITTED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["freeze", "admit"])
    args = parser.parse_args()
    freeze() if args.mode == "freeze" else admit()
