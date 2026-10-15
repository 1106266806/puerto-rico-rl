"""Read-only authentication of the completed F36--F38 study."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from scripts.f36_inputs import verify_history as verify_older_history
from scripts.f39_assets import (
    ASSET_ROOT,
    F38_ROOT,
    PREVIOUS_ROOT,
)
from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json
from scripts.stage_f39_f41 import PROTOCOL, model_identity


def verify_history() -> dict[str, Any]:
    result = verify_older_history()
    final = read_json(F38_ROOT / "final.json")
    delivery = read_json(F38_ROOT / "delivery_postcheck.json")
    if (
        final.get("status") != "COMPLETE"
        or delivery.get("safe_to_sleep") is not True
        or delivery.get("status") != "PASS"
    ):
        raise ProtocolViolation("completed F38 terminal evidence missing")
    if (
        file_sha256(F38_ROOT / "delivery_postcheck.json")
        != "FDEFF852DBBF7F2DE9E90AC273DA8EC7872B9714CDE60B9EF5250852839E4F5F"
    ):
        raise ProtocolViolation("known F38 delivered receipt changed")
    selected = read_json(F38_ROOT / "new_candidate_selection.json")
    if selected["dev_task_manifest_sha256"] != file_sha256(
        F38_ROOT / "dev_task_manifest.json"
    ) or selected["dev_status_sha256"] != file_sha256(F38_ROOT / "dev_status.json"):
        raise ProtocolViolation("F38 complete DEV final binding changed")
    post = read_json(
        PREVIOUS_ROOT
        / "runs/engineering_validation/stage_f36_f38/execution_02/terminal_postcheck_result.json"
    )
    if post.get("status") != "PASS" or post["receipt_sha256"] != file_sha256(
        F38_ROOT / "delivery_postcheck.json"
    ):
        raise ProtocolViolation("F38 external postcheck binding differs")
    for key, name in [
        ("summary_sha256", "summary.json"),
        ("audit_sha256", "independent_statistics_audit.json"),
        ("new_selection_sha256", "new_candidate_selection.json"),
    ]:
        if final[key] != file_sha256(F38_ROOT / name):
            raise ProtocolViolation("F38 final binding changed")
    report = PREVIOUS_ROOT / "reports/90_STAGE_F36_F38_H_CONTINUATION_REPORT.md"
    if file_sha256(report) != "70517B65B5118BE71D70D65564A50DBEACFA27C04220BCC9DE51F57481B60915":
        raise ProtocolViolation("F38 report changed")
    names = (
        "final.json",
        "summary.json",
        "independent_statistics_audit.json",
        "source_manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "dev_task_manifest.json",
        "dev_status.json",
        "new_candidate_selection.json",
        "training_summary.json",
        "delivery_postcheck.json",
    )
    result["bindings"] = {str(F38_ROOT / name): file_sha256(F38_ROOT / name) for name in names}
    result["bindings"][str(report)] = file_sha256(report)
    training = read_json(F38_ROOT / "training_summary.json")
    result["old_c_models"] = {}
    expected_c_sha = (
        "A83876EB3527D05BFBC80424D50E16BD46A4A6257BD06FCF8809A61CD013E594",
        "A8BE5A20A74A14D111D4BEA0172F4C283A94D6E9F6784B0310F79EDFB2C2155B",
        "012655A420B48E3F7EB6E1943E32BAB61DFD8BCDCD02313C11BDB8DC14A485FB",
    )
    for i in range(3):
        row = training["endpoints"][f"s{i}C"]
        if (
            row["sha256"] != expected_c_sha[i]
            or Path(row["path"]).resolve()
            != (F38_ROOT / "formal" / f"s{i}C" / "milestone_000524288.pt").resolve()
        ):
            raise ProtocolViolation("known old C checkpoint changed")
        if (
            row["added_samples"] != 524288
            or row["updates"] != 256
            or file_sha256(Path(row["path"])) != row["sha256"]
        ):
            raise ProtocolViolation("old C endpoint identity changed")
        result["old_c_models"][f"OLD_s{i}C"] = model_identity(
            Path(row["path"]), PREVIOUS_ROOT / "configs/ppo_stage_f37.json"
        )
    if any(
        result["old_c_models"][f"OLD_s{i}C"]["identity"]
        != next(x["identity"] for x in selected["scores_vs_h"] if x["model_id"] == f"s{i}C")
        for i in range(3)
    ):
        raise ProtocolViolation("old C identity differs from final audited selection")
    result["additional_assets"] = {**result["bindings"]}
    for item in result["old_c_models"].values():
        result["additional_assets"][item["path"]] = item["checkpoint_sha256"]
        result["additional_assets"][item["config_path"]] = file_sha256(Path(item["config_path"]))
    result["historical_training_seconds"] = 0.5 * 19131.42906188965
    result["historical_dev_seconds"] = 25445.180819200352
    result["timing_scope"] = "PREVIOUS_FROZEN_CONSERVATIVE_ESTIMATE_NOT_NEW_MEASUREMENT"
    return result


def select_history(root: Path) -> dict[str, Any]:
    from scripts.train_stage_f40 import write_once

    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        **verify_history(),
        "selection_kind": "REUSE_H_NO_NEW_CANDIDATE_SELECTION",
        "promotion_status": "NOT_AUTHORIZED",
    }
    write_once(root / "historical_selection.json", value)
    write_once(root / "historical_selection_timing.json", {"wall_seconds": 0.0})
    return value


def diagnose(root: Path) -> dict[str, Any]:
    """Verify every old DEV receipt before using the archived aggregates."""
    from scripts.train_stage_f40 import write_once

    path = root / "historical_dev_diagnosis.json"
    if path.exists():
        return read_json(path)
    started = time.time()
    finish = started + 1800
    manifest_path = F38_ROOT / "dev_task_manifest.json"
    digest = file_sha256(manifest_path)
    tasks = read_json(manifest_path)["tasks"]
    if len(tasks) != 7168 or len({x["task_id"] for x in tasks}) != 7168:
        raise ProtocolViolation("old complete DEV inventory differs")
    for spec in tasks:
        check_deadline(finish)
        directory = (
            F38_ROOT
            / "evaluation"
            / "DEV"
            / spec["model_id"]
            / spec["table_id"]
            / f"seed_{spec['seed_index']:04d}"
        )
        commit = read_json(directory / "commit.json")
        if (
            commit["task_id"] != spec["task_id"]
            or commit["task_manifest_sha256"] != digest
            or commit["sha256"] != file_sha256(directory / "shard.json")
        ):
            raise ProtocolViolation("old DEV committed input changed")
        shard = read_json(directory / "shard.json")
        if (
            shard["spec"] != spec
            or len(shard["rows"]) != 4
            or {r["focal"] for r in shard["rows"]} != {0, 1, 2, 3}
        ):
            raise ProtocolViolation("old DEV row identity differs")
    value = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "scope": "READ_ONLY_ARCHIVED_F38_COMPLETE_DEV",
        "shards": 7168,
        "games": 28672,
        "new_games": 0,
        "old_bootstrap_recomputed": False,
        "task_manifest_sha256": digest,
        "selection_sha256": file_sha256(F38_ROOT / "new_candidate_selection.json"),
        "wall_seconds": time.time() - started,
    }
    write_once(path, value)
    return value


def verify_original_checkout(path: Path) -> dict[str, Any]:
    import os
    import subprocess

    guard = read_json(path)
    environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}

    def git(*args: str) -> str:
        return (
            subprocess.check_output(["git", *args], cwd=ASSET_ROOT, env=environment, timeout=15)
            .decode("utf-8")
            .strip()
        )

    files = [
        p
        for p in git("ls-files", "--others", "--exclude-standard", "-z").strip("\x00").split("\x00")
        if p
    ]
    for key, args in (
        ("head", ("rev-parse", "HEAD")),
        ("branch", ("branch", "--show-current")),
        ("main", ("rev-parse", "main")),
        ("tags", ("show-ref", "--tags")),
    ):
        if git(*args) != guard[key]:
            raise ProtocolViolation("original checkout Git identity changed")
    if (
        git("diff", "--name-only")
        or {p: file_sha256(ASSET_ROOT / p) for p in files} != guard["untracked"]
    ):
        raise ProtocolViolation("original checkout files changed")
    return {
        "status": "PASS",
        "untracked_files": len(files),
        "main": guard["main"],
        "guard_sha256": file_sha256(path),
    }
