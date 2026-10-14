"""Bounded F36--F38 terminal verification, report, Git backup, and native postcheck."""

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
    from scripts import train_stage_f37 as runner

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
    from scripts import train_stage_f37 as runner

    record = read_json(root / "terminal_verification.json")
    if record.get("status") != "PASS" or record["bindings"] != terminal_bindings(root):
        raise ProtocolViolation("terminal verification binding changed")
    runner.verify_source(root)
    return stopped(root)


def report(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f37 as runner

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    fast_verify(root)
    bound = root / "report_generation.json"
    if bound.exists():
        saved = read_json(bound)
        if file_sha256(Path(saved["path"])) != saved["sha256"]:
            raise ProtocolViolation("report changed")
        return saved
    number = max(int(p.name.split("_", 1)[0]) for p in (ROOT / "reports").glob("[0-9]*_*.md")) + 1
    path = ROOT / "reports" / f"{number:02d}_STAGE_F36_F38_H_CONTINUATION_REPORT.md"
    summary = read_json(root / "summary.json")
    selected = read_json(root / "new_candidate_selection.json")
    curves = {}
    for kind in ("pilot", "formal"):
        for directory in sorted((root / kind).glob("s*")):
            curves[f"{kind}/{directory.name}"] = [
                {"path": str(p), "sha256": file_sha256(p)}
                for p in sorted((directory / "receipts").glob("update_*.json"))
            ]
    runner.write_once(
        root / "complete_update_curves.json", {"protocol": runner.PROTOCOL, "routes": curves}
    )
    diagnosis = read_json(root / "historical_dev_diagnosis.json")
    branch = read_json(root / "budget.json")["branch"]
    lines = [
        "# F36–F38 H接入、诊断与继续训练报告",
        "",
        "研究候选promotion_status=NOT_AUTHORIZED。H已新增为手动选项，F21继续默认。",
        "真实模型API整局、旧会话兼容、前端选择及跨进程恢复的通过证据见完整G1/G5。",
        "H1、main、Tag未修改；模型与原始数据仅在本地忽略目录保存。",
        "",
        "## 结果",
        f"执行分支：{branch}。",
        "",
        f"推荐角色：{summary['recommendation_role']}；证据状态：{summary['learning_evidence_status']}。",
        f"唯一N：{selected.get('N')}。",
        f"B-C方法证据：{selected.get('method')}。",
        "",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 上轮DEV诊断",
        "",
        "读取全部3584原片、14336局，逐片哈希和已有审计绝对结果一致；没有重算旧bootstrap或生成新诊断游戏。",
        "只有描述性关联；没有逐动作轨迹，不能归因为某一步选择。",
        "",
        "|模型|对P整体名次增益|对H整体名次增益|对P首位率保护线失败桌数|对H失败桌数|",
        "|---|---:|---:|---:|---:|",
    ]
    for model, row in diagnosis["comparisons"].items():
        losses = [
            sum(t["first_gain"] < -0.05 for t in row[b]["tables"].values()) for b in ("P", "H")
        ]
        lines.append(
            f"|{model}|{row['P']['overall_rank_gain']:.6f}|{row['H']['overall_rank_gain']:.6f}|{losses[0]}|{losses[1]}|"
        )
    lines += [
        "",
        "|模型|基准|M13名次增益|X9名次增益|模型池6桌名次增益|",
        "|---|---|---:|---:|---:|",
    ]
    for model, comparisons in diagnosis["comparisons"].items():
        for baseline in ("P", "H"):
            family = comparisons[baseline]["families"]
            lines.append(
                f"|{model}|{baseline}|{family['0']['rank_gain']:.6f}|{family['1']['rank_gain']:.6f}|{family['2']['rank_gain']:.6f}|"
            )
    for arm, baselines in diagnosis["first_loss_repeat_counts"].items():
        for baseline, tables in baselines.items():
            repeated = ", ".join(f"{table}({count}/3)" for table, count in tables.items() if count)
            lines.append(
                f"{arm}臂对{baseline}首位率损失>5个百分点的桌及重复次数：{repeated or '无'}。"
            )
    lines.append(
        "课程覆盖的真实记录粒度：C为原课程桶，B为28桌；不能由现存C记录推导逐桌因果关系。角色、公开机会和行为只作同现关联。"
    )
    lines += [
        "",
        "完整逐桌、重复次数、公开行为与课程样本覆盖见本地historical_dev_diagnosis.json。",
        "",
        "## 数量、时间与工程证据",
        "",
    ]
    pilot_samples = (
        sum(len(rows) for name, rows in curves.items() if name.startswith("pilot/")) * 2048
    )
    formal_samples = (
        sum(len(rows) for name, rows in curves.items() if name.startswith("formal/")) * 2048
    )
    lines.append(f"Pilot真实新增learner样本：{pilot_samples}；正式新增样本：{formal_samples}。")
    for split in ("calibration", "dev", "confirm"):
        status_path = root / f"{split}_status.json"
        games = int(read_json(status_path)["complete"]) * 4 if status_path.exists() else 0
        lines.append(f"{split}完整评测游戏数：{games}。")
    final_record = read_json(root / "final.json")
    total_wall = final_record["ended_at"] - final_record["started_at"]
    lines.append(f"从实施T0至科学终局墙钟：{total_wall:.3f}秒。")
    for name in [
        "pilot_summary.json",
        "training_summary.json",
        "dev_status.json",
        "confirm_status.json",
    ]:
        if (root / name).exists():
            value = read_json(root / name)
            lines.append(
                f"- {name}：SHA256 {file_sha256(root / name)}"
                f"；wall_seconds={value.get('wall_seconds')}"
                f"；complete={value.get('complete')}"
            )
    for stage in ("g1", "g5"):
        validation = read_json(root / f"validation_{stage}.json")
        lines.append(
            f"- 完整{stage.upper()}：{len(validation['results'])}条命令PASS，"
            f"总命令墙钟{sum(x['seconds'] for x in validation['results']):.3f}秒。"
        )
        lines.extend(
            f"  - {x['command']}：exit={x['exit_code']}，{x['seconds']:.3f}秒。"
            for x in validation["results"]
        )
    method = selected.get("method")
    if method is not None:
        interval = method["descriptive_95_ci"]
        lines.append("B-C点筛选通过。" if method["passed"] else "B-C点筛选未通过。")
        lines.append(
            "描述区间包含零，课程方法收益未获确证。"
            if interval[0] <= 0 <= interval[1]
            else "方法结论限于本轮训练重复和已知评测分布。"
        )
    lines += [
        "",
        "## 身份及归档",
        "",
        "实际Prompt：prompts/82_STAGE_F36_F38_H_CONTINUATION_PROMPT.md。",
        f"运行目录：{root}。",
        f"asset_root：{runner.ASSET_ROOT}。",
        "源码/测试/协议已在开发分支本地提交并逐Git blob核验。"
        "远程状态见report_backup.json，模型/原始数据未进入Git。",
        "最终安全停机以delivery_postcheck.json及writer实际退出复核为准，本报告写入时不提前宣称可以合盖。",
    ]
    with path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    value = {
        "path": str(path),
        "sha256": file_sha256(path),
        "curve_index_sha256": file_sha256(root / "complete_update_curves.json"),
        "terminal_verification_sha256": file_sha256(root / "terminal_verification.json"),
    }
    runner.write_once(bound, value)
    return value


def deliver(root: Path, postcheck: bool = False) -> dict[str, Any]:
    from scripts import train_stage_f37 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    if postcheck and os.getenv("F38_CHECK_OWNER_PID") is not None:
        raise ProtocolViolation("postcheck must run after maintenance owner exits")
    stopped_result = fast_verify(root)
    if postcheck:
        inventory = read_json(root / "protected_inventory.json")["files"]
        current_paths: set[str] = set()
        from scripts.f36_assets import ASSET_ROOT

        directories = [
            ASSET_ROOT / "runs/ppo_baseline" / name
            for name in (
                "stage_f31_role_only_parent_anchor",
                "stage_f30r_role_weighted_parent_anchor",
                "stage_f32_frozen_state_rehearsal",
                "stage_f33_f35_curriculum_confirmation",
            )
        ]
        directories.append(ASSET_ROOT / "runs/analysis/stage_f31_postprocess_repair_01")
        for directory in directories:
            current_paths.update(str(p) for p in directory.rglob("*") if p.is_file())
        if current_paths != set(inventory):
            raise ProtocolViolation("protected historical file set changed")
        for text, row in inventory.items():
            stat = Path(text).stat()
            if stat.st_size != row["size"] or stat.st_mtime_ns != row["mtime_ns"]:
                raise ProtocolViolation("history changed after heavy verification")
        runner.runtime_inputs(root)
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
            "F38_TERMINAL_BASE",
            str(ROOT / "runs/engineering_validation/stage_f36_f38/execution_01"),
        )
    ).resolve()
    if not terminal_base.is_relative_to(ROOT / "runs/engineering_validation/stage_f36_f38"):
        raise ProtocolViolation("terminal maintenance directory escapes authorized workspace")
    if args.mode == "postcheck":
        from scripts import train_stage_f37 as runner
        from scripts import training_process_safety as native
        from scripts.training_runtime_safety import ProcessIdentity

        finish = min(time.time() + 900, runner.active_window(args.root)["delivery_finish_at"])
        own = native.identity(os.getpid())
        if own is None:
            raise ProtocolViolation("postcheck native identity unavailable")

        from scripts.f38_native_deadline import arm_native_deadline

        arm_native_deadline(finish)
        driver_pid, driver_ticks = (
            os.getenv("F38_TERMINAL_DRIVER_PID"),
            os.getenv("F38_TERMINAL_DRIVER_TICKS"),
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
    from scripts import train_stage_f37 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    window = runner.active_window(root)
    folder = root / "windows" / window["window_id"]
    current = native.identity(os.getpid())
    allowed = {(current.pid, current.created_ticks)} if current is not None else set()
    active_maintenance = []
    owner_pid, owner_ticks = os.getenv("F38_CHECK_OWNER_PID"), os.getenv("F38_CHECK_OWNER_TICKS")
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
    from scripts import train_stage_f37 as runner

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
        branch != "codex/stage-f36-f38-h-continuation"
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
        ["git", "commit", "-m", "report: archive F36-F38 curriculum confirmation results"],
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
            float(os.getenv("F38_CHECK_DEADLINE", "inf")),
        )
        if time.time() + 30 > command_finish:
            break
        from scripts.f38_backup_budget import claim_push_attempt

        push_slot = claim_push_attempt(root, "report")
        if push_slot is None:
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
    from scripts import train_stage_f37 as runner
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
