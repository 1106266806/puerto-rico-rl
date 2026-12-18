import numpy as np
from research.scale_checks.inference import scale_estimates, verdict

from land_stats import check_synthetic


def test_old() -> None:
    check_synthetic()


def test_paired() -> None:
    x = np.random.default_rng(87).choice([0, 3, 4, 6, 12], size=(32, 7))
    e = scale_estimates(x, 99, 4, 250)
    rng = np.random.default_rng(99)
    total: np.ndarray = np.zeros((250, 7), dtype=np.int64)
    for b in (0, 16):
        for s in range(4):
            for r, row in enumerate(rng.integers(0, 4, (250, 4))):
                for i in row:
                    total[r] += x[b + s + 4 * i]

    def alt(z: np.ndarray) -> list:
        n, a, c, b, u, v, w = z.T
        return [
            u - a,
            v - c,
            w - b,
            v - u,
            w - v,
            w - u,
            (v - u) - (c - a),
            (w - v) - (b - c),
            (w - u) - (b - a),
            u - n,
            v - n,
            w - n,
        ]

    for key, p, q in zip(list(e)[7:], alt(x), alt(total), strict=True):
        np.testing.assert_allclose(e[key]["mean"], p.sum() / 384)
        np.testing.assert_allclose(e[key]["adjusted"], np.quantile(q / 384, [1 / 480, 479 / 480]))
        np.testing.assert_allclose(e[key]["ci"], np.quantile(q / 384, [0.025, 0.975]))


def test_gate() -> None:
    assert verdict(0.02, 0.001, 0.03) == "practical"
    assert verdict(0.02, 0, 0.03) == "uncertain"
    assert verdict(-0.02, -0.03, -0.001) == "regression"
    assert verdict(0.019, 0.001, 0.03) == "positive_small"
    assert verdict(0.019, -0.001, 0.0199) == "below_target"
