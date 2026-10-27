"""Independent F32 audit, report, bounded backup and native exit postcheck."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts.stage_f20 import file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json  # noqa: E402


def audit(root: Path) -> dict[str, Any]:
    from scripts import evaluate_stage_f32 as evaluation
    from scripts import train_stage_f32 as runner
    from scripts.f32_statistics import independent_audit

    deadline = runner.active_window(root)["compute_finish_at"]
    check_deadline(deadline)
    summary = read_json(root / "summary.json")
    arrays = evaluation.summary_tensors(root)
    result = {
        **independent_audit(*arrays, summary, deadline),
        "summary_sha256": file_sha256(root / "summary.json"),
        "source_hash": runner.verify_source(root),
        "task_manifest_sha256": file_sha256(root / "evaluation_task_manifest.json"),
        "ended_at": time.time(),
    }
    runner.write_once(root / "independent_statistics_audit.json", result)
    return result


def stopped(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    window = runner.active_window(root)
    folder = root / "windows" / window["window_id"]
    current = native.identity(os.getpid())
    allowed = {(current.pid, current.created_ticks)} if current is not None else set()
    active_maintenance = []
    owner_pid, owner_ticks = os.getenv("F32_CHECK_OWNER_PID"), os.getenv("F32_CHECK_OWNER_TICKS")
    owner = None
    if owner_pid is not None or owner_ticks is not None:
        if owner_pid is None or owner_ticks is None or current is None:
            raise ProtocolViolation("incomplete maintenance ownership context")
        owner = ProcessIdentity(int(owner_pid), int(owner_ticks))
        proof = next(
            (
                row
                for row in runner.registered(root, window["window_id"])
                if row["pid"] == owner.pid
                and row["created_ticks"] == owner.created_ticks
                and row["owner_pid"] == owner.pid
                and str(row["purpose"]).startswith("maintenance/")
            ),
            None,
        )
        descendants = native.descendants(owner)
        if (
            proof is None
            or native.identity(owner.pid) != owner
            or descendants.get(current.pid) != current
        ):
            raise ProtocolViolation("maintenance owner ancestry differs")
        allowed.add((owner.pid, owner.created_ticks))
        active_maintenance.append(proof)
        # Current maintenance participants are still active and cannot authorize
        # sleep. Their complete native subtree is rechecked without exclusions by
        # the later direct postcheck, after wrapper/watchdog/writer exit.
        allowed.update((item.pid, item.created_ticks) for item in descendants.values())
        snapshot = native.snapshot()
        ancestor = current.pid
        seen = set()
        while ancestor != owner.pid:
            if ancestor in seen or ancestor not in snapshot:
                raise ProtocolViolation("maintenance ancestor chain unavailable")
            seen.add(ancestor)
            node = snapshot[ancestor]
            if descendants.get(ancestor) != node.identity:
                raise ProtocolViolation("maintenance ancestor identity differs")
            allowed.add((node.identity.pid, node.identity.created_ticks))
            ancestor = node.parent_pid
        for path in (folder / "watchdogs").glob("*.json"):
            row = read_json(path)
            if (
                row.get("controller_pid") == owner.pid
                and row.get("owner_created_ticks") == owner.created_ticks
                and descendants.get(row["pid"]) == ProcessIdentity(row["pid"], row["created_ticks"])
            ):
                allowed.add((row["pid"], row["created_ticks"]))
    survivors = []
    for kind in ("processes", "launches", "watchdogs"):
        for path in (folder / kind).glob("*.json"):
            row = read_json(path)
            if (
                "pid" in row
                and row.get("created_ticks")
                and (row["pid"], row["created_ticks"]) not in allowed
                and native.identity(row["pid"]) == ProcessIdentity(row["pid"], row["created_ticks"])
            ):
                survivors.append(
                    {"record": str(path), "pid": row["pid"], "created_ticks": row["created_ticks"]}
                )
    for path in (root / "maintenance").glob("*/processes/*.json"):
        row = read_json(path)
        if (row["pid"], row["created_ticks"]) not in allowed and native.identity(
            row["pid"]
        ) == ProcessIdentity(row["pid"], row["created_ticks"]):
            survivors.append({"record": str(path), **row})
    for path in (folder / "watchdogs").glob("*.json"):
        row = read_json(path)
        if row.get("purpose") == "bounded_maintenance" and (
            owner is None
            or row["controller_pid"] != owner.pid
            or row["owner_created_ticks"] != owner.created_ticks
        ):
            cleanup = read_json(
                folder
                / "maintenance_cleanups"
                / f"{row['controller_pid']}_{row['owner_created_ticks']}.json"
            )
            if (
                cleanup.get("survivors")
                or cleanup.get("owner_pid") != row["controller_pid"]
                or cleanup.get("owner_created_ticks") != row["owner_created_ticks"]
            ):
                raise ProtocolViolation("maintenance cleanup receipt differs")
    if survivors or (root / "controller.lock").exists():
        raise ProtocolViolation(f"F32 native processes/lock remain: {survivors}")
    closure = read_json(folder / "closure.json")
    if (
        not closure.get("safe_to_sleep")
        or closure.get("survivors")
        or closure["window_hash"] != runner.window_hash(root)
        or closure.get("execution_status_hash") != file_sha256(root / "execution_status.json")
    ):
        raise ProtocolViolation("F32 safe closure missing")
    return {
        "status": "PASS",
        "survivors": [],
        "lock_released": True,
        "closure_sha256": file_sha256(folder / "closure.json"),
        "active_maintenance": active_maintenance,
    }


def verify(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    runner.verify_source(root)
    runner.verify_local_commit(root)
    runner.verify_history_inventory(root)
    result = stopped(root)
    if (root / "final.json").exists():
        runner.verify_complete_delivery(root)
        final = read_json(root / "final.json")
        if final.get("status") != "COMPLETE":
            raise ProtocolViolation("F32 final status differs")
        for name in (
            "validation_g1.json",
            "validation_g5.json",
            "same_state_mechanism.json",
            "independent_statistics_audit.json",
        ):
            if read_json(root / name).get("status") != "PASS":
                raise ProtocolViolation(f"F32 missing passed stage: {name}")
        if (
            final["summary_sha256"] != file_sha256(root / "summary.json")
            or final["audit_sha256"] != file_sha256(root / "independent_statistics_audit.json")
            or final["mechanism_sha256"] != file_sha256(root / "same_state_mechanism.json")
        ):
            raise ProtocolViolation("F32 final artifact hashes differ")
    return result


def report(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    verify(root)
    bind = root / "report_generation.json"
    if bind.exists():
        saved = read_json(bind)
        if file_sha256(Path(saved["path"])) != saved["sha256"]:
            raise ProtocolViolation("F32 generated report changed")
        return saved
    next_number = (
        max(int(p.name.split("_", 1)[0]) for p in (ROOT / "reports").glob("[0-9]*_*.md")) + 1
    )
    path = ROOT / "reports" / f"{next_number:02d}_STAGE_F32_FROZEN_STATE_REHEARSAL_REPORT.md"
    state = read_json(root / "execution_status.json")
    body = [
        "# F32 固定局面复习实验报告",
        "",
        f"执行状态：{state['status']}；promotion=NOT_AUTHORIZED。",
        "",
        "## 协议、身份与阶段证据",
        "",
    ]
    for name in (
        "manifest.json",
        "input_manifest.json",
        "source_manifest.json",
        "seed_manifest.json",
        "budget.json",
        "training_summary.json",
        "evaluation_status.json",
        "production_banks.json",
        "validation_g1.json",
        "validation_g5.json",
        "same_state_mechanism.json",
        "independent_statistics_audit.json",
    ):
        path_item = root / name
        body.append(
            f"- {name}: `{file_sha256(path_item) if path_item.exists() else 'MISSING'}`"
            f"；本地 `{path_item}`"
        )
    if (root / "summary.json").exists():
        summary = read_json(root / "summary.json")
        body += [
            "",
            f"学习证据：{summary['learning_evidence_status']}。",
            "",
            "全部比较、五重复、逐桌结果和门槛：",
            "",
            "```json",
            json.dumps(summary, ensure_ascii=False, indent=2),
            "```",
        ]
    body += ["", "## 曲线与全部验证尝试", ""]
    for path_item in sorted(
        [*root.glob("pilot/*/receipts/*.json"), *root.glob("formal/*/receipts/*.json")]
    ):
        body.append(f"- `{path_item}` SHA256 `{file_sha256(path_item)}`")
    for path_item in sorted((root / "validation_attempts").rglob("*.json")):
        body.append(f"- `{path_item}` SHA256 `{file_sha256(path_item)}`")
    body += [
        "",
        "原F31与F30R字节和mtime核验通过；原失败证据保持保存。",
        "源码/报告由Git备份；模型、复习数据和原始评测本地保存，未声称远程备份。",
        "",
    ]
    with path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(body))
    value = {"path": str(path), "sha256": file_sha256(path), "generated_at": time.time()}
    runner.write_once(bind, value)
    return value


def backup(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    stopped(root)
    bound = read_json(root / "report_generation.json")
    report_path = Path(bound["path"])
    if file_sha256(report_path) != bound["sha256"] or not report_path.resolve().is_relative_to(
        (ROOT / "reports").resolve()
    ):
        raise ProtocolViolation("backup report binding differs")
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True, timeout=10
    ).strip()
    remote = subprocess.check_output(
        ["git", "remote", "get-url", "origin"], cwd=ROOT, text=True, timeout=10
    ).strip()
    if (
        branch != "codex/stage-f32-frozen-state-rehearsal"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ProtocolViolation("unexpected F32 branch/remote")
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True, timeout=10
    ).strip()
    if staged:
        raise ProtocolViolation("backup refuses preexisting staged work")
    relative = report_path.relative_to(ROOT).as_posix()
    subprocess.run(["git", "add", "--", relative], cwd=ROOT, check=True, timeout=10)
    subprocess.run(["git", "diff", "--cached", "--check"], cwd=ROOT, check=True, timeout=10)
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True, timeout=10
    ).strip()
    if staged != relative:
        raise ProtocolViolation("unexpected staged report scope")
    subprocess.run(
        ["git", "commit", "-m", "report: archive F32 frozen-state rehearsal results"],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=10
    ).strip()
    blob = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=ROOT, timeout=10)
    if blob.replace(b"\r\n", b"\n") != report_path.read_bytes().replace(b"\r\n", b"\n"):
        raise ProtocolViolation("committed report blob differs")
    runner.write_once(
        root / "report_local_backup.json",
        {
            "local_commit": commit,
            "report_sha256": bound["sha256"],
            "branch": branch,
            "remote": remote,
        },
    )
    attempts = []
    for index in range(2):
        command_finish = min(
            runner.active_window(root)["network_finish_at"],
            float(os.getenv("F32_CHECK_DEADLINE", "inf")),
        )
        if time.time() + 30 > command_finish:
            break
        started = time.time()
        try:
            result = subprocess.run(
                ["git", "push", "-u", "origin", branch],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            attempts.append(
                {
                    "attempt": index + 1,
                    "started_at": started,
                    "exit_code": result.returncode,
                    "output": result.stdout + result.stderr,
                }
            )
            if result.returncode == 0:
                break
        except subprocess.TimeoutExpired:
            attempts.append(
                {
                    "attempt": index + 1,
                    "started_at": started,
                    "exit_code": None,
                    "error": "TIMEOUT_30_SECONDS",
                }
            )
    value = {
        "local_commit": commit,
        "branch": branch,
        "remote": remote,
        "backup_status": "SYNCED"
        if attempts and attempts[-1]["exit_code"] == 0
        else "PUSH_PENDING",
        "attempts": attempts,
    }
    runner.write_once(root / "report_backup.json", value)
    return value


def deliver(root: Path, postcheck: bool = False) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    if postcheck and os.getenv("F32_CHECK_OWNER_PID") is not None:
        raise ProtocolViolation("postcheck must run directly after maintenance writers exit")
    check_deadline(runner.active_window(root)["delivery_finish_at"])
    stopped_result = verify(root)
    report_bind = read_json(root / "report_generation.json")
    backup_result = read_json(root / "report_backup.json")
    if file_sha256(Path(report_bind["path"])) != report_bind["sha256"]:
        raise ProtocolViolation("delivered report changed")
    name = "delivery_postcheck.json" if postcheck else "delivery_receipt.json"
    from scripts import training_process_safety as native

    own = native.identity(__import__("os").getpid())
    if own is None:
        raise ProtocolViolation("delivery writer native identity unavailable")
    if postcheck:
        receipt = read_json(root / "delivery_receipt.json")
        from scripts.training_runtime_safety import ProcessIdentity

        if native.identity(receipt["writer_pid"]) == ProcessIdentity(
            receipt["writer_pid"], receipt["writer_created_ticks"]
        ):
            raise ProtocolViolation("previous delivery writer still alive")
        if (
            receipt["report_sha256"] != report_bind["sha256"]
            or receipt["local_commit"] != backup_result["local_commit"]
        ):
            raise ProtocolViolation("delivery binding differs")
    value = {
        **stopped_result,
        "safe_to_sleep": postcheck and not stopped_result["active_maintenance"],
        "report_path": report_bind["path"],
        "report_sha256": report_bind["sha256"],
        **backup_result,
        "at": time.time(),
        "promotion_status": "NOT_AUTHORIZED",
        "writer_pid": own.pid,
        "writer_created_ticks": own.created_ticks,
    }
    runner.write_once(root / name, value)
    return value


def instrument_delivery(root: Path, postcheck: bool = False) -> dict[str, Any]:
    """Exercise actual report/writer/exit I/O without a production report or Git."""
    from scripts import train_stage_f32 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    if runner.validate_manifest(root)["run_kind"] != "INSTRUMENT":
        raise ProtocolViolation("instrument delivery cannot enter production")
    runner.verify_source(root)
    state = stopped(root)
    result = read_json(root / "instrument_result.json")
    if result.get("status") != "PASS":
        raise ProtocolViolation("instrument result incomplete")
    report_path = root / "instrument_report.json"
    receipt_path = root / "instrument_delivery.json"
    if postcheck:
        receipt = read_json(receipt_path)
        if (
            native.identity(receipt["writer_pid"])
            == ProcessIdentity(receipt["writer_pid"], receipt["writer_created_ticks"])
            or state["active_maintenance"]
        ):
            raise ProtocolViolation("instrument delivery writer remains alive")
        if file_sha256(report_path) != receipt["report_sha256"]:
            raise ProtocolViolation("instrument report changed")
        value = {
            **state,
            "safe_to_sleep": True,
            "report_sha256": receipt["report_sha256"],
            "at": time.time(),
        }
        runner.write_once(root / "instrument_delivery_postcheck.json", value)
        return value
    writer = native.identity(os.getpid())
    if writer is None:
        raise ProtocolViolation("instrument writer identity unavailable")
    runner.write_once(
        report_path,
        {
            "scope": "INSTRUMENT_ONLY_NOT_SCIENTIFIC_RESULTS",
            "result": result,
            "synthetic_audit_sha256": file_sha256(root / "synthetic_audit.json"),
            "mechanism_sha256": file_sha256(root / "same_state_mechanism.json"),
        },
    )
    value = {
        "report_sha256": file_sha256(report_path),
        "writer_pid": writer.pid,
        "writer_created_ticks": writer.created_ticks,
        "at": time.time(),
        "safe_to_sleep": False,
    }
    runner.write_once(receipt_path, value)
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=(
            "audit",
            "verify",
            "report",
            "backup",
            "deliver",
            "postcheck",
            "instrument",
            "instrument-postcheck",
        ),
    )
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    operations: dict[str, Callable[[Path], dict[str, Any]]] = {
        "audit": audit,
        "verify": verify,
        "report": report,
        "backup": backup,
        "deliver": deliver,
        "postcheck": lambda root: deliver(root, True),
        "instrument": instrument_delivery,
        "instrument-postcheck": lambda root: instrument_delivery(root, True),
    }
    print(json.dumps(operations[args.mode](args.root.resolve()), ensure_ascii=False))


if __name__ == "__main__":
    main()
