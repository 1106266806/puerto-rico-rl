"""Postcompute exact-sign verification; preserve frozen statistics and all trajectories."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import gzip
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import sha
from experiment_ops.native import register

from scripts import role_reliability_ops as ops
from scripts.role_reliability_delivery import REPORT

COMPARISONS = {
    "R4_vs_R2": ("R4", "R2"),
    "M4_vs_R4": ("M4", "R4"),
    **{n + "_vs_greedy": (n, "greedy") for n in ("R2", "R4", "M4")},
}


def exact(game: Any, seat: int) -> dict[str, Fraction]:
    groups = game["ranking_groups"]
    if sorted(s for group in groups for s in group) != list(range(4)):
        raise ValueError("invalid ranking groups")
    p = next(i for i, group in enumerate(groups) if seat in group)
    rank = 1 + sum(len(g) for g in groups[:p])
    q = Fraction(1) if len(groups) == 1 else Fraction(len(groups) - 1 - 2 * p, len(groups) - 1)
    if game["rank"] != rank or abs(game["terminal_rank"] - float(q)) > 1e-12:
        raise ValueError("raw outcome identity differs")
    own = game["scores"][str(seat)]
    others = [v for key, v in game["scores"].items() if int(key) != seat]
    return dict(
        rank=Fraction(rank),
        reward=q,
        score=Fraction(own),
        margin_mean=Fraction(3 * own - sum(others), 3),
        margin_best=Fraction(own - max(others)),
        margin_lowest=Fraction(own - min(others)),
    )


def exact_state(row: Any, records: Any) -> Any:
    choices = {n: row["candidates"][n] for n in ("R2", "R4", "M4")}
    choices["greedy"] = row["greedy"]
    games = {(g["repeat"], g["role"]): exact(g["game"], row["seat"]) for g in records}
    if len(games) != len(row["legal"]) * 4:
        raise ValueError("incomplete exact-audit state")
    means = {
        n: {k: sum(games[r, a][k] for r in range(4)) / 4 for k in games[0, a]}
        for n, a in choices.items()
    }
    return {
        name: {
            k: means[b][k] - means[a][k] if k == "rank" else means[a][k] - means[b][k]
            for k in means[a]
        }
        for name, (a, b) in COMPARISONS.items()
    }


def run() -> None:
    register(ops.BASE_CONTROL / "maintenance")
    original = ops.get("analysis/summary.json")
    rows = ops.get("control/candidates.json")["states"]
    values = [
        exact_state(
            row, ops.unit(ops.relative("A", row["table"], row["index"], row["seat"]))["records"]
        )
        for row in rows
    ]
    updated = copy.deepcopy(original)
    draws = np.random.default_rng(ops.seed("bootstrap", "statistics")).integers(0, 8, (10000, 8))
    changed, maximum = [], 0.0
    for label, tables in (
        ("main", ops.MAIN),
        ("T5", ("T5",)),
        *(("by_table/" + t, (t,)) for t in ops.TABLES),
    ):
        target = updated["by_table"][label.split("/")[1]] if "/" in label else updated[label]
        for name in COMPARISONS:
            for metric, previous in target["comparisons"][name].items():
                blocks = [
                    sum(
                        v[name][metric]
                        for row, v in zip(rows, values, strict=True)
                        if row["table"] in tables and row["index"] == i
                    )
                    / len(tables)
                    for i in range(8)
                ]
                floats = [float(b) for b in blocks]
                mean = float(sum(blocks) / 8)
                ci = np.quantile(np.array(floats)[draws].mean(axis=1), [0.025, 0.975]).tolist()
                error = max(
                    abs(mean - previous["mean"]),
                    *(abs(x - y) for x, y in zip(floats, previous["blocks"], strict=True)),
                    *(abs(x - y) for x, y in zip(ci, previous["ci95"], strict=True)),
                )
                maximum = max(maximum, error)
                if error > 1e-12:
                    raise ValueError("exact audit changed substantive statistics")
                positive = sum(b > 0 for b in blocks)
                if positive != previous["positive_blocks"]:
                    if metric == "rank":
                        raise ValueError("primary rank sign mismatch")
                    changed.append(
                        dict(
                            group=label,
                            comparison=name,
                            metric=metric,
                            original_positive_blocks=previous["positive_blocks"],
                            exact_positive_blocks=positive,
                            exact_blocks=[str(b) for b in blocks],
                        )
                    )
                target["comparisons"][name][metric] = dict(
                    mean=mean,
                    blocks=floats,
                    exact_blocks=[str(b) for b in blocks],
                    positive_blocks=positive,
                    ci95=ci,
                )
    ops.put("analysis/exact/summary.json", updated)
    audit = dict(
        status="PASS",
        maximum_numeric_difference=maximum,
        changes=changed,
        primary_rank_signs_unchanged=True,
        primary_conclusions_unchanged=True,
        original_summary_sha256=sha(ops.PRIMARY / "analysis/summary.json"),
        original_outputs_preserved=True,
        new_continuations=0,
        policy_inferences=0,
        supervised_updates=0,
        ppo_updates=0,
    )
    ops.put("analysis/exact/audit.json", audit)
    # Expose mathematically exact per-root differences without changing the frozen export.
    data = [
        dict(
            table=r["table"],
            index=r["index"],
            seat=r["seat"],
            differences={n: {k: str(v) for k, v in d.items()} for n, d in value.items()},
        )
        for r, value in zip(rows, values, strict=True)
    ]
    from experiment_ops.core import encoded

    ops.put(
        "analysis/exact/state_differences.jsonl.gz",
        gzip.compress(b"".join(encoded(r) for r in data), mtime=0),
        raw=True,
    )
    p = ROOT / "reports" / REPORT
    text = p.read_text(encoding="utf8")
    introduction = """**本轮未确认增加估值重复次数或改用分差排序能改善名次。** 四次相对两次的
