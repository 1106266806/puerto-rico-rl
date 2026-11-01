"""Static scientific figure from independently reviewed final JSON; no model imports."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    manifest = json.loads(
        (ROOT / "runs/engineering_validation/expert_pool_credit_01/manifest.json").read_text(
            encoding="utf-8"
        )
    )
    source = Path(manifest["primary"]) / "analysis/export01/independent_audit.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    output = ROOT / "reports/assets/report200_credit_results.png"
    if output.exists():
        raise ValueError("figure already exists; preserve the existing artifact")
    output.parent.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, (left, right) = plt.subplots(
        1, 2, figsize=(12, 6.4), gridspec_kw={"width_ratios": [1, 1.05]}
    )
    conditions = data["conditions"]
    labels = ["Init", "C0S", "C1S", "C0M", "C1M", "Random", "E6"]
    plotted: dict[str, Any] = {}
    for y, label in enumerate(labels):
        if label in ("Random", "E6"):
            value = conditions[label]["main_rank"]
            left.scatter(
                value,
                y,
                color="#555555",
                marker="s",
                s=45,
                label="Frozen / random anchor" if label == "Random" else None,
            )
            left.text(value + 0.045, y + 0.04, f"{value:.3f}", fontsize=9)
            plotted[label] = dict(anchor=value)
            continue
        key = "init" if label == "Init" else label
        sample, argmax = [
            conditions[key + "_" + mode]["main_rank"] for mode in ("sample", "argmax")
        ]
        left.plot([sample, argmax], [y, y], color="#BBBBBB", linewidth=1.2, zorder=1)
        left.scatter(
            sample,
            y,
            color="#0072B2",
            s=50,
            label="Sample, temperature 1" if y == 0 else None,
            zorder=3,
        )
        left.scatter(
            argmax,
            y,
            color="#D55E00",
            marker="D",
            s=35,
            label="Argmax" if y == 0 else None,
            zorder=2,
        )
        left.text(sample + 0.045, y + 0.23, f"{sample:.3f}", color="#005A8C", fontsize=9)
        plotted[label] = dict(sample=sample, argmax=argmax)
    left.set(
        yticks=range(len(labels)),
        yticklabels=labels,
        xlim=(0.9, 4.25),
        ylim=(6.65, -0.7),
        xticks=[1, 2, 3, 4],
        xlabel="Mean competition rank (lower is better)",
        title="Main six expert tables",
    )
    left.grid(axis="x", color="#DDDDDD", linewidth=0.6)
    left.legend(loc="upper left", frameon=False, fontsize=8.5)
    names = ["D_S", "D_M", "E_0", "E_1", "interaction"]
    captions = [
        "Clock effect, strong tables (D_S)",
        "Clock effect, mixed tables (D_M)",
        "Mixture effect, micro clock (E_0)",
        "Mixture effect, semantic clock (E_1)",
        "Interaction (D_M - D_S)",
    ]
    for y, name in enumerate(names):
        row = data["effects"][name]
        mean, (low, high) = row["mean"], row["ci95"]
        right.errorbar(
            mean,
            y,
            xerr=[[mean - low], [high - mean]],
            fmt="o",
            color="#0072B2",
            capsize=4,
            linewidth=1.5,
        )
        right.text(high + 0.012, y + 0.06, f"{mean:+.3f}", fontsize=9)
    right.axvline(0, color="#666666", linestyle="--", linewidth=1)
    right.set(
        yticks=range(5),
        yticklabels=captions,
        ylim=(4.65, -0.7),
        xlim=(-0.09, 0.49),
        xlabel="Rank improvement (+ favors intervention)",
        title="Paired effects and 95% bootstrap intervals",
    )
    right.grid(axis="x", color="#DDDDDD", linewidth=0.6)
    fig.suptitle("Semantic credit and mixed tables: one-seed diagnostic", fontsize=15, y=0.97)
    fig.tight_layout(rect=(0, 0.14, 1, 0.91), w_pad=2.2)
    fig.text(
        0.02,
        0.075,
        "Main set: 6 tables x 4 scenario seeds x 4 seats = 96 games per condition. "
        "Same MLP; 131072 micro transitions per cell.",
        fontsize=9,
    )
    fig.text(
        0.02,
        0.035,
        "Intervals cover scenario variation for ONE training seed and four paired blocks. "
        "They do not establish stable architecture superiority.",
        fontsize=9,
        color="#555555",
    )
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)
    evidence = dict(
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        plotted_main_ranks=plotted,
        effects=data["effects"],
        renderer=matplotlib.__version__,
        interpreter=sys.executable,
        figure_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
    )
    output.with_suffix(".json").write_text(
        json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(output)


if __name__ == "__main__":
    main()
