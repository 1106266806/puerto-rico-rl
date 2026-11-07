"""Read recorded objective results; never advance games, infer or update weights."""

# ruff: noqa: E402
from __future__ import annotations

import inspect
import re
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import encoded, publish_bytes, sha
from experiment_ops.native import controller_lock, register

from puerto_rico.rl import objective_spec as spec
from scripts import generalist_closeout as original
from scripts import objective_ops as ops
from scripts.generalist_analysis import metrics
from scripts.objective_binding import adapted, bind

SCOPE = ops.CONTROL.parent / "objective_delivery_01"
ASSETS = ROOT / "reports/assets/objective_refinement_01"
_base = bind(original, ops=ops, spec=spec, ASSETS=ASSETS)
_source = inspect.getsource(original.compute)
_begin = _source.index("        cross = []")
_end = _source.index("        for target in economy.values():", _begin)
_compute = adapted(
    original.compute,
    vars(_base),
    [
        ("range(97)", "range(129)"),
        ('cold["update"] != 96', 'cold["update"] != 128'),
        ("evaluation_blocks != 1976", "evaluation_blocks != 1616"),
        (_source[_begin:_end], "        cross = []\n"),
        (
            '"Training rewards have changing opponents; "',
            '"Recorded terminal-rank rewards are descriptive; "',
        ),
    ],
)


