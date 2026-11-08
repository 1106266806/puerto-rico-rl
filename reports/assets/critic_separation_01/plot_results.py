"""Render archived, checked results; preserve original interval levels."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
d = json.loads((ROOT / "analysis.json").read_text(encoding="utf-8"))
plt.rcParams.update(
    {"font.family": "Microsoft YaHei", "axes.unicode_minus": False, "font.size": 11}
)
fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.6), gridspec_kw={"width_ratios": [1.2, 1]})
rows = [d["mechanisms"]["D_vs_S"], d["practical"]["D"], d["practical"]["S"]]
labels = ["D − S（95%区间）", "D − 旧P（97.5%区间）", "S − 旧P（97.5%区间）"]
for i, r in enumerate(rows):
    m, (lo, hi) = r["mean"], r["interval"]
    axes[0].errorbar(m, 2 - i, xerr=[[m - lo], [hi - m]], fmt="o", capsize=6, color="#176b9b")
    axes[0].text(m, 2 - i + 0.18, f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]", ha="center", fontsize=10)
axes[0].axvline(0, color="#555555", linewidth=1)
axes[0].set(
    yticks=[2, 1, 0],
    yticklabels=labels,
    ylim=(-0.6, 2.6),
    xlim=(-0.19, 0.43),
    xlabel="综合名次改善（向右更好）",
    title="正向点估计，仍未通过预定检验",
)
axes[0].grid(axis="x", alpha=0.2)
groups = ["P", "S", "D", "E6"]
bottom = np.zeros(4)
for key, label, color in [
    ("vp", "游戏VP", "#3d7fac"),
    ("building_points", "建筑基础分", "#d89a42"),
    ("large_bonus", "大建筑额外分", "#609b7f"),
]:
    vals = np.array([d["d2"][g]["economy"][key] for g in groups])
    axes[1].bar(groups, vals, bottom=bottom, label=label, color=color, width=0.58)
    bottom += vals
for i, total in enumerate(bottom):
    axes[1].text(i, total + 0.7, f"{total:.2f}", ha="center")
axes[1].set(ylim=(0, 55), ylabel="平均终局得分", title="留出强专家桌 D2：经营差距仍大")
axes[1].legend(loc="upper left", fontsize=9)
fig.suptitle("Critic分离实验：优化信号改善，强专家突破尚未出现", fontsize=16)
fig.text(
    0.5,
    0.025,
    "来源：封存主评记录；P/S/D各384局，E6为128局。经济差额是描述性比较，不能当作可恢复收益。",
    ha="center",
    fontsize=10,
    color="#555555",
)
fig.tight_layout(rect=(0, 0.07, 1, 0.94))
fig.savefig(ROOT / "results.png", dpi=160)
