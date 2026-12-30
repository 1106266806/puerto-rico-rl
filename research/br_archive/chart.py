# ruff: noqa: E501
"""Produce the training ledger and plot from committed results only."""

import csv
import gzip
import io
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "br"))
from land_ops import ROOT, pair, read, require

out = ROOT / "reports/evidence/br326"
f = io.StringIO()
w = csv.writer(f)
w.writerow("seed arm batch index opening seat table parent hash share rank vp choices".split())
curves = {}
for j in range(1, 4):
    for a in "GS":
        y = []
        for t in range(1, 33):
            v = json.loads(gzip.decompress(read(f"train/{j}/{a}/{t:03}.gz")))
            r = v["games"]
            for g in r:
                s = g["spec"]
                w.writerow(
                    [
                        j,
                        a,
                        t,
                        s["index"],
                        s["seed"],
                        s["seat"],
                        g["table"],
                        g["weight"],
                        g["state_hash"],
                        g["reward"],
                        g["rank"],
                        g["board"][s["seat"]][0],
                        g["choices"],
                    ]
                )
            y.append(mean(g["reward"] for g in r))
        curves[j, a] = y
require(len(f.getvalue().splitlines()) == 3073, "train csv")
pair("delivery/training_games.csv", f.getvalue().encode("utf-8-sig"))
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="450" viewBox="0 0 960 450">',
    '<rect width="960" height="450" fill="#f7fafb"/><g font-family="Microsoft YaHei, sans-serif" fill="#123148">',
    '<text x="38" y="40" font-size="23" font-weight="bold">BR-Pilot 01　训练期首位份额</text>',
    '<text x="38" y="70" font-size="15">每点为连续 4 批（64 局）均值。两组训练对手不同，请在各自图内看趋势。</text>',
]
for i, a in enumerate("GS"):
    left = 70 + 460 * i
    title = ["通用组 · 随机 Evolver", "专项组 · 三名 Q"][i]
    svg.append(f'<text x="{left}" y="110" font-size="18">{title}</text>')
    for pct in range(0, 81, 20):
        y = 355 - pct * 2.75
        svg.append(
            f'<path d="M{left} {y}h370" stroke="#d8e3e9"/><text x="{left - 42}" y="{y + 4}" font-size="13">{pct}%</text>'
        )
    for k in range(8):
        svg.append(f'<text x="{left + k * 52 - 7}" y="378" font-size="13">{(k + 1) * 64}</text>')
    for j, c in enumerate(["#006c87", "#c65521", "#8052ad"], 1):
        v = curves[j, a]
        points = " ".join(
            f"{left + k * 52},{355 - 275 * mean(v[4 * k : 4 * k + 4])}" for k in range(8)
        )
        svg.append(f'<polyline points="{points}" fill="none" stroke="{c}" stroke-width="3"/>')
        if not i:
            svg.append(
                f'<text x="{left + 105 * (j - 1)}" y="420" fill="{c}" font-size="17">━ 种子 {j}</text>'
            )
svg.append('<text x="800" y="420" font-size="15">累计训练局数</text></g></svg>')
(out / "curves.svg").write_text("\n".join(svg), encoding="utf8")
pair("delivery/curves.svg", (out / "curves.svg").read_bytes())
