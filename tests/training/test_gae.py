import numpy as np

from puerto_rico.rl.ppo import compute_gae


def test_gae_does_not_bootstrap_terminal_state() -> None:
    advantages, returns = compute_gae(
        np.asarray([1.0, 2.0], dtype=np.float32),
        np.asarray([0.0, 0.0], dtype=np.float32),
        np.asarray([False, True]),
        last_value=100.0,
        gamma=0.9,
        gae_lambda=0.95,
    )
    assert np.allclose(advantages, [1.0 + 0.9 * 0.95 * 2.0, 2.0])
    assert np.allclose(returns, advantages)


def test_gae_supports_vectorized_lanes() -> None:
    advantages, returns = compute_gae(
        np.ones((3, 2), dtype=np.float32),
        np.zeros((3, 2), dtype=np.float32),
        np.asarray([[False, True], [False, False], [True, False]]),
        last_value=np.asarray([4.0, 5.0], dtype=np.float32),
    )
    assert advantages.shape == (3, 2)
    assert returns.shape == (3, 2)
    assert np.isfinite(advantages).all()
