"""Immutable metadata for the authorized paired credit continuation; no Torch imports."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from experiment_ops.core import checked, encoded, io, publish, publish_bytes, read, sha

CONTROL = ROOT / "runs/engineering_validation/expert_pool_credit_followup_01"
PARENT = ROOT / "runs/engineering_validation/expert_pool_credit_01"
ID = "EXPERT_POOL_CREDIT_FOLLOWUP_01"
AUTOMATION = "credit"
THREAD = "01a18c8a-b7f9-7592-98f1-51228a2004f5"
EXPECTED = {
    "C0M": "dda8837e7e0591f12d9d57a3ac59959eb343b9189960096b72b93ae00976cb7e",
    "C1M": "b28c7fd5fbfe531c31da4b3271c9968a7198b4f971a4559742eea9ebae7800cf",
}


def manifest() -> Any:
    return read(CONTROL / "manifest.json")


def put(relative: Any, value: Any) -> Any:
    m = manifest()
    if time.time() >= m["window"]["writer_end"]:
        raise TimeoutError("followup writer cutoff")
    data = encoded(value)
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / relative, data)
    a, b = [io(Path(m[k]) / relative) for k in ("primary", "backup")]
    checked(b, sha(a))
    if os.path.samestat(a.stat(), b.stat()):
        raise ValueError("aliased replicas")
    return sha(a)


def get(relative: Any) -> Any:
    m = manifest()
    a, b = [Path(m[k]) / relative for k in ("primary", "backup")]
    if not io(a).exists() and not io(b).exists():
        return None
    checked(b, sha(a))
    return read(a)


def context(source: Any) -> Any:
    last = None
    for line in Path(source).open(encoding="utf-8"):
        row = json.loads(line)
        if row.get("type") == "turn_context":
            last = row
    if last is None or (last["payload"].get("model"), last["payload"].get("effort")) != (
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("actual Sol/xhigh context required")
    return dict(
        source=str(source),
        timestamp=last["timestamp"],
        **{k: last["payload"].get(k) for k in ("model", "effort", "turn_id", "service_tier")},
    )


def prepare(source: Any) -> Any:
    from experiment_ops.native import verify_exit

    ctx = context(source)
    old = read(PARENT / "manifest.json")
    proof = verify_exit(
        [PARENT],
        [dict(path=str(PARENT / "controller.lock"), sha256=sha(PARENT / "controller.lock"))],
    )
    if proof["status"] != "PASS":
        raise ValueError("parent processes remain")
    seal = read(Path(old["primary"]) / "control/delivery_seal01.json")
    checked(
        Path(old["backup"]) / "control/delivery_seal01.json",
        sha(Path(old["primary"]) / "control/delivery_seal01.json"),
    )
    if seal["status"] != "SEALED":
        raise ValueError("parent not sealed")
    sources = {}
    for group, digest in EXPECTED.items():
        relative = f"runs/{group}/receipts/0064.json"
        row = read(Path(old["primary"]) / relative)
        checked(Path(old["backup"]) / relative, sha(Path(old["primary"]) / relative))
        if row["checkpoint_sha256"] != digest or row["updates"] != 64 or row["samples"] != 131072:
            raise ValueError("parent checkpoint identity")
        for key in ("primary", "backup"):
            checked(Path(old[key]) / row["checkpoint"], digest)
        sources[group] = row

    def cutoff(hour: Any, minute: Any) -> Any:
        return datetime.fromisoformat(f"2026-11-02T{hour:02}:{minute:02}:00+08:00").timestamp()

    m = dict(
        protocol=ID,
        thread_id=THREAD,
        created_at=time.time(),
        context=ctx,
        primary=f"D:/PuertoRicoArtifacts/{ID}",
        backup=f"C:/Users/Lenovo/PuertoRicoArtifactBackup/{ID}",
        parent=str(PARENT),
        parent_manifest_sha256=sha(PARENT / "manifest.json"),
        parent_seal_sha256=sha(Path(old["primary"]) / "control/delivery_seal01.json"),
        sources=sources,
        experts=old["experts"],
        expert_backup=old["expert_backup"],
        seed_root=9500000,
        authorization_sha256=sha(
            ROOT / "prompts/prompt149_EXPERT_POOL_CREDIT_FOLLOWUP_IMPLEMENTATION.md"
        ),
        review_sha256=sha(
            ROOT / "reports/report201_EXPERT_POOL_CREDIT_ASTRA_REVIEW_AND_NEXT_PLAN.md"
        ),
        window=dict(
            engineering_end=cutoff(7, 0),
            compute_end=cutoff(7, 30),
            report_end=cutoff(8, 0),
            writer_end=cutoff(8, 10),
            verify_end=cutoff(8, 20),
            hard_end=cutoff(8, 30),
        ),
    )
    publish(CONTROL / "manifest.json", m)
    put("control/manifest.json", m)
    put("control/parent_exit_precheck.json", proof)
    put(
        "control/inherited_history00.json",
        read(Path(old["primary"]) / "control/inherited_history05.json"),
    )
    print(dict(status="REGISTERED", manifest_sha256=sha(CONTROL / "manifest.json"), context=ctx))


def freeze() -> Any:
    from scripts.credit_ops import check_freeze as old_check

    old_check()
    tracked = subprocess.check_output(
        ["git", "diff", "HEAD", "--stat"], cwd=ROOT, text=True
    ).strip()
    if tracked:
        raise ValueError("uncommitted execution source")
    names = subprocess.check_output(
        ["git", "ls-files", "*.py", "*.md", "*.toml"], cwd=ROOT, text=True
    ).splitlines()
    selected = [
        n
        for n in names
        if n.startswith(("src/", "experiment_ops/"))
        or n.startswith("scripts/")
        or "credit-followup" in n
        or "prompt149" in n
    ]
    value = dict(
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        manifest_sha256=sha(CONTROL / "manifest.json"),
        files={n: sha(ROOT / n) for n in selected},
    )
    publish(CONTROL / "execution.json", value)
    put("control/execution.json", value)


def check_freeze() -> Any:
    e = read(CONTROL / "execution.json")
    checked(CONTROL / "manifest.json", e["manifest_sha256"])
    for name, digest in e["files"].items():
        checked(ROOT / name, digest)
    return e


def trigger_check() -> Any:
    h = read(CONTROL / "heartbeat_trigger.json")
    m = manifest()
    if (
        h.get("manifest_sha256"),
        h.get("thread_id"),
        h.get("automation_id"),
        h.get("origin"),
        h.get("model"),
        h.get("effort"),
    ) != (
        sha(CONTROL / "manifest.json"),
        THREAD,
        AUTOMATION,
        "scheduled_heartbeat",
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("genuine trigger binding")
    matched = None
    for line in Path(h["source"]).open(encoding="utf-8"):
        row = json.loads(line)
        if row.get("type") == "turn_context" and row["payload"].get("turn_id") == h["turn_id"]:
            matched = row
    if (
        not matched
        or matched["timestamp"] != h["context_timestamp"]
        or (matched["payload"].get("model"), matched["payload"].get("effort"))
        != ("gpt-6.1-sol", "xhigh")
    ):
        raise ValueError("trigger context missing")
    if (
        datetime.fromisoformat(matched["timestamp"].replace("Z", "+00:00")).timestamp()
        < m["created_at"]
    ):
        raise ValueError("trigger predates task")
    return h


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["prepare", "freeze"])
    p.add_argument("--context")
    a = p.parse_args()
    prepare(a.context) if a.mode == "prepare" else freeze()
