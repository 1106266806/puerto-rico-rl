"""Source-backed completion report and the existing independent D/F archive checks."""

# ruff: noqa: E402
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish_bytes, sha
from experiment_ops.native import register, verify_exit

from puerto_rico.rl import objective_spec as spec
from scripts import generalist_delivery as old
from scripts import objective_ops as ops
from scripts.objective_binding import adapted, bind

SCOPE = ops.CONTROL.parent / "objective_delivery_01"


def scopes():
    return [ops.CONTROL, SCOPE]


_delivery = bind(old, ops=ops, scopes=scopes)
inventory = _delivery.inventory
archive = adapted(
    old.archive,
    vars(_delivery),
    [
        ('"generalist_delivery_01"', '"objective_delivery_01"'),
    ],
)


def report():
    register(SCOPE / "report")
    ops.freeze_check()
    status = ops.get("control/status.json")
    rows = []
    total = 0
    for arm in spec.ARMS:
        for s in range(3):
            row = ops.latest(arm, s)
            u = row["update"] if row else 0
            total += u
            rows.append((arm, s, u))
    dev = midpoint = test = 0
    for path in (ops.PRIMARY / "evaluation").rglob("*.json"):
        value = ops.get(path.relative_to(ops.PRIMARY).as_posix())
        if value["table"].startswith("X"):
            test += value["games"]
        else:
            dev += value["games"]
    for path in (ops.PRIMARY / "midpoint").rglob("*.json"):
        midpoint += ops.get(path.relative_to(ops.PRIMARY).as_posix())["games"]
    complete = status["status"] == "SCIENTIFIC_COMPLETE"
    if complete and (total != 1152 or dev != 6464 or midpoint != 576):
        raise ValueError("completion report disagrees with immutable scientific counts")
    manifest = ops.get("control/manifest.json")
    lines = [
        "# 旧P终局目标与折扣对照结果",
        "",
        f"任务：{spec.TASK}；实际状态：{status['status']}。",
        f"正式完成{total}/1152次更新、{total * 2048}/2359296微步；"
        f"开发评测{dev + midpoint}/7040局；保留TEST {test}/3584局。",
        "工程更新、恢复对照及诊断重放不计入上述生产数量。",
        "",
        "A为旧P继续训练，γ=.99；B取消语义时间折扣，γ=1；C在B上增加固定终局分差项.1*tanh((自身分-平均对手分)/20)。",
        "三组均从配对P0/P1/P2权重出发，重置Adam和环境；三个父模型共享更早母体，结论不代表三个独立从零初始化。",
        "第64次仅中期诊断，第128次唯一正式终点；固定对手池，无新增自身快照、模仿或搜索。",
        "",
        "|组别|父模型|完成更新|",
        "|---|---|---:|",
    ]
    lines += [f"|{a}|P{s}|{u}|" for a, s, u in rows]
    if complete:
        summary = ops.get("analysis/summary.json")
        selection = ops.get("analysis/selection.json")
        lines += [
            "",
            "## 机制比较",
            "",
            "正名次改善表示优于基准；区间已按两项机制比较校正。",
            "",
            "|比较|名次改善|97.5%区间|三个路径|完整支持|",
            "|---|---:|---|---|---|",
        ]
        for name, row in summary["mechanisms"].items():
            lines.append(
                f"|{name}|{row['mean']:.6f}|{row['interval']}|{row['per_seed']}|{row['supported']}|"
            )
        lines += [
            "",
            "## 相对旧P的实际实力",
            "",
            "|组|综合名次改善|98⅓%区间|D2改善|D2胜率变化|准入|",
            "|---|---:|---|---:|---:|---|",
        ]
        for arm, row in summary["practical"].items():
            lines.append(
                f"|{arm}|{row['mean']:.6f}|{row['interval']}|{row['d2_rank_gain']:.6f}|{row['d2_win_gain']:.2%}|{row['eligible']}|"
            )
        lines += ["", f"保留TEST候选：{selection['arm']}。"]
        if selection["eligible"]:
            if test != 3584:
                raise ValueError("selected candidate missing full TEST")
            confirmation = ops.get("analysis/test.json")
            lines.append(
                f"保留测试确认通过：{confirmation['confirmed']}；完整区间见analysis/test.json。"
            )
        else:
            lines.append("所有候选未达到冻结开发准入标准，按协议不运行TEST；这不属于时间不足跳过。")
        lines += [
            "",
            "分桌、三父模型路径、敏感性模式和配对统计见analysis/summary.json。",
            "单独分差或训练奖励上涨不构成实力通过；护栏点估计不是统计非劣证明。",
        ]
    else:
        lines += [
            "",
            "本轮不完整，保留完整恢复点与缺失清单，不发布完整机制或确认通过结论。",
            json.dumps(status, ensure_ascii=False),
        ]
    failures = ops.failure_history()
    lines += [
        "",
        "## 工程、备份与退出边界",
        "",
        f"本任务工程失败记录{len(failures)}条，见control/engineering_failures；历史继承账本保持，不清零。",
        f"主资产：{ops.PRIMARY}；实际备份：{ops.BACKUP}。模型、Adam、RNG和在途状态不因Git提交获得远程备份。",
        "主备逐文件SHA与归档有各自采集时点；最后writer、Git和封存收据仍需其退出后的独立外部核验。本文不自证最后writer已退出。",
        "北京时间2026-11-09：07:00修复、07:30科学、08:00报告、08:10写入/Git、08:20外部核验、08:30全部退出；截止不延长。",
        "开发分支codex/next-generation-ai；未合并main、未创建或修改Tag、未自动部署；Merge由用户决定。",
        f"科学冻结提交：{ops.get('control/freeze.json')['commit']}；执行身份：{manifest['context']}。",
        "归档：prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md，report231_OBJECTIVE_READONLY_DIAGNOSTIC.md及docs/objective-refinement-protocol.md。",
    ]
    number = (
        max(
            int(m.group(1))
            for p in (ROOT / "reports").iterdir()
            if (m := re.match(r"(?:report)?(\d+)_", p.name))
        )
        + 1
    )
    path = ROOT / f"reports/report{number}_OBJECTIVE_REFINEMENT_FINAL_DELIVERY.md"
    raw = ("\n".join(lines) + "\n").encode("utf8")
    publish_bytes(path, raw)
    ops.put("delivery/report.md", raw, True)
    ops.put(
        "delivery/report_identity.json",
        dict(path=str(path), sha256=sha(path), status=status["status"]),
    )
    print(path, flush=True)


def witness():
    result = verify_exit(scopes(), [])
    print(json.dumps(result), flush=True)
    if result["status"] != "PASS":
        raise ValueError("objective processes still live")


if __name__ == "__main__":
    {"report": report, "inventory": inventory, "archive": archive, "witness": witness}[
        sys.argv[1]
    ]()
