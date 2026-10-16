"""Bounded F39--F41 verification, report, Git backup and native postcheck."""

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
        "diagnostic_schedule.json",
        "diagnostic_result.json",
        "diagnostic_trace_summary.json",
        "dev_trace_summary.json",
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
    from scripts import train_stage_f40 as runner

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
    from scripts import train_stage_f40 as runner

    record = read_json(root / "terminal_verification.json")
    if record.get("status") != "PASS" or record["bindings"] != terminal_bindings(root):
        raise ProtocolViolation("terminal verification binding changed")
    runner.verify_source(root)
    return stopped(root)


def diagnostic_explanation(root: Path, diagnostic: dict[str, Any]) -> list[str]:
    """Explain fixed observations without assigning counterfactual action quality."""
    from scripts.f39_assets import DIAGNOSTIC_TABLES

    trace = read_json(root / "diagnostic_trace_summary.json")
    result = ["", "## 固定四桌的可复现关联"]
    for table in DIAGNOSTIC_TABLES:
        gains = {m: d[table]["rank_gain"] for m, d in diagnostic["comparisons_vs_H"].items()}
        losses = [m for m, gain in gains.items() if gain < 0]
        result.append(
            f"- {table}：相对H名次增益{gains}；退步出现在{len(losses)}/3个旧C重复：{losses}。"
            "这是本轮16种子四座位的描述结果。"
        )
        h = diagnostic["visible_behavior"][f"H|{table}"]["means"]
        for model in gains:
            cell = diagnostic["visible_behavior"][f"{model}|{table}"]
            c = cell["means"]
            differences = {
                k: round(c.get(k, 0) - h.get(k, 0), 5)
                for k in (
                    "produced",
                    "sold",
                    "shipped",
                    "shipping_vp",
                    "trading_income",
                    "terminal_goods",
                    "terminal_unused_money",
                    "building_count",
                    "rounds",
                )
            }
            result.append(
                f"  - {model}：各局公开行为/终局资源均值差{differences}；"
                f"终局触发次数{cell['end_conditions']}。不同模型自然轨迹会分叉，"
                "上述差异不等于错误动作或因果效应。"
            )
            rows = [
                (key.split("|")[-1], item)
                for key, item in trace["comparisons"].items()
                if key.split("|")[:3] == ["H", table, model]
            ]
            rows.sort(key=lambda x: (-x[1]["greedy_disagreement_rate"], x[0]))
            result.append(
                "  - 在同一H轨迹局面上的动作分歧率最高三类："
                + str(
                    [
                        {
                            "kind": kind,
                            "states": item["states"],
                            "greedy_disagreement": item["greedy_disagreement_rate"],
                            "KL_H_to_C": item["mean_H_to_candidate_kl"],
                        }
                        for kind, item in rows[:3]
                    ]
                )
            )
            rounds: dict[str, list[float]] = {}
            for key, item in trace["round_comparisons"].items():
                fields = key.split("|")
                if fields[:3] == ["H", table, model]:
                    total = rounds.setdefault(fields[-1], [0, 0])
                    total[0] += item["states"]
                    total[1] += item["disagreements"]
            ordered = sorted(rounds.items(), key=lambda x: (-x[1][1] / x[1][0], int(x[0])))
            result.append(
                "  - 同局面分歧率最高三轮（轮次/局面数/分歧率）："
                + str([(r, int(v[0]), v[1] / v[0]) for r, v in ordered[:3]])
            )
    result.append(
        "首4末4采样不是全局面随机抽样；上述最高分歧项仅用于解释，不反向选择系数、课程或终点。单动作的真实价值及因果方向仍未知。"
    )
    return result


