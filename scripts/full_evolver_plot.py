"""Draw the loss, validation agreement, and independent final placement panels."""

import json

from course_ppo_evidence import COLORS, INK, MUTE, OUT, caption, page


def plot() -> None:
    """Use only the audited experiment summary."""
    d = json.loads((OUT / "report301_full_transformer.json").read_bytes())
    bc = d["bc"]
    b = page(
        "Learning a four-player policy from Evolver games",
        "Four layers   /   52 training games   /   12 validation games   /   24 fresh tables",
        802,
    )
    b.append(caption(42, 126, "A    Imitation loss", 20, INK, 700))
    b.append(caption(543, 126, "B    Validation agreement by decision", 20, INK, 700))
    b.append(caption(78, 157, "Training", 15, COLORS[0], 700))
    b.append(caption(178, 157, "Validation", 15, COLORS[1], 700))
    for v in [0.2, 0.4, 0.6, 0.8, 1.0]:
        y = 435 - 250 * v
        b.extend(
            [
                f'<path d="M80 {y}h392" stroke="#dae4ea"/>',
                caption(69, y + 5, f"{v:.1f}", 14, MUTE, 400, "end"),
            ]
        )
    for j, key in enumerate(["train_ce", "dev_ce"]):
        xy = [(80 + 392 * i / 15, 435 - 250 * h[key]) for i, h in enumerate(bc["history"])]
        p = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy)
        b.append(f'<polyline points="{p}" fill="none" stroke="{COLORS[j]}" stroke-width="3"/>')
        if j:
            x, y = xy[bc["best"]["epoch"] - 1]
            b.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{COLORS[j]}"/>')
            b.append(caption(x - 6, y - 16, "Selected", 14, COLORS[j], 600, "middle"))
    for i in [1, 4, 7, 10, 13, 16]:
        b.append(caption(80 + 392 * (i - 1) / 15, 416, i, 14, MUTE, 400, "middle"))
    b.append(caption(270, 447, "Epoch", 15, MUTE, 400, "middle"))
    groups = [
        ("choose_role", "Role"),
        ("choose_building_or_pass", "Building"),
        ("choose_plantation_or_quarry", "Plantation"),
        ("choose_shipment", "Shipment"),
        ("storage_plan", "Storage step"),
        ("colonist_allocation", "Mayor step"),
        ("choose_good_or_pass", "Trade"),
    ]
    for i, (k, label) in enumerate(groups):
        y = 171 + 35 * i
        v = bc["by_kind"][k]
        rate = v["hits"] / v["dev"]
        b.extend(
            [
                caption(543, y + 14, label, 15),
                f'<rect x="671" y="{y}" width="245" height="17" rx="3" fill="#e4edef"/>',
                f'<rect x="671" y="{y}" width="{245 * rate}" height="17" '
                f'rx="3" fill="{COLORS[0]}"/>',
                caption(930, y + 14, f"{rate:.1%}", 15, INK, 600),
                caption(1055, y + 14, v["dev"], 14, MUTE, 400, "end"),
            ]
        )
    b.append(caption(1055, 153, "n", 14, MUTE, 600, "end"))
    b.append(caption(543, 438, "Selected categories, excluding forced moves", 15, MUTE))
    b.append(
        caption(
            42,
            505,
            "C    Finishing positions against three randomly sampled opponents",
            20,
            INK,
            700,
        )
    )
    colors = ["#096d6b", "#6fb9b4", "#cedde4", "#354a66"]
    for j, label in enumerate(["1st", "2nd", "3rd", "4th"]):
        b.append(f'<rect x="{240 + 113 * j}" y="529" width="15" height="15" fill="{colors[j]}"/>')
        b.append(caption(265 + 113 * j, 542, label, 15))
    b.append(caption(1043, 542, "Mean rank", 15, MUTE, 600, "end"))
    for i, (k, label) in enumerate(
        zip("ABC", ["N09_P", "Imitation", "Imitation + PPO"], strict=True)
    ):
        arm = d["outcomes"]["arms"][k]
        y = 566 + i * 50
        b.append(caption(48, y + 22, label, 17, INK, 600))
        x = 240
        for j, value in enumerate(arm["ranks"]):
            w = 28 * value
            if w:
                b.append(f'<rect x="{x}" y="{y}" width="{w}" height="32" fill="{colors[j]}"/>')
                b.append(
                    caption(
                        x + w / 2, y + 22, value, 16, "white" if j in (0, 3) else INK, 700, "middle"
                    )
                )
                x += w
        b.append(caption(1043, y + 22, f"{arm['rank']:.3f}", 18, INK, 700, "end"))
    b.append(
        caption(
            48,
            742,
            "Counts are complete games. Lower mean rank is better. All arms played 24 tables.",
            16,
            MUTE,
        )
    )
    b.append(
        caption(
            48,
            770,
            "The PPO policy used eight batches of four additional games before testing.",
            16,
            MUTE,
        )
    )
    (OUT / "report301_full_transformer.svg").write_text(
        "\n".join(b + ["</g></svg>"]) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    plot()
