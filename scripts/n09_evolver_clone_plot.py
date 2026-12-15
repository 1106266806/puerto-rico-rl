"""Draw Report300's validation curves and full-game paired rank distribution."""

import json

from course_ppo_evidence import COLORS, INK, MUTE, OUT, caption, page


def plot() -> None:
    """Build the vector figure from audited aggregates only."""
    body = json.loads((OUT / "report300_clone.json").read_bytes())
    data = body["trained"]
    test = body["result"]
    h = data["history"]
    n = data["validation"]
    cash = data["heuristic_hits"] / n
    strokes = ["#dde5ed", *COLORS]
    b = page(
        "Learning to choose roles from random Evolver opponents",
        "Four layers   /   52 training games   /   12 validation games   /   24 fresh pairs",
        710,
    )
    for panel, (title, ticks) in enumerate(
        [
            ("A    Cross-entropy", [0.8, 1.0, 1.2, 1.4, 1.6, 1.8]),
            ("B    Role agreement", [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]),
        ]
    ):
        x = 87 + panel * 531
        b.append(caption(x - 30, 122, title, 19, INK, 700))

        def y(v: float, ticks=ticks) -> float:
            return round(344 - 188 * (v - ticks[0]) / (ticks[-1] - ticks[0]), 2)

        for v in ticks:
            label = f"{v:.0%}" if panel else f"{v:.1f}"
            b.extend(
                [
                    f'<path d="M{x} {y(v)}h410" stroke="{strokes[0]}"/>',
                    caption(x - 11, y(v) + 5, label, 14, MUTE, 400, "end"),
                ]
            )
        for e in (1, 6, 12, 18, 24):
            b.append(caption(x + (e - 1) * 410 / 23, 365, e, 14, MUTE, 400, "middle"))
        b.append(caption(x + 205, 388, "Epoch", 14, MUTE, 400, "middle"))
        if panel:
            b.append(
                f'<path d="M{x} {y(cash)}h410" stroke="{strokes[3]}" '
                'stroke-width="2" stroke-dasharray="5 4"/>'
            )
        for j in range(2):
            if panel:
                vals = [r["hits"] / n if j else r["train_acc"] for r in h]
            else:
                vals = [r["dev_ce" if j else "train_ce"] for r in h]
            points = " ".join(f"{x + i * 410 / 23:.2f},{y(v)}" for i, v in enumerate(vals))
            b.append(
                f'<polyline points="{points}" fill="none" stroke="{strokes[j + 1]}" '
                'stroke-width="3"/>'
            )
            b.append(f'<circle cx="{x + 410}" cy="{y(vals[-1])}" r="4" fill="{strokes[j + 1]}"/>')
    for j, txt in enumerate(
        ["Training batches", "Validation games", "Highest coin bonus (validation)"]
    ):
        b.append(caption([90, 365, 640][j], 425, txt, 16, COLORS[j], 700))
    b.append(
        caption(
            55,
            473,
            "C    Final rank of the focal player after switching the role policy",
            19,
            INK,
            700,
        )
    )
    total = len(body["cases"])
    x = 64
    for key, color in [("improved", COLORS[0]), ("same", "#dae3ec"), ("worse", COLORS[2])]:
        width = 972 * test[key] / total
        b.append(f'<rect x="{x}" y="502" width="{width}" height="42" fill="{color}"/>')
        if width:
            b.append(
                caption(
                    x + width / 2,
                    530,
                    test[key],
                    18,
                    INK if key == "same" else "white",
                    700,
                    "middle",
                )
            )
        x += width
    for k, txt in enumerate(["Improved", "Unchanged", "Worsened"]):
        b.append(caption([65, 464, 878][k], 574, txt, 16, [COLORS[0], MUTE, COLORS[2]][k], 700))
    lo, hi = test["ci95"]
    b.append(
        caption(
            65,
            620,
            f"Mean rank gain   {test['gain']:+.3f} places"
            f"       95% paired bootstrap interval   [{lo:+.3f}, {hi:+.3f}]",
            18,
            INK,
            700,
        )
    )
    b.append(
        caption(
            65,
            654,
            "Each pair shares the same focal seat, starting seed and three opponent draws.",
            16,
            MUTE,
        )
    )
    b.append(
        caption(
            65,
            680,
            "Positive gain means a better finish. The intervals condition on one trained model.",
            16,
            MUTE,
        )
    )
    (OUT / "report300_clone.svg").write_text("\n".join(b + ["</g></svg>"]) + "\n", encoding="utf8")


if __name__ == "__main__":
    plot()
