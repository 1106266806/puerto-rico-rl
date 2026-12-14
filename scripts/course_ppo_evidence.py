"""Rebuild the Stage C learning and evaluation figures using archived v1 logs."""

import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "runs/ppo_baseline"
OUT = ROOT / "reports/evidence"
COLORS = ["#086e72", "#6354ab", "#b84e24"]
LABELS = ["Rank", "Winner", "VP gap"]
INK = "#172e47"
MUTE = "#53667a"


def caption(x, y, label, size=15, color=INK, weight=400, align="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}"'
        f' font-weight="{weight}" text-anchor="{align}">{escape(str(label))}</text>'
    )


def page(title, subtitle, height):
    return [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1100"'
            f' height="{height}" viewBox="0 0 1100 {height}">'
        ),
        (
            f'<title>{title}</title><rect width="100%" height="100%"'
            f' fill="white"/><g font-family="Arial, sans-serif">'
        ),
        caption(38, 44, title, 27, INK, 700),
        caption(38, 75, subtitle, 17, MUTE),
    ]


def save(body, name):
    (OUT / f"report297_{name}.svg").write_text(
        "\n".join(body + ["</g></svg>"]) + "\n", encoding="utf-8"
    )


def dump(name, rows):
    with (OUT / f"report297_{name}.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def verify(d, arm, step, start):
    rows = d["rows"]
    if len(rows) != 252 or {(r["seed"], r["ppo_seat"]) for r in rows} != {
        (i, j) for i in range(start, start + 63) for j in range(4)
    }:
        raise ValueError("incomplete rotation")
    record = dict(reward=arm, steps=step, opponent=d["opponent"], games=len(rows))
    for key, field in (
        ("average_rank", "rank"),
        ("first_place_rate", "first_place"),
        ("average_vp", "score"),
    ):
        value = mean(r[field] for r in rows)
        if not math.isclose(value, d[key], abs_tol=1e-10):
            raise ValueError(key)
        record[key] = value
    return record


def extract():
    updates = []
    outcomes = []
    sources = {}

    def source(p):
        sources[p.relative_to(ROOT).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
        return p

    for i, arm in enumerate(("terminal_rank", "winner_only", "score_margin")):
        folder = BASE / f"stage_c_20260826_{arm}"
        with source(folder / "metrics.csv").open(encoding="utf-8-sig") as file:
            raw = list(csv.DictReader(file))
        if [int(x["ppo_update"]) for x in raw] != list(range(1, 491)) or int(
            raw[-1]["global_env_steps"]
        ) != 10**6:
            raise ValueError("training history")
        for k, row in enumerate(raw):
            window = raw[max(0, k - 19) : k + 1]
            total = sum(int(t["episodes_completed"]) for t in window)
            ret = (
                sum(float(t["mean_episode_return"]) * int(t["episodes_completed"]) for t in window)
                / total
            )
            updates.append(
                dict(
                    reward=LABELS[i],
                    step=int(row["global_env_steps"]),
                    update=k + 1,
                    episodes=int(row["episodes_completed"]),
                    raw_return=float(row["mean_episode_return"]),
                    trailing20=ret,
                    entropy=float(row["entropy"]),
                    value_loss=float(row["value_loss"]),
                    approx_kl=float(row["approx_kl"]),
                    clip_fraction=float(row["clip_fraction"]),
                )
            )
        for step in [100000, 500000, 1000000] if i == 0 else [500000, 1000000]:
            file = f"formal_step_{step}_random.json" if i == 0 else f"step_{step:09d}.json"
            d = json.loads(source(folder / "evaluation" / file).read_bytes())
            outcomes.append(verify(d, LABELS[i], step, 0))
    hold = source(BASE / "stage_c_holdout/evaluation/strategic_holdout_1000_1062.json")
    for item in json.loads(hold.read_bytes())["candidates"]:
        name, step = {
            "winner_only_1m": ("Winner", 1000000),
            "terminal_rank_500k": ("Rank", 500000),
        }[item["label"]]
        outcomes.append(verify(item["metrics"], name, step, 1000))
    dump("updates", updates)
    dump("checkpoints", outcomes)
    (OUT / "report297_sources.json").write_text(
        json.dumps(sources, indent=2) + "\n", encoding="utf-8"
    )
    return updates, outcomes


def plot(series, evals):
    b = page(
        "PPO training returns improved under all three objectives",
        (
            "Basic Game v1    /    Training seed 17    /    490 updates per run"
            "    /    Three random opponents"
        ),
        625,
    )
    for j, name in enumerate(LABELS):
        rows = [x for x in series if x["reward"] == name]
        low, high = [(-1, 1), (0, 1), (-18, 0)][j]
        x = 66 + j * 357
        b.append(caption(x, 128, name + " reward", 20, COLORS[j], 700))
        for i in range(5):
            y = 164 + i * 74
            b.append(f'<path d="M{x} {y}h292" stroke="#dfe7ec"/>')
            b.append(
                caption(x - 8, y + 5, f"{high - i * (high - low) / 4:g}", 13, MUTE, 400, "end")
            )
        for key, w, opacity in (("raw_return", 1, 0.24), ("trailing20", 3, 1)):
            pts = " ".join(
                f"{x + 292 * r['step'] / 1e6:.1f},{164 + 296 * (high - r[key]) / (high - low):.1f}"
                for r in rows
            )
            b.append(
                f'<polyline fill="none" stroke="{COLORS[j]}"'
                f' stroke-width="{w}" opacity="{opacity}" points="{pts}"/>'
            )
        for k, label in enumerate(("0", "500k", "1M")):
            b.append(caption(x + 146 * k, 485, label, 14, MUTE, 400, "middle"))
        b.append(
            caption(
                x,
                525,
                (
                    f"First 20   {rows[19]['trailing20']:.3f}      Last 20  "
                    f" {rows[-1]['trailing20']:.3f}"
                ),
                16,
                INK,
                700,
            )
        )
    b.extend(
        [
            caption(
                38,
                575,
                (
                    "Horizontal axis: environment steps. Faint lines show raw"
                    " update means. Bold lines pool the last 20 updates by completed games."
                ),
                15,
                MUTE,
            ),
            caption(
                38,
                599,
                (
                    "Reward units differ across panels. Compare strength using"
                    " the same evaluation opponents."
                ),
                15,
                MUTE,
            ),
        ]
    )
    save(b, "returns")
    b = page(
        "A stronger training curve can hide a weaker checkpoint",
        "Deterministic first-place rate    /    63 seeds × 4 seats per point    /    Basic Game v1",
        540,
    )
    for j, name in enumerate(LABELS):
        b.append(caption(50, 141 + j * 100, name, 19, COLORS[j], 700))
    for k, step in enumerate([100000, 500000, 1000000]):
        x = 210 + 212 * k
        b.append(caption(x, 115, f"{step // 1000}k", 16, INK, 700))
        for j, name in enumerate(LABELS):
            y = 137 + j * 100
            d = next((r for r in evals[:7] if r["reward"] == name and r["steps"] == step), None)
            if not d:
                b.append(caption(x, y + 15, "No evaluation", 15, MUTE))
                continue
            v = d["first_place_rate"]
            b.append(
                f'<rect x="{x}" y="{y}" width="166" height="12"'
                ' fill="#edf1f4"/>'
                f'<rect x="{x}" y="{y}" width="{166 * v}" height="12" fill="{COLORS[j]}"/>'
            )
            b.append(caption(x, y + 39, f"{100 * v:.2f}%   /   #{d['average_rank']:.2f}", 16))
    b.append(caption(860, 115, "Strategic holdout", 16, INK, 700))
    for r in evals[7:]:
        y = 137 + LABELS.index(r["reward"]) * 100
        b.extend(
            [
                caption(860, y + 12, f"{r['steps'] // 1000}k checkpoint", 15, MUTE),
                caption(
                    860,
                    y + 39,
                    f"{100 * r['first_place_rate']:.2f}%   /   #{r['average_rank']:.2f}",
                    16,
                    INK,
                    700,
                ),
            ]
        )
    b.extend(
        [
            caption(
                50,
                450,
                (
                    "Bars compare random-opponent tests on a 0–100% scale. Each"
                    " cell gives first-place rate and mean rank."
                ),
                16,
                MUTE,
            ),
            caption(
                50,
                481,
                (
                    "The holdout changed both opponents and seeds. Only the two"
                    " selected checkpoints were tested there."
                ),
                16,
                MUTE,
            ),
        ]
    )
    save(b, "strength")


if __name__ == "__main__":
    plot(*extract())
