"""Independent information, queue, identity and mutable-state qualification."""

import copy
import os
from pathlib import Path

import numpy as np
import pytest
import torch

from puerto_rico.bots.expert_pool.inference import BatchInference, ReferenceNetwork
from puerto_rico.bots.expert_pool.observation import encode
from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.rl.env import PuertoRicoEnv

ROOT = Path(os.environ.get("EXPERT_POOL_ASSET_ROOT", "D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01"))


def test_two_layouts_and_hidden_information():
    env = PuertoRicoEnv()
    env.reset(seed=9103000)
    viewer = env.agent_selection
    before = encode(env, viewer)
    np.testing.assert_array_equal(before.flat, before.entities.reshape(-1))
    env.state.plantation_deck.reverse()
    env.state.players[(viewer + 1) % 4].secret_vp += 17
    after = encode(env, viewer)
    np.testing.assert_array_equal(before.entities, after.entities)
    np.testing.assert_array_equal(before.action_mask, after.action_mask)


@pytest.mark.parametrize("kind", ["mlp", "transformer"])
def test_batch_and_padding_invariance(kind):
    torch.set_num_threads(1)
    env = PuertoRicoEnv()
    env.reset(seed=9103001)
    encoded = encode(env, env.agent_selection)
    model = ReferenceNetwork(kind).eval()
    queue = BatchInference(model, capacity=2)
    queue.submit("a", encoded)
    queue.submit("b", encoded)
    with pytest.raises(RuntimeError, match="full"):
        queue.submit("c", encoded)
    a, b = queue.flush()
    assert a[1] == b[1] and encoded.action_mask[a[1]]
    x = torch.as_tensor(encoded.entities[None].copy())
    padding = torch.as_tensor(encoded.padding[None])
    with torch.inference_mode():
        expected = model(x, padding)
        x[padding] = 731
        torch.testing.assert_close(model(x, padding), expected, atol=1e-4, rtol=1e-4)


@pytest.mark.skipif(
    not (ROOT / "control/expert_manifest.json").exists(),
    reason="explicit local qualification assets required",
)
@pytest.mark.parametrize(
    "name", ["s0M", "s1M", "s2M", "E6", "E1973", "E1996", "E1910", "E59", "E469", "E1611", "E1239"]
)
def test_expert_restore_and_instance_isolation(name):
    env = PuertoRicoEnv()
    env.reset(
        seed=9103002,
    )
    actor = env.agent_selection
    a = FrozenExpert(ROOT, name, seed=73, seat=actor)
    b = FrozenExpert(ROOT, name, seed=73, seat=actor)
    a.notify(env.state)
    b.notify(env.state)
    saved = a.snapshot()
    a.act_env(env)
    assert b.snapshot() == saved
    a.restore(copy.deepcopy(saved))
    assert a.act_env(env) == b.act_env(env)
    assert a.snapshot() == b.snapshot()


def test_wrong_snapshot_identity_rejected():
    expert = FrozenExpert(ROOT, "E6")
    snapshot = expert.snapshot()
    snapshot["policy_id"] = "s0M"
    with pytest.raises(ValueError, match="identity"):
        expert.restore(snapshot)
