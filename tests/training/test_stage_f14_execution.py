"""Contract and bounded integration tests for the Stage F.14 updater."""

from __future__ import annotations

import numpy as np
import pytest

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.compact_observation_contract import build_compact_policy
from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, require_torch
from puerto_rico.rl.stage_f4 import F4SampleWeightedScheduler
from puerto_rico.rl.stage_f14 import (
    F14_ARMS,
    F14_SEED_NAMESPACES,
    F14PPOUpdater,
    f14_seed_for,
    make_f14_contract,
    validate_f14_contract,
)


def test_f14_contract_is_authorized_and_locked() -> None:
    contract = make_f14_contract()
    assert validate_f14_contract(contract)["status"] == "PASS"
    assert tuple(contract["training"]["order"]) == F14_ARMS
    assert contract["parent"]["read_only"] is True
    assert contract["provenance"]["source_of_truth"] == "scheduler_sampling_time"
    assert contract["optimizer"]["amp"] is False


def test_f14_seed_namespaces_are_disjoint() -> None:
    intervals = []
    for name, bounds in F14_SEED_NAMESPACES.items():
        start = int(bounds["start"])
        end = start + int(bounds["count"])
        intervals.append((name, start, end))
        assert f14_seed_for(name, 0) == start
    for index, (_name, left_start, left_end) in enumerate(intervals):
        for _other, right_start, right_end in intervals[index + 1 :]:
            assert max(left_start, right_start) >= min(left_end, right_end)


def test_f14_scheduler_can_lock_episode_id_seat_formula() -> None:
    scheduler = F4SampleWeightedScheduler(learner_seat_formula="episode_id_mod_4")
    assignments = [scheduler.next_assignment(index).assignment for index in range(8)]
    assert [item.ppo_seat for item in assignments] == list(range(4)) * 2
    restored = F4SampleWeightedScheduler(
        learner_seat_formula="episode_id_mod_4", state=scheduler.state_snapshot()
    )
    assert restored.state_snapshot()["learner_seat_formula"] == "episode_id_mod_4"


@pytest.mark.skipif(require_torch() is None, reason="PyTorch is optional")
def test_f14_g1_updater_records_finite_projection_runtime() -> None:
    torch = require_torch()
    config = PPOConfig(
        rollout_steps=4,
        num_envs=4,
        minibatch_size=8,
        update_epochs=1,
        hidden_dims=(128, 128),
        torch_num_threads=1,
    )
    model = build_compact_policy(config, "observation-v3c11-groupwise-fullrank-v1")
    updater = F14PPOUpdater(model, config, mitigation=True)
    action_size = ActionCodec.action_space_size
    buffer = RolloutBuffer(4, 4, 462, action_size)
    for step in range(4):
        for env_index in range(4):
            buffer.add(
                env_index,
                np.zeros(462, dtype=np.float32),
                [True] * action_size,
                action=(step + env_index) % action_size,
                log_prob=0.0,
                value=0.0,
                reward=float(step == 3),
                done=step == 3,
                episode_id=step * 4 + env_index,
                ppo_seat=env_index,
            )
    buffer.finish(np.zeros(4, dtype=np.float32), config.gamma, config.gae_lambda)
    rows = []
    for index in range(16):
        source_set = ("CONTROL_RETENTION_SET", "MIXED_SET", "OTHER_SET")[index % 3]
        rows.append(
            {
                "sample_index": index,
                "source_set_id": source_set,
                "source_bucket_id": "MIXED_STRATEGIC_EXPERT",
                "source_composition_id": "synthetic",
            }
        )
    stats = updater.update(buffer, rows)
    assert all(np.isfinite(value) for value in stats.values())
    assert updater.counters["total_update_units"] > 0
    assert updater.counters["fallback_update_count"] == 0
    assert updater.counters["head_gradient_mismatch_count"] == 0
    assert all(np.isfinite(value) for row in updater.last_diagnostics for value in row.values())
    assert all(torch.isfinite(parameter).all() for parameter in model.parameters())
