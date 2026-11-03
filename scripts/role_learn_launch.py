"""Single native launch after this continuation's actual scheduled supervision proof."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, register

from scripts import p2_diag_monitor
from scripts import role_learn_ops as ops


def verify_trigger(row: dict[str, Any]) -> None:
    metadata = ops.get("control/heartbeat.json")
    if (
        row.get("origin") != "scheduled_heartbeat"
        or row.get("automation_id") != metadata["automation_id"]
        or row.get("manifest_sha256") != sha(ops.PRIMARY / "control/manifest.json")
        or row.get("at", 0) < metadata["created_at"]
    ):
        raise ValueError("new scheduled supervision identity mismatch")
    source = Path(row["context_source"]).resolve()
    if not source.is_relative_to(Path("C:/Users/Lenovo/.codex/sessions").resolve()):
        raise ValueError("unregistered context source")
    context_ok = trigger_ok = False
    for line in source.open(encoding="utf8"):
        digest = hashlib.sha256(line.encode()).hexdigest()
        if digest not in (row["context_record_sha256"], row["trigger_record_sha256"]):
            continue
        event = json.loads(line)
        payload = event.get("payload", {})
        if event.get("type") == "turn_context":
            context_ok = (
                payload.get("turn_id") == row["turn_id"]
                and payload.get("model") == "gpt-6.1-sol"
                and payload.get("effort") == "xhigh"
            )
        elif event.get("type") == "response_item" and payload.get("role") == "user":
            text = "\n".join(x.get("text", "") for x in payload.get("content", []))
            trigger_ok = (
                "<heartbeat>" in text
                and f"<automation_id>{metadata['automation_id']}</automation_id>" in text
                and "接续02" in text
            )
    if not context_ok or not trigger_ok:
        raise ValueError("actual new scheduled trigger and Sol/xhigh context not proven")


def verify_active_supervision(row: dict[str, Any]) -> None:
    """A real user-supervised start is distinct from scheduled-trigger validation."""
    if (
        row.get("origin") != "active_user_supervision"
        or row.get("manifest_sha256") != sha(ops.PRIMARY / "control/manifest.json")
        or not 0 <= time.time() - row.get("at", 0) <= 900
    ):
        raise ValueError("active supervision binding is stale or invalid")
    checked(ROOT / row["authorization"], row["authorization_sha256"])
    source = Path(row["context_source"]).resolve()
    if not source.is_relative_to(Path("C:/Users/Lenovo/.codex/sessions").resolve()):
        raise ValueError("unregistered active context source")
    context_ok = user_ok = False
    for line in source.open(encoding="utf8"):
        digest = hashlib.sha256(line.encode()).hexdigest()
        if digest not in (row["context_record_sha256"], row["user_record_sha256"]):
            continue
        event = json.loads(line)
        payload = event.get("payload", {})
        if event.get("type") == "turn_context":
            context_ok = (
                payload.get("turn_id") == row["turn_id"]
                and payload.get("model") == "gpt-6.1-sol"
                and payload.get("effort") == "xhigh"
            )
        elif event.get("type") == "response_item" and payload.get("role") == "user":
            text = "\n".join(x.get("text", "") for x in payload.get("content", []))
            user_ok = "别一直卡在等待心跳" in text and "<heartbeat>" not in text
    if not context_ok or not user_ok:
        raise ValueError("actual active user instruction and Sol/xhigh context not proven")


def main() -> None:
    register(ops.CONTROL / "launcher")
    with controller_lock(ops.CONTROL / "launcher"):
        ops.freeze_check()
        ops.input_check()
        print("WAITING_FIRST_NEW_SCHEDULED_HEARTBEAT", flush=True)
        ready = ops.CONTROL / "heartbeat_ready.json"
        active = ops.CONTROL / "active_supervision_start.json"
        while not ready.exists() and not active.exists():
            if time.time() >= ops.parent.cutoff("07:00"):
                raise TimeoutError("supervision not ready before original repair cutoff")
            time.sleep(1)
        if ready.exists():
            verify_trigger(read(ready))
            print("SCHEDULED_SUPERVISION_VERIFIED_STARTING_SINGLE_NIGHT", flush=True)
        else:
            verify_active_supervision(read(active))
            print(
                "ACTIVE_USER_SUPERVISION_START; new scheduled trigger remains pending", flush=True
            )
        name = os.environ.get("ROLE_LEARN_NIGHT_NAME", "night01")
        if name not in ("night01", "night02"):
            raise ValueError("unregistered night execution")
        result = p2_diag_monitor.run(  # type: ignore[no-untyped-call]
            [
                sys.executable,
                "scripts/role_learn_supervise.py",
                "run",
                str(ops.CONTROL / name / "plan.json"),
            ],
            ops.CONTROL / "launcher_outer",
            ops.parent.cutoff("07:30"),
            ops.parent.cutoff("07:30") - time.time(),
        )
        ops.put("control/launcher_result.json", result)
        if result["exit_code"] != 0:
            raise RuntimeError("continuation supervisor needs diagnosis")


if __name__ == "__main__":
    main()
