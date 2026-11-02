"""Read-only findings, immutable report export and externally witnessed closeout."""

# ruff: noqa: E402, E501 -- report prose follows the archived presentation.
from __future__ import annotations

import gzip
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import encoded, sha

from scripts import role_ident_ops as ops

REPORT = "report212_EXPERT_POOL_ROLE_IDENTIFIABILITY_FINAL_REPORT.md"


def report() -> None:
    a, v = ops.get("analysis/summary.json"), ops.get("analysis/validation.json")
    if v["status"] != "PASS":
        raise ValueError("independent validation required")

    def value(name: str) -> str:
        x = a["main"][name]
        return f"{x['mean']:.6f}；95%场景块区间[{x['ci95'][0]:.6f}, {x['ci95'][1]:.6f}]"

    text = f"""# 角色价值可辨识性与候选稳定性分析

任务`{ops.ID}`；依据Prompt152与用户批准计划，由实际GPT-6.1 Sol/xhigh单主实施。
仅分析原A域，完整192状态、1042状态—角色组合、4168条已有接续；192条源轨迹及
4168条接续全部语义回放，终局hash、分数、competition rank、并列胜率及原奖励通过。
新增对局/接续/策略推理/监督更新/PPO更新全部0，CPU单工作进程，无GPU使用。
本次属于事后探索；原筛选失败保持，未重开B/C、未部署或自动启动后续实验。

## 原结论复现

原0/1重复选非greedy候选、平分最小动作ID，2/3确认；选择依据原dense排名组奖励，
名次改善依据competition rank，两者在并列时不可互换。五桌等权均值
{a["original_reproduction"]["mean"]:+.6f}，八块
{" / ".join(f"{x:+.6f}" for x in a["original_reproduction"]["blocks"])}，
95%区间{a["original_reproduction"]["ci95"]}。候选及逐状态效果全部重现；原训练未准入。

## 可辨识性与稳定性

|非T5五桌指标|结果|
|---|---|
|四重复平均奖励全部角色并列状态比例|{value("all_mean_tied")}|
|单重复内全部角色并列比例|{value("tied_repeat_rate")}|
|greedy属于样本内最佳集合比例|{value("greedy_in_best")}|
|最佳集合平均大小|{value("best_size")}|
|最佳与次佳均值差（最佳并列记0）|{value("top_gap")}|
|选候选时存在并列比例|{value("selection_tied")}|
|选择阶段候选奖励优势|{value("selection_reward_gain")}|
|确认阶段候选奖励优势|{value("confirmation_reward_gain")}|
|奖励优势回落（选择减确认）|{value("optimism")}|
|两阶段最佳替代集合Jaccard|{value("jaccard")}|
|候选仍在确认最佳集合比例（含无区分信息）|{value("candidate_retained")}|
|任一阶段全部替代角色并列比例|{value("uninformative")}|
|确认奖励改善/持平/变差比例|{a["main"]["positive"]["mean"]:.4f} / {a["main"]["zero"]["mean"]:.4f} / {a["main"]["negative"]["mean"]:.4f}|
|选择并列候选等权后的确认名次改善|{value("equal_tie_rank_gain")}|

无区分信息状态不能被“候选保持一致”当作强稳定证据。排除任一阶段全部替代角色
并列后的候选保留分子/分母及比例：{a["main_counts"]["informative_retained"]}。
四次重复和八个场景块限制推断能力；样本内最佳不是真实最优，不做单状态显著性声明。

六种二选二划分结果（共享同批数据，不增加样本量、不择优）：

|选择重复|确认名次改善|确认奖励改善|无区分信息状态数（/160）|
|---|---:|---:|---:|
"""
    for x in a["splits"]:
        text += f"|{x['choose']}|{x['rank']['mean']:+.6f}|{x['reward']['mean']:+.6f}|{x['uninformative']}|\n"
    text += "\n## 名次遮蔽与逐桌结果\n\n"
    text += "|桌型|状态|全部角色均值并列|选候选并列|确认名次改善|自身分变化|对最低分对手分差改善|\n|---|---:|---:|---:|---:|---:|---:|\n"
    for t, x in a["tables"].items():
        text += (
            f"|{t}|{x['n']}|{x['all_mean_tied']['mean']:.4f}|"
            f"{x['selection_tied']['mean']:.4f}|{x['confirmation_rank_gain']['mean']:+.6f}|"
            f"{x['score_gain']['mean']:+.6f}|{x['margin_lowest_gain']['mean']:+.6f}|\n"
        )
    text += f"""
五桌确认接续名次相同的比例：{value("same_rank")}。
名次相同且自身得分变化：{value("same_rank_score_changed")}；
名次相同且至少一个相对分差变化：{value("same_rank_margin_changed")}。
这些比例的分母为全部确认配对（五桌320对）；它们不是“在相同名次条件下”的条件比例。
T5单列32状态/64确认配对，不进入主汇总或任何准入。
两种分差均为自身减对手，正变化表示缩小落后或扩大领先；不代替原名次主指标。

## 经济衔接

下表为候选减greedy，原确认重复配对；公共VP只累计VictoryPointsEarned，
装船VP另列且不相加。累计建设/生产/售货/装船从干预点开始，阶段和轮末快照记录
四名玩家，表内展示焦点玩家。无后续完整轮记null，不补零。

|组别/时点|有效配对/应有|建筑数差|占用建筑差|产货差|售货收入差|装船差|公开VP差|
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for t in ("MAIN", "T5"):
        for label, x in a["trajectory"][t].items():
            m = x["players_relative_to_focal"]["0"]

            def fmt(k: str, m: Any = m) -> str:
                return "不可估计" if m[k] is None else f"{m[k]:+.4f}"

            text += (
                f"|{t}/{label}|{x['paired_coverage']}/{x['expected']}|{fmt('buildings')}|"
                f"{fmt('occupied_buildings')}|{fmt('produced')}|{fmt('sale_income')}|"
                f"{fmt('shipped')}|{fmt('public_vp')}|\n"
            )
    text += f"""
