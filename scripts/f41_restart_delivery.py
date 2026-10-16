"""Finite delivery for complete diagnostics and explicitly incomplete checkpoints."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from scripts import train_stage_f40 as r  # noqa:E402
from scripts import training_process_safety as native  # noqa:E402
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json  # noqa:E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa:E402


def verify_scientific_delivery(root: Path) -> dict[str, Any]:
    from scripts.f41_restart import PROTOCOL, RUN_SCOPE

    final = read_json(root / "final.json")
    if (final.get("protocol"), final.get("run_scope")) != (PROTOCOL, RUN_SCOPE):
        raise ProtocolViolation("terminal execution identity differs")
    r.verify_source(root)
    if final["budget_sha256"] != r.file_sha256(root / "budget.json"):
        raise ProtocolViolation("terminal budget binding differs")
    stages = ("G1", "G5") if final["status"] == "COMPLETE" else ("G1",)
    for stage in stages:
        evidence = read_json(root / f"validation_{stage.lower()}.json")
        if (
            evidence["status"] != "PASS"
            or len(evidence["results"]) != 12
            or any(
                x["exit_code"] != 0 or r.file_sha256(Path(x["log_path"])) != x["log_sha256"]
                for x in evidence["results"]
            )
        ):
            raise ProtocolViolation("complete validation evidence differs")
    if final["status"] == "COMPLETE":
        audit = read_json(root / "independent_diagnostic_audit.json")
        if (
            audit["status"] != "PASS"
            or audit["games"] != 1024
            or audit["diagnostic_result_sha256"] != r.file_sha256(root / "diagnostic_result.json")
        ):
            raise ProtocolViolation("complete diagnostic audit differs")
    elif final["status"] != "ENGINEERING_CHECKPOINT" or read_json(root / "budget.json")["fits"]:
        raise ProtocolViolation("unknown terminal status or checkpoint admission")
    if (
        final["formal_training_status"] != "NOT_RUN"
        or final["promotion_status"] != "NOT_AUTHORIZED"
    ):
        raise ProtocolViolation("restart scope changed")
    return final


def verify_history_metadata(root: Path) -> None:
    from scripts.f39_inputs import verify_original_checkout

    inventory = read_json(root / "protected_inventory.json")["files"]
    current = {
        str(p)
        for directory in r.protected_history_roots()
        for p in directory.rglob("*")
        if p.is_file()
    }
    if current != set(inventory):
        raise ProtocolViolation("protected historical file set changed")
    for text, row in inventory.items():
        stat = Path(text).stat()
        if (stat.st_size, stat.st_mtime_ns) != (row["size"], row["mtime_ns"]):
            raise ProtocolViolation("protected history metadata changed")
    verify_original_checkout(root / "original_checkout_guard.json")
    r.runtime_inputs(root)


def failure_checkpoint(root: Path, reason: str) -> dict[str, Any]:
    path = root / "failure_checkpoint.json"
    if path.exists():
        return read_json(path)
    value = {
        "status": "ENGINEERING_CHECKPOINT",
        "reason": reason,
        "at": time.time(),
        "diagnostic_status": "INCOMPLETE",
        "formal_training_status": "NOT_RUN",
        "learning_evidence_status": "NOT_EVALUATED",
        "recommendation_role": "H",
        "promotion_status": "NOT_AUTHORIZED",
        "verified_normal_exit": False,
    }
    r.write_once(path, value)
    return value


def checkpoint_report(root: Path) -> dict[str, Any]:
    """Archive an honest failure even when full scientific delivery cannot run."""
    if root.resolve() != r.RUN_ROOT.resolve():
        return {"status": "ENGINEERING_FIXTURE_ONLY"}
    saved = root / "failure_report_generation.json"
    if saved.exists():
        return read_json(saved)
    folder = ROOT / "reports"
    used = [
        int(p.name.split("_", 1)[0])
        for p in folder.glob("*_REPORT.md")
        if p.name.split("_", 1)[0].isdigit()
    ]
    path = (
        folder
        / f"{max(used, default=0) + 1:02d}_STAGE_F39_F41_RESTART_ENGINEERING_CHECKPOINT_REPORT.md"
    )
    values = {
        name: read_json(root / name)
        for name in (
            "failure_checkpoint.json",
            "failure_delivery.json",
            "old_run_investigation.json",
        )
        if (root / name).exists()
    }
    text = "# F39–F41 restart engineering checkpoint\n\n"
    text += (
        "The complete diagnostic experiment did not finish. Full G1/G5 acceptan"
        "ce must be read from their actual receipts. Formal training NOT_RUN; l"
        "earning comparison NOT_EVALUATED. H recommended, F21 default, promotio"
        "n NOT_AUTHORIZED.\n\n"
    )
    text += (
        "Unknown process exits are preserved as UNKNOWN. PID reuse was never tr"
        "eated as ownership. No full scientific PASS or safe_to_sleep is inferr"
        "ed.\n\n"
    )
    text += "```json\n" + json.dumps(values, ensure_ascii=False, indent=2) + "\n```\n"
    path.write_text(text, encoding="utf-8")
    value = {
        "status": "ENGINEERING_CHECKPOINT",
        "path": str(path),
        "sha256": r.file_sha256(path),
        "at": time.time(),
        "safe_to_sleep": False,
    }
    r.write_once(saved, value)
    return value


def bindings(root: Path) -> dict[str, str]:
    names = (
        "final.json",
        "failure_checkpoint.json",
        "budget.json",
        "manifest.json",
        "source_manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "validation_g1.json",
        "validation_g5.json",
        "diagnostic_result.json",
        "diagnostic_trace_summary.json",
        "independent_diagnostic_audit.json",
        "old_run_investigation.json",
        "protected_inventory.json",
    )
    return {name: r.file_sha256(root / name) for name in names if (root / name).is_file()}


def verify(root: Path) -> dict[str, Any]:
    from scripts.f41_delivery import stopped

    r.verify_source(root)
    r.verify_local_commit(root)
    final = verify_scientific_delivery(root)
    verify_history_metadata(root)
    value = {
        "status": "PASS",
        "scientific_status": final["status"],
        "bindings": bindings(root),
        "native_stopped": stopped(root),
        "at": time.time(),
    }
    r.write_once(root / "terminal_verification.json", value)
    return value


def report(root: Path) -> dict[str, Any]:
    verify_scientific_delivery(root)
    final = read_json(root / "final.json")
    evidence = read_json(root / "terminal_verification.json")
    if evidence["bindings"] != bindings(root):
        raise ProtocolViolation("verified artifacts changed")
    folder = ROOT / "reports"
    used = [
        int(p.name.split("_", 1)[0])
        for p in folder.glob("*_REPORT.md")
        if p.name.split("_", 1)[0].isdigit()
    ]
    path = folder / f"{max(used, default=0) + 1:02d}_STAGE_F39_F41_DIAGNOSTIC_RESTART_REPORT.md"
    if (root / "report_generation.json").exists():
        return read_json(root / "report_generation.json")
    diagnostic = (
        read_json(root / "diagnostic_result.json")
        if (root / "diagnostic_result.json").exists()
        else None
    )
    investigation = read_json(root / "old_run_investigation.json")
    text = "# F39–F41 diagnostic restart report\n\n"
    text += "Protocol: stage_f39_f41_diagnostic_restart_v1. Actual Prompt84.\n\n"
    text += (
        "This run performs engineering acceptance and fixed F39 diagnosis only."
        " Formal training was NOT_RUN; method learning evidence is NOT_EVALUATE"
        "D. Recommendation H; default F21; promotion NOT_AUTHORIZED.\n\n"
    )
    text += (
        "The old pytest cache named the F21 spawned-wave test; isolated reprodu"
        "ction passed. Model switching and missing old process-exit receipts ar"
        "e separate observations. Original failure/exit cause remains UNKNOWN.\n"
        "\n"
    )
    text += (
        "Diagnostic behavior is descriptive association using visible informati"
        "on. Differences in role choices, production, inventory or shipping do "
        "not establish an action was wrong or caused a loss.\n\n"
    )
    text += (
        "## Actual final state\n\n```json\n"
        + json.dumps(final, ensure_ascii=False, indent=2)
        + "\n```\n\n"
    )
    if diagnostic:
        text += (
            "## Fixed 1024-game diagnostic results\n\n```json\n"
            + json.dumps(diagnostic, ensure_ascii=False, indent=2)
            + "\n```\n\n"
        )
        text += "## Repetition consistency\n\n"
        comparisons = diagnostic["comparisons_vs_H"]
        for table in ("X01", "X02", "M13_EXPERT_TRIPLE", "D01"):
            ranks = [comparisons[f"OLD_s{i}C"][table]["rank_gain"] for i in range(3)]
            text += (
                f"- {table}: old-C rank gains vs H {ranks}; "
                f"negative in {sum(x < 0 for x in ranks)}/3 repeats.\n"
            )
        trace = read_json(root / "diagnostic_trace_summary.json")
        text += (
            "\n## Fixed visible-state shadow summaries\n\n```json\n"
            + json.dumps(trace, ensure_ascii=False, indent=2)
            + "\n```\n"
        )
    text += "\n## Validation and audit\n\n"
    for stage in ("g1", "g5"):
        data = (
            read_json(root / f"validation_{stage}.json")
            if (root / f"validation_{stage}.json").exists()
            else None
        )
        text += (
            f"- {stage.upper()}: "
            + (
                f"{data['status']}, {len(data['results'])} commands; "
                f"{sum(x['seconds'] for x in data['results']):.3f}s"
                if data
                else "NOT_COMPLETE"
            )
            + "\n"
        )
    text += (
        "\n## Old evidence provenance\n\n```json\n"
        + json.dumps(investigation, ensure_ascii=False, indent=2)
        + "\n```\n"
    )
    text += (
        "\nRaw games, replay envelopes, models and detailed indices remain local"
        " ignored artifacts with SHA receipts; Git backup does not back up mode"
        "l weights. Final safe-to-sleep status requires the external watcher re"
        "ceipt after this writer exits.\n"
    )
    path.write_text(text, encoding="utf-8")
    value = {"path": str(path), "sha256": r.file_sha256(path), "at": time.time()}
    r.write_once(root / "report_generation.json", value)
    return value


def backup(root: Path) -> dict[str, Any]:
    from scripts.f41_backup_budget import claim_push_attempt

    bound = read_json(root / "report_generation.json")
    path = Path(bound["path"])
    if r.file_sha256(path) != bound["sha256"]:
        raise ProtocolViolation("report changed")

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True
        )

    branch = git("branch", "--show-current").stdout.strip()
    if (
        branch != "codex/stage-f39-f41-diagnostic-restart"
        or git("remote", "get-url", "origin").stdout.strip()
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ProtocolViolation("backup branch/remote differs")
    git("status", "--short")
    git("diff", "--", str(path))
    git("add", "--", str(path))
    git("diff", "--cached", "--stat")
    git("commit", "-m", "report: archive fixed F39 restart diagnostics")
    commit = git("rev-parse", "HEAD").stdout.strip()
    result = {
        "local_commit": commit,
        "branch": branch,
        "backup_status": "PUSH_PENDING",
        "report_sha256": bound["sha256"],
    }
    if claim_push_attempt(root, "terminal_report"):
        try:
            pushed = subprocess.run(
                ["git", "push", "-u", "origin", branch],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            result["push_exit_code"] = pushed.returncode
            if pushed.returncode == 0:
                query = subprocess.run(
                    ["git", "ls-remote", "origin", f"refs/heads/{branch}"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if (
                    query.returncode == 0
                    and query.stdout.split()
                    and query.stdout.split()[0] == commit
                ):
                    result["backup_status"] = "SYNCED"
        except subprocess.TimeoutExpired:
            result["push_reason"] = "BOUNDED_NETWORK_TIMEOUT"
    r.write_once(root / "report_backup.json", result)
    return result


def deliver(root: Path, postcheck: bool = False) -> dict[str, Any]:
    from scripts.f41_delivery import stopped

    check_deadline(r.active_window(root)["delivery_finish_at"])
    verification = read_json(root / "terminal_verification.json")
    if verification["bindings"] != bindings(root):
        raise ProtocolViolation("terminal binding changed")
    report_info = read_json(root / "report_generation.json")
    if r.file_sha256(Path(report_info["path"])) != report_info["sha256"]:
        raise ProtocolViolation("report SHA changed")
    if postcheck:
        verify_history_metadata(root)
        previous = read_json(root / "delivery_receipt.json")
        if native.identity(previous["writer_pid"]) == ProcessIdentity(
            previous["writer_pid"], previous["writer_created_ticks"]
        ):
            raise ProtocolViolation("previous writer is still alive")
    own = native.identity(os.getpid())
    if own is None:
        raise ProtocolViolation("writer native identity unavailable")
    value = {
        **stopped(root),
        **read_json(root / "report_backup.json"),
        "report_path": report_info["path"],
        "report_sha256": report_info["sha256"],
        "writer_pid": own.pid,
        "writer_created_ticks": own.created_ticks,
        "safe_to_sleep": False,
        "postcheck_passed": postcheck,
        "at": time.time(),
    }
    r.write_once(
        root / ("delivery_postcheck.json" if postcheck else "delivery_receipt.json"), value
    )
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "report", "backup", "deliver", "postcheck"))
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "postcheck":
        from scripts.f38_native_deadline import arm_native_deadline

        finish = min(time.time() + 900, r.active_window(args.root)["delivery_finish_at"])
        arm_native_deadline(finish)
        driver = ProcessIdentity(
            int(os.environ["F41_TERMINAL_DRIVER_PID"]), int(os.environ["F41_TERMINAL_DRIVER_TICKS"])
        )
        driver_finish = min(finish, time.time() + 15)
        while native.identity(driver.pid) == driver:
            check_deadline(driver_finish)
            time.sleep(0.1)
        base = Path(os.environ["F41_TERMINAL_BASE"])
        for name in ("engineering_guardian_native.json", "window_guardian_native.json"):
            if (base / name).exists():
                item = read_json(base / name)
                if native.identity(item["pid"]) == ProcessIdentity(
                    item["pid"], item["created_ticks"]
                ):
                    raise ProtocolViolation("guardian remains alive")
        result = deliver(args.root, True)
        r.write_once(
            base / "terminal_postcheck_result.json",
            {
                "status": "PASS",
                "receipt_sha256": r.file_sha256(args.root / "delivery_postcheck.json"),
                "writer": {
                    "pid": result["writer_pid"],
                    "created_ticks": result["writer_created_ticks"],
                },
                "at": time.time(),
            },
        )
    else:
        result = {"verify": verify, "report": report, "backup": backup, "deliver": deliver}[
            args.mode
        ](args.root)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
