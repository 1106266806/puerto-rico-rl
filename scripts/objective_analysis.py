"""Same independent paired arithmetic, with two objective comparisons and no crossplay."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.rl import objective_spec as spec
from scripts import generalist_analysis as original
from scripts import objective_ops as ops
from scripts.objective_binding import adapted, bind

_analysis = bind(original, ops=ops, spec=spec)
blocks, interval = _analysis.blocks, _analysis.interval


def analyze() -> None:
    source = __import__("inspect").getsource(original.analyze)
    begin = source.index("    interaction_matrix =")
    end = source.index("    focus_rng =", begin)
    removed = source[begin:end]
    fn = adapted(
        original.analyze,
        vars(_analysis),
        [
            ("crossplay = crossplay_summary()", "crossplay = dict(games=0, diagnostic_only=True)"),
            ("comparison(a, b, 0.05 / 3)", "comparison(a, b, 0.05 / 2)"),
            ('(("TF", "MF"), ("MS", "MF"), ("TS", "TF"))', '(("B", "A"), ("C", "B"))'),
            ('comparison(a, "P", 0.05 / 4)', 'comparison(a, "P", 0.05 / 3)'),
            (removed, "    interaction = dict(not_applicable=True)\n"),
        ],
    )
    fn()


def test_analysis() -> None:
    from scripts import generalist_extra

    module = bind(generalist_extra, spec=spec, ops=ops)
    fn = adapted(
        generalist_extra.test_analysis,
        vars(module),
        [
            (
                "from scripts.generalist_analysis import blocks, interval",
                "from scripts.objective_analysis import blocks, interval",
            ),
        ],
    )
    fn()


if __name__ == "__main__":
    (test_analysis if sys.argv[1:] == ["test"] else analyze)()