不同接续可能改变剩余局长，累计差不能直接称效率差。轨迹表展示变化路径，不能
单凭相关衔接认定建设/生产/信用分配为根因；终局大建筑奖励与建筑基础分另行记录。

## 解释与下一步

本轮同时检查并列、重复波动、候选翻转与名次遮蔽；这些现象可以共存。
选择阶段与确认阶段的差距、六划分敏感性应优先用于判断现有两次接续能否可靠
选出替代角色；大量并列须与名次相同但分差改变结合看。现有数据不能直接证明
持续改选或联合经济决策能提升强度，也不能确认原表示或value梯度冲突为根因。
本报告完整原值供最终证据解释；不新增科学阈值，不自动触发估值、持续选角或训练。

## 验收、资产与版本

第二统计路径从原排名组用整数六分之一奖励独立重算角色与六划分，
最大浮点差{v["maximum_statistic_difference"]:.3g}，原bootstrap区间独立复算一致。
原1733项主备封存全清单、late metadata、母体模型及冻结核心前后SHA一致。
逐状态/逐角色/六划分：analysis/state_metrics.jsonl.gz；轨迹配对：
analysis/trajectory_comparisons.jsonl.gz；案例索引：analysis/case_index.jsonl.gz；
完整四玩家每轮与边界轨迹：units/；汇总与核验：analysis/summary.json、validation.json。

开发分支`{ops.git("branch", "--show-current")}`；执行冻结提交
`{ops.get("control/freeze.json")["commit"]}`。本轮测试与资源/运行、故障历史、
实际Git收据另存control/；最终主备清单、外部退出和封存分别见
control/final_inventory.json.gz、external_exit.json、delivery_seal.json。
原33个未跟踪文件保留；main/Tag/Web不改，Merge由用户决定。
全部阶段截止保持2026-11-03北京时间；报告不能自证最后writer退出。
"""
    p = ROOT / "reports" / REPORT
    if p.exists():
        raise ValueError("report slot already used")
    p.write_text(text, encoding="utf8")
    ops.put("delivery/" + REPORT, p.read_bytes(), raw=True)


def inventory() -> None:
    rows = []
    for p in sorted(ops.PRIMARY.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ops.PRIMARY).as_posix()
        if rel in ("control/final_inventory.json.gz", "control/delivery_seal.json"):
            continue
        digest = sha(p)
        from experiment_ops.core import checked, io

        checked(ops.BACKUP / rel, digest)
        import os

        if os.path.samestat(io(p).stat(), io(ops.BACKUP / rel).stat()):
            raise ValueError("final replicas alias")
        rows.append(dict(path=rel, sha256=digest, bytes=p.stat().st_size))
    ops.put(
        "control/final_inventory.json.gz",
        gzip.compress(encoded(dict(files=rows)), mtime=0),
        raw=True,
    )


def git_final() -> None:
    ops.put(
        "control/git_final.json",
        dict(
            branch=ops.git("branch", "--show-current"),
            commit=ops.git("rev-parse", "HEAD"),
            upstream=ops.git("rev-parse", "@{upstream}"),
            remote=ops.git("remote", "get-url", "origin"),
            tracked=ops.git("status", "--short", "-uno"),
            untracked=ops.git("ls-files", "--others", "--exclude-standard").splitlines(),
            at=time.time(),
        ),
    )


if __name__ == "__main__":
    {"report": report, "inventory": inventory, "git": git_final}[sys.argv[1]]()
