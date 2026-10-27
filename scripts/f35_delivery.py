"""Bounded F33--F35 terminal verification, report, Git backup, and native postcheck."""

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

from scripts.stage_f20 import file_sha256  # noqa: E402
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json  # noqa: E402


def terminal_bindings(root: Path) -> dict[str, str]:
    names = (
        "manifest.json",
        "source_manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "historical_selection.json",
        "new_candidate_selection.json",
        "confirmation_candidates.json",
        "summary.json",
        "independent_statistics_audit.json",
        "final.json",
        "validation_g1.json",
        "validation_g5.json",
        "protected_inventory.json",
        "windows/0001/closure.json",
        "execution_status.json",
        "budget.json",
        "training_summary.json",
        "endpoint_models.json",
        "dev_task_manifest.json",
        "dev_status.json",
        "confirm_task_manifest.json",
        "confirm_status.json",
    )
    return {n: file_sha256(root / n) for n in names if (root / n).exists()}


def verify(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner

    check_deadline(runner.active_window(root)["compute_finish_at"])
    runner.verify_source(root)
    runner.verify_local_commit(root)
    runner.verify_history_inventory(root)
    runner.verify_complete_delivery(root)
    result = stopped(root)
    value = {
        "status": "PASS",
        "bindings": terminal_bindings(root),
        "native_stopped": result,
        "verified_at": time.time(),
    }
    runner.write_once(root / "terminal_verification.json", value)
    return value


def fast_verify(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner

    record = read_json(root / "terminal_verification.json")
    if record.get("status") != "PASS" or record["bindings"] != terminal_bindings(root):
        raise ProtocolViolation("terminal verification binding changed")
    runner.verify_source(root)
    return stopped(root)


def report(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    fast_verify(root)
    bound = root / "report_generation.json"
    if bound.exists():
        saved = read_json(bound)
        if file_sha256(Path(saved["path"])) != saved["sha256"]:
            raise ProtocolViolation("report changed")
        return saved
    next_number = (
        max(int(p.name.split("_", 1)[0]) for p in (ROOT / "reports").glob("[0-9]*_*.md")) + 1
    )
    path = ROOT / "reports" / f"{next_number:02d}_STAGE_F33_F35_CURRICULUM_CONFIRMATION_REPORT.md"
    summary = read_json(root / "summary.json")
    historical = read_json(root / "historical_selection.json")
    selection = read_json(root / "new_candidate_selection.json")
    curve_rows = []
    for receipt in sorted(
        [*root.glob("pilot/*/receipts/*.json"), *root.glob("formal/*/receipts/*.json")]
    ):
        curve_rows.append(
            {"path": str(receipt), "sha256": file_sha256(receipt), "receipt": read_json(receipt)}
        )
    index = root / "complete_update_curves.json"
    runner.write_once(index, {"updates": len(curve_rows), "rows": curve_rows})
    phases = {
        n: read_json(root / n)
        for n in (
            "pilot_summary.json",
            "training_summary.json",
            "dev_status.json",
            "confirm_status.json",
        )
        if (root / n).exists()
    }
    final = read_json(root / "final.json")
    transitions = sorted(
        [read_json(p) for p in (root / "phase_history").glob("*.json")],
        key=lambda row: row["started_at"],
    )
    durations: dict[str, float] = {}
    for transition_index, row in enumerate(transitions):
        end = (
            transitions[transition_index + 1]["started_at"]
            if transition_index + 1 < len(transitions)
            else final["ended_at"]
        )
        durations[row["phase"]] = durations.get(row["phase"], 0.0) + end - row["started_at"]
    durations["G1_COMMANDS"] = sum(
        row["seconds"] for row in read_json(root / "validation_g1.json")["results"]
    )
    durations["G5_COMMANDS"] = sum(
        row["seconds"] for row in read_json(root / "validation_g5.json")["results"]
    )
    durations["TOTAL_THROUGH_SCIENTIFIC_CLOSE"] = final["ended_at"] - final["started_at"]
    body = [
        "# F33–F35 课程覆盖与独立确认报告",
        "",
        "执行状态：COMPLETE；promotion=NOT_AUTHORIZED。",
        "",
        f"历史候选 H：{historical['historical_model_id']}，"
        f"身份 {historical['H']['identity']}。历史提名不改写旧实验结论。",
        f"新课程方法筛选：{selection.get('method', '正式训练因预算未准入')}。",
        f"独立确认：{summary['learning_evidence_status']}；推荐角色：{summary['recommendation_role']}。",
        "具体检查点验收与课程方法证据分别报告；候选没有自动部署。",
        "",
        "原二十八桌为已知课程分布；九张新增桌仅检验跨组合表现。",
        "",
        "## 完整结果与选择依据",
        "",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 各阶段实际耗时与计数",
        "",
        "```json",
        json.dumps(durations, ensure_ascii=False, indent=2),
        "```",
        "",
        "```json",
        json.dumps(phases, ensure_ascii=False, indent=2),
        "```",
        "",
        f"完整更新曲线：{len(curve_rows)} updates；本地索引 {index}；SHA256 {file_sha256(index)}。",
        "",
        "## 全部历史候选收益／损失",
        "",
        "```json",
        json.dumps(historical["scores"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## 终局凭证",
        "",
    ]
    for name, digest in terminal_bindings(root).items():
        body.append(f"- `{root / name}` SHA256 `{digest}`")
    body += [
        "",
        "原模型、历史输入、原始结果按 protected_inventory 核验。",
        "源码和报告由 Git 保存；模型、检查点、原始对局与曲线索引仅本地忽略保存，未声称远程备份。",
        "安全停机结论以报告生成后独立 delivery_postcheck 凭证和其写入进程实际退出为准。",
        "",
    ]
    with path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(body))
    value = {
        "path": str(path),
        "sha256": file_sha256(path),
        "generated_at": time.time(),
        "curve_index_sha256": file_sha256(index),
    }
    runner.write_once(bound, value)
    return value


def deliver(root: Path, postcheck: bool = False) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    if postcheck and os.getenv("F35_CHECK_OWNER_PID") is not None:
        raise ProtocolViolation("postcheck must run after maintenance owner exits")
    stopped_result = fast_verify(root)
    bound, backup_result = (
        read_json(root / "report_generation.json"),
        read_json(root / "report_backup.json"),
    )
    report_path = Path(bound["path"])
    if file_sha256(report_path) != bound["sha256"]:
        raise ProtocolViolation("delivered report changed")
    if file_sha256(root / "complete_update_curves.json") != bound["curve_index_sha256"]:
        raise ProtocolViolation("complete curve index changed")
    blob = subprocess.check_output(
        [
            "git",
            "show",
            f"{backup_result['local_commit']}:{report_path.relative_to(ROOT).as_posix()}",
        ],
        cwd=ROOT,
        timeout=30,
    )
    if blob.replace(b"\r\n", b"\n") != report_path.read_bytes().replace(b"\r\n", b"\n"):
        raise ProtocolViolation("delivered report Git blob differs")
    own = native.identity(os.getpid())
    if own is None:
        raise ProtocolViolation("postcheck native identity unavailable")
    if postcheck:
        previous = read_json(root / "delivery_receipt.json")
        if native.identity(previous["writer_pid"]) == ProcessIdentity(
            previous["writer_pid"], previous["writer_created_ticks"]
        ):
            raise ProtocolViolation("previous writer still alive")
        if (
            previous["report_sha256"] != bound["sha256"]
            or previous["local_commit"] != backup_result["local_commit"]
        ):
            raise ProtocolViolation("delivery receipt binding differs")
    value = {
        **stopped_result,
        **backup_result,
        "report_path": bound["path"],
        "report_sha256": bound["sha256"],
        "safe_to_sleep": postcheck and not stopped_result["active_maintenance"],
        "writer_pid": own.pid,
        "writer_created_ticks": own.created_ticks,
        "at": time.time(),
        "promotion_status": "NOT_AUTHORIZED",
    }
    runner.write_once(
        root / ("delivery_postcheck.json" if postcheck else "delivery_receipt.json"), value
    )
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=(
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
    terminal_base = Path(
        os.getenv(
            "F35_TERMINAL_BASE",
            str(ROOT / "runs/engineering_validation/stage_f33_f35/execution_01"),
        )
    ).resolve()
    if not terminal_base.is_relative_to(ROOT / "runs/engineering_validation/stage_f33_f35"):
        raise ProtocolViolation("terminal maintenance directory escapes authorized workspace")
    if args.mode == "postcheck":
        import threading

        from scripts import train_stage_f34 as runner
        from scripts import training_process_safety as native
        from scripts.training_runtime_safety import ProcessIdentity

        finish = min(time.time() + 900, runner.active_window(args.root)["delivery_finish_at"])
        own = native.identity(os.getpid())
        if own is None:
            raise ProtocolViolation("postcheck native identity unavailable")

        def deadline_reaper() -> None:
            while time.time() < finish:
                time.sleep(min(0.5, max(0.001, finish - time.time())))
            for child in native.descendants(own).values():
                native.terminate(child, min(time.time() + 2, runner.DEADLINE_AT))
            native.terminate(own, min(time.time() + 2, runner.DEADLINE_AT))

        threading.Thread(target=deadline_reaper, daemon=True).start()
        driver_pid, driver_ticks = (
            os.getenv("F35_TERMINAL_DRIVER_PID"),
            os.getenv("F35_TERMINAL_DRIVER_TICKS"),
        )
        if driver_pid and driver_ticks:
            driver = ProcessIdentity(int(driver_pid), int(driver_ticks))
            wait_finish = min(time.time() + 15, finish)
            while native.identity(driver.pid) == driver:
                if time.time() >= wait_finish:
                    raise ProtocolViolation("terminal driver has not actually exited")
                time.sleep(0.1)
        base = terminal_base
        for name in ("engineering_guardian_native.json", "window_guardian_native.json"):
            if (base / name).exists():
                row = read_json(base / name)
                if native.identity(row["pid"]) == ProcessIdentity(row["pid"], row["created_ticks"]):
                    raise ProtocolViolation("a terminal guardian remains alive")
    if args.mode in {"instrument", "instrument-postcheck"}:
        result = instrument_delivery(args.root, args.mode == "instrument-postcheck")
    elif args.mode in {"deliver", "postcheck"}:
        result = deliver(args.root, args.mode == "postcheck")
    else:
        result = {"verify": verify, "report": report, "backup": backup}[args.mode](args.root)
    print(json.dumps(result, ensure_ascii=False))
    if args.mode == "postcheck":
        assert own is not None
        runner.write_once(
            terminal_base / "terminal_postcheck_result.json",
            {
                "status": "PASS",
                "receipt_sha256": file_sha256(args.root / "delivery_postcheck.json"),
                "writer": {"pid": own.pid, "created_ticks": own.created_ticks},
                "at": time.time(),
            },
        )
    return 0


def stopped(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    window = runner.active_window(root)
    folder = root / "windows" / window["window_id"]
    current = native.identity(os.getpid())
    allowed = {(current.pid, current.created_ticks)} if current is not None else set()
    active_maintenance = []
    owner_pid, owner_ticks = os.getenv("F35_CHECK_OWNER_PID"), os.getenv("F35_CHECK_OWNER_TICKS")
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
        raise ProtocolViolation(f"F35 native processes/lock remain: {survivors}")
    closure = read_json(folder / "closure.json")
    if (
        not closure.get("safe_to_sleep")
        or closure.get("survivors")
        or closure["window_hash"] != runner.window_hash(root)
        or closure.get("execution_status_hash") != file_sha256(root / "execution_status.json")
    ):
        raise ProtocolViolation("F35 safe closure missing")
    return {
        "status": "PASS",
        "survivors": [],
        "lock_released": True,
        "closure_sha256": file_sha256(folder / "closure.json"),
        "active_maintenance": active_maintenance,
    }


def backup(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f34 as runner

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
        branch != "codex/stage-f33-f35-curriculum-confirmation"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ProtocolViolation("unexpected F35 branch/remote")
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
        ["git", "commit", "-m", "report: archive F33-F35 curriculum confirmation results"],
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
            float(os.getenv("F35_CHECK_DEADLINE", "inf")),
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
    remote_commit = None
    remote_check = None
    if attempts and attempts[-1]["exit_code"] == 0 and time.time() + 10 < command_finish:
        try:
            query = subprocess.run(
                ["git", "ls-remote", "origin", f"refs/heads/{branch}"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=10,
            )
            remote_check = {"exit_code": query.returncode, "output": query.stdout + query.stderr}
            if query.returncode == 0 and query.stdout.split():
                remote_commit = query.stdout.split()[0]
        except subprocess.TimeoutExpired:
            remote_check = {"exit_code": None, "reason": "REMOTE_CHECK_TIMEOUT"}
    value = {
        "local_commit": commit,
        "branch": branch,
        "remote": remote,
        "backup_status": "SYNCED" if remote_commit == commit else "PUSH_PENDING",
        "remote_verified_commit": remote_commit,
        "remote_check": remote_check,
        "attempts": attempts,
    }
    runner.write_once(root / "report_backup.json", value)
    return value


def instrument_delivery(root: Path, postcheck: bool = False) -> dict[str, Any]:
    """Exercise actual report/writer/exit I/O without a production report or Git."""
    from scripts import train_stage_f34 as runner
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


if __name__ == "__main__":
    raise SystemExit(main())