名次改善为+0.00625，95%区间[-0.0375,+0.04375]；分差排序相对四次排名排序为
+0.03125，区间[-0.025,+0.09375]。M4相对R4自身分数+0.65，描述性区间
[+0.025,+1.23125]，但相对平均对手分差的区间仍包含0，不能据此确认名次或总体强度提升。
T5的greedy/R2/R4/M4各32次确认接续全部第四；M4对greedy平均相对分差有正信号，
对最低分对手分差区间仍包含0，未证明追上第三名。当前证据不支持直接恢复训练。

"""
    marker = "## 设计与解释边界"
    if introduction not in text:
        text = text.replace(marker, introduction + marker, 1)
    text = text.replace(
        "最终清单、Git、外部退出和封存收据见control/final_inventory.json.gz、git_final.json、external_exit.json、delivery_seal.json。",
        "最终清单、Git、外部退出和封存收据分别为control/revision02/final_inventory.json.gz、control/revision02/git_final.json、control/revision02/external_exit.json和control/revision02/delivery_seal.json。",
    )
    text = text.replace(
        "心跳真实触发以control/heartbeat_trigger.json为准",
        "心跳真实触发以control/revision02/heartbeat_trigger.json为准",
    )
    text += f"""
## 最终交付补充

独立精确分数审计检查全部桌型、比较和六指标；{len(changed)}个次要指标的正块数受浮点近零影响，
原输出保留，正式精确统计以analysis/exact/summary.json和audit.json为准。
所有主要名次分块与正块数完全一致，统计最大数值变化{maximum:.3g}；没有改变种子、指标定义、阈值或生成新接续。
逐状态精确差值见analysis/exact/state_differences.jsonl.gz。原初导出保留，最终报告资产副本为delivery/report_export02/{REPORT}。
主五桌M4对greedy名次改善+0.10不能套用旧报告211门槛：本轮根数量、候选规则及科学目的不同，且未设置训练准入。
准备和独立审计工具的同步宿主返回与原生登记人口退出分别核验，最后writer仍须有宿主成功返回。
"""
    p.write_text(text, encoding="utf8")
    relative = "delivery/report_export02/" + REPORT
    ops.put(relative, p.read_bytes(), raw=True)
    ops.put(
        "control/report_final_pointer.json",
        dict(
            path=relative,
            sha256=sha(p),
            source_script_sha256=sha(Path(__file__)),
            statistic_audit_sha256=sha(ops.PRIMARY / "analysis/exact/audit.json"),
        ),
    )
    print("EXACT_AUDIT_PASS", len(changed), maximum, flush=True)


if __name__ == "__main__":
    run()
