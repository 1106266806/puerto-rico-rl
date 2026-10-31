"""Reserved profiles are loaded and round-tripped on fixtures, never strength-tested."""

from pathlib import Path

import pytest
from scripts.expert_pool_admission import fixture
from scripts.qualify_expert_pool_p2 import equal

from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.rl import expert_pool_p2_state as codec
from puerto_rico.rl.expert_pool_p2 import seed


@pytest.mark.parametrize("policy_id", ("E59", "E469", "E1611", "E1239"))
@pytest.mark.parametrize("scenario", ("mayor", "storage"))
def test_reserved_profile_typed_restore_on_constructed_decision(policy_id, scenario):
    env = fixture(scenario, 0)
    original = FrozenExpert(
        Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01"),
        policy_id,
        seed("fault", "holdout-codec", policy_id, scenario),
        0,
    )
    codec.compact(original)
    original.notify(env.state)
    saved = codec.dumps(original)
    recovered = FrozenExpert(
        Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01"), policy_id, 999, 0
    )
    codec.restore(recovered, codec.loads(saved))
    equal(codec.capture(original), codec.capture(recovered))
    expected = original.act_env(env)
    assert env.action_mask()[expected] and recovered.act_env(env) == expected
    equal(codec.capture(original), codec.capture(recovered))
