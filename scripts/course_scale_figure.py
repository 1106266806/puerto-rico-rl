"""Plot the three pre-registered levels and their matched probe contrasts."""

import json
from statistics import mean

from course_ppo_evidence import COLORS, INK, MUTE, OUT, caption, page


def plot() -> None:
    """Draw the frozen probe and training losses from the audited summaries."""
    stats = json.loads((OUT / "report298_probe.json").read_bytes())
    runs = json.loads((OUT / "report298_levels.json").read_bytes())
    b = page(
        "Ranking estimates rose but gains at the decision threshold stayed small",
        "New probe   /   768 positions   /   Three replicas per policy   /   2,048 updates",
        790,
    )
    for j in range(2):
        b.append(caption(40 + j * 150, 111, f"{2 + 2 * j} layers", 17, COLORS[j], 700))
    b.append(
        caption(
            370, 111, "Vertical intervals show 98.75% paired seed bootstrap estimates", 15, MUTE
        )
    )
    for i, (field, title) in enumerate(
        [
            ("ranking", "Ranking on shared opportunities"),
            ("actual", "Actions above the +0.10 threshold"),
        ]
    ):
        x = 95 + i * 535
        b.append(caption(x, 155, title, 19, INK, 700))
        for v in (-0.08, -0.04, 0, 0.04, 0.08, 0.12, 0.16):
            y = 360 - v * 1100
            color = MUTE if v == 0 else "#dae4ea"
            b.extend(
                [
                    f'<path d="M{x} {y}h408" stroke="{color}"/>',
                    caption(x - 10, y + 5, f"{v:+.2f}", 14, MUTE, 400, "end"),
                ]
            )
        for j, a in enumerate("SD"):
            pts = []
            for k, n in enumerate((1, 2, 4)):
                r = stats["stats"][f"{a}{n}_2048"][field]
                u = x + 47 + k * 146 + 21 * j
                y = 360 - r["mean"] * 1100
                lo, hi = [360 - v * 1100 for v in r["ci"]]
                c = COLORS[j]
                pts.append(f"{u},{y:.2f}")
                b.extend(
                    [
                        f'<path d="M{u} {lo}V{hi}m-6 0h12M{u - 6} {lo}h12" '
                        f'stroke="{c}" stroke-width="2"/>',
                        f'<circle cx="{u}" cy="{y}" r="5" fill="{c}"/>',
                    ]
                )
                if not j:
                    b.append(caption(u + 10, 475, f"{768 * n:,}", 16, INK, 400, "middle"))
            coords = " ".join(pts)
            b.append(f'<polyline points="{coords}" stroke="{c}" fill="none" stroke-width="2"/>')
    b.append(
        caption(
            40,
            511,
            "Training positions on x-axis. Mean places gained over the frozen policy "
            "across all 768 probe positions on y-axis.",
            16,
            MUTE,
        )
    )
    b.append(caption(40, 553, "Training Huber loss by update", 20, INK, 700))
    for k, n in enumerate((1, 2, 4)):
        x = 82 + k * 350
        b.append(caption(x + 130, 586, f"{768 * n:,} training positions", 16, INK, 700, "middle"))
        for tick in (0.08, 0.12, 0.16):
            y = 720 - (tick - 0.08) * 1200
            b.extend(
                [
                    f'<path d="M{x} {y}h260" stroke="#dce4ea"/>',
                    caption(x - 8, y + 5, str(tick), 13, MUTE, 400, "end"),
                ]
            )
        for j, a in enumerate("SD"):
            values = [mean(vals) for vals in zip(*runs[str(n)]["curves"][a], strict=True)]
            p = " ".join(
                f"{x + 260 * i / 15:.1f},{720 - (v - 0.08) * 1200:.1f}"
                for i, v in enumerate(values)
            )
            b.append(
                f'<polyline points="{p}" stroke="{COLORS[j]}" fill="none" stroke-width="2.6"/>'
            )
        for step in (128, 1024, 2048):
            b.append(caption(x + 260 * (step - 128) / 1920, 746, step, 14, MUTE, 400, "middle"))
    b.append(
        caption(
            40,
            777,
            "Each point pools 128 consecutive updates. The same update budget gives "
            "fewer exposures per position in larger sets.",
            15,
            MUTE,
        )
    )
    (OUT / "report298_scale.svg").write_text("\n".join(b + ["</g></svg>"]) + "\n", encoding="utf-8")


if __name__ == "__main__":
    plot()