def report(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f40 as runner

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    fast_verify(root)
    bound = root / "report_generation.json"
    if bound.exists():
        value = read_json(bound)
        if file_sha256(Path(value["path"])) != value["sha256"]:
            raise ProtocolViolation("report changed")
        return value
    number = max(int(p.name.split("_", 1)[0]) for p in (ROOT / "reports").glob("[0-9]*_*.md")) + 1
    path = ROOT / "reports" / f"{number:02d}_STAGE_F39_F41_RETENTION_DIAGNOSTIC_REPORT.md"
    curves = {}
    from scripts.stage_f39_f41 import RUN_IDS

    for kind in ("pilot", "formal"):
        for run in RUN_IDS:
            receipts = sorted((root / kind / run / "receipts").glob("update_*.json"))
            curves[f"{kind}/{run}"] = [{"path": str(p), "sha256": file_sha256(p)} for p in receipts]
    runner.write_once(
        root / "complete_update_curves.json", {"protocol": runner.PROTOCOL, "routes": curves}
    )
    final = read_json(root / "final.json")
    summary = read_json(root / "summary.json")
    diagnostic = read_json(root / "diagnostic_result.json")
    audit = read_json(root / "independent_statistics_audit.json")
    sections = [
        "# F39–F41 局部退步诊断与全决策H约束配对实验报告",
        "",
        "研究范围为探索性诊断及C/K配对实验；推荐H，默认F21；无N筛选、无CONFIRM、无自动晋级或部署。",
        "",
        "## 实际结果",
        "```json",
        json.dumps(
            {
                "final": final,
                "method": summary.get("method"),
                "diagnostic": diagnostic,
                "independent_audit": audit,
            },
            ensure_ascii=False,
            indent=2,
        ),
        "```",
        "",
        "## 六终点逐桌保留诊断",
        "```json",
        json.dumps(summary.get("comparisons", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "## 解释边界",
        "轨迹与同局面策略分布支持描述性关联；角色选择、生产次数、库存或KL下降本身不是正确动作标签或因果证明。首4末4为固定采样，不是全局面随机样本。三个训练重复及95%描述区间不构成正式方法确证。",
        "",
        "## 数量与时间",
    ]
    sections.extend(diagnostic_explanation(root, diagnostic))
    sections.extend(["", "## 直接回答"])
    sections.append(
        "核心代码交付包含真实RL/micro/semantic轨迹、固定可见局面采样、统一H约束更新器、C/K完整恢复、探索统计与独立原生停机；完整G1/G5及真实仪器结果构成工程证据。"
    )
    if summary.get("method") is not None:
        method = summary["method"]
        overall = method["overall_rank_K_minus_C"]
        local = method["X9_first_K_minus_C"]
        sections.append(
            f"K相对C整体平均名次增益为{overall['overall']:+.6f}，三个重复为{overall['per_repeat']}，95%描述区间为{overall['descriptive_95_ci']}。"
        )
        sections.append(
            f"X9首位率差为{100 * local['overall']:+.3f}个百分点，"
            f"三个重复为{local['per_repeat']}，95%描述区间为{local['descriptive_95_ci']}。"
        )
        for arm in ("C", "K"):
            violations = sum(
                len(summary["comparisons"][f"s{i}{arm}"]["H"]["first_violations"]) for i in range(3)
            )
            sections.append(
                f"{arm}臂相对H的首位率越线桌数按三个训练重复合计为{violations}；完整逐桌与重复次数见下列数据及summary.json。"
            )
        trace = read_json(root / "dev_trace_summary.json")
        sections.append(
            f"DEV的固定1024局轨迹覆盖{trace['sampled_states']}个首末可见局面；按轨迹来源、桌、影子模型和决策种类分别报告KL及动作分歧，不能把不同来源局面混为同一分布。"
        )
        drift: dict[str, list[float]] = {}
        for key, item in trace["comparisons"].items():
            origin, _table, model, _kind = key.split("|")
            if origin == "H":
                values = drift.setdefault(model, [0, 0])
                values[0] += item["states"]
                values[1] += item["kl_sum"]
        sections.append(
            "在完全相同H轨迹的固定可见局面上，各正式终点的平均KL(H||learner)为"
            + str({m: v[1] / v[0] for m, v in sorted(drift.items())})
            + "。它衡量该固定局面分布上的偏移，须与上述X9/整体结果共同解读；KL更小本身不代表更强。"
        )

    else:
        sections.append(
            "本轮未进入完整正式训练/DEV；学习效果未评估。原因及实际Pilot/CAL证据见冻结budget.json，不以工程通过替代训练结论。"
        )
    sections.append(
        "所有行为解释均为关联；本轮没有单动作干预或独立CONFIRM，因此继续推荐H，不宣布新模型更强。"
    )
    for name in (
        "diagnostic_result.json",
        "pilot_summary.json",
        "training_summary.json",
        "calibration_status.json",
        "dev_status.json",
        "dev_trace_summary.json",
        "budget.json",
    ):
        p = root / name
        if p.exists():
            data = read_json(p)
            sections.append(
                f"- {name}: SHA256 {file_sha256(p)}; "
                f"wall_seconds={data.get('wall_seconds')}; complete={data.get('complete')}; "
                f"target_samples={data.get('target_samples')}"
            )
    for stage in ("g1", "g5"):
        validation = read_json(root / f"validation_{stage}.json")
        sections.append(
            f"- 完整{stage.upper()}: {len(validation['results'])}命令PASS，"
            f"总命令墙钟{sum(x['seconds'] for x in validation['results']):.3f}秒。"
        )
        sections.extend(
            f"  - {row['command']}: exit={row['exit_code']}, "
            f"seconds={row['seconds']:.3f}, log_sha256={row['log_sha256']}"
            for row in validation["results"]
        )
    sections.extend(
        [
            "",
            "## 归档与版本",
            "实际Prompt：prompts/83_STAGE_F39_F41_RETENTION_DIAGNOSTIC_PROMPT.md。",
            f"实施worktree：{ROOT}。",
            f"本轮运行根：{root}。",
            "源码、测试及协议以本地Git逐blob核验准入；远程状态见report_backup.json。模型、原片、轨迹和曲线仅在本地ignored目录，Git提交不代表它们被远程备份。",
            "main、Tag、H1和既有服务未修改。最终安全状态以delivery_postcheck.json及最后writer实际退出的外部复核为准。",
        ]
    )
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(sections) + "\n")
    value = {
        "path": str(path),
        "sha256": file_sha256(path),
        "curve_index_sha256": file_sha256(root / "complete_update_curves.json"),
        "at": time.time(),
    }
    runner.write_once(bound, value)
    return value


def deliver(root: Path, postcheck: bool = False) -> dict[str, Any]:
    from scripts import train_stage_f40 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    check_deadline(runner.active_window(root)["delivery_finish_at"])
    if postcheck and os.getenv("F41_CHECK_OWNER_PID") is not None:
        raise ProtocolViolation("postcheck must run after maintenance owner exits")
    stopped_result = fast_verify(root)
    if postcheck:
        inventory = read_json(root / "protected_inventory.json")["files"]
        current_paths: set[str] = set()
        from scripts.f39_assets import ASSET_ROOT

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
        from scripts.f39_assets import F38_ROOT, PREVIOUS_ROOT

        directories.extend([F38_ROOT, PREVIOUS_ROOT / "runs/engineering_validation/stage_f36_f38"])
        for directory in directories:
            current_paths.update(str(p) for p in directory.rglob("*") if p.is_file())
        if current_paths != set(inventory):
            raise ProtocolViolation("protected historical file set changed")
        for text, row in inventory.items():
            stat = Path(text).stat()
            if stat.st_size != row["size"] or stat.st_mtime_ns != row["mtime_ns"]:
                raise ProtocolViolation("history changed after heavy verification")
        runner.runtime_inputs(root)
        from scripts.f39_inputs import verify_original_checkout

        verify_original_checkout(runner.RUN_ROOT / "original_checkout_guard.json")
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
            "F41_TERMINAL_BASE",
            str(ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart/execution_01"),
        )
    ).resolve()
    if not terminal_base.is_relative_to(
        ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
    ):
        raise ProtocolViolation("terminal maintenance directory escapes authorized workspace")
    if args.mode == "postcheck":
        from scripts import train_stage_f40 as runner
        from scripts import training_process_safety as native
        from scripts.training_runtime_safety import ProcessIdentity

        finish = min(time.time() + 900, runner.active_window(args.root)["delivery_finish_at"])
        own = native.identity(os.getpid())
        if own is None:
            raise ProtocolViolation("postcheck native identity unavailable")

        from scripts.f38_native_deadline import arm_native_deadline

        arm_native_deadline(finish)
        driver_pid, driver_ticks = (
            os.getenv("F41_TERMINAL_DRIVER_PID"),
            os.getenv("F41_TERMINAL_DRIVER_TICKS"),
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
    from scripts import train_stage_f40 as runner
    from scripts import training_process_safety as native
    from scripts.training_runtime_safety import ProcessIdentity

    window = runner.active_window(root)
    folder = root / "windows" / window["window_id"]
    current = native.identity(os.getpid())
    allowed = {(current.pid, current.created_ticks)} if current is not None else set()
    active_maintenance = []
    owner_pid, owner_ticks = os.getenv("F41_CHECK_OWNER_PID"), os.getenv("F41_CHECK_OWNER_TICKS")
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
    from scripts import train_stage_f40 as runner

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
        branch != "codex/stage-f39-f41-retention-diagnostic"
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
        ["git", "commit", "-m", "report: archive F39-F41 retention diagnostic results"],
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
            float(os.getenv("F41_CHECK_DEADLINE", "inf")),
        )
        if time.time() + 30 > command_finish:
            break
        from scripts.f41_backup_budget import claim_push_attempt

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
    from scripts import train_stage_f40 as runner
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
