"""Render English, self-contained paper figures from already verified sprint summaries.

The renderer has no file, environment, random or training dependencies. It uses the
registered paired estimates and confidence limits directly, without recomputing them.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from html import escape
from statistics import mean
from typing import Any

Row = dict[str, Any]
Point = tuple[float, float]
INK, SUB, GRID = "#18353e", "#455e67", "#d6e0e1"
TEAL, BLUE, ORANGE, PALE = "#00675f", "#30558a", "#b44c1b", "#f1f6f6"
WIDTH = 1200
BC_NAMES = ("Plain", "Public", "Repeat", "Elite")
COMPARISONS = [
    ("Plain", "B", "More data, new recipe, no PPO"),
    ("Public", "Plain", "Public production features"),
    ("Repeat", "Public", "New training seed"),
    ("Elite", "Public", "Teacher rank weighting"),
    ("P64", "Elite", "64 games of PPO"),
    ("P256", "Elite", "256 games of PPO"),
    ("Pair", "Elite", "Pairwise preferences"),
    ("Distill", "Elite", "Three-teacher distillation"),
]
LINEUPS = [
    ("blind", "Random Evolvers", "Three independent draws"),
    ("T_E", "Fixed Evolvers", "E1973, E1996, E1910"),
    ("T_E6", "Three E6 policies", "E6, E6, E6"),
    ("T_S", "Three Strategic policies", "Heuristic opponents"),
    ("T_X", "Mixed opponents", "E1973, s0M, Strategic"),
]
HEADS = [
    ("constant", "Constant", BLUE, "diamond"),
    ("logistic", "Logistic", ORANGE, "square"),
    ("mlp", "MLP", TEAL, "circle"),
]


class _Canvas:
    """Minimal SVG primitives with explicit text layout and no external resources."""

    def __init__(self, title: str, subtitle: str):
        self.title = title
        self.subtitle = subtitle
        self.body: list[str] = []
        self.text(36, 46, title, 32, bold=True)
        self.text(36, 82, subtitle, 20, SUB)
        self.line(36, 102, 1164, 102, INK, 2)

    def text(
        self,
        x: float,
        y: float,
        value: object,
        size: int = 18,
        color: str = INK,
        anchor: str = "start",
        bold: bool = False,
        rotate: bool = False,
    ) -> None:
        trans = f' transform="rotate(-90 {x:g} {y:g})"' if rotate else ""
        self.body.append(
            f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" font-size="{size}" '
            f'fill="{color}" font-weight="{700 if bold else 400}"{trans}>'
            f"{escape(str(value))}</text>"
        )

    def line(
        self,
        x: float,
        y: float,
        x2: float,
        y2: float,
        color: str = GRID,
        width: float = 1,
        dashed: bool = False,
    ) -> None:
        self.curve([(x, y), (x2, y2)], color, width, dashed)

    def curve(
        self, pts: Sequence[Point], color: str, width: float = 3, dashed: bool = False
    ) -> None:
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        self.body.append(
            f'<polyline points="{path}" stroke="{color}" stroke-width="{width}" '
            f'fill="none" stroke-linecap="round" stroke-linejoin="round"{dash}/>'
        )

    def shade(self, x: int, y: int, w: int, h: int) -> None:
        self.body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{PALE}"/>')

    def dot(
        self, x: float, y: float, color: str, shape: str = "circle", r: int = 6, solid: bool = True
    ) -> None:
        fill = color if solid else "white"
        if shape == "circle":
            figure = f'circle cx="{x:.2f}" cy="{y:.2f}" r="{r}"'
        else:
            rot = f' transform="rotate(45 {x:.2f} {y:.2f})"' if shape == "diamond" else ""
            figure = f'rect x="{x - r:.2f}" y="{y - r:.2f}" width="{2 * r}" height="{2 * r}"{rot}'
        self.body.append(f'<{figure} fill="{fill}" stroke="{color}" stroke-width="2.5"/>')

    def finish(self, y: int, *notes: str) -> str:
        self.line(36, y, 1164, y, INK, 1.5)
        for i, line in enumerate(notes):
            self.text(36, y + 28 + i * 25, line, 18, SUB)
        h = y + 28 + 25 * len(notes)
        root = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{h}" '
            f'viewBox="0 0 {WIDTH} {h}" role="img" font-family="Arial,Helvetica,sans-serif">'
            f"<title>{escape(self.title)}</title><desc>{escape(self.subtitle)}</desc>"
            f'<rect width="{WIDTH}" height="{h}" fill="white"/>'
        )
        return "\n".join([root, *self.body, "</svg>", ""])


def _pair(data: Row, new: str, ref: str) -> Row:
    pair: Row = data["comparisons"][new + "_vs_" + ref]
    first, second = data["arms"][new], data["arms"][ref]
    n = sum(pair["outcomes"])
    if not n or any(arm["n"] != n for arm in (first, second)):
        raise ValueError("inconsistent paired sample sizes")
    if not math.isclose(second["rank"] - first["rank"], pair["gain"], abs_tol=1e-9):
        raise ValueError("rank differences are reference minus candidate")
    return pair


def _interval(row: Row, digits: int = 3) -> str:
    low, high = row["ci"]
    if not all(math.isfinite(v) for v in [low, high, row["gain"]]) or low > high:
        raise ValueError("invalid paired confidence interval")
    return f"{row['gain']:+.{digits}f}  [{low:+.{digits}f}, {high:+.{digits}f}]"


class _Forest:
    """Use a common, zero-centered rank axis across all displayed matchups."""

    def __init__(self, c: _Canvas, rows: list[Row], top: int, bottom: int, x1: int, x2: int):
        self.c = c
        self.center = (x1 + x2) / 2
        extent = max(abs(float(v)) for r in rows for v in (*r["ci"], r["gain"]))
        step = 0.05 if extent <= 0.5 else 0.25
        limit = max(0.2, math.ceil(extent / step) * step)
        self.scale = (x2 - x1) / (2 * limit)
        for i in (-2, -1, 0, 1, 2):
            value = limit * i / 2
            x = self.pos(value)
            c.line(x, top, x, bottom, SUB if not i else GRID, 1.8 if not i else 1)
            c.text(x, bottom + 24, f"{value:g}", 17, SUB, "middle")
        c.text(self.center, bottom + 51, "Rank gain (places)", 19, INK, "middle", True)

    def pos(self, value: float) -> float:
        return self.center + self.scale * value

    def row(self, y: float, pair: Row, color: str, marker: str = "circle") -> None:
        low, high = map(self.pos, pair["ci"])
        self.c.line(low, y, high, y, color, 3)
        for x in (low, high):
            self.c.line(x, y - 7, x, y + 7, color, 2)
        self.c.dot(self.pos(pair["gain"]), y, color, marker, 6, pair["expand"])


def _ablation(data: Row) -> str:
    pairs = [_pair(data, a, b) for a, b, _ in COMPARISONS]
    n = data["arms"]["B"]["n"]
    c = _Canvas(
        "Method ablations on matched four-player games",
        f"Eight contrasts on {n} shared scenarios. Positive gains favor the first policy.",
    )
    c.text(43, 139, "Policies and change", 19, bold=True)
    c.text(550, 139, "Paired rank effect", 19, INK, "middle", True)
    c.text(886, 139, "Gain [99.375% CI]", 19, INK, "middle", True)
    c.text(1097, 139, "Better / same / worse", 16, INK, "middle", True)
    top = 158
    bottom = top + len(pairs) * 74
    for i in range(1, len(pairs), 2):
        c.shade(36, top + i * 74, 1128, 74)
    plot = _Forest(c, pairs, top, bottom, 361, 739)
    for i, ((a, b, label), pair) in enumerate(zip(COMPARISONS, pairs, strict=True)):
        y = top + i * 74 + 37
        c.text(43, y - 4, f"{a} vs {b}", 20, bold=True)
        c.text(43, y + 20, label, 17, SUB)
        plot.row(y, pair, TEAL)
        c.text(886, y + 6, _interval(pair), 18, INK, "middle")
        c.text(1097, y + 6, " / ".join(map(str, pair["outcomes"])), 17, INK, "middle")
    return c.finish(
        bottom + 75,
        "Gain is reference rank minus candidate rank. Counts compare finishing places.",
        "Intervals use 20,000 seat-stratified paired bootstrap draws and an eight-test "
        "Bonferroni correction.",
        "Filled markers require a gain of at least 0.10 and a lower limit above zero. "
        "Checkpoints are held fixed.",
        "B used 132 demonstration games and 32 PPO games. Plain also changes training settings.",
    )


def _transfer(data: Row) -> str:
    sources = {"blind": data.get("blind"), **(data.get("transfer") or {})}
    rows = []
    for key, label, description in LINEUPS:
        if not sources.get(key):
            continue
        source = sources[key]
        points = {ref: _pair(source, "S", ref) for ref in ("B", "N")}
        rows.append((key, label, description, source["arms"]["S"]["n"], points))
    selected = data.get("winner")
    ident = f" ({selected})" if selected in {a for a, _, _ in COMPARISONS} else ""
    c = _Canvas(
        "Does the selected policy transfer to other opponents?",
        f"S{ident} and each reference share initial conditions. Positive gains favor S.",
    )
    c.dot(48, 134, TEAL)
    c.text(67, 141, "S vs B, previous Transformer", 19)
    c.dot(403, 134, ORANGE, "diamond")
    c.text(422, 141, "S vs N, archived N09_P", 19)
    c.text(1160, 141, "Each lineup uses a separate sample.", 18, SUB, "end")
    c.text(43, 187, "Opponents", 19, bold=True)
    c.text(349, 187, "Scenarios", 18, INK, "middle", True)
    c.text(620, 187, "Paired rank effect", 19, INK, "middle", True)
    c.text(1043, 187, "Gain [interval]", 19, INK, "middle", True)
    top = 205
    bottom = top + len(rows) * 94
    for i in range(0, len(rows), 2):
        c.shade(36, top + i * 94, 1128, 94)
    plot = _Forest(c, [p for *_, pairs in rows for p in pairs.values()], top, bottom, 445, 802)
    for i, (key, label, description, n, points) in enumerate(rows):
        y = top + 94 * i + 47
        c.text(43, y - 3, label, 20, bold=True)
        c.text(43, y + 22, description, 17, SUB)
        c.text(349, y - 3, n, 20, INK, "middle", True)
        level = "98 1/3%" if key == "blind" else "99.375%"
        c.text(349, y + 22, level + " CI", 17, SUB, "middle")
        for j, (ref, color, shape) in enumerate((("B", TEAL, "circle"), ("N", ORANGE, "diamond"))):
            cy = y - 17 + 34 * j
            plot.row(cy, points[ref], color, shape)
            c.text(858, cy + 6, "S vs " + ref, 17, color, "middle", True)
            c.text(1043, cy + 6, _interval(points[ref]), 18, INK, "middle")
    return c.finish(
        bottom + 73,
        "Gain is reference rank minus S rank. Each interval uses 20,000 paired bootstrap "
        "draws stratified by seat.",
        "Bonferroni correction covers three random-pool tests and, separately, "
        "eight fixed-lineup tests.",
        "Filled markers require a gain of at least 0.10 and a lower limit above zero. "
        "Checkpoints are held fixed.",
    )


def _metric(v: float | None) -> str:
    return f"{v:.4f}" if v is not None else "-"


def _calibration(data: Row) -> str:
    metrics = data["metrics"]
    overall = metrics["overall"]
    n, games = data["test"]["decisions"], data["test"]["tables"]
    c = _Canvas(
        "Forecasting first-place share before role selection",
        f"{n:,} decisions across {games} fresh games with four random Evolvers. "
        "Tied winners split first place equally.",
    )
    for i, (_, label, color, shape) in enumerate(HEADS):
        x: float = [47, 310, 685][i]
        c.dot(x, 135, color, shape, 7 - i, i != 1)
        description = ["0.25", "62 board features", "board + frozen Public context"][i]
        c.text(x + 19, 142, label + "  /  " + description, 19)
    c.text(36, 193, "A   Reliability by prediction bin", 22, bold=True)
    left, base, side = 112, 631, 403
    for i in range(6):
        x = left + side * i / 5
        y = base - side * i / 5
        label = f"{i / 5:.1f}"
        c.line(x, base - side, x, base)
        c.line(left, y, left + side, y)
        c.text(x, base + 25, label, 17, SUB, "middle")
        c.text(left - 14, y + 6, label, 17, SUB, "end")
    c.line(left, base, left + side, base - side, SUB, 1.8, True)
    c.text(left + side / 2, base + 55, "Mean predicted share", 19, INK, "middle", True)
    c.text(51, base - side / 2, "Mean observed share", 19, INK, "middle", True, True)
    c.text(585, 193, "B   Held-out scores", 22, bold=True)
    c.text(1158, 193, "Lower is better", 17, SUB, "end")
    columns = [(593, "Forecast"), (846, "Brier"), (1007, "Log loss"), (1153, "ECE")]
    c.shade(585, 212, 579, 34)
    for x, h in columns:
        c.text(x, 235, h, 18, INK, "start" if x == 593 else "end", True)
    for i, (arm, label, color, shape) in enumerate(HEADS):
        values = overall[arm]
        bins = values["bins"]
        if values["n"] != n or len(bins) != 10 or sum(b["n"] for b in bins) != n:
            raise ValueError("inconsistent calibration bin counts")
        for b in bins:
            if b["n"]:
                px, py = b["predicted"], b["observed"]
                if not (0 <= px <= 1 and 0 <= py <= 1):
                    raise ValueError("invalid probability")
                c.dot(left + side * px, base - side * py, color, shape, 7 - i, i != 1)
        y = 275 + 36 * i
        c.text(593, y, label, 18, color, bold=True)
        for (x, _), metric in zip(columns[1:], ("brier", "logloss", "ece"), strict=True):
            c.text(x, y, _metric(values[metric]), 18, INK, "end")
    c.text(585, 399, "C   Brier score by round", 22, bold=True)
    c.shade(585, 417, 579, 34)
    for x, h in (
        (593, "Round"),
        (794, "Decisions"),
        (922, "Constant"),
        (1044, "Logistic"),
        (1153, "MLP"),
    ):
        c.text(x, 440, h, 17, INK, "start" if x == 593 else "end", True)
    total = 0
    for i, key in enumerate(("1-4", "5-8", "9-12", "13+")):
        block = metrics["round_band"][key]
        size = block["constant"]["n"]
        total += size
        y = 480 + 36 * i
        c.text(593, y, key, 18)
        c.text(794, y, f"{size:,}", 18, INK, "end")
        for (arm, _, color, _), x in zip(HEADS, [922, 1044, 1153], strict=True):
            if block[arm]["n"] != size:
                raise ValueError("round band count differs by forecast")
            c.text(x, y, _metric(block[arm]["brier"]), 18, color, "end")
    if total != n:
        raise ValueError("round bands do not cover all decisions")
    c.text(585, 642, "D   Brier reduction with MLP", 22, bold=True)
    c.text(1157, 642, "Gain [97.5% CI]", 18, INK, "end", True)
    for i, (arm, label, color, _) in enumerate(HEADS[:2]):
        row = data["comparisons"]["mlp_vs_" + arm]
        if abs(row["gain"] - (overall[arm]["brier"] - overall["mlp"]["brier"])) > 1e-9:
            raise ValueError("Brier difference mismatch")
        y = 682 + i * 33
        c.text(593, y, "vs " + label, 18, color, bold=True)
        c.text(1157, y, _interval(row, 5), 18, INK, "end")
    c.text(36, 765, "E   Decision counts per prediction bin", 22, bold=True)
    c.text(1158, 765, "Bin labels are lower limits in percent.", 17, SUB, "end")
    c.shade(36, 783, 1128, 33)
    for i in range(10):
        c.text(234 + i * 99, 806, f"{i * 10}%", 17, INK, "middle", True)
    for i, (arm, label, color, _) in enumerate(HEADS):
        y = 841 + 30 * i
        c.text(43, y, label, 18, color, bold=True)
        for j, b in enumerate(overall[arm]["bins"]):
            c.text(234 + j * 99, y, f"{b['n']:,}", 17, INK, "middle")
    return c.finish(
        926,
        "Each point summarizes one nonempty bin. The diagonal marks ideal calibration. "
        "ECE is expected calibration error.",
        "Brier scores average squared errors against final first-place shares. "
        "Each decision receives equal weight.",
        "Gain is reference Brier score minus MLP score. The two intervals use "
        "10,000 paired whole-game bootstrap draws.",
    )


def _panel(
    c: _Canvas,
    x: int,
    y: int,
    title: str,
    first: Sequence[Point],
    second: Sequence[Point],
    low: float,
    high: float,
    xlabel: str,
    best: int | None = None,
    inverted: bool = False,
) -> None:
    """Small multiples with an identical vertical scale for all imitation arms."""
    c.text(x, y, title, 20, bold=True)
    left, right, top, base = x + 66, x + 526, y + 24, y + 159
    max_x = max(p[0] for p in first)

    def sx(t: float) -> float:
        return left + (right - left) * (t - 1) / max(1, max_x - 1)

    def sy(v: float) -> float:
        if not math.isfinite(v) or not low <= v <= high:
            raise ValueError("learning metric out of range")
        t = (v - low) / (high - low)
        return top + (base - top) * (t if inverted else 1 - t)

    intervals = 3 if inverted else 4
    for i in range(intervals + 1):
        value = low + (high - low) * i / intervals
        height = sy(value)
        c.line(left, height, right, height, SUB if value == 0 else GRID)
        c.text(left - 12, height + 6, f"{value:g}", 16, SUB, "end")
    ticks = {1, max_x, *[max(1, round(max_x * i / 4)) for i in range(1, 4)]}
    for point in sorted(ticks):
        c.text(sx(point), base + 23, point, 16, SUB, "middle")
    c.text((left + right) / 2, base + 48, xlabel, 17, SUB, "middle")
    for points, color, dash in ((first, BLUE, True), (second, TEAL, False)):
        if not points:
            continue
        xy = [(sx(t), sy(value)) for t, value in points]
        c.curve(xy, color, 3, dash)
        if best is None or len(xy) == 1:
            for px, py in xy:
                c.dot(px, py, color, r=2)
    if best is not None:
        c.dot(sx(best), sy(dict(second)[best]), TEAL, r=6, solid=False)


def _learning(data: Row) -> str:
    bc = data.get("bc") or {}
    names = [name for name in BC_NAMES if bc.get(name, {}).get("history")]
    ppo = sorted(data.get("ppo") or [], key=lambda item: item["index"])
    totals = {
        (
            sum(v["train"] for v in bc[k]["by_kind"].values()),
            sum(v["dev"] for v in bc[k]["by_kind"].values()),
        )
        for k in names
        if bc[k].get("by_kind")
    }
    if len(totals) > 1:
        raise ValueError("inconsistent training or validation counts")
    subtitle = "Each batch contains 16 sampled games."
    if names:
        subtitle = "The same training and validation decisions are used for each imitation model."
        if totals:
            train, dev = next(iter(totals))
            subtitle = (
                f"Each model uses {train:,} training and {dev:,} validation decisions. "
                "Forced moves are excluded."
            )
    c = _Canvas("Learning curves for four-layer Transformer policies", subtitle)
    y = 144
    notes = []
    if names:
        c.text(36, y, "A   Imitation cross-entropy", 22, bold=True)
        for x, label, color, dashed in (
            (486, "Training", BLUE, True),
            (664, "Validation", TEAL, False),
        ):
            c.line(x, y - 7, x + 44, y - 7, color, 3, dashed)
            c.text(x + 56, y, label, 18)
        c.dot(901, y - 7, TEAL, r=6, solid=False)
        c.text(918, y, "Selected checkpoint", 18)
        y += 48
        peak = max(r[f] for k in names for r in bc[k]["history"] for f in ("train_ce", "dev_ce"))
        scale = max(0.2, math.ceil(peak / 0.2) * 0.2)
        for i, key in enumerate(names):
            result = bc[key]
            history = sorted(result["history"], key=lambda row: row["epoch"])
            best = result["best"]
            if min(history, key=lambda row: row["dev_ce"])["epoch"] != best["epoch"]:
                raise ValueError("checkpoint selection changed")
            if [r["epoch"] for r in history] != list(range(1, len(history) + 1)):
                raise ValueError("incomplete training history")
            title = (
                f"{key}    /    Epoch {best['epoch']}, validation accuracy {best['dev_acc']:.2%}"
            )
            _panel(
                c,
                36 + (i % 2) * 587,
                y + (i // 2) * 248,
                title,
                [(r["epoch"], r["train_ce"]) for r in history],
                [(r["epoch"], r["dev_ce"]) for r in history],
                0,
                scale,
                "Epoch",
                best["epoch"],
            )
        y += ((len(names) + 1) // 2) * 248
        notes.append(
            "Validation cross-entropy selects each checkpoint. "
            "Both curves show unweighted means across decisions."
        )
    if ppo:
        if [r["index"] for r in ppo] != list(range(1, len(ppo) + 1)):
            raise ValueError("incomplete PPO history")
        parent = data.get("parent")
        model = f" from {parent}" if parent in BC_NAMES else ""
        games = 16 * len(ppo)
        if names:
            c.line(36, y - 8, 1164, y - 8)
            y += 31
        c.text(
            36,
            y,
            ("B   " if names else "") + "PPO" + model + f"   /   {games:,} games",
            22,
            bold=True,
        )
        c.line(549, y - 7, 593, y - 7, BLUE, 3, True)
        c.text(607, y, "16-game batch", 18)
        c.line(834, y - 7, 878, y - 7, TEAL, 3)
        c.text(893, y, "Trailing four-batch mean", 18)
        y += 47
        for j, (key, label) in enumerate(
            (("mean_reward", "Mean terminal reward"), ("mean_rank", "Mean rank (first at top)"))
        ):
            values = [(r["index"], r[key]) for r in ppo]
            smooth = [
                (i + 1, mean(v for _, v in values[i - 3 : i + 1])) for i in range(3, len(values))
            ]
            low, high = (1.0, 4.0) if j else (-1.25, 1.25)
            _panel(
                c, 36 + j * 587, y, label, values, smooth, low, high, "PPO batch", inverted=bool(j)
            )
        y += 240
        decisions = sum(r["n"] for r in ppo)
        notes.append(
            f"PPO collected {decisions:,} non-forced decisions. "
            "Batch outcomes describe sampled play before each update."
        )
    return c.finish(y, *notes)


def _swaps(data: Row) -> str:
    c = _Canvas(
        "Which part of the policy improved full-game play?",
        "Each row uses the same 256 initial scenarios and three random Evolver opponents.",
    )
    arms = data["arms"]
    c.text(42, 142, "Policy", 19, bold=True)
    c.text(180, 142, "Role choice", 19, bold=True)
    c.text(396, 142, "Other actions", 19, bold=True)
    for x, h in [(735, "Mean rank"), (932, "First share"), (1110, "Mean VP")]:
        c.text(x, 142, h, 19, INK, "middle", True)
    for i, (a, r, o) in enumerate(
        [
            ("B", "Previous", "Previous"),
            ("R", "Selected", "Previous"),
            ("O", "Previous", "Selected"),
            ("S", "Selected", "Selected"),
        ]
    ):
        y = 183 + 46 * i
        if i % 2:
            c.shade(36, y - 30, 1128, 43)
        d = arms[a]
        c.text(42, y, a, 21, bold=True)
        c.text(180, y, r, 19, TEAL if r == "Selected" else SUB)
        c.text(396, y, o, 19, TEAL if o == "Selected" else SUB)
        for x, v in [
            (735, f"{d['rank']:.3f}"),
            (932, f"{d['first']:.2%}"),
            (1110, f"{d['vp']:.2f}"),
        ]:
            c.text(x, y, v, 19, INK, "middle")
    c.line(36, 352, 1164, 352, INK)
    rows = [
        ("R", "B", "Change only role choice"),
        ("S", "O", "Change only role choice"),
        ("O", "B", "Change other actions"),
        ("S", "R", "Change other actions"),
    ]
    pairs = [_pair(data, a, b) for a, b, _ in rows]
    c.text(42, 393, "Component replaced", 19, bold=True)
    c.text(620, 393, "Paired rank effect", 19, INK, "middle", True)
    c.text(1010, 393, "Gain [98.75% CI]", 19, INK, "middle", True)
    plot = _Forest(c, pairs, 414, 679, 380, 856)
    for j, ((a, b, desc), pair) in enumerate(zip(rows, pairs, strict=True)):
        y = 448 + 65 * j
        c.text(42, y - 3, desc, 20, bold=True)
        c.text(42, y + 21, f"{a} vs {b}", 17, SUB)
        plot.row(y, pair, BLUE if j < 2 else TEAL)
        c.text(1010, y + 6, _interval(pair), 19, INK, "middle")
    return c.finish(
        756,
        "B uses the previous policy. S uses the selected Elite "
        "checkpoint. Lower mean rank is better.",
        "Positive gains favor the first policy. Filled markers "
        "require a gain of at least 0.10 and a lower limit above zero.",
        "Whiskers show seat-stratified paired intervals using "
        "20,000 draws with adjustment for four contrasts.",
    )


def _buildings(mill: Row, diag: Row) -> str:
    n = mill["n"]
    data = mill["results"]
    c = _Canvas(
        "First construction decision with a matching crop",
        f"Three legal alternatives in {n} matched openings. Only "
        "the first building action changes.",
    )
    c.text(40, 141, "First action", 19, bold=True)
    for x, label in [
        (520, "Chosen originally"),
        (753, "Mean rank"),
        (946, "First share"),
        (1100, "Mean VP"),
    ]:
        c.text(x, 141, label, 19, INK, "middle", True)
    for j, (a, name) in enumerate(
        [("M", "Matching small mill"), ("A", "Best other legal building"), ("P", "Pass")]
    ):
        y = 190 + j * 55
        row = data["arms"][a]
        if j % 2:
            c.shade(36, y - 34, 1128, 51)
        c.text(40, y, a + "    " + name, 20, bold=True)
        for x, value in [
            (520, str(mill["original"][a])),
            (753, f"{row['rank']:.3f}"),
            (946, f"{row['first']:.2%}"),
            (1100, f"{row['vp']:.2f}"),
        ]:
            c.text(x, y, value, 20, INK, "middle")
    c.line(36, 337, 1164, 337, INK)
    c.text(40, 380, "Matched interventions", 21, bold=True)
    c.text(996, 380, "Gain [97.5% CI]", 19, INK, "middle", True)
    pairs = [_pair(data, "M", b) for b in ("A", "P")]
    chart = _Forest(c, pairs, 400, 532, 339, 823)
    for j, pair in enumerate(pairs):
        y = 438 + j * 61
        c.text(40, y + 6, ("Mill vs other building", "Mill vs pass")[j], 19, bold=True)
        chart.row(y, pair, TEAL)
        c.text(996, y + 6, _interval(pair), 19, INK, "middle")
    c.line(36, 608, 1164, 608)
    c.text(40, 648, "Observational comparison in four-Evolver demonstrations", 21, bold=True)
    for j, key in enumerate(("discovery", "replication")):
        effect = diag["probe"]["splits"][key]["mill"]["rank"]
        c.text(40, 688 + 34 * j, ("First 384 tables", "Next 384 tables")[j], 18, SUB)
        c.text(393, 688 + 34 * j, "Mill vs all alternatives, including pass", 18, INK)
        c.text(996, 688 + 34 * j, _interval(effect), 18, INK, "middle")
    return c.finish(
        753,
        "Gains are in finishing places. A positive value favors the "
        "small indigo or sugar mill matched to an existing field.",
        "The matched trial resumes Elite after one action. "
        "Opponents react to the resulting game state.",
        "Observational intervals are 98.33% descriptive estimates. "
        "Different policies and situations can confound them.",
    )


def _replication(data: Row) -> str:
    rows = [("S", "E", "Elite vs random Evolver", data["replacement"])]
    if data.get("confirmation"):
        rows.append(("P256", "S", "PPO vs Elite", data["confirmation"]))
    c = _Canvas(
        "Independent evaluation against random Evolver opponents",
        "Each scenario fixes three opponents and replaces the "
        "fourth player. Lower mean rank is better.",
    )
    c.text(40, 142, "Focal player", 19, bold=True)
    for x, h in [
        (483, "Games"),
        (625, "Mean rank"),
        (784, "First share"),
        (951, "Mean VP"),
        (1100, "VP margin"),
    ]:
        c.text(x, 142, h, 18, INK, "middle", True)
    values = {**data["replacement"]["arms"], **data.get("confirmation", {}).get("arms", {})}
    order = [
        ("E", "Random Evolver"),
        ("S", "Elite, selected on development"),
        ("P256", "Elite + 256 PPO games"),
    ]
    for i, (name, label) in enumerate(order):
        if name not in values:
            continue
        y = 193 + 52 * i
        r = values[name]
        if i % 2:
            c.shade(36, y - 34, 1128, 50)
        c.text(40, y, label, 19, bold=True)
        for x, v in [
            (483, f"{r['n']:,}"),
            (625, f"{r['rank']:.3f}"),
            (784, f"{r['first']:.2%}"),
            (951, f"{r['vp']:.2f}"),
            (1100, f"{r['margin']:+.2f}"),
        ]:
            c.text(x, y, v, 19, INK, "middle")
    c.line(36, 333, 1164, 333, INK)
    c.text(40, 377, "Registered contrast", 19, bold=True)
    c.text(610, 377, "Paired rank effect", 19, INK, "middle", True)
    c.text(1018, 377, "Gain [95% CI]", 19, INK, "middle", True)
    pairs = [_pair(src, a, b) for a, b, _, src in rows]
    plot = _Forest(c, pairs, 401, 544, 366, 852)
    for i, (_, _, label, _) in enumerate(rows):
        y = 442 + i * 65
        c.text(40, y + 7, label, 20, bold=True)
        plot.row(y, pairs[i], TEAL if not i else BLUE)
        c.text(1018, y + 6, _interval(pairs[i]), 19, INK, "middle")
    return c.finish(
        618,
        "First-place credit is shared in ties. The VP margin "
        "compares the focal player with the other three players' mean.",
        "Positive gains favor the first policy. A filled point "
        "requires a gain of at least 0.10 and a positive lower bound.",
        "These are separate questions on the same 1,024 fresh "
        "scenarios. The development winner remains fixed.",
    )


def render(data: Row) -> dict[str, str]:
    """Return standalone SVG strings for supplied result families, with no disk access."""
    figures = {}
    if data.get("swap"):
        figures["report303_role_swap.svg"] = _swaps(data["swap"])
    if data.get("replacement"):
        figures["report303_replication.svg"] = _replication(data)
    if data.get("mill") and data.get("intervention"):
        figures["report303_early_building.svg"] = _buildings(data["mill"], data["intervention"])
    if data.get("ablation"):
        figures["report303_ablation.svg"] = _ablation(data["ablation"])
    if data.get("calibration"):
        figures["report303_calibration.svg"] = _calibration(data["calibration"])
    if data.get("blind") or data.get("transfer"):
        figures["report303_transfer.svg"] = _transfer(data)
    if data.get("bc") or data.get("ppo"):
        figures["report303_learning.svg"] = _learning(data)
    return figures
