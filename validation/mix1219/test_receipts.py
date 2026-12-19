"""No new games. Check tie scoring, seat balance and rejection of corrupted evidence."""

from __future__ import annotations

import copy
import json
import unittest
from typing import Any

import numpy as np
from statistics_cup import ci, line, samples
from verify import CUP, FOCAL, JOINT, MAIN, OLD, audit, ranking, receipts, rows_in


class Verification(unittest.TestCase):
    games: list[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.games = receipts(CUP / "set00")

    def test_tied_first(self) -> None:
        board = [[50, 30, 20, 0, 3], [50, 30, 20, 0, 4], [50, 30, 20, 0, 4], [40, 30, 10, 0, 6]]
        self.assertEqual(ranking(board), [[1, 2], [0], [3]])
        g = dict(self.games[0], board=board, groups=ranking(board), extras=[{}] * 4)
        out = [line(g, j) for j in range(4)]
        self.assertEqual([r["rank"] for r in out], [3, 1, 1, 4])
        self.assertEqual([r["first"] for r in out], [0, 0.5, 0.5, 0])
        self.assertEqual([r["last"] for r in out], [0, 0, 0, 1])

    def test_balance(self) -> None:
        for g in MAIN:
            for v in FOCAL:
                a = [
                    z["spec"]
                    for z in self.games
                    if z["spec"]["group"] == g and z["spec"]["candidate"] == v
                ]
                self.assertEqual(sorted(p["seat"] for p in a), list(range(4)))
                if "H" in g:
                    self.assertEqual(
                        sorted(q for p in a for q in p["seats"] if q in OLD), sorted(OLD)
                    )
        for g in JOINT:
            for v in FOCAL[1:]:
                a = [z["spec"]["seats"].index(v) for z in self.games if z["spec"]["group"] == g]
                self.assertEqual(sorted(a), list(range(4)))

    def test_unchanged_rivals(self) -> None:
        for i in range(4):
            for g in MAIN:
                group = [z for z in self.games if z["spec"]["group"] == g and z["spec"]["i"] == i]
                for z in group:
                    rows_in(z)
                self.assertEqual(len({z["spec"]["seed"] for z in group}), 1)
                self.assertEqual(
                    len({tuple(z["spec"]["seats"][(i + j) % 4] for j in [1, 2, 3]) for z in group}),
                    1,
                )
                self.assertEqual(len({json.dumps(z["rows"], sort_keys=True) for z in group}), 1)

    def test_known_cross_cell_deviation(self) -> None:
        # The intended EER/ERH fixed-position contrast must remain unavailable.
        for i in range(4):
            a = self.games[20 * i + 4]["spec"]["seats"]
            b = self.games[20 * i + 12]["spec"]["seats"]
            self.assertNotEqual(a.index("Random"), b.index("Random"))

    def test_refuse_wrong_evolver(self) -> None:
        bad = copy.deepcopy(self.games[0])
        bad["rows"]["1"] = -1
        with self.assertRaisesRegex(ValueError, "workbook identities"):
            rows_in(bad)

    def test_refuse_wrong_final(self) -> None:
        bad = copy.deepcopy(self.games[12])
        bad["terminal"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "end state"):
            audit(bad)

    def test_refuse_wrong_score(self) -> None:
        bad = copy.deepcopy(self.games[15])
        bad["board"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "score"):
            audit(bad)

    def test_fixed_streams(self) -> None:
        bad = copy.deepcopy(self.games[7])
        bad["spec"]["random_seed"] += 1
        with self.assertRaisesRegex(ValueError, "random"):
            rows_in(bad)

    def test_resampling(self) -> None:
        idx = samples(12)
        self.assertTrue(np.array_equal(idx, samples(12)))
        self.assertTrue(np.all(idx % 4 == np.arange(12) % 4))
        self.assertEqual(ci(np.full(12, 0.375), idx), [0.375] * 3)
        self.assertEqual(ci(np.tile(np.array([0.0, 1.0, 0.0, 1.0]), 3), idx), [0.5] * 3)


if __name__ == "__main__":
    unittest.main()
