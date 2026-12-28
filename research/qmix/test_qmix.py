"""No new games. Exercise pairing, ranking and percentile units."""

import unittest
from unittest.mock import patch

import numpy as np
from report import metrics, summarize, verify
from run import OUT, encode, h, plans, ready


class TestMix(unittest.TestCase):
    def test_schedule(self) -> None:
        games = plans()
        verify(games)
        self.assertEqual(
            h(encode(games)), "19fb6825a0222f52c3657119bdeedef80ffa42c6ec08e11b8b42d58cf04f65e4"
        )
        games[1]["random_seed"] += 1
        with self.assertRaises(ValueError):
            verify(games)

    def test_tiebreak(self) -> None:
        board = [[41, 20, 15, 6, 3], [41, 26, 15, 0, 3], [41, 21, 15, 5, 2], [40, 25, 15, 0, 12]]
        self.assertEqual(metrics(board, 0)[:5], [0.5, 0, 1, 1, 0])
        self.assertEqual(metrics(board, 2)[:5], [0, 0, 3, 0, 0])
        self.assertEqual(metrics(board, 3)[:5], [0, 0, 4, 0, 1])
        board[1][4] = 4
        self.assertEqual(metrics(board, 1)[:5], [1, 1, 1, 1, 0])
        board[3] = board[2]
        self.assertEqual(metrics(board, 3)[:5], [0, 0, 3, 0, 1])

    def test_bench(self) -> None:
        with patch("run.DF", OUT / "absent"):
            self.assertFalse(ready())

    def test_pairs(self) -> None:
        x = np.zeros((5, 25, 2, 5, 9))
        x[:, :, 0, 0, 0] = 1
        self.assertEqual(summarize(x)["overall"]["Q"]["share"], [0.5, 0.5, 0.5])


if __name__ == "__main__":
    unittest.main()
