"""Bind preparation evidence and immutable sources to an ordinary local commit."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, copy_verified, encoded, publish, read, sha
from experiment_ops.native import register
from experiment_ops.revision import actual_context


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    o = Path(
        os.environ.get(
            "FINITE_SEARCH_EVIDENCE", str(root / "runs/engineering_validation/f21_finite_search01")
        )
    )
    register(o / "preparation")
    spec = read(o / "specification.json")
    old = read(checked(Path(spec["parent_manifest"]), spec["parent_manifest_sha256"]))
    prepared = read(o / "input_preparation.json")
    sources = dict(old["source_hashes"])
    additions = list((root / "finite_search").glob("*.py")) + [
        root / "tests/operations/test_finite_search.py",
        root / "docs/f21-finite-search-protocol.md",
        Path(read(o / "prompt_final_receipt.json")["path"]),
    ]
    for p in additions:
        p = Path(str(p).removeprefix("\\\\?\\"))
        relative = str(p.resolve().relative_to(root.resolve())).replace("\\", "/")
        sources[relative] = sha(p)
    for n, h in sources.items():
        checked(root / n, h)
    head = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, timeout=30).decode().strip()
    )
    for n, h in sources.items():
        blob = subprocess.check_output(["git", "show", head + ":" + n], cwd=root, timeout=30)
        if hashlib.sha256(blob).hexdigest() != h:
            raise ValueError("local commit has different bytes: " + n)
    checks = read(o / "engineering_checks_ready.json")
    if checks["status"] != "PASS":
        raise ValueError("engineering checks incomplete")
    for n, h in checks["new_source_hashes"].items():
        checked(root / n, h)
    checks = {**checks, "source_hashes": sources, "local_commit": head}
    publish(o / "engineering_checks_bound.json", checks)
    old_history = Path(prepared.get("revision_parent_history", prepared["parent_history"]))
    history = read(old_history)
    revision = o / "revision_admission.json"
    if revision.exists():
        change = read(revision)
        issue = change["issue_id"]
        counts = dict(history["attempts_by_issue"])
        counts[issue] = counts.get(issue, 0) + change["attempt"]
        if counts[issue] > 10:
            raise ValueError("inherited same-root repair budget exhausted")
        history["attempts_by_issue"] = counts
        history["definitions"] = {
            **history["definitions"],
            issue: "pointer-width Windows memory-query ABI in isolated runtime safeguard",
        }
        interval = read(o / "repair_interval.json")["interval"]
        merged: list[list[float]] = []
        for start, end in sorted([*history["repair_intervals"], interval]):
            if end < start:
                raise ValueError("negative repair wall interval")
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        history["repair_intervals"] = merged
        history["repair_seconds"] = sum(b - a for a, b in merged)
    publish(
        o / "inherited_history.json",
        {
            **history,
            "parent": str(old_history),
            "parent_sha256": sha(old_history),
            "development_checks": read(o / "development_checks.json"),
        },
    )
    # Cross-check every new explicit scientific seed against previously audited registries.
    audit = read(Path(old["evidence"]) / "seed_audit.json")
    new_seeds = {41_000_000_000_000 + i for i in range(6)} | {
        42_000_000_000_000 + i for i in range(6)
    }
    integers: set[int] = set()

    def visit(x: Any) -> None:
        if type(x) is int:
            integers.add(x)
        elif isinstance(x, dict):
            for v in x.values():
                visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)

    for registry in audit["registries"]:
        visit(read(checked(Path(registry["path"]), registry["sha256"])))
    visit(audit["new_explicit_seeds"])
    if new_seeds & integers:
        raise ValueError("scientific seed collision")
    publish(
        o / "seed_audit.json",
        {
            "status": "PASS",
            "explicit_seeds": sorted(new_seeds),
            "registries": audit["registries"],
            "parent_new_seeds": audit["new_explicit_seeds"],
            "scope": "inherited audited scientific registries, not all engineering fixtures",
        },
    )
    m = {
        **spec,
        "source_hashes": sources,
        "inputs": prepared["inputs"],
        "local_commit": head,
        "engineering_checks": str(o / "engineering_checks_bound.json"),
        "engineering_history": {
            "path": str(o / "inherited_history.json"),
            "sha256": sha(o / "inherited_history.json"),
        },
        "native_qualification": checks["native_qualification"],
        "domain": "main",
        "maximum_workers": 1,
        "bootstrap_rng": 2026110201,
        "binding": hashlib.sha256(
            encoded(
                {"sources": sources, "inputs": prepared["inputs"], "protocol": spec["protocol"]}
            )
        ).hexdigest(),
    }
    publish(o / "manifest.json", m)
    for location in (spec["primary"], spec["backup"]):
        base = Path(location)
        for name in (
            "manifest.json",
            "engineering_checks_bound.json",
            "inherited_history.json",
            "seed_audit.json",
            "initial_context.json",
            "prompt_final_receipt.json",
        ):
            copy_verified(o / name, base / "control" / name)
        for n in sources:
            copy_verified(root / n, base / "sources" / n)
    publish(
        o / "freeze_receipt.json",
        {
            "status": "PASS",
            "source_files": len(sources),
            "local_commit": head,
            "manifest_sha256": sha(o / "manifest.json"),
            "actual_context": actual_context(),
            "two_source_copies": True,
            "physical_independence": "NOT_PROVEN",
            "optimizer_steps": 0,
        },
    )
    print(
        json.dumps(
            {
                "status": "FROZEN",
                "manifest_sha256": sha(o / "manifest.json"),
                "local_commit": head,
                "sources": len(sources),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
