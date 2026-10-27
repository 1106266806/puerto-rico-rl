"""Read-only reuse of audited F32 results to nominate one historical challenger."""

from __future__ import annotations

import dataclasses
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, read_json
from scripts.stage_f33_f35 import (
    FAMILIES,
    OLD_TABLES,
    PROTOCOL,
    choose_candidate,
    model_identity,
    score_candidate,
)
from scripts.training_runtime_safety import publish_once

ROOT = Path(__file__).resolve().parents[1]
F32_ROOT = ROOT / "runs/ppo_baseline/stage_f32_frozen_state_rehearsal"


def publish(path: Path, value: dict[str, Any]) -> None:
    publish_once(path, value)


def verify_history() -> dict[str, Any]:
    from scripts import f32_delivery
    from scripts import training_process_safety as native
    from scripts.f32_rehearsal import start_checkpoint
    from scripts.train_stage_f32 import PARENT
    from scripts.training_runtime_safety import ProcessIdentity

    report_path = ROOT / "reports/84_STAGE_F32_FROZEN_STATE_REHEARSAL_REPORT.md"
    report_blob = subprocess.check_output(
        [
            "git",
            "show",
            "3985e590811f61179e728812fa92a4ec62d07b5e:"
            "reports/84_STAGE_F32_FROZEN_STATE_REHEARSAL_REPORT.md",
        ],
        cwd=ROOT,
        timeout=30,
    )
    if report_blob.replace(b"\r\n", b"\n") != report_path.read_bytes().replace(b"\r\n", b"\n"):
        raise ProtocolViolation("committed F32 report anchor changed")
    report_bindings = {}
    pattern = r"- `([^`]+)` SHA256 `([0-9A-F]{64})`"
    for path_text, digest in re.findall(pattern, report_blob.decode("utf-8")):
        path = Path(path_text)
        if path.is_relative_to(F32_ROOT):
            name = path.relative_to(F32_ROOT).as_posix()
            if file_sha256(path) != digest:
                raise ProtocolViolation("F32 artifact differs from committed terminal report")
            report_bindings[name] = digest
    required = {
        "final.json",
        "summary.json",
        "independent_statistics_audit.json",
        "pilot_summary.json",
        "evaluation_status.json",
        "evaluation_task_manifest.json",
    }
    if not required <= set(report_bindings):
        raise ProtocolViolation("F32 committed report lacks terminal anchors")
    final = read_json(F32_ROOT / "final.json")
    audit = read_json(F32_ROOT / "independent_statistics_audit.json")
    if final.get("status") != "COMPLETE" or final.get("promotion_status") != "NOT_AUTHORIZED":
        raise ProtocolViolation("F32 terminal state differs")
    for binding_key, name in (
        ("summary_sha256", "summary.json"),
        ("audit_sha256", "independent_statistics_audit.json"),
        ("mechanism_sha256", "same_state_mechanism.json"),
    ):
        if final[binding_key] != file_sha256(F32_ROOT / name):
            raise ProtocolViolation("F32 final hash binding changed")
    if (
        audit.get("status") != "PASS"
        or audit.get("shape") != [21, 28, 48, 4]
        or audit["summary_sha256"] != final["summary_sha256"]
        or audit["source_hash"] != file_sha256(F32_ROOT / "source_manifest.json")
        or audit["task_manifest_sha256"] != file_sha256(F32_ROOT / "evaluation_task_manifest.json")
    ):
        raise ProtocolViolation("F32 audited result/manifest binding changed")
    evaluation = read_json(F32_ROOT / "evaluation_status.json")
    if evaluation.get("status") != "PASS":
        raise ProtocolViolation("F32 complete evaluation missing")
    stopped = f32_delivery.stopped(F32_ROOT)
    base = ROOT / "runs/engineering_validation/stage_f32/execution_01"
    post = read_json(base / "terminal_postcheck_result.json")
    if post.get("status") != "PASS" or not post.get("safe_to_sleep"):
        raise ProtocolViolation("F32 final independent postcheck missing")
    for row in (post["writer"], read_json(base / "terminal_driver_native.json")):
        if native.identity(row["pid"]) == ProcessIdentity(row["pid"], row["created_ticks"]):
            raise ProtocolViolation("F32 maintenance process remains alive")
    paths: dict[str, tuple[Path, Path]] = {"PARENT": (PARENT, ROOT / "configs/ppo_stage_c.json")}
    for i in range(5):
        path, digest = start_checkpoint(i)
        if file_sha256(path) != digest:
            raise ProtocolViolation("F31 start checkpoint changed")
        paths[f"START_s{i}"] = (path, ROOT / "configs/ppo_stage_f32.json")
    endpoints = read_json(F32_ROOT / "endpoint_models.json")
    for model, row in endpoints.items():
        path = Path(row["path"])
        if (
            row["added_samples"] != 262144
            or row["updates"] != 128
            or file_sha256(path) != row["sha256"]
        ):
            raise ProtocolViolation("F32 official endpoint changed")
        paths[model] = (path, ROOT / "configs/ppo_stage_f32.json")
    expected = {
        "PARENT",
        *(f"START_s{i}" for i in range(5)),
        *(f"s{i}{a}" for i in range(5) for a in ("U", "K", "T")),
    }
    if set(paths) != expected:
        raise ProtocolViolation("F33 historical candidate set changed")
    identities = {m: model_identity(*p) for m, p in paths.items()}
    tasks = read_json(F32_ROOT / "evaluation_task_manifest.json")["tasks"]
    if len(tasks) != 28224:
        raise ProtocolViolation("F32 task count differs")
    keys = set()
    for task in tasks:
        key = (task["model_id"], task["table_id"], task["seed_index"])
        if (
            key in keys
            or key[0] not in identities
            or key[1] not in OLD_TABLES
            or not 0 <= key[2] < 48
        ):
            raise ProtocolViolation("F32 task coverage/uniqueness differs")
        if task["checkpoint_sha256"] != identities[key[0]]["checkpoint_sha256"]:
            raise ProtocolViolation("F32 evaluation candidate binding differs")
        if task["effective_config_hash"] != identities[key[0]]["config_sha256"]:
            raise ProtocolViolation("F32 evaluation candidate configuration binding differs")
        keys.add(key)
    summary = read_json(F32_ROOT / "summary.json")
    if set(summary["absolute"]) != expected:
        raise ProtocolViolation("F32 summary candidate set differs")
    return {
        "status": "PASS",
        "summary": summary,
        "identities": identities,
        "bindings": {
            name: file_sha256(F32_ROOT / name)
            for name in (
                "final.json",
                "summary.json",
                "independent_statistics_audit.json",
                "evaluation_task_manifest.json",
                "endpoint_models.json",
                "evaluation_status.json",
            )
        },
        "native_stopped": stopped,
        "evaluation_wall_seconds": evaluation["wall_seconds"],
        "report_bindings": report_bindings,
    }


