"""Prepare source identities, input restoration and task seed registration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from experiment_ops.closeout import archive
from experiment_ops.core import checked, copy_verified, publish, read, sha
from experiment_ops.native import register
from experiment_ops.revision import actual_context


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence = root / "runs/engineering_validation/f21_finite_search01"
    register(evidence / "preparation")
    spec = read(evidence / "specification.json")
    checked(Path(spec["parent_manifest"]), spec["parent_manifest_sha256"])
    old = read(Path(spec["parent_manifest"]))
    context = actual_context()
    inputs = {}
    for name in ("ppo_config.json", "s0M.pt", "s1M.pt", "s2M.pt"):
        source = checked(Path(old["primary"]) / "inputs" / name, old["inputs"][name])
        checked(Path(old["backup"]) / "inputs" / name, old["inputs"][name])
        for key in ("primary", "backup"):
            copy_verified(source, Path(spec[key]) / "inputs" / name)
        copy_verified(Path(spec["backup"]) / "inputs" / name, evidence / "restores" / name)
        inputs[name] = sha(source)
    histories: list[dict[str, Any]] = []
    for path in root.glob("runs/engineering_validation/**/engineering_history*.json"):
        if "finite_search" not in str(path):
            histories.append({"path": str(path), "sha256": sha(path)})
    publish(
        evidence / "input_preparation.json",
        {
            "status": "BYTES_RESTORED_PENDING_LOAD",
            "context": context,
            "inputs": inputs,
            "parent_binding": old["binding"],
            "history_candidates": histories,
            "parent_history": str(Path(old["evidence"]) / "engineering_history_delivery.json"),
            "prior_initialization_failure_host": "1b0450",
            "permission_retry_host": "e682fd",
            "heartbeat": {
                "automation_id": "30",
                "active": True,
                "interval_minutes": 30,
                "scheduled_trigger_verified": False,
                "notification_guarantee": "UNVERIFIED",
            },
        },
    )
    # Archive the actual human execution prompt, not a reconstructed short summary.
    prompt = None
    path = Path(context["rollout"])
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 16 * 1024 * 1024))
        tail = f.read()
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        p = row.get("payload", {})
        if p.get("type") == "message" and p.get("role") == "user":
            text = "\n".join(
                c.get("text", "")
                for c in p.get("content", [])
                if c.get("type") in ("input_text", "text")
            )
            if text.startswith("PLEASE IMPLEMENT THIS PLAN:") and "固定模型有限搜索" in text:
                prompt = text
    if prompt is None:
        raise ValueError("actual execution prompt absent")
    target = archive(
        root, "prompts", "F21_FINITE_SEARCH_VALIDATION", prompt.encode("utf-8"), spec["protocol"]
    )
    publish(evidence / "prompt_receipt.json", {"path": str(target), "sha256": sha(target)})
    print(
        json.dumps(
            {"status": "PREPARED", "inputs": inputs, "prompt": str(target)}, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
