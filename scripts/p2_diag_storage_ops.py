# ruff: noqa: E402 -- explicit repository and versioned factory imports.
"""Explicit storage revision, immutable inheritance and qualification gates."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, io, publish, read, sha

from scripts import p2_diag as legacy

CONTROL = legacy.CONTROL / "storage_v2"


def both(m, relative):
    a, b = (Path(m[k]) / relative for k in ("primary", "backup"))
    checked(b, sha(a))
    if os.path.samestat(io(a).stat(), io(b).stat()):
        raise ValueError("aliased backup")
    return read(a)


def prepare():
    from puerto_rico.rl.expert_pool_storage_v2 import BEHAVIOR, fingerprint

    parent = legacy.manifest()
    # Prior scientific records remain immutable. Authorization is this new Prompt.
    old = read(legacy.CONTROL / "execution.json")
    for name, digest in old["files"].items():
        checked(ROOT / name, digest)
    review = legacy.CONTROL / "astra_review_resolution01.json"
    checked(review, "36d35cabce1d7ced950f093b42ec19280071ceefa3752d00b5a23635a016728c")
    value = dict(
        behavior=BEHAVIOR,
        implementation_sha256=fingerprint(),
        parent_manifest_sha256=sha(legacy.CONTROL / "manifest.json"),
        parent_execution_sha256=sha(legacy.CONTROL / "execution.json"),
        parent_closed_sha256=sha(legacy.CONTROL / "operational/revision01/controller_closed.json"),
        parent_block_sha256=sha(legacy.CONTROL / "scientific_review_required01.json"),
        review_sha256=sha(review),
        report_sha256=sha(ROOT / "reports/report192_EXPERT_POOL_P2_DIAG_STORAGE_ASTRA_DECISION.md"),
        authorization_sha256=sha(ROOT / "prompts/prompt143_EXPERT_POOL_P2_STORAGE_CONTINUATION.md"),
        primary=parent["primary"] + "/revisions/storage_int_v2",
        backup=parent["backup"] + "/revisions/storage_int_v2",
        window=parent["window"],
        original_expert_sha256=sha(Path(parent["experts"]) / "control/expert_manifest.json"),
        lineage="old experts steps0-131072; storage-v2 experts only in qualified continuation",
        identity=dict(
            model="gpt-6.1-sol", effort="xhigh", turn_id="01a19356-3d33-7d00-b51f-14be14457907"
        ),
    )
    publish(CONTROL / "revision_final.json", value)
    legacy.put(value, "control/revision_final.json", value)
    history_path = Path(parent["primary"]) / "control/inherited_history02.json"
    legacy.put(
        value,
        "control/inherited_history03.json",
        dict(
            parent_sha256=sha(history_path),
            inherited=read(history_path),
            new_restarts=[],
            resource_envelope=10,
            storage_negative_observations=3,
            no_reset=True,
        ),
    )
    print("REVISION_REGISTERED_NOT_ADMITTED", flush=True)


def read_block(m, condition, table, index):
    unit = f"{condition}/{table}/{index:02}"
    inherited = Path(m["primary"]) / f"inheritance/{unit}.json"
    if io(inherited).exists():
        mapping = both(m, f"inheritance/{unit}.json")
        revision = read(CONTROL / "revision_final.json")
        if (
            mapping["target_behavior"],
            mapping["implementation_sha256"],
            mapping["revision_sha256"],
        ) != (
            revision["behavior"],
            revision["implementation_sha256"],
            sha(CONTROL / "revision_final.json"),
        ):
            raise ValueError("inheritance behavior mismatch")
        proof = both(m, "control/inheritance_proof.json")
        if (
            proof["games"],
            proof["storage_decisions"],
            proof["multidigit"],
            len(proof["units"]),
        ) != (592, 1684, 0, 148):
            raise ValueError("inheritance proof domain incomplete")
        if proof["revision_sha256"] != sha(CONTROL / "revision_final.json"):
            raise ValueError("inheritance proof revision conflict")
        ready_path = CONTROL / "qualification_ready.json"
        if (
            ready_path.exists()
            and read(ready_path)["inheritance_proof_sha256"] != mapping["proof_sha256"]
        ):
            raise ValueError("inheritance proof differs from qualified proof")
        if mapping["proof_sha256"] != sha(Path(m["primary"]) / "control/inheritance_proof.json"):
            raise ValueError("inheritance proof conflict")
        item = next(x for x in proof["units"] if x["unit"] == unit)
        old = legacy.manifest()
        row, receipt = legacy.read_block(old, condition, table, index)
        if (
            receipt["sha256"] != item["payload_sha256"]
            or mapping["source_payload_sha256"] != receipt["sha256"]
        ):
            raise ValueError("inherited source SHA mismatch")
        checked(
            Path(old["primary"]) / f"eval/{unit}.receipt.json", mapping["source_receipt_sha256"]
        )
        return row, receipt
    row, receipt = legacy.read_block(m, condition, table, index)
    if (row.get("behavior"), row.get("implementation_sha256")) != (
        m["behavior"],
        m["implementation_sha256"],
    ):
        raise ValueError("new payload behavior identity differs")
    return row, receipt


def inherit():
    from scripts.p2_diag_storage_eval import manifest

    m = manifest()
    old_scan = both(m, "qualification/legacy_scan.json")
    new_scan = both(m, "qualification/revised_scan.json")
    if (
        old_scan != new_scan
        or old_scan["games"] != 592
        or old_scan["storage_decisions"] != 1684
        or old_scan["multidigit"] != 0
    ):
        raise ValueError("complete path equivalence not proven")
    proof_sha = legacy.put(
        m,
        "control/inheritance_proof.json",
        dict(
            **old_scan,
            legacy_scan_sha256=sha(Path(m["primary"]) / "qualification/legacy_scan.json"),
            revised_scan_sha256=sha(Path(m["primary"]) / "qualification/revised_scan.json"),
            revision_sha256=sha(CONTROL / "revision_final.json"),
        ),
    )
    for item in old_scan["units"]:
        legacy.put(
            m,
            f"inheritance/{item['unit']}.json",
            dict(
                kind="legacy_payload_reused_by_path_equivalence",
                target_behavior=m["behavior"],
                implementation_sha256=m["implementation_sha256"],
                revision_sha256=sha(CONTROL / "revision_final.json"),
                proof_sha256=proof_sha,
                source_payload_sha256=item["payload_sha256"],
                source_receipt_sha256=item["receipt_sha256"],
            ),
        )
    print("148_BLOCKS_MAPPED", flush=True)


def check_freeze(admitted=False):
    execution = read(CONTROL / "execution.json")
    for name, digest in execution["files"].items():
        checked(ROOT / name, digest)
    checked(CONTROL / "revision_final.json", execution["revision_sha256"])
    if admitted:
        a = read(CONTROL / "production_admission.json")
        if a["execution_sha256"] != sha(CONTROL / "execution.json") or a["status"] != "PASS":
            raise ValueError("revised admission conflict")
        checked(legacy.CONTROL / "heartbeat_trigger.json", a["heartbeat_sha256"])
        checked(CONTROL / "qualification_ready.json", a["qualification_sha256"])
    return execution


def freeze():
    import tomllib

    from scripts.p2_diag_monitor import audit
    from scripts.p2_diag_storage_eval import manifest

    m = manifest()
    config_path = Path("C:/Users/Lenovo/.codex/automations/p2-960/automation.toml")
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if (config["status"], config["target_thread_id"], config["rrule"]) != (
        "ACTIVE",
        m["thread_id"],
        "FREQ=MINUTELY;INTERVAL=30",
    ):
        raise ValueError("existing heartbeat not active in this thread")
    # No unconditional checks: enumerate actual passed contracts and native entries.
    import xml.etree.ElementTree as ET

    xml = CONTROL / "qualification/contracts_final03.xml"
    suites = ET.parse(xml).getroot()
    for s in suites.iter("testsuite"):
        if int(s.get("failures", 0)) or int(s.get("errors", 0)) or int(s.get("skipped", 0)):
            raise ValueError("storage contracts incomplete")
    tests = sum(int(s.get("tests", 0)) for s in suites.iter("testsuite"))
    if tests != 21:
        raise ValueError("storage qualification tests missing")
    entries = {}
    names = [
        "oracle",
        "legacy_scan",
        "revised_scan",
        "deep_legacy",
        "deep_revised",
        "A_export",
        "A_restore",
        "B_export",
        "B_restore",
        "failed_block",
        "Random",
        "E6",
        "A_argmax",
        "shipping_legacy",
        "shipping_revised",
    ]
    for name in names:
        root = CONTROL / "qualification" / name
        r = read(root / "monitor_result.json")
        if r["status"] != "PASS" or r["result"]["exit_code"] != 0:
            raise ValueError("real qualification not passed: " + name)
        entries[name] = dict(sha256=sha(root / "monitor_result.json"), witness=audit(root))
    if both(m, "qualification/deep_legacy.json") != both(m, "qualification/deep_revised.json"):
        raise ValueError("full VM equivalence failed")
    if both(m, "qualification/shipping_legacy.json") != both(
        m, "qualification/shipping_revised.json"
    ):
        raise ValueError("shipping behavior changed outside reviewed scope")
    for arm in "AB":
        if both(m, f"qualification/cold_{arm}_restored.json")["status"] != "PASS":
            raise ValueError("cold recovery failed")
    proof = both(m, "control/inheritance_proof.json")
    if len(proof["units"]) != 148:
        raise ValueError("inheritance incomplete")
    parent = read(legacy.CONTROL / "execution.json")
    for name, digest in parent["files"].items():
        checked(ROOT / name, digest)
    original = legacy.manifest()
    asset_manifest = read(Path(original["experts"]) / "control/expert_manifest.json")
    for key in ("experts", "expert_backup"):
        for name, digest in asset_manifest["files"].items():
            checked(Path(original[key]) / name, digest)
    for item in original["checkpoints"].values():
        for key in ("primary", "backup"):
            checked(Path(original[key]) / item["copy"], item["sha256"])
    files = dict(parent["files"])
    for pattern in (
        "scripts/p2_diag_storage*.py",
        "src/puerto_rico/rl/expert_pool_storage_v2.py",
        "tests/training/test_p2_storage_v2.py",
        "docs/expert-pool-storage-v2.md",
        "prompts/prompt143_*.md",
    ):
        for file in ROOT.glob(pattern):
            files[file.relative_to(ROOT).as_posix()] = sha(file)
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    for name in files:
        if name.startswith("runs/"):
            continue
        if name not in tracked:
            raise ValueError("uncommitted execution source: " + name)
        blob = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=ROOT)
        if blob.replace(b"\r\n", b"\n") != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("HEAD differs from execution source: " + name)
    execution = dict(
        files=files,
        revision_sha256=sha(CONTROL / "revision_final.json"),
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    )
    publish(CONTROL / "execution.json", execution)
    legacy.put(m, "control/execution.json", execution)
    for name in files:
        if "storage" in name:
            for root in (m["primary"], m["backup"]):
                copy_verified(ROOT / name, Path(root) / "source" / name)
    ready = dict(
        status="PASS",
        tests=tests,
        tests_sha256=sha(xml),
        entries=entries,
        execution_sha256=sha(CONTROL / "execution.json"),
        inherited_blocks=148,
        inheritance_proof_sha256=sha(Path(m["primary"]) / "control/inheritance_proof.json"),
        heartbeat_configuration_sha256=sha(config_path),
        unchanged_qualification=(
            "Original monitor, native fault, masks and model paths: "
            "original 664 files verified unchanged"
        ),
    )
    publish(CONTROL / "qualification_ready.json", ready)
    legacy.put(m, "control/qualification_ready.json", ready)


def admit():
    from scripts.p2_diag_storage_eval import manifest

    m = manifest()
    check_freeze()
    trigger = read(legacy.CONTROL / "heartbeat_trigger.json")
    if (trigger["model"], trigger["effort"], trigger["origin"], trigger["automation_id"]) != (
        "gpt-6.1-sol",
        "xhigh",
        "scheduled_heartbeat",
        "p2-960",
    ):
        raise ValueError("invalid real trigger")
    if trigger["manifest_sha256"] != sha(legacy.CONTROL / "manifest.json"):
        raise ValueError("trigger source conflict")
    binding = dict(
        status="PASS",
        revision_sha256=sha(CONTROL / "revision_final.json"),
        execution_sha256=sha(CONTROL / "execution.json"),
        qualification_sha256=sha(CONTROL / "qualification_ready.json"),
        heartbeat_sha256=sha(legacy.CONTROL / "heartbeat_trigger.json"),
        at=time.time(),
        source_trigger_preserved=True,
        training_admitted=False,
    )
    publish(CONTROL / "production_admission.json", binding)
    legacy.put(m, "control/production_admission.json", binding)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["prepare", "inherit", "freeze", "admit"])
    a = p.parse_args()
    globals()[a.mode]()