def select_history(root: Path) -> dict[str, Any]:
    path = root / "historical_selection.json"
    began = time.time()
    history = verify_history()
    absolute = history["summary"]["absolute"]
    parent = absolute["PARENT"]
    scores = [
        score_candidate(m, row["identity"], parent, absolute[m])
        for m, row in history["identities"].items()
        if m != "PARENT"
    ]
    selected = choose_candidate(scores)
    model = selected.model_id if selected else "PARENT"
    selection = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "historical_model_id": model,
        "P": history["identities"]["PARENT"],
        "H": history["identities"][model],
        "scores": [{**dataclasses.asdict(s), "eligible": s.eligible} for s in scores],
        "table_gains": {
            m: {
                t: {
                    "rank_gain": parent[t]["mean_rank"] - row[t]["mean_rank"],
                    "first_gain": row[t]["first_place_rate"] - parent[t]["first_place_rate"],
                }
                for t in OLD_TABLES
            }
            for m, row in absolute.items()
            if m != "PARENT"
        },
        "families": [list(g) for g in FAMILIES],
        "bindings": history["bindings"],
        "evaluation_wall_seconds": history["evaluation_wall_seconds"],
        "evidence_scope": "HISTORICAL_NOMINATION_ONLY_NOT_INDEPENDENT_CONFIRMATION",
        "promotion_status": "NOT_AUTHORIZED",
    }
    publish(path, selection)
    time_path = root / "historical_selection_timing.json"
    if not time_path.exists():
        publish(
            time_path,
            {
                "started_at": began,
                "ended_at": time.time(),
                "wall_seconds": time.time() - began,
                "selection_sha256": file_sha256(path),
            },
        )
    if read_json(time_path)["wall_seconds"] > 7200:
        raise ProtocolViolation("candidate organization budget exceeded")
    return selection
