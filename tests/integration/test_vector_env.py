import random

from puerto_rico.rl.vector_env import VectorPuertoRicoEnv


def test_vector_environment_resets_and_steps_each_lane() -> None:
    env = VectorPuertoRicoEnv(2)
    observations, infos = env.reset(seeds=[7, 8])
    assert len(observations) == len(infos) == 2
    assert all(info["replay_id"] for info in infos)

    action_ids = []
    for mask in env.action_masks():
        legal_ids = [index for index, legal in enumerate(mask) if legal]
        assert legal_ids
        action_ids.append(random.Random(0).choice(legal_ids))
    observations, rewards, terminated, truncated, infos = env.step(action_ids)
    assert len(observations) == len(rewards) == len(terminated) == len(truncated) == 2
    assert all("replay_id" in info for info in infos)
