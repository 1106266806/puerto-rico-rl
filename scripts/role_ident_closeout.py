"""Independent delivery formatting and resource receipts; no scientific execution."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import encoded, read, sha
from experiment_ops.native import register

from scripts import p2_diag_monitor
from scripts import role_ident_ops as ops
from scripts.role_ident_delivery import REPORT


def deliver() -> None:
    register(ops.CONTROL / "maintenance")
    a = ops.get("analysis/revision02/summary.json")
    v = ops.get("analysis/revision02/validation.json")
    if v["status"] != "PASS":
        raise ValueError("independent validation required")
    prefix = "analysis/revision02/"
    for name in ("state_metrics", "trajectory_comparisons", "case_index"):
        raw = gzip.decompress((ops.PRIMARY / (prefix + name + ".jsonl.gz")).read_bytes())
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if len(rows) != 192:
            raise ValueError("export row count mismatch")
        # Earlier exporter added an extra separator after encoded()'s newline.
        # Retain the raw output, publish valid JSON Lines without blank records.
        data = b"".join(encoded(r) for r in rows)
        if any(not line.strip() for line in data.splitlines()):
            raise ValueError("blank JSONL record")
        ops.put(f"delivery/exports/{name}.jsonl.gz", gzip.compress(data, mtime=0), raw=True)
        if name == "state_metrics":
            role_rows = [
                dict(table=s["table"], index=s["index"], seat=s["seat"], **r)
                for s in rows
                for r in s["roles"]
            ]
            if len(role_rows) != 1042:
                raise ValueError("state-role count mismatch")
            ops.put(
                "delivery/exports/role_metrics.jsonl.gz",
                gzip.compress(b"".join(encoded(r) for r in role_rows), mtime=0),
                raw=True,
            )
    scopes = [
        ops.CONTROL / "outer",
        ops.CONTROL / "revision02/statistics",
        ops.CONTROL / "revision02/audit",
    ]
    resources = []
    for scope in scopes:
        witness: Any = p2_diag_monitor.audit(scope)  # type: ignore[no-untyped-call]
        result = read(scope / "monitor_result.json")
        resources.append(dict(scope=str(scope), witness=witness, result=result))
    unit_seconds = [
        ops.get(f"control/commands/T{t}_{i}_{s}.json")["seconds"]
        for t in range(1, 7)
        for i in range(8)
        for s in range(4)
    ]
    cost = dict(
        states=192,
        state_roles=1042,
        continuations=4168,
        source_games=192,
        extract_seconds=sum(unit_seconds),
        maximum_unit_seconds=max(unit_seconds),
        maximum_tree_rss=max(r["result"]["maximum_tree_rss"] for r in resources),
        minimum_system_free=min(r["result"]["minimum_system_free"] for r in resources),
        resource_scopes=resources,
        policy_inferences=0,
        new_games=0,
        new_continuations=0,
        supervised_updates=0,
        ppo_updates=0,
        original_failed_statistics_preserved=True,
    )
    ops.put("analysis/final_cost.json", cost)
    paths = {
        **ops.get("control/freeze.json")["files"],
        **ops.get("control/input_inventory.json")["core"],
        **ops.get("control/revision02/freeze.json")["files"],
    }
    paths["scripts/role_ident_closeout.py"] = sha(ROOT / "scripts/role_ident_closeout.py")
    out = io.BytesIO()
    provenance = []
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, digest in paths.items():
            data = (ROOT / name).read_bytes()
            origin = "verified_working_bytes"
            if ops.digest(data) != digest:
                commit = ops.get("control/freeze.json")["commit"]
                data = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT)
                if ops.digest(data) != digest:
                    raise ValueError("frozen bytes not recoverable from original commit")
                origin = commit
            provenance.append(dict(path=name, sha256=digest, origin=origin))
            z.writestr(name, data)
    ops.put("delivery/frozen_source_provenance.json", dict(files=provenance))
    ops.put("delivery/frozen_sources.zip", out.getvalue(), raw=True)
    report = ROOT / "reports" / REPORT
    text = report.read_text(encoding="utf8")
    lead = """
**本轮的主要发现是：现有两次接续选候选的信号较弱，同时终局名次压缩了大量经济差异。**
非T5五桌44/160状态所有角色四重复平均奖励并列；选择阶段95/160状态存在精确并列。
候选总体保留率115/160，但其中包含无区分信息情形；排除任一阶段全部替代角色并列后，
保留率为42/80（52.5%）。选择阶段奖励优势+0.221875，确认仅+0.014583，回落+0.207292。
这支持先研究估值与候选选择的可靠性，不能直接把现有标签用于扩大监督或PPO训练。

