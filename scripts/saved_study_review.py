"""Describe completed critic-study records without changing frozen science or running games."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, pvariance
from typing import Any

from experiment_ops.core import sha
from experiment_ops.native import register

from scripts import critic_ops as ops
from scripts.generalist_analysis import macro


def review() -> dict[str, Any]:
    """Cross-check raw recorded means and aggregate the pre-existing diagnostics."""
    summary = ops.get("analysis/summary.json")
    before = sha(ops.PRIMARY / "analysis/summary.json")
    by_table: Any = defaultdict(list)
    calibration: Any = defaultdict(list)
    sources = []
    counts = Counter()
    for root in ("evaluation", "midpoint"):
        for path in sorted((ops.PRIMARY / root).glob("*/*/*/*.json")):
            ops.guard()
            name = path.relative_to(ops.PRIMARY).as_posix()
            receipt = ops.get(name)
            sources.append(dict(path=name, sha256=sha(path)))
            games = ops.load(receipt["payload"], receipt["sha256"])
            if len(games) != receipt["games"]:
                raise ValueError("evaluation receipt count mismatch")
            counts[root] += len(games)
            n, mode, table = (receipt[k] for k in ("condition", "mode", "table"))
            for game in games:
                if root == "evaluation" and mode == "H_role":
                    by_table[n, table].append(game)
                if mode == "sample":
                    group = "P" if n in ("P0", "P1", "P2") else n[0]
                    for row in game["critic_calibration"]:
                        calibration[root, group].append((row["value"], game["terminal_rank"]))
    if counts != dict(evaluation=5024, midpoint=384):
        raise ValueError("formal scientific game counts differ")
    if ops.get("analysis/selection.json")["eligible"]:
        raise ValueError("this closeout expects the actual no-TEST decision")
    tables = {}
    for (condition, table), games in by_table.items():
        row = {k: mean(g[k] for g in games) for k in ("rank", "win")}
        row["score"] = mean(g["trajectory"]["terminal"]["score"] for g in games)
        if any(abs(row[k] - summary["mean"][condition][table][k]) > 1e-12 for k in row):
            raise ValueError("raw means differ from sealed scientific analysis")
        economics: Any = defaultdict(list)
        for g in games:
            seat = g["spec"]["seat"]
            metrics = g["trajectory"]["boundaries"]["terminal"]["players"][seat]["metrics"]
            for key in (
                "score",
                "vp",
                "building_points",
                "large_bonus",
                "build_spend",
                "sale_income",
                "produced",
                "shipped",
                "money",
            ):
                economics[key].append(metrics[key])
            economics["cash_in"].append(g["strategy_diagnostic"]["opportunities"]["cash_in_total"])
        row.update({k: mean(v) for k, v in economics.items()})
        row["games"] = len(games)
        tables.setdefault(condition, {})[table] = row
    groups = {
        "P": [f"P{s}" for s in range(3)],
        "S": [f"S_s{s}" for s in range(3)],
        "D": [f"D_s{s}" for s in range(3)],
        "E6": ["E6"],
        "Strategic": ["Strategic"],
    }
    economy = {}
    for label, names in groups.items():
        economy[label] = {
            key: mean(float(macro(tables[n], key)) for n in names)
            for key in (
                "rank",
                "win",
                "score",
                "vp",
                "building_points",
                "large_bonus",
                "build_spend",
                "sale_income",
                "produced",
                "shipped",
                "cash_in",
            )
        }
    training = {}
    for arm in ("S", "D"):
        gradients = []
        rows, commits = Counter(), Counter()
        losses: Any = defaultdict(Counter)
        complete = 0
        for s in range(3):
            for u in range(1, 129):
                path = f"train/{arm}/s{s}/receipts/{u:04}.json"
                r = ops.get(path)
                if (r["update"], r["arm"], r["seed"], r["domain"]) != (u, arm, s, "train"):
                    raise ValueError("formal update identity mismatch")
                m = r["metrics"]
                # Trainer.metrics samples/updates are cumulative; category rows are this update.
                if (m["samples"], m["updates"]) != (u * 2048, u):
                    raise ValueError("formal cumulative sample/update count differs")
                sources.append(dict(path=path, sha256=sha(ops.PRIMARY / path)))
                d = m["decision_diagnostics"]
                if sum(v["rows"] for v in d["categories"].values()) != 2048:
                    raise ValueError("per-update category rows do not total 2048")
                gradients.append(d["gradient"])
                complete += len(m["games"])
                for k, v in d["categories"].items():
                    rows[k] += v["rows"]
                    commits[k] += v["semantic_commits"]
                    for metric in (
                        "actor_loss",
                        "value_loss",
                        "entropy",
                        "approx_kl",
                        "clip_fraction",
                    ):
                        losses[k][metric] += v[metric] * v["optimization_rows"]
                    losses[k]["optimization_rows"] += v["optimization_rows"]
        for values in losses.values():
            n = values["optimization_rows"]
            for k in tuple(values):
                if k != "optimization_rows":
                    values[k] /= n
        training[arm] = dict(
            updates=len(gradients),
            microsteps=sum(rows.values()),
            semantic_commits=sum(commits.values()),
            completed_games=complete,
            rows=dict(rows),
            category_losses=dict(losses),
            first_minibatch_gradient=dict(
                observations=len(gradients),
                adam_actor_alignment=mean(x["actual_adam_actor_alignment"] for x in gradients),
                negative_alignment=sum(x["actual_adam_actor_alignment"] < 0 for x in gradients),
                negative_cosine=sum(x["cosine"] < 0 for x in gradients) if arm == "S" else None,
                weighted_value_gt_actor=sum(
                    x["weighted_value_norm"] > x["actor_norm"] for x in gradients
                )
                if arm == "S"
                else None,
                max_value_actor_leak=max(x["value_actor_leak"] for x in gradients)
                if arm == "D"
                else None,
            ),
        )
        if training[arm]["microsteps"] != 786432:
            raise ValueError("diagnostic rows do not cover every formal sample")
    values = {}
    for (root, group), pairs in calibration.items():
        errors = [v - r for v, r in pairs]
        variance = pvariance(r for _, r in pairs)
        values[root + "/" + group] = dict(
            rows=len(pairs),
            bias=mean(errors),
            mae=mean(abs(e) for e in errors),
            rmse=math.sqrt(mean(e * e for e in errors)),
            explained_variance=None if variance < 1e-12 else 1 - pvariance(errors) / variance,
        )
    probes = {}
    for u in (0, 32, 64, 128):
        record = ops.get(f"diagnostics/probes/{u:04}.json")
        cells = [v for parent in record["parents"].values() for v in parent.values()]
        count = sum(c["count"] for c in cells)
        probes[str(u)] = dict(
            cells=len(cells),
            states=count,
            comparisons={
                key: {
                    metric: sum(c[key][metric] * c["count"] for c in cells) / count
                    for metric in ("kl", "symmetric_kl", "top1_mismatch")
                }
                if all(key in c for c in cells)
                else None
                for key in ("S_vs_P", "D_vs_P", "S_vs_D")
            },
            normalized_entropy={
                key: sum(c["normalized_entropy"][key] * c["count"] for c in cells) / count
                if all(key in c["normalized_entropy"] for c in cells)
                else None
                for key in ("P", "S", "D")
            },
        )
    if sha(ops.PRIMARY / "analysis/summary.json") != before:
        raise ValueError("original scientific analysis changed during review")
    return dict(
        status="PASS",
        new_games=0,
        new_updates=0,
        original_summary_sha256=before,
        counts=dict(counts),
        tables=tables,
        economy_family_weighted=economy,
        training=training,
        calibration_own_policy_row_weighted=values,
        public_probes_count_weighted=probes,
        sources=sources,
        source_sha256=sha(Path(__file__)),
    )


def report(result: dict[str, Any]) -> Path:
    """Archive a new supplementary report, preserving report237 and its original hash."""
    summary = ops.get("analysis/summary.json")
    bonus = ops.get("delivery/saved_bonus_audit.json")
    affected = Counter(r["source"].split("/")[1] for r in bonus["changes"])
    lines = [
        "# Critic对照：完整统计与独立收尾核验",
        "",
        "2026-11-08北京时间。EXPERT_POOL_CRITIC_SEPARATION_01。",
        "本补充报告保留report237原件及其已提交SHA，只读正式记录；没有新增游戏、策略决策或PPO更新。",
        "768次更新、1572864微步、5024局终点评测（含192局复用初始父模型）及384局中期评测已完成。",
        "三父模型共享较早母体，不是三个独立从零训练。原10000次四座位场景块配对bootstrap不重抽样、不改阈值。",
        "",
        "## 实力结论",
        "",
        "D−S综合名次改善+0.121962，95%区间[-0.011285,+0.242622]。三个父路径均为正，但区间跨零，机制完整支持=False。",
        "D相对旧P改善+0.137153，97.5%校正区间[-0.050781,+0.369792]；D2名次改善0、胜率改善0。",
        "S相对旧P改善+0.015191，97.5%校正区间[-0.134120,+0.184033]。两组实用准入均=False，按协议不运行3584局TEST。",
        "这表示未得到稳定实力提升或强专家突破的证据，不等于证明独立Critic在所有任务上无效。",
        "D的三父路径相对S改善分别+0.022135、+0.200521、+0.143229；全评测与此前单D1分析的范围不同。",
        "",
        "|组|综合名次|D1|D2|D3|D4|D5|D6|D7|D8|D2胜率|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, names in {
        "P": [f"P{s}" for s in range(3)],
        "S": [f"S_s{s}" for s in range(3)],
        "D": [f"D_s{s}" for s in range(3)],
        "E6": ["E6"],
        "Strategic": ["Strategic"],
    }.items():
        rank = mean(macro(summary["mean"][n]) for n in names)
        cells = [mean(summary["mean"][n][f"D{t}"]["rank"] for n in names) for t in range(1, 9)]
        win = mean(summary["mean"][n]["D2"]["win"] for n in names)
        lines.append(f"|{group}|{rank:.4f}|" + "|".join(f"{x:.4f}" for x in cells) + f"|{win:.2%}|")
    lines += [
        "",
        "综合按三类桌型等权、类内桌型等权；神经组再对三父模型等权。D2每神经组384局，E6为128局。",
        "D1训练专家组合、D2留出DEV专家、D3旧M、D4三个Strategic、D5两M一训练E、"
        "D6一M两训练E、D7旧P/M/Strategic、D8留出DEV E/P/M。",
        "",
        "## 动作模式护栏",
        "",
        "|组|模式|相对P的四桌均值改善|区间|D2改善|",
        "|---|---|---:|---|---:|",
    ]
    for arm, modes in summary["sensitivity"].items():
        for mode, v in modes.items():
            lines.append(
                f"|{arm}|{mode}|{v['mean_gain']:+.6f}|{v['mean_interval']}|{v['d2_gain']:+.6f}|"
            )
    lines += [
        "",
        "H_role只在选角色时采样，其余动作argmax；sample/argmax分别完整采样/贪心。护栏点估计不构成统计非劣。",
        "",
        "## 梯度、覆盖与价值校准",
        "",
        "|组|更新|微步|语义提交|完成局|首小批次负余弦|加权value范数较大|实际Adam对齐均值|",
        "|---|---:|---:|---:|---:|---|---|---:|",
    ]
    for arm, row in result["training"].items():
        g = row["first_minibatch_gradient"]
        lines.append(
            f"|{arm}|{row['updates']}|{row['microsteps']}|{row['semantic_commits']}|{row['completed_games']}|{g['negative_cosine']}|{g['weighted_value_gt_actor']}|{g['adam_actor_alignment']:.6f}|"
        )
    lines += [
        "",
        "每组384条梯度记录均为每次更新首小批次。D的value→actor泄漏最大值0，跨空间余弦不适用；全模型裁剪范数耦合仍在。",
        "真实Adam方向与局部梯度不是整局实力的因果证明；完成局按完成时更新归属，不是固定策略学习曲线。",
        "所有类别forced/nonforced行数、semantic commits和按optimization_rows加权损失"
        "见delivery/saved_record_review.json；原始逐更新优势/TD/目标/V分布仍在训练收据中。",
        "",
        "|冻结轨迹|估值记录数|偏差|MAE|RMSE|解释方差|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, v in result["calibration_own_policy_row_weighted"].items():
        ev = "N/A" if v["explained_variance"] is None else f"{v['explained_variance']:.6f}"
        lines.append(f"|{key}|{v['rows']}|{v['bias']:.6f}|{v['mae']:.6f}|{v['rmse']:.6f}|{ev}|")
    lines += [
        "",
        "evaluation/P为初始父模型192局复用记录；midpoint为64更新、evaluation/S和D为128更新。",
        "只用各策略自己的完整sample轨迹终局回报标注V；按记录行池化，访问分布/决策类型不同，RMSE改善不等于同分布因果收益。按阶段与类型细分见analysis/value_calibration.json。",
        "",
        "## 固定公开状态探针",
        "",
        "|更新|状态数|S对父模型KL|D对父模型KL|S/D对称KL|S/D top1不一致|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for u, row in result["public_probes_count_weighted"].items():
        v = row["comparisons"]
        if any(v[key] is None for key in ("S_vs_P", "D_vs_P", "S_vs_D")):
            lines.append(f"|{u}|{row['states']}|N/A|N/A|N/A|N/A|")
            continue
        lines.append(
            f"|{u}|{row['states']}|{v['S_vs_P']['kl']:.6f}|{v['D_vs_P']['kl']:.6f}|{v['S_vs_D']['symmetric_kl']:.6f}|{v['S_vs_D']['top1_mismatch']:.2%}|"
        )
    lines += [
        "",
        "表按实际公开状态数加权，不以缺失cell补零；原始各父模型/决策/阶段及归一化熵见diagnostics/probes。没有新增随机抽样。",
        "0更新探针原件只保存父策略归一化熵，S/D漂移列记N/A；初始π/V等价已有真实工程资格证据，不冒充0更新探针测量。",
        "",
        "## 经济差距",
        "",
        "|组|总分|游戏VP|建筑基础分|大建筑额外分|总现金收入|售货收入|建造投入|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, row in result["economy_family_weighted"].items():
        lines.append(
            f"|{arm}|"
            + "|".join(
                f"{row[k]:.3f}"
                for k in (
                    "score",
                    "vp",
                    "building_points",
                    "large_bonus",
                    "cash_in",
                    "sale_income",
                    "build_spend",
                )
            )
            + "|"
        )
    lines += [
        "",
        "经济指标使用与综合名次相同的桌型/父路径权重。经营轨迹受到局长及全桌反馈影响，不逐项当作可恢复分数或因果贡献。",
        "",
        "## 独立诊断更正",
        "",
        f"全量5408局已保存终局核验通过。逐建筑分解中{bonus['affected_games']}局受影响，条件分布{dict(affected)}。",
        "原实现隔离单栋大建筑能力时，把其他大建筑上的殖民者清零但没有转入San Juan，"
        "导致Fortress分项少算1分。",
        "独立sidecar保留人口后重算；所有5408局原始aggregate large_bonus及总分均与core重构一致，"
        "分项之和核对通过。",
        "原始payload、规则、奖励、排名、胜率、bootstrap和准入结果均未修改；原32条诊断原件保留，更正逐条列于delivery/saved_bonus_audit.json。",
        "新增独立核验5项回归通过，Ruff通过；不声称全仓库回归。冻结训练/评测代码未热改。",
        "",
        "## 恢复、备份和退出边界",
        "",
        "六条128更新终点均已从F盘完整冷恢复PASS，每条新增样本/更新均0，不冒充额外一次更新等价证明。",
        "原交付inventory核验5415个独立D/F文件、10186368848字节；随后新增维护记录、Git与seal须由最终清单另行绑定。",
        "主资产D:/PuertoRicoArtifacts/EXPERT_POOL_CRITIC_SEPARATION_01，实际备份F:/PuertoRicoArtifactBackup/EXPERT_POOL_CRITIC_SEPARATION_01。Git不备份模型、Adam、环境和轨迹；不声称D/F物理介质独立。",
        "交付最终目录清单、控制证据归档及seal见delivery/和control/seal.json。最后writer不能自证退出，必须在封存writer退出后另作无文件写入的外部核验。",
        "最终外部证明以聊天中独立命令的两个原生进程快照、完整scope/锁核验及宿主exit_code=0为准。",
        "原截止均保持北京时间2026-11-09：修复07:00、科学07:30、报告08:00、写入/Git08:10、外部核验08:20、全部退出08:30。",
        "",
        "实际执行Prompt：prompts/prompt168_CRITIC_SEPARATION_IMPLEMENTATION.md；协议docs/critic-separation-protocol.md；原结果report237_CRITIC_SEPARATION_FINAL_DELIVERY.md。",
        "分支codex/next-generation-ai；适合版本控制的新增核验工具、测试及报告按任务提交并推送，原33个历史未跟踪Prompt保留。未修改main或Tag、未部署；Merge由用户决定。",
    ]
    numbers = [
        int(m.group(1))
        for p in (ops.ROOT / "reports").glob("*.md")
        if (m := re.match(r"(?:report)?(\d+)_", p.name))
    ]
    path = ops.ROOT / "reports" / f"report{max(numbers) + 1}_CRITIC_SEPARATION_CLOSEOUT_AUDIT.md"
    with path.open("x", encoding="utf8") as stream:
        stream.write("\n".join(lines) + "\n")
    ops.put(
        "delivery/supplement_identity.json",
        dict(path=path.relative_to(ops.ROOT).as_posix(), sha256=sha(path)),
    )
    return path


def main() -> None:
    register(ops.CONTROL / "saved_review_writer")
    ops.guard()
    ops.freeze_check()
    if ops.get("control/status.json")["status"] != "DELIVERY_READY_FOR_EXTERNAL_WITNESS":
        raise ValueError("science has not completed")
    result = review()
    ops.put("delivery/saved_record_review.json", result)
    destination = report(result)
    print(
        json.dumps(
            dict(
                status="PASS",
                report=str(destination),
                counts=result["counts"],
                new_games=0,
                new_updates=0,
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
