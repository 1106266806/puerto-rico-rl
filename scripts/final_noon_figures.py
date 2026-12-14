"""Print-ready vector figures for the final evaluation and training snapshots."""

import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "reports/evidence"
NAVY = "#19304c"
TEAL = "#007768"
GREY = "#56687a"


def canvas(title, subtitle):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="550" viewBox="0 0 1040 550">',
        f'<title>{title}</title><rect width="1040" height="550" fill="white"/>',
        '<g font-family="Arial, sans-serif">',
        label(32, 47, title, 29, NAVY, 700),
        label(32, 79, subtitle, 17, GREY),
    ]


def label(x, y, t, size=16, color=NAVY, weight=400, align="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{align}">{t}</text>'
    )


def line(x, y, z, w, c="#e0e6eb", size=1):
    return f'<line x1="{x}" y1="{y}" x2="{z}" y2="{w}" stroke="{c}" stroke-width="{size}"/>'


def export(body, name):
    (OUT / f"report296_{name}.svg").write_text(
        "\n".join(body + ["</g></svg>"]) + "\n", encoding="utf-8"
    )


def rank():
    table = json.loads((OUT / "report296_confirm.json").read_text())
    body = canvas(
        "Mayor ensemble improves mean rank by 0.126 places",
        "s0M versus N08_Y   /   48 paired seeds, four seats, four lineups   /   1,536 games",
    )

    def axis(x):
        return round(383 + 940 * x, 2)

    for i in range(-1, 5):
        x = axis(i / 10)
        body.extend(
            [
                line(x, 120, x, 465, GREY if i == 0 else "#dce4ea"),
                label(x, 491, f"{i / 10:+.1f}" if i else "0", 15, GREY, 400, "middle"),
            ]
        )
    for j, (key, name) in enumerate(
        [
            ("T_S", "Strategic × 3"),
            ("T_X", "Mixed"),
            ("U1", "Held out 1"),
            ("U2", "Held out 2"),
            ("main", "Familiar mean"),
            ("reserved", "Held-out mean"),
            ("overall", "All lineups"),
        ]
    ):
        row = table[key]["effects"]["rank"]
        v = row["mean"]
        lo, hi = row["ci"]
        c = TEAL if lo > 0 else GREY
        y = 143 + 46 * j + 14 * (j >= 4) + 10 * (j == 6)
        body.extend(
            [
                label(34, y + 6, name, 18, NAVY, 700 if j >= 4 else 400),
                line(axis(lo), y, axis(hi), y, c, 3),
                line(axis(lo), y - 6, axis(lo), y + 6, c, 2),
                line(axis(hi), y - 6, axis(hi), y + 6, c, 2),
                f'<circle cx="{axis(v)}" cy="{y}" r="7" fill="{c}"/>',
                label(
                    788, y + 6, f"{v:+.3f}   [{lo:+.3f}, {hi:+.3f}]", 17, c, 700 if j == 6 else 400
                ),
            ]
        )
    body.extend(
        [
            line(32, 307, 1000, 307),
            line(32, 409, 1000, 409),
            label(788, 112, "Estimate and 95% CI", 15, GREY),
            label(
                32,
                529,
                "Positive favors N08_Y. Intervals resample seeds with all seats and lineups.",
                16,
                GREY,
            ),
        ]
    )
    export(body, "rank")


def curves():
    import torch

    root = HERE / "PuertoRicoArtifactBackup/N08Y_ROLE_DATA_SCALE_01"
    levels = [n for n in (1, 2, 4) if (root / f"level{n}/trained.json.gz").exists()]
    if not levels:
        return
    body = canvas(
        "Role selection under matched optimization budgets",
        "Training Huber loss   /   Three replicas per architecture   /   128-update blocks",
    )
    data = {}
    for level in levels:
        for arm in "SD":
            rows = []
            for r in range(3):
                path = root / f"level{level}/checkpoints/{arm}{r}/2048.pt"
                record = torch.load(path, map_location="cpu", weights_only=True)
                losses = record["losses"]
                rows.append([mean(losses[i : i + 128]) for i in range(0, 2048, 128)])
            data[f"{arm}{level}"] = [mean(x) for x in zip(*rows, strict=True)]
    (OUT / "report296_loss.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    bottom = min(map(min, data.values())) - 0.005
    top = max(map(max, data.values())) + 0.005
    for i in range(6):
        y = 140 + 60 * i
        body.extend(
            [
                line(91, y, 1000, y),
                label(22, y + 5, f"{top - i * (top - bottom) / 5:.3f}", 15, GREY),
            ]
        )
    width = 890 / len(levels)
    for j, level in enumerate(levels):
        x = 100 + width * j
        body.append(
            label(
                x + width / 2, 118, f"{level * 768:,} training positions", 17, NAVY, 700, "middle"
            )
        )
        for k in (1, 4, 8, 12, 16):
            body.append(
                label(
                    x + 12 + (width - 24) * (k - 1) / 15, 468, str(k * 128), 13, GREY, 400, "middle"
                )
            )
        for a, c in (("S", TEAL), ("D", "#ba5120")):
            points = " ".join(
                f"{x + 12 + (width - 24) * i / 15:.1f},{140 + 300 * (top - v) / (top - bottom):.1f}"
                for i, v in enumerate(data[f"{a}{level}"])
            )
            body.append(f'<polyline points="{points}" stroke="{c}" stroke-width="3" fill="none"/>')
    body.extend(
        [
            label(42, 520, "2 layers", 17, TEAL, 700),
            label(155, 520, "4 layers", 17, "#ba5120", 700),
            label(
                307,
                520,
                "Updates on x-axis. Training fit alone cannot establish playing strength.",
                16,
                GREY,
            ),
        ]
    )
    export(body, "training")


if __name__ == "__main__":
    rank()
    curves()