确认阶段219/320配对名次相同，其中196对自身得分变化、216对至少一个相对分差变化。
因此“名次没动”不等于“选角没有影响”；但主五桌候选自身总分平均反而-0.178125，
对最低分对手分差平均+0.4375，反映相对结果还受对手变化影响，不能声称整体变强。
T5全部64对仍名次相同，60对自身得分变化、63对相对分差变化；平均自身分-0.71875，
对最低分对手分差-1.390625，未见本候选规则追近对手的总体证据。

经济衔接方面，五桌终局建筑基础分+0.384375、大建筑奖励+0.021875，但VP差为-0.584375，
三部分合计-0.178125。下一完整轮时占用建筑约+0.06875、累计产货-0.56875、
公开VP-0.91875；这描述了收益构成的变化，尚不足以证明建设能力或规划协同是根因。
推荐下一步先另行设计评价敏感性与候选估值可靠性确认，再决定是否研究持续选角及联合
经济决策。四重复及六种划分共享同批数据，不能据此声称已证明重复数不足或找到根因。

"""
    # Verify every numeric takeaway against the inspected summary before publishing.
    expected = {
        "all_mean_tied": 0.275,
        "selection_tied": 0.59375,
        "candidate_retained": 0.71875,
        "confirmation_reward_gain": 0.014583333333333332,
        "optimism": 0.20729166666666665,
        "same_rank": 0.684375,
        "same_rank_score_changed": 0.6125,
        "same_rank_margin_changed": 0.675,
        "score_gain": -0.178125,
        "margin_lowest_gain": 0.4375,
    }
    for key, number in expected.items():
        if abs(a["main"][key]["mean"] - number) > 1e-12:
            raise ValueError("narrative metric mismatch " + key)
    insertion = text.index("## 原结论复现")
    text = text[:insertion] + lead + text[insertion:]
    text += """
## 原始浮点候选与精确并列的兼容处理

首次统计实现把精确数学并列的最小ID直接作为原候选，导致3状态未复现旧实现，
原失败与所有已提交回放事务完整保留。旧浮点均值在(1/3,-1)与(-1/3,-1/3)的
数学并列中可产生极小差异；T1/3/0、T1/6/3、T6/2/2的精确最小ID均为4，
旧实际选择均为6。独立修订保留旧原样浮点候选以复现原结论，精确排名组奖励仍用于
新增并列集合与差值诊断，两类字段明确分开。原回放源码、数据和失败状态没有改写。
六种二分的实际候选均按原浮点规则重现；精确最小ID选择的五桌改善+0.021875只作为
实现细节敏感性，不替换原+0.018750、不改变原训练未准入结论。
原候选按浮点值平分时取最小ID；表中“选候选并列”指精确数学并列，不能混称全部
都是旧程序通过编号决出的候选。相关原浮点最佳集合和差异标记保存在逐状态splits字段。

## 交付与运行补充

最终分析事实源为analysis/revision02/summary.json与validation.json；最初原失败保持。
规范JSONL交付位于delivery/exports/，共192状态、1042角色、192配对组（384确认配对）；
完整4168条接续经济轨迹仍位于units/。提取192条源轨迹与4168条接续均只进行一次正式
语义回放；工程测试中的少量旧轨迹回放独立于正式计数，不是新增科学对局。
角色收益仅针对本次真实隐藏实现与冻结H_role接续，不是信息集最优Q；无训练输入变更。
工厂等未单独发出收入事件的收益反映于金币状态，不能由产货事件虚构现金收入。
标准差采用总体标准差ddof=0；阶段/轮末的当前大建筑奖励只是状态分解，不是已兑现VP。
来源Prompt152原文归档；33项基础验收及1项浮点兼容负例通过，Ruff/mypy通过。
原失败根因original_float_tie_compatibility保留，修订账本累计3轮，未改名清零。

心跳已设置30分钟并绑定本聊天，实际Sol/xhigh有会话上下文证据。活跃会话期间未取得
独立自动触发回执，不以配置代替实际运行证明；本轮提前完成后删除，不等待后续触发。
本项定时触发验收未能证明，其限制不改变本地原生进程/资源/绝对截止的实际验收。
"""
    text += f"\n完整提取耗时{sum(unit_seconds):.3f}秒，最慢单元{max(unit_seconds):.3f}秒；"
    text += f"全过程作业树峰值{cost['maximum_tree_rss'] / 2**30:.4f}GiB，"
    text += f"最小系统可用{cost['minimum_system_free'] / 2**30:.4f}GiB。资源全量链已重新审计。\n"
    report.write_text(text, encoding="utf8")
    ops.put("delivery/report_export02/" + REPORT, report.read_bytes(), raw=True)


if __name__ == "__main__":
    deliver()
