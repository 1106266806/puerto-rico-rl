"""Read-only computation from committed results for Report206; no policy execution."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, read, sha

from scripts.followup_ops import CONTROL, get, manifest, put


def export() -> dict[str, Any]:
    """Preserve table means and paired four-seat blocks, keeping auxiliaries separate."""
    from scripts.followup_op04 import check_operation

    check_operation()
    m = manifest()
    official = get("analysis/F3.json")
    audit = get("analysis/final_audit01.json")
    tables = {}
    seconds: dict[str, list[float]] = {"F1": [], "F3": []}
    gpu_allocated, gpu_free = [], []
    for condition in official["conditions"]:
        rows = {}
        for table in ("T1", "T2", "T3", "T4", "T5", "T6", "R", "Bridge"):
            blocks = []
            for i in range(4):
                receipt = get(f"eval/F3/{condition}/{table}/{i:02}.json")
                payload_path = Path(m["primary"]) / receipt["payload"]
                checked(payload_path, receipt["sha256"])
                payload = read(payload_path)
                games = payload["games"]
                blocks.append(
                    dict(
                        rank=statistics.mean(g["rank"] for g in games),
                        win=statistics.mean(g["win"] for g in games),
                        score=statistics.mean(g["scores"][str(g["spec"]["seat"])] for g in games),
                    )
                )
                seconds["F3"].append(receipt["seconds_with_save"])
                resource = payload["resources"]
                gpu_allocated.append(resource["maximum"]["cuda_peak_allocated"])
                gpu_free.append(resource["minimum"]["cuda_free"])
            mean = {k: statistics.mean(b[k] for b in blocks) for k in ("rank", "win", "score")}
            for k, value in mean.items():
                if abs(value - official["conditions"][condition]["tables"][table][k]) > 1e-12:
                    raise ValueError("export table differs from domain analysis")
            rows[table] = dict(**mean, blocks=blocks)
        tables[condition] = rows
    changes = {}
    for group in ("C0M", "C1M"):
        for mode in ("argmax", "sample"):
            changes[f"{group}_{mode}"] = {
                table: dict(
                    G=tables[f"{group}_64_{mode}"][table]["rank"]
                    - tables[f"{group}_128_{mode}"][table]["rank"],
                    blocks=[
                        a["rank"] - b["rank"]
                        for a, b in zip(
                            tables[f"{group}_64_{mode}"][table]["blocks"],
                            tables[f"{group}_128_{mode}"][table]["blocks"],
                            strict=True,
                        )
                    ],
                )
                for table in tables[f"{group}_64_{mode}"]
            }
    for mode in ("H_role", "H_other"):
        for table in tables["C0M_64_argmax"]:
            for i in range(4):
                seconds["F1"].append(
                    get(f"eval/F1/C1M_64_{mode}/{table}/{i:02}.json")["seconds_with_save"]
                )
    training = {}
    for group in ("C0M", "C1M"):
        timing = [get(f"timing/{group}/{u:04}.json") for u in range(65, 129)]
        for u in range(65, 129):
            r = get(f"runs/{group}/receipts/{u:04}.json")["metrics"]["resources"]
            gpu_allocated.append(r["maximum"]["cuda_peak_allocated"])
            gpu_free.append(r["minimum"]["cuda_free"])
        values = [t["seconds_with_save"] for t in timing]
        training[group] = dict(
            units=64,
            total_seconds=sum(values),
            maximum_seconds=max(values),
            average_seconds=statistics.mean(values),
        )
    value = dict(
        status="PASS",
        source_sha256=sha(Path(m["primary"]) / "analysis/F3.json"),
        independent_audit_sha256=sha(Path(m["primary"]) / "analysis/final_audit01.json"),
        tables=tables,
        changes=changes,
        role_profiles={
            c: {k: a[k] for k in ("main_roles", "role_tables")}
            for c, a in audit["conditions"].items()
        },
        training=training,
        evaluation={
            stage: dict(blocks=len(v), total_seconds=sum(v), maximum_seconds=max(v))
            for stage, v in seconds.items()
        },
        production_outer=read(CONTROL / "outer04/compute_scope/monitor_result.json"),
        cuda_peak_allocated=max(gpu_allocated),
        cuda_minimum_free=min(gpu_free),
        interpretation=(
            "One training seed; four paired scene blocks. R/Bridge excluded from main metric."
        ),
    )
    put("analysis/report_tables01.json", value)
    return value


def plot() -> None:
    """Render the exported values using the isolated report plotting environment."""
    import matplotlib.pyplot as plt  # type: ignore[import-not-found]  # isolated plot venv
    import numpy as np

    d = get("analysis/report_tables01.json")
    final = get("analysis/F3.json")
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.5), constrained_layout=True)
    colors = {"C0M": "#2670a8", "C1M": "#d07029"}
    for group in colors:
        for mode, style in (("sample", "-"), ("argmax", "--")):
            y = [final["conditions"][f"{group}_{u}_{mode}"]["rank"] for u in (64, 128)]
            axes[0].plot(
                [131072, 262144], y, style, marker="o", color=colors[group], label=f"{group} {mode}"
            )
            for x, v in zip([131072, 262144], y, strict=True):
                axes[0].annotate(
                    f"{v:.3f}",
                    (x, v),
                    xytext=(4, 5 if mode == "argmax" else -15),
                    textcoords="offset points",
                    fontsize=8,
                )
    axes[0].set(
        title="Main six tables: paired learning curve",
        ylabel="Mean competition rank (lower is better)",
        xlabel="Learner transitions",
        xticks=[131072, 262144],
        ylim=[3.4, 4.04],
    )
    axes[0].legend(loc="lower left", fontsize=9)
    positions = np.arange(4)
    for j, group in enumerate(colors):
        y = [d["changes"][f"{group}_sample"][t]["G"] for t in ("T2", "T3", "T4", "T5")]
        bars = axes[1].bar(positions + (j - 0.5) * 0.34, y, 0.34, label=group, color=colors[group])
        axes[1].bar_label(bars, fmt="%.3f", padding=3, fontsize=8)
    axes[1].axhline(0, color="#333333", linewidth=0.8)
    axes[1].set(
        title="Sample mode: Evolver table improvement",
        ylabel="Rank at 131072 minus rank at 262144",
        xticks=positions,
        xticklabels=["T2: 3 E", "T3: 2 M + E", "T4: M + 2 E", "T5: held-out E"],
        ylim=[-0.2, 0.47],
    )
    axes[1].legend()
    fig.suptitle("CREDIT_FOLLOWUP_01 | one training seed; four paired scene blocks", fontsize=13)
    out = ROOT / "reports/assets/report206_followup_results.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["export", "plot"])
    if p.parse_args().mode == "export":
        print(export()["evaluation"])
    else:
        plot()
