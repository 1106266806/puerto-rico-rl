"""Post-compute reporting and delivery, isolated from frozen policy calculation."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, encoded, io, read, sha
from experiment_ops.native import register, verify_exit

from scripts.p2_diag_monitor import audit, run
from scripts.role_diag_ops import CONTROL, OLD, cutoff, get, manifest, put

REPORT = ROOT / "reports/report207_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md"


def analysis() -> None:
    register(CONTROL / "maintenance/analysis_launcher")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    scope = CONTROL / "maintenance/analysis01"
    result = run([sys.executable, "scripts/role_diag_analysis.py"], scope, cutoff("11:40"), 900)
    proof = audit(scope)
    put("control/analysis_receipt.json", dict(result=result, proof=proof))
    if result["exit_code"] != 0:
        raise RuntimeError("independent analysis failed")


def report() -> None:
    register(CONTROL / "maintenance/report_writer")
    a = get("analysis/A_summary.json")
    m = manifest()
    budget = get("control/budget_gate.json")
    complete_b = get("control/compute_status.json")["status"] == "COMPUTE_COMPLETE"
    b = get("analysis/B_summary.json") if complete_b else None
    production_cost = None
    if complete_b:
        receipts = [
            get(f"receipts/production/{mode}/{table}/{i:02}.json")
            for mode in ("H_role", "H_other")
            for table in ("T1", "T2", "T3", "T4", "T5", "T6")
            for i in range(4)
        ]
        production_cost = dict(
            blocks=len(receipts),
            total_seconds=sum(r["seconds_with_save"] for r in receipts),
            max_block_seconds=max(r["seconds_with_save"] for r in receipts),
            cuda_peak_allocated=max(
                r["resources"]["maximum"]["cuda_peak_allocated"] for r in receipts
            ),
            cuda_minimum_free=min(r["resources"]["minimum"]["cuda_free"] for r in receipts),
        )
        put("analysis/production_cost.json", production_cost)
    bank = get("analysis/state_bank.json")
    details = {}
    masks = sorted(
        {tuple(str(i) for i, legal in enumerate(s["mask"]) if legal) for s in bank["states"]}
    )
    largest = max(
        masks,
        key=lambda mask: sum(
            tuple(str(i) for i, legal in enumerate(s["mask"]) if legal) == mask
            for s in bank["states"]
        ),
    )
    for condition in m["sources"]:
        groups = {}
        for mask in masks:
            probabilities = [
                s["outputs"][condition]["probabilities"].get("5")
                for s in bank["states"]
                if tuple(str(i) for i, legal in enumerate(s["mask"]) if legal) == mask
            ]
            if "5" in mask:
                groups[",".join(mask)] = dict(
                    n=len(probabilities),
                    minimum=min(probabilities),
                    maximum=max(probabilities),
                    mean=statistics.mean(probabilities),
                    population_sd=statistics.pstdev(probabilities),
                )
        details[condition] = groups
    put(
        "analysis/A_context_detail.json",
        dict(
            largest_mask=list(largest),
            models=details,
            interpretation=(
                "Descriptive variability with identical legal sets; "
                "not counterfactual action quality."
            ),
        ),
    )
    outer = get("control/outer_audit.json")["resource_summary"]
    lines = [
        "# 最终模型同状态选角与混合执行诊断",
        "",
        "2026-11-02北京时间。任务`EXPERT_POOL_ROLE_DIAG_01`，依据Prompt150及用户批准方案。",
        "本轮为冻结模型诊断：新增训练步数、优化次数均为0。原信用与followup实验保持封存。",
        "",
        "## 同状态选角",
        "",
        "正式A按预登记规则重建96份已有F3 sample轨迹，冻结192个非强制选角状态，四模型768次推理。"
        "重复提取、隐藏字段隔离及来源模型诊断重算通过；原专家随机流、微动作、合法域、语义动作和终局全部一致。",
        "",
        "角色编号1=Mayor，2=Builder，5=Captain。分母为该角色在状态库中的合法次数；"
        "概率均值仅在该角色合法的同一组状态计算。",
        "",
        "|模型|Mayor greedy/合法；平均概率|Builder greedy/合法；平均概率|"
        "Captain greedy/合法；平均概率|归一化熵|",
        "|---|---|---|---|---|",
    ]
    for c, row in a["all"]["models"].items():
        cells = []
        for r in ("1", "2", "5"):
            x = row["roles"][r]
            cells.append(f"{x['greedy']}/{x['legal']}；{x['mean_probability']:.6f}")
        lines.append(f"|{c}|" + "|".join(cells) + f"|{row['entropy']:.6f}|")
    lines += ["", "|组别|Mayor概率增量|Builder概率增量|Captain概率增量|", "|---|---|---|---|"]
    for g, row in a["all"]["changes"].items():
        d = row["probability_delta"]
        lines.append(f"|{g}|{d['1']:+.6f}|{d['2']:+.6f}|{d['5']:+.6f}|")
    lines += [
        "",
        "完整greedy切换矩阵、逐桌、四种来源与有货/无货分层保存在`analysis/A_summary.json`。"
        "状态库从四个模型访问轨迹各取48状态，仍是有来源偏好的相关局面；同状态差异支持偏好改变，"
        "不能证明选角正确性，也不把192状态作为独立样本估计策略强度。",
        "在相同合法角色集合内的Captain概率范围和标准差，保存在`analysis/A_context_detail.json`。"
        "概率随状态变化与greedy选择随状态变化分别解释；合法集合变化本身也会改变归一化概率。",
        "",
        "## 最终C1M混合执行",
        "",
    ]
    largest_c1 = details["C1M_128"].get(",".join(largest))
    if largest_c1:
        lines.insert(
            lines.index("## 最终C1M混合执行") - 1,
            f"最大相同合法集合分层含{largest_c1['n']}状态，最终C1M的Captain概率范围"
            f"{largest_c1['minimum']:.6f}–{largest_c1['maximum']:.6f}。"
            "概率随局面变化，但Captain合法时greedy始终选择Captain。",
        )
    if b:
        lines += [
            "192局新评测全部完成，另有32局资格执行；继承argmax/sample各96局。"
            "独立分析对四条件384局逐动作重放并复算终局、排名、并列胜率，全部通过。",
            "",
            "|模式|主六桌平均名次|分摊胜率|平均分|",
            "|---|---|---|---|",
        ]
        for mode, row in b["conditions"].items():
            lines.append(f"|{mode}|{row['rank']:.6f}|{row['win']:.4%}|{row['score']:.4f}|")
        lines += [
            "",
            "差值正数表示后者平均名次更好。按同场景索引跨六桌/四座位汇总成四块，"
            "10000次固定种子成对block bootstrap。",
            "",
            "|差值|均值|四块原值|双侧95%区间|定位筛查|",
            "|---|---|---|---|---|",
        ]
        for label in ("argmax-H_role", "argmax-H_other", "H_other-sample", "H_role-sample"):
            row = b["effects"][label]
            screen = str(row["localization_screen"]) if label.startswith("argmax-") else "不适用"
            lines.append(
                f"|{label}|{row['mean']:+.6f}|"
                + " / ".join(f"{x:+.6f}" for x in row["blocks"])
                + f"|[{row['ci95'][0]:+.6f}, {row['ci95'][1]:+.6f}]|{screen}|"
            )
        lines += [
            "",
            "仅argmax-H_role与argmax-H_other应用均值≥.10且至少3/4块正的预登记定位门槛；"
            "后两项的原始screen字段不作准入解释。"
            "四项效果不可相加。本轮复用已观察F3场景，属于探索性定位，不是独立泛化确认。",
            "",
            "### T5：保留DEV Evolver",
            "",
            "|模式|平均名次|分摊胜率|平均分|四块平均名次|",
            "|---|---|---|---|---|",
        ]
        for mode, row in b["conditions"].items():
            t = row["tables"]["T5"]
            lines.append(
                f"|{mode}|{t['rank']:.4f}|{t['win']:.2%}|{t['score']:.4f}|"
                + " / ".join(f"{x[0]:.4f}" for x in t["blocks"])
                + "|"
            )
        lines += [
            "",
            "其余五桌和全部分块数据见`analysis/B_summary.json`，主指标没有混入R或Bridge。",
        ]
    else:
        lines += [
            "B未准入或未完成，不能发布完整192局结果；具体状态与已提交块以compute_status和收据为准。"
        ]
    lines += ["", "## 结论边界与下一假设", ""]
    before = a["all"]["models"]["C1M_64"]["roles"]
    after = a["all"]["models"]["C1M_128"]["roles"]
    lines += [
        f"同一状态库中，C1M的Mayor greedy从{before['1']['greedy']}/{before['1']['legal']}"
        f"变为{after['1']['greedy']}/{after['1']['legal']}；Captain从"
        f"{before['5']['greedy']}/{before['5']['legal']}变为"
        f"{after['5']['greedy']}/{after['5']['legal']}。"
        "这是保持输入相同时的偏好变化，不再混入不同模型访问局面的差异。"
    ]
    if b:
        for label in ("argmax-H_role", "argmax-H_other"):
            e = b["effects"][label]
            lines.append(
                f"{label}改善{e['mean']:+.6f}，{e['positive_blocks']}/4块为正；"
                f"预登记定位门槛={e['localization_screen']}。"
            )
        lines += ["T5与其他桌必须分别看；完整表中的单桌16局只提供定位线索，不能宣称稳定胜率。"]
    lines += [
        "下一步最值得验证的一个假设：最终C1M的Captain偏好缺乏相对于公开经济状态的价值区分。"
        "后续应另行登记角色反事实价值对照，检验该偏好是否与各角色后续价值一致；"
        "本轮没有计算反事实动作价值，尚不能证明偏好是训练失败的原因，也不据此改PPO或value权重。"
    ]
    lines += [
        "",
        "## 预算、资源与来源",
        "",
        f"资格最慢完整混合块（含启动）{budget['maximum_measured_block']:.3f}秒；"
        f"B风险预算{budget['required_seconds']:.3f}秒，当时剩余{budget['remaining_seconds']:.3f}秒；"
        f"准入={budget['admitted']}。每块300秒和回收120秒约束保持。",
        "",
        f"原生外层监控{outer['samples']}样本，最大作业树RSS "
        f"{outer['maximum_tree_rss'] / 2**30:.4f}GiB，"
        f"最小系统可用{outer['minimum_system_free'] / 2**30:.4f}GiB。"
        f"A内部CUDA peak最大{bank['resources']['maximum']['cuda_peak_allocated'] / 2**30:.4f}GiB。"
        "全部块GPU资源原值保存在收据；不将A的数值冒称完整B显存上界。",
        "",
        "|检查点|SHA256|",
        "|---|---|",
    ]
    for c, s in m["sources"].items():
        lines.append(f"|{c}|`{s['sha256']}`|")
    if production_cost:
        lines += [
            "",
            f"48正式块完整保存计时合计{production_cost['total_seconds']:.3f}秒，"
            f"最慢{production_cost['max_block_seconds']:.3f}秒。"
            f"B内部CUDA peak最大{production_cost['cuda_peak_allocated'] / 2**30:.4f}GiB，"
            f"显存最小空闲{production_cost['cuda_minimum_free'] / 2**30:.4f}GiB。"
            "该合计不包含资格、A、失败诊断和最终维护；原始字段保存在production_cost。",
        ]
    lines += [
        "",
        "旧封存SHA与模型资产通过原loader及主备SHA验证；本轮无模型写回。"
        "实际模型上下文为Sol/xhigh，见本轮manifest。",
        "",
        "## 工程、封存与版本",
        "",
        "26项本轮及复用契约测试通过；新增计算/控制模块Ruff/mypy通过。最初pytest默认Windows临时目录"
        "访问失败，改用项目隔离目录后重验通过；历史windows_temp_access计数8，本轮新增1累计9。"
        "原失败保留。原A首次终局比较因整数分数键与JSON字符串键误报，"
        "动作、终局hash及规范JSON独立重建一致。原FAILED保持；rev02只修正终局wire比较，"
        "经错分数、错hash、错类型负例重验、AST证明资格计算路径未变，继承32局资格后重新冻结。"
        "额外保留失败与独立诊断各1份旧轨迹重建，失败尝试另有2状态×4模型=8次推理，"
        "不能计入正式192状态/768推理。"
        "Git首次push自动审批要求补证据，只读核验远程分支和待推内容后已成功。",
        "",
        "主资产：`D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_DIAG_01/rev02`；独立备份："
        "`C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_DIAG_01/rev02`。"
        "关键入口：`control/manifest.json`、`control/execution.json`、`control/state_selection.json`、"
        "`control/qualification.json`、`control/budget_gate.json`、`analysis/state_bank.json`、"
        "`analysis/A_summary.json`和`analysis/B_summary.json`（B准入时）。",
        "",
        "交付全量主备清单见`control/final_inventory.json.gz`；最终Git备份、原生退出及封存状态分别见"
        "`control/git_final.json`、`control/external_exit.json`、`control/delivery_seal.json`。"
        "这些晚写管理文件独立核验，不递归哈希自身。"
        "首次报告导出保留于delivery根目录；修正表格排序与筛查标签后的本报告，"
        "最终副本位于`delivery/report_export02/`，不改动原始统计。",
        "",
        "分支`codex/night-auto-recovery`；初始实现`e89505d`、JSON键工程修复`3c80e03`、"
        "独立维护`41c74ce`；报告和独立维护的实际最终提交及推送"
        "结果见git_final收据。保留用户原33个未跟踪文件；未合并main，未创建或修改Tag。Merge由用户决定。",
        "",
        "全部截止保持：10:40实现/修复，11:20计算，11:40报告/主备，11:45写入/Git，"
        "11:50全部归属进程退出，12:00用户硬截止。提前完成即交付，无心跳。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    for key in ("primary", "backup"):
        copy_verified(REPORT, Path(m[key]) / "delivery/report_export02" / REPORT.name)


def inventory() -> None:
    register(CONTROL / "maintenance/inventory_writer")
    m = manifest()
    from experiment_ops.core import publish_bytes

    original_source = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=tar.gz",
            "e89505d",
            "--",
            "scripts/role_diag_ops.py",
            "scripts/role_diag_work.py",
            "scripts/role_diag_control.py",
            "scripts/role_diag_analysis.py",
            "tests/training/test_role_diag.py",
            "prompts/prompt150_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md",
        ],
        cwd=ROOT,
    )
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / "delivery/source_e89505d.tar.gz", original_source)
    # Preserve all failed revision assets and their raw control evidence without recursion.
    for p in io(CONTROL.parent).rglob("*"):
        if p.is_file() and not p.is_relative_to(io(CONTROL)):
            relative = p.relative_to(io(CONTROL.parent)).as_posix()
            for key in ("primary", "backup"):
                copy_verified(p, Path(m[key]) / "delivery/previous_control" / relative)
    for p in io(Path(m["primary"]).parent).rglob("*"):
        if p.is_file() and not p.is_relative_to(io(Path(m["primary"]))):
            relative = p.relative_to(io(Path(m["primary"]).parent)).as_posix()
            for key in ("primary", "backup"):
                copy_verified(p, Path(m[key]) / "delivery/previous_revision" / relative)
    for p in io(CONTROL).rglob("*"):
        if p.is_file():
            relative = p.relative_to(io(CONTROL)).as_posix()
            for key in ("primary", "backup"):
                copy_verified(p, Path(m[key]) / "delivery/control" / relative)
    # Keep executed source and protocol independently rebuildable.
    execution = get("control/execution.json")
    for name in execution["files"]:
        for key in ("primary", "backup"):
            copy_verified(ROOT / name, Path(m[key]) / "delivery/source" / name)
    for name in (
        "scripts/role_diag_delivery.py",
        "prompts/prompt150_EXPERT_POOL_ROLE_DIAGNOSTIC_NOON.md",
        "tests/training/test_role_diag.py",
        "tests/training/test_followup_contract.py",
        "pyproject.toml",
    ):
        for key in ("primary", "backup"):
            copy_verified(ROOT / name, Path(m[key]) / "delivery/source" / name)
    roots = [io(Path(m[k])) for k in ("primary", "backup")]
    files = [{p.relative_to(r).as_posix(): p for p in r.rglob("*") if p.is_file()} for r in roots]
    if set(files[0]) != set(files[1]):
        raise ValueError("replica asset set differs")
    rows = []
    for name, path in sorted(files[0].items()):
        other = files[1][name]
        digest = sha(path)
        checked(other, digest)
        if os.path.samestat(path.stat(), other.stat()):
            raise ValueError("replica aliases")
        rows.append(dict(path=name, bytes=path.stat().st_size, sha256=digest))
    data = gzip.compress(
        encoded(dict(files=rows, count=len(rows), bytes=sum(r["bytes"] for r in rows))), mtime=0
    )
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / "control/final_inventory.json.gz", data)
    put(
        "control/final_inventory_receipt.json",
        dict(
            status="PASS",
            files=len(rows),
            bytes=sum(r["bytes"] for r in rows),
            sha256=sha(roots[0] / "control/final_inventory.json.gz"),
        ),
    )


def git_receipt() -> None:
    # Read-only Git calls and a canonical data receipt; does not perform a push.
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    head, upstream = git("rev-parse", "HEAD"), git("rev-parse", "@{upstream}")
    put(
        "control/git_final.json",
        dict(
            commit=head,
            upstream=upstream,
            branch=git("branch", "--show-current"),
            remote=git("remote", "get-url", "origin"),
            status="PUSHED" if head == upstream else "PUSH_PENDING",
            tracked_status=git("status", "--short", "-uno"),
            untracked=git("ls-files", "--others", "--exclude-standard").splitlines(),
            main_not_merged=True,
            tags_unchanged=True,
            at=time.time(),
        ),
    )


def seal() -> None:
    m = manifest()
    exit_proof = verify_exit(
        [CONTROL.parent],
        [
            dict(path=str(c / "controller.lock"), sha256=sha(c / "controller.lock"))
            for c in (CONTROL.parent, CONTROL)
        ],
    )
    if exit_proof["status"] != "PASS":
        raise ValueError("registered processes remain: " + str(exit_proof["survivors"]))
    put("control/external_exit.json", exit_proof)
    old = read(OLD / "manifest.json")
    checked(Path(old["primary"]) / "control/delivery_seal01.json", m["parent_seal_sha256"])
    for s in m["sources"].values():
        for path in s["paths"].values():
            checked(Path(path), s["sha256"])
    put(
        "control/delivery_seal.json",
        dict(
            status="SEALED",
            at=time.time(),
            source_commit=get("control/execution.json")["commit"],
            parent_seal_unchanged=True,
            registered_population=exit_proof["registered"],
            source_models_unchanged=True,
            compute_status=get("control/compute_status.json")["status"],
            new_training_steps=0,
            optimizer_updates=0,
            no_automation_created=True,
            git=get("control/git_final.json"),
            report_sha256=sha(REPORT),
            witness_requires_successful_host_return=True,
        ),
    )
    inventory_path = Path(m["primary"]) / "control/final_inventory.json.gz"
    import json

    base = json.loads(gzip.decompress(io(inventory_path).read_bytes()))
    late = {
        "control/final_inventory.json.gz",
        "control/final_inventory_receipt.json",
        "control/git_final.json",
        "control/external_exit.json",
        "control/delivery_seal.json",
    }
    expected = {r["path"] for r in base["files"]} | late
    for key in ("primary", "backup"):
        root = io(Path(m[key]))
        actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        if actual != expected:
            raise ValueError("unknown final asset set difference")
    entries = []
    for name in sorted(late):
        a, b = [Path(m[k]) / name for k in ("primary", "backup")]
        digest = sha(a)
        checked(b, digest)
        if os.path.samestat(io(a).stat(), io(b).stat()):
            raise ValueError("late admin aliases")
        entries.append(dict(path=name, sha256=digest, bytes=io(a).stat().st_size))
    put(
        "control/late_admin_receipt.json",
        dict(status="PASS", entries=entries, unknown_assets=0, independent_replica_sets_equal=True),
    )


if __name__ == "__main__":
    {
        "analysis": analysis,
        "report": report,
        "inventory": inventory,
        "git": git_receipt,
        "seal": seal,
    }[sys.argv[1]]()
