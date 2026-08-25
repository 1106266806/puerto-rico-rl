import numpy as np

from puerto_rico.rl.ppo import RolloutBuffer


def test_rollout_buffer_retains_masks_and_episode_metadata() -> None:
    buffer = RolloutBuffer(2, 1, 3, 4)
    mask = (True, False, True, False)
    for index in range(2):
        buffer.add(
            0, np.ones(3, dtype=np.float32) * index, mask, 2, -0.1, 0.2, 0.0, index == 1, index, 3
        )
    buffer.finish(np.asarray([0.0], dtype=np.float32))
    flat = buffer.flattened()
    assert flat["action_masks"].tolist() == [list(mask), list(mask)]
    assert flat["episode_ids"].tolist() == [0, 1]
    assert np.isfinite(flat["advantages"]).all()