def aggregate_categories(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Weight optimizer diagnostics by their actual optimization-row denominator."""
    result: dict[str, Any] = {}
    for diagnostic in rows:
        if sum(v["rows"] for v in diagnostic.values()) != 2048:
            raise ValueError("decision categories do not cover the learner rollout")
        for name, row in diagnostic.items():
            target = result.setdefault(name, dict(rows=0, semantic_commits=0, optimization_rows=0))
            for key in ("rows", "semantic_commits", "optimization_rows"):
                target[key] += row[key]
            for key in ("actor_loss", "value_loss", "entropy", "approx_kl", "clip_fraction"):
                target[key] = target.get(key, 0.0) + row[key] * row["optimization_rows"]
    for target in result.values():
        if target["optimization_rows"] <= 0:
            raise ValueError("missing optimizer denominator")
        for key in ("actor_loss", "value_loss", "entropy", "approx_kl", "clip_fraction"):
            target[key] /= target["optimization_rows"]
    return result


def midpoint_summary(values: dict[str, dict[str, dict[str, float]]]) -> dict[str, Any]:
    """Four diagnostic tables only; never substitute this for the official macro."""
    result = {}
    for arm in ("P", *spec.ARMS):
        names = [f"P{s}" if arm == "P" else f"{arm}_s{s}" for s in range(3)]
        tables = {}
        for table in ("D1", "D2", "D3", "D7"):
            tables[table] = {
                key: mean(values[name][table][key] for name in names)
                for key in values[names[0]][table]
            }
        result[arm] = dict(
            games=192,
            by_table=tables,
            equal_table_rank=mean(v["rank"] for v in tables.values()),
        )
    return result


def compute() -> None:
    """Reuse audited streaming arithmetic, adding only recorded midpoint/diagnostics."""
    register(SCOPE / "diagnostics")
    _compute()
    with controller_lock(ops.CONTROL / "controller"):
        _base.check()
        gradients = {}
        categories = {}
        early_economy = {}
        for arm in spec.ARMS:
            rows = []
            gradients[arm] = {}
            for seed in range(3):
                gradients[arm][str(seed)] = {}
                early = Counter()
                completed = 0
                for update in range(1, 129):
                    row = ops.get(ops.receipt(arm, seed, update))["metrics"]
                    rows.append(row["decision_diagnostics"]["categories"])
                    diagnostic = row["decision_diagnostics"]["gradient"]
                    if update in (1, 32, 64, 128):
                        if not diagnostic or diagnostic["optimizer_updates_added"] != 0:
                            raise ValueError("recorded no-update gradient diagnostic missing")
                        gradients[arm][str(seed)][str(update)] = diagnostic
                    elif diagnostic is not None:
                        raise ValueError("gradient diagnostic outside frozen schedule")
                    for game in row["games"]:
                        rounds = game["economy_diagnostic"]["first_six_rounds"]
                        if rounds and rounds[-1]["round"] == 6:
                            completed += 1
                            early.update(rounds[-1]["metrics"])
                early_economy[f"{arm}_s{seed}"] = dict(
                    games_reaching_round6=completed,
                    round6_mean={k: v / completed for k, v in early.items()} if completed else None,
                )
            categories[arm] = aggregate_categories(rows)
        values = {}
        references = []
        for condition in [f"{a}_s{s}" for a in spec.ARMS for s in range(3)] + list(spec.P):
            domain = "evaluation" if condition in spec.P else "midpoint"
            values[condition] = {}
            for table in ("D1", "D2", "D3", "D7"):
                games = []
                for index in spec.midpoint(table):
                    name = f"{domain}/{condition}/H_role/{table}/{index:03}.json"
                    receipt = ops.get(name)
                    block = ops.load(receipt["payload"], receipt["sha256"])
                    if receipt["games"] != 4 or len(block) != 4:
                        raise ValueError("incomplete midpoint pairing block")
                    for seat, game in enumerate(block):
                        if game["spec"] != spec.evaluation(table, index, seat, "H_role"):
                            raise ValueError("midpoint pairing differs")
                    games.extend(metrics(game) for game in block)
                    references.append(dict(path=name, sha256=sha(ops.PRIMARY / name)))
                values[condition][table] = {
                    key: mean(game[key] for game in games) for key in games[0]
                }
        result = dict(
            status="COMPLETE",
            at=time.time(),
            execution_commit=ops.git("rev-parse", "HEAD"),
            midpoint=midpoint_summary(values),
            midpoint_conditions=values,
            gradients=gradients,
            decision_categories=categories,
            early_training_economy=early_economy,
            sources=references,
            endpoint_development_games=6464,
            midpoint_games=576,
            development_games=7040,
            new_games=0,
            new_updates=0,
        )
        ops.put("analysis/closeout.json", result)
        print("RECORDED_DIAGNOSTICS_COMPLETE", flush=True)


def report() -> None:
    """Create the next archived report with final paired statistics and limitations."""
    register(SCOPE / "report")
    ops.freeze_check()
    if ops.get("control/status.json")["status"] != "SCIENTIFIC_COMPLETE":
        raise ValueError("science is not complete")
    summary = ops.get("analysis/summary.json")
    diagnostics = ops.get("analysis/diagnostics.json")
    detail = ops.get("analysis/closeout.json")
    selection = ops.get("analysis/selection.json")
    if selection["eligible"] or detail["development_games"] != 7040:
        raise ValueError("unexpected candidate/count for this no-TEST report")
    groups = {a: [f"{a}_s{s}" for s in range(3)] for a in spec.ARMS}
    groups.update({"旧P": list(spec.P), "E6": ["E6"], "Strategic": ["Strategic"]})
    lines = [
        "# 旧P终局目标与折扣对照：完整执行，未获得可晋级候选",
        "",
        "2026-11-07，北京时间。任务EXPERT_POOL_OBJECTIVE_REFINEMENT_01；科学状态SCIENTIFIC_COMPLETE。",
        "九条路径全部完成128次更新，共1152次、2359296个learner微步；7040局DEV全部完成。",
        "A/B/C均未达到冻结准入标准，按协议不运行3584局TEST；不是时间不足跳过。未晋级、未部署。",
        "",
        "A：原terminal_rank，语义γ=.99；B：原奖励、γ=1；C：γ=1，额外.1*tanh((自身终局分-平均对手分)/20)。",
        "三组分别从配对旧P0/P1/P2权重出发、空Adam及新环境/RNG；共享更早母体，不能视为三次独立从零训练。",
        "同一MLP、固定32局对手日程、原PPO及λ=.95；内部微动作γ=λ=1。没有新自身快照、BC、搜索或课程。",
        "第64次只诊断，第128次为唯一正式终点；未按中期结果挑选或延长。",
        "",
        "## 正式机制比较",
        "",
        "正名次改善表示更好。三类等权、类内桌型等权；四座位场景为配对区块，10000次分层配对bootstrap。",
        "",
        "|比较|综合名次改善|97.5%校正区间|父路径0/1/2|完整支持|",
        "|---|---:|---|---|---|",
    ]
    for name, row in summary["mechanisms"].items():
        lines.append(
            f"|{name}|{row['mean']:+.6f}|{row['interval']}|{row['per_seed']}|{row['supported']}|"
        )
    lines += [
        "",
        "B-A为小幅正点估计，但低于+0.10、只有两条路径为正且区间跨零；不能确认取消折扣有效。",
        "C-B点估计为负、仅一条路径为正且区间跨零；不能确认这项分差奖励有效，也不能证明它必然有害。",
        "",
        "## 相对配对旧P与准入",
        "",
        "|组|综合名次改善|98⅓%校正区间|父路径0/1/2|D2改善|D2胜率变化|准入|",
        "|---|---:|---|---|---:|---:|---|",
    ]
    for arm, row in summary["practical"].items():
        lines.append(
            f"|{arm}|{row['mean']:+.6f}|{row['interval']}|{row['per_seed']}|"
            f"{row['d2_rank_gain']:+.6f}|{row['d2_win_gain']:+.2%}|{row['eligible']}|"
        )
    lines += [
        "",
        "三组综合改善点估计都为负，但三组校正区间均跨零；正式结论是没有达到实力准入，不是已证明整体显著退化。",
        "准入同时要求综合改善≥.10、三路径均正、校正下界>0、D2改善≥.20且胜率提升≥.05，以及各项护栏。",
        "未达准入，候选为None；不启动TEST，不利用TEST反向调整。",
        "",
        "|组/锚点|综合平均名次|D1|D2|D3|D4|D5|D6|D7|D8|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, names in groups.items():
        overall = mean(_base.macro(summary["mean"][n], "rank") for n in names)
        cells = "|".join(
            f"{mean(summary['mean'][n][f'D{i}']['rank'] for n in names):.4f}" for i in range(1, 9)
        )
        lines.append(f"|{group}|{overall:.6f}|{cells}|")
    lines += [
        "",
        "D1训练池专家；D2留出DEV专家；D3旧M；D4三个Strategic；"
        "D5两M一训练E；D6一M两训练E；D7旧P/M/Strategic；D8 DEV E/P/M。",
        "新模型与旧P按三条父路径等权，E6及Strategic各仅一个策略。平均名次越低越好。",
        "",
        "## 中期诊断与行动模式敏感性",
        "",
        "中期仅D1/D2/D3/D7各四场景四座位，每组192局；下列四桌等权不是正式三类综合指标。",
        "",
        "|组|中期四桌平均名次|终点sample相对P改善|终点argmax相对P改善|",
        "|---|---:|---:|---:|",
    ]
    lines.append(f"|旧P|{detail['midpoint']['P']['equal_table_rank']:.6f}|—|—|")
    for arm in spec.ARMS:
        sens = summary["sensitivity"][arm]
        lines.append(
            f"|{arm}|{detail['midpoint'][arm]['equal_table_rank']:.6f}|{sens['sample']['mean_gain']:+.6f}|{sens['argmax']['mean_gain']:+.6f}|"
        )
    lines += [
        "",
        "中期四桌平均名次下降，但终点更广桌型及sample/argmax出现不同点估计，不能用中期子集替代最终全量结论。",
        "sample/argmax焦点为D1/D2/D3/D7等权、各四场景；其区间和D2点估计见复核JSON，不混为H_role正式指标。",
        "",
        "## 已记录训练覆盖与梯度诊断",
        "",
        "|路径|完成训练局|在途局|语义提交|含Evolver启动局|最后池版本|F盘128终点冷恢复|",
        "|---|---:|---:|---:|---|---|",
    ]
    for name, row in diagnostics["coverage"].items():
        lines.append(
            f"|{name}|{row['completed_games']}|{row['in_flight_games']}|{row['semantic_commits']}|{row['evolver_games']}/{row['started_games']}|{row['final_pool_version']}|{row['cold_restore']['status']}|"
        )
    lines += [
        "",
        "完成局加最终在途局的episode连续性、对手绑定、同路径引用及DEV/TEST专家未进训练均逐记录核验。",
        "每次更新的2048条样本均由决策类别覆盖；forced/nonforced、语义提交及按optimization_rows加权的损失/KL/熵在复核JSON。",
        "",
        "|组|首小批次actor/加权value共享编码器梯度余弦为负的记录|总记录|额外优化更新|",
        "|---|---:|---:|---:|",
    ]
    for arm in spec.ARMS:
        gs = [v for per in detail["gradients"][arm].values() for v in per.values()]
        lines.append(f"|{arm}|{sum(v['cosine'] < 0 for v in gs)}|{len(gs)}|0|")
    lines += [
        "",
        "梯度仅原计划1/32/64/128次更新的首小批次快照，负余弦是局部诊断，不能据此认定最终失利的因果机制。",
        "首六轮经济指标来自原记录，无额外对局、推理或PPO更新。自身得分、训练奖励、微动作熵均不能单独代替固定对手实力。",
        "",
        "## 工程、备份与封存边界",
        "",
        "原工程资格18次完整更新、36864微步与正式生产分开；57项初始组件测试以及后续29项定向恢复检查不重复充作全仓库回归。",
        "九个128终点F盘完整状态冷恢复全部PASS，new_samples/new_updates均0；它们不冒充新增下一PPO更新等价证明。",
        "两次外部系统可用内存越线停止、原资源极值及未落盘触发样本的缺口均保留。没有把失败阶段改写成全程无越线。",
        "第一次系统最低约5.996GiB，第二次约5.969GiB；整树均低于6GiB。原6GiB运行保护线及C/D/F15/30/15GiB磁盘线未放宽。",
        "第二次资源等待使用11.25GiB启动余量、两次30秒达标，再F冷恢复。累计原因计数继承，不清零。",
        "generic freeze漏掉四项辅助输入SHA的准备断言失败被保留；"
        "输入字节未变、没有计算派发，修复后保留全部原绑定。",
        "成功最终监督阶段及交付资源链有独立SHA审计；原生退出、D/F逐文件清单、控制归档和封存收据以delivery各自采集时点为准。",
        "主资产D:/PuertoRicoArtifacts/EXPERT_POOL_OBJECTIVE_REFINEMENT_01；实际独立文件备份F:/PuertoRicoArtifactBackup/EXPERT_POOL_OBJECTIVE_REFINEMENT_01。",
        "不声称D/F必为不同物理介质。模型、Adam、RNG和在途状态不因Git而获得远程备份。",
        "清单不能包含自身最终SHA；之后的Git/封存/最后writer由晚写入清单及退出后的外部双快照证明补足。本文不自证writer退出。",
        "",
        "## Git、归档与决定",
        "",
        f"科学冻结提交b2b8661；本次只读诊断代码提交{ops.git('rev-parse', 'HEAD')}。",
        "分支codex/next-generation-ai；origin=https://github.com/1106266806/puerto-rico-rl.git。",
        "最终报告提交及普通push见delivery/git_status.json和聊天最终回执；保留原33个未跟踪历史Prompt。",
        "未修改main、未创建或移动Tag、未部署；Merge由用户决定。此次完整执行不等于实力通过。",
        "本轮比较终局目标与折扣，没有比较网络架构；不据此否定MLP、强化学习或所有分差奖励。后续新实验须另行冻结授权。",
        "",
        "实际归档：[Prompt166](../prompts/prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md)、[只读诊断231](report231_OBJECTIVE_READONLY_DIAGNOSTIC.md)、[工程启动232](report232_OBJECTIVE_REFINEMENT_ENGINEERING_AND_START.md)、[资源恢复233](report233_OBJECTIVE_MIDPOINT_RESOURCE_RECOVERY.md)、[冻结协议](../docs/objective-refinement-protocol.md)。",
        "复核数据：[reviewed_results.json](assets/objective_refinement_01/reviewed_results.json)；完整来源SHA及训练记录在D/F的analysis/diagnostics.json与analysis/closeout.json。",
        "绝对截止仍为北京时间2026-11-09：修复07:00、科学07:30、报告08:00、写入/Git08:10、外部核验08:20、全部退出08:30。",
    ]
    maximum = max(
        int(m.group(1))
        for p in (ROOT / "reports").iterdir()
        if (m := re.match(r"(?:report)?(\d+)_", p.name))
    )
    path = ROOT / f"reports/report{maximum + 1}_OBJECTIVE_REFINEMENT_FINAL_DELIVERY.md"
    reviewed = dict(
        summary=summary,
        midpoint=detail["midpoint"],
        gradients=detail["gradients"],
        coverage=diagnostics["coverage"],
        source_sha256={
            "analysis/summary.json": sha(ops.PRIMARY / "analysis/summary.json"),
            "analysis/diagnostics.json": sha(ops.PRIMARY / "analysis/diagnostics.json"),
            "analysis/closeout.json": sha(ops.PRIMARY / "analysis/closeout.json"),
        },
    )
    publish_bytes(ASSETS / "reviewed_results.json", encoded(reviewed))
    raw = ("\n".join(lines) + "\n").encode("utf8")
    publish_bytes(path, raw)
    ops.put("delivery/report.md", raw, True)
    ops.put("delivery/reviewed_results.json", encoded(reviewed), True)
    ops.put(
        "delivery/report_identity.json",
        dict(path=str(path), sha256=sha(path), status="SCIENTIFIC_COMPLETE"),
    )
    print(path, flush=True)


if __name__ == "__main__":
    {"compute": compute, "report": report}[sys.argv[1]]()
