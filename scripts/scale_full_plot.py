"""Draw validation, training returns, and paired independent test rank effects."""

import json
import math
from statistics import mean

from course_ppo_evidence import COLORS, INK, MUTE, OUT, caption, page


def plot() -> None:
    data = json.loads((OUT / "report302_scale.json").read_bytes())
    old = json.loads((OUT / "report301_full_transformer.json").read_bytes())
    chart = page(
        "Scaling a four-layer Puerto Rico policy",
        "Same 12 validation games   /   128 PPO games   /   24 matched test scenarios per model",
        808,
    )
    chart.append(caption(42, 125, "A     Validation cross-entropy", 19, INK, 700))
    chart.append(caption(572, 125, "B     PPO training reward", 19, INK, 700))

    def line(x1, y1, x2, y2, c="#dde6ec", w=1):
        chart.append(f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{c}" stroke-width="{w}"/>')

    def curve(points, c, w):
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        chart.append(
            f'<polyline points="{path}" stroke="{c}" stroke-width="{w}" '
            'fill="none" stroke-linejoin="round"/>'
        )

    loss = [[r["dev_ce"] for r in d["bc"]["history"]] for d in (old, data)]
    reward = [r["mean_reward"] for r in data["ppo"]]
    smooth = [mean(reward[j - 3 : j + 1]) for j in range(3, len(reward))]
    top = math.ceil(max(map(max, loss)) * 10) / 10
    low = math.floor(min(map(min, loss)) * 10) / 10
    for panel, (x0, a, z, n) in enumerate([(87, low, top, 16), (625, -1.25, 1.25, 32)]):

        def coords(x, y, x0=x0, a=a, z=z, n=n):
            return x0 + 418 * (x - 1) / (n - 1), 365 - 194 * (y - a) / (z - a)

        for tick in range(5):
            v = a + tick * (z - a) / 4
            _, y = coords(1, v)
            line(x0, y, x0 + 418, y, "#a0b2c0" if abs(v) < 1e-8 else "#dde6ec")
            chart.append(caption(x0 - 9, y + 5, f"{v:.2f}", 14, MUTE, 400, "end"))
        for j in (1, n // 4, n // 2, n * 3 // 4, n):
            chart.append(caption(coords(j, 0)[0], 389, j, 14, MUTE, 400, "middle"))
        if panel == 0:
            for k, values in enumerate(loss):
                points = [coords(j, v) for j, v in enumerate(values, 1)]
                color = COLORS[1 - k]
                curve(points, color, 3)
                x, y = points[values.index(min(values))]
                chart.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{color}"/>')
                chart.append(
                    caption(87 + 175 * k, 154, ["52 games", "132 games"][k], 15, color, 600)
                )
            chart.append(
                caption(296, 419, "Epoch   /   Dots mark minimum loss", 15, MUTE, 400, "middle")
            )
        else:
            curve([coords(j, v) for j, v in enumerate(reward, 1)], "#a0b2c0", 2)
            curve([coords(j, v) for j, v in enumerate(smooth, 4)], COLORS[2], 3)
            chart.append(caption(625, 154, "Batch mean", 15, MUTE, 600))
            chart.append(caption(765, 154, "4-batch moving average", 15, COLORS[2], 600))
            chart.append(
                caption(
                    834, 419, "Update batch   /   Four games per batch", 15, MUTE, 400, "middle"
                )
            )
    chart.append(caption(42, 476, "C     Paired rank improvement on fresh tables", 20, INK, 700))
    chart.append(
        caption(
            42,
            506,
            "Budgets show demonstration games + PPO games. Positive values favor the first model.",
            16,
            MUTE,
        )
    )
    comp = data["outcomes"]["comparisons"]
    span = max(0.5, math.ceil(2 * max(abs(t) for v in comp.values() for t in v["ci"])) / 2)

    def xpos(v):
        return 552 + 230 * v / span

    for v in (-span, -span / 2, 0, span / 2, span):
        x = xpos(v)
        line(x, 540, x, 698, MUTE if not v else "#dde6ec")
        chart.append(caption(x, 720, f"{v:g}", 14, MUTE, 400, "middle"))
    chart.append(caption(1056, 540, "Gain    [98.33% interval]", 15, MUTE, 600, "end"))
    for i, (k, label) in enumerate(
        [
            ("C_vs_D", "132 + 128  vs  52 + 32"),
            ("C_vs_B", "132 + 128  vs  132 + 32"),
            ("B_vs_D", "132 + 32  vs  52 + 32"),
        ]
    ):
        row = comp[k]
        y = 566 + 55 * i
        lo, hi = row["ci"]
        v = row["gain"]
        chart.append(caption(48, y + 6, label, 17, INK, 600))
        line(xpos(lo), y, xpos(hi), y, COLORS[0], 3)
        for bound in (lo, hi):
            line(xpos(bound), y - 6, xpos(bound), y + 6, COLORS[0], 2)
        chart.append(f'<circle cx="{xpos(v)}" cy="{y}" r="6" fill="{INK}"/>')
        chart.append(
            caption(1056, y + 6, f"{v:+.3f}    [{lo:+.3f}, {hi:+.3f}]", 16, INK, 600, "end")
        )
    chart.append(
        caption(
            42,
            774,
            "Intervals resample tables within seats. They exclude variation across training runs.",
            16,
            MUTE,
        )
    )
    (OUT / "report302_scale.svg").write_text(
        "\n".join(chart + ["</g></svg>"]) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    plot()
