"""G1 tests for an unchanged PPO baseline and resumable F20 instrumentation."""

from __future__ import annotations

import copy
import itertools
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from scripts import train_stage_f20 as runner
from scripts.stage_f20 import (
    F20PPOUpdater,
    RoleSidecar,
    active_unit_deadline,
    balanced_assignments,
    can_dispatch,
    choose_target,
    collector_decision_deadline,
    crossed_paired_ci,
    evidence_label,
    extra_role_coef,
    focal_policy_map,
    load_f20_checkpoint,
    make_seed_plan,
    progression_intersects,
    restore_opponents,
    sampled_role_flag,
    snapshot_opponents,
    update_extra,
)

from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    RolloutBuffer,
    build_policy,
    encode_policy_observation,
    load_checkpoint,
    masked_categorical,
    require_torch,
)
from puerto_rico.rl.stage_f4 import F4Composition, F4EpisodeAssignment


def _equal(left: Any, right: Any) -> bool:
    torch = require_torch()
    if isinstance(left, torch.Tensor):
        return isinstance(right, torch.Tensor) and torch.equal(left, right)
    if isinstance(left, dict):
        return (
            isinstance(right, dict)
            and left.keys() == right.keys()
            and all(_equal(left[key], right[key]) for key in left)
        )
    if isinstance(left, (tuple, list)):
        return (
            type(left) is type(right)
            and len(left) == len(right)
            and all(_equal(a, b) for a, b in zip(left, right, strict=True))
        )
    return left == right


def _small_buffer(model: Any, config: PPOConfig) -> RolloutBuffer:
    torch = require_torch()
    torch.manual_seed(101)
    buffer = RolloutBuffer(2, config.num_envs, 447, ActionCodec.action_space_size)
    rng = np.random.default_rng(101)
    roles = [ActionCodec.encode(ChooseRole(role)) for role in Role]
    with torch.inference_mode():
        for step in range(2):
            for env in range(config.num_envs):
                obs = rng.normal(size=447).astype(np.float32)
                mask = np.zeros(ActionCodec.action_space_size, dtype=np.bool_)
                if (step + env) % 2:
                    mask[roles[:2]] = True
                else:
                    mask[17:19] = True
                logits, value = model(torch.as_tensor(obs).unsqueeze(0))
                dist = masked_categorical(logits, torch.as_tensor(mask).unsqueeze(0))
                action = int(torch.nonzero(torch.as_tensor(mask))[0].item())
                buffer.add(
                    env,
                    obs,
                    mask,
                    action,
                    float(dist.log_prob(torch.tensor([action])).item()),
                    float(value.item()),
                    float(step == 1),
                    step == 1,
                    step,
                    env,
                )
    buffer.finish(np.zeros(config.num_envs, dtype=np.float32))
    return buffer


def test_f20_zero_extra_matches_original_ppo_with_d0_adam() -> None:
    torch = require_torch()
    _contract, _source, config, parent = runner._inputs()
    torch.set_num_threads(1)
    model_a, model_b = build_policy(config), build_policy(config)
    optimizer_a = torch.optim.Adam(model_a.parameters(), lr=config.learning_rate)
    optimizer_b = torch.optim.Adam(model_b.parameters(), lr=config.learning_rate)
    load_checkpoint(parent, model_a, optimizer_a, config)
    load_checkpoint(parent, model_b, optimizer_b, config)
    assert _equal(optimizer_a.state_dict(), optimizer_b.state_dict())
    buffer = _small_buffer(model_a, config)
    flags = np.asarray([False, True] * config.num_envs, dtype=np.bool_)
    torch.manual_seed(901)
    original = PPOUpdater(model_a, config)
    original.optimizer = optimizer_a
    old_metrics = original.update(buffer)
    torch.manual_seed(901)
    new_metrics = F20PPOUpdater(model_b, config, optimizer_b).update(buffer, flags, 0.0)
    assert old_metrics == new_metrics
    assert _equal(model_a.state_dict(), model_b.state_dict())
    assert _equal(optimizer_a.state_dict(), optimizer_b.state_dict())
    assert all(
        _equal(a.grad, b.grad)
        for a, b in zip(model_a.parameters(), model_b.parameters(), strict=True)
    )


def test_f20_entropy_changes_only_when_role_flags_present() -> None:
    torch = require_torch()
    config = PPOConfig(
        rollout_steps=2, num_envs=4, minibatch_size=8, update_epochs=1, hidden_dims=(128, 128)
    )
    torch.manual_seed(22)
    initial = build_policy(config)
    buffer = _small_buffer(initial, config)
    models = [copy.deepcopy(initial) for _ in range(3)]
    flags = np.asarray([False, True] * 4, dtype=np.bool_)
    for model, current_flags, extra in zip(
        models, (flags, np.zeros_like(flags), flags), (0.0, 0.04, 0.04), strict=True
    ):
        torch.manual_seed(567)
        F20PPOUpdater(model, config).update(buffer, current_flags, extra)
    assert _equal(models[0].state_dict(), models[1].state_dict())
    assert not _equal(models[0].state_dict(), models[2].state_dict())


def test_f20_sidecar_uses_sampled_mask_not_post_step_decision() -> None:
    role = ActionCodec.encode(ChooseRole(Role.CRAFTSMAN))
    mask = np.zeros(ActionCodec.action_space_size, dtype=np.bool_)
    mask[role] = True
    assert sampled_role_flag(mask)
    sidecar = RoleSidecar(1, 1)
    lane_after_step = SimpleNamespace(
        env=SimpleNamespace(state=SimpleNamespace(pending_decision="NOT_CHOOSE_ROLE"))
    )
    sidecar.hook(0, 0, lane_after_step, {}, (role, 0, 0, np.zeros(447), mask), 0, False)
    buffer = RolloutBuffer(1, 1, 447, ActionCodec.action_space_size)
    buffer.add(0, np.zeros(447, dtype=np.float32), mask, role, 0, 0, 0, False, 0, 0)
    buffer.finish(np.zeros(1, dtype=np.float32))
    assert sidecar.verify(buffer).tolist() == [True]
    with pytest.raises(ValueError, match="duplicate"):
        sidecar.hook(0, 0, lane_after_step, {}, (role, 0, 0, np.zeros(447), mask), 0, False)
    mask[17] = True
    with pytest.raises(ValueError, match="mixes"):
        sampled_role_flag(mask)
    with pytest.raises(ValueError, match="empty"):
        sampled_role_flag(np.zeros_like(mask))


def test_f20_rng_opponent_state_is_not_reset() -> None:
    assignment = F4EpisodeAssignment(0, 0, F4Composition(("R", "R", "R")), (None, "R", "R", "R"))
    bots = {seat: RandomBot(seed=seat) for seat in (1, 2, 3)}
    bots[1]._rng.random()
    lane = SimpleNamespace(episode_id=0, opponents=bots)
    collector = SimpleNamespace(lanes=[lane], _episode_assignments={0: assignment})
    snapshot = snapshot_opponents(collector)
    expected = bots[1]._rng.getstate()
    lane.opponents = {seat: RandomBot(seed=seat) for seat in (1, 2, 3)}
    restore_opponents(collector, snapshot)
    assert lane.opponents[1]._rng.getstate() == expected
    corrupted = copy.deepcopy(snapshot)
    corrupted[0][1]["token"] = "S_NEW"
    with pytest.raises(ValueError, match="identity"):
        restore_opponents(collector, corrupted)


def test_f20_public_input_ignores_hidden_deck_and_secret_vp() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=18)
    baseline = encode_policy_observation(env.observe(0))
    assert env.state is not None
    env.state.plantation_deck.reverse()
    env.state.players[1].vp_chips_acquired += 10
    np.testing.assert_array_equal(encode_policy_observation(env.observe(0)), baseline)


def test_f20_schedule_and_deadline_boundaries() -> None:
    for target in (524_288, 1_048_576, 2_097_152):
        for trained in range(0, target, 2048):
            coef = update_extra("B", trained, target)
            assert update_extra("A", trained, target) == 0
            if 5 * (trained + 2048) > 4 * target:
                assert coef == 0
            else:
                assert coef == extra_role_coef("B", trained, target)
    assert can_dispatch("train", 11, 11 + 8 * 3600 - 1)
    assert not can_dispatch("train", 11, 11 + 8 * 3600)
    assert can_dispatch("holdout", 11, 11 + 10.75 * 3600 - 1)
    assert not can_dispatch("holdout", 11, 11 + 10.75 * 3600)
    assert active_unit_deadline("train", 0, 8 * 3600 - 1) == 8.25 * 3600 - 1
    assert active_unit_deadline("holdout", 0, 10.75 * 3600 - 1) == 11 * 3600 - 1
    with pytest.raises(ValueError, match="outside"):
        active_unit_deadline("train", 0, 8 * 3600)


def test_f20_real_on_policy_logprob_matches_stored_mask() -> None:
    torch = require_torch()
    model, _optimizer, collector, _updater, _config, _identity = runner._runtime()
    sidecar = RoleSidecar(2, 4)
    collector.sample_hook = sidecar.hook
    buffer, _stats = collector.collect(steps=2)
    flags = sidecar.verify(buffer)
    flat = buffer.flattened()
    with torch.inference_mode():
        logits, _values = model(torch.as_tensor(flat["observations"]))
        dist = masked_categorical(logits, torch.as_tensor(flat["action_masks"]))
        recomputed = dist.log_prob(torch.as_tensor(flat["actions"]))
    np.testing.assert_allclose(recomputed.numpy(), flat["log_probs"], atol=1e-6, rtol=0)
    assert flags.shape == (8,) and flags.dtype == np.bool_


def test_f20_role_entropy_is_neutral_to_role_names_and_public_production() -> None:
    torch = require_torch()
    role_ids = sorted(ActionCodec.encode(ChooseRole(role)) for role in Role)
    mask = torch.zeros(ActionCodec.action_space_size, dtype=torch.bool)
    mask[role_ids] = True
    logits = torch.zeros(ActionCodec.action_space_size)
    logits[role_ids] = torch.tensor([0.1, 0.9, -0.5, 1.2, -0.1, 0.4, -0.2])
    swapped = logits.clone()
    swapped[role_ids[0]], swapped[role_ids[1]] = logits[role_ids[1]], logits[role_ids[0]]
    base_entropy = masked_categorical(logits, mask).entropy()
    swapped_entropy = masked_categorical(swapped, mask).entropy()
    torch.testing.assert_close(base_entropy, swapped_entropy, atol=1e-6, rtol=0)
    assert extra_role_coef("B", 0, 524_288) == 0.04
    assert sampled_role_flag(mask.numpy())


def test_f20_seat_pairing_and_model_namespace() -> None:
    from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES

    marker = object()
    pool = {key: object() for key in ("A", "B", "C", "D0")}
    mapped = focal_policy_map(pool, marker)
    assert mapped["E"] is marker and all(mapped[key] is pool[key] for key in pool)
    for template in F4_PROTOCOL_TEMPLATES.values():
        orders = set()
        for seed_index in range(96):
            assignments = balanced_assignments(template, seed_index)
            assert {labels.index("E") for labels in assignments} == set(range(4))
            for labels in assignments:
                focal = labels.index("E")
                orders.add(tuple(labels[(focal + j) % 4] for j in (1, 2, 3)))
        assert orders == set(itertools.permutations(x for x in template if x != "E"))


def test_f20_paired_zero_and_classification_priority() -> None:
    assert crossed_paired_ci(np.zeros((3, 6, 96))) == (0.0, (0.0, 0.0))
    keys = ("ba_primary", "bd_primary", "b_consistency", "b_retention", "ad_primary", "a_retention")
    for bits in itertools.product((False, True), repeat=6):
        result = evidence_label("COMPLETE", **dict(zip(keys, bits, strict=True)))
        ba, bd, consistent, retained, ad, a_retained = bits
        expected = (
            "ROLE_EXPLORATION_REPLICATION_CANDIDATE"
            if ba and bd and consistent and retained
            else "TRADEOFF_OR_INSUFFICIENT"
            if ba
            else "LONG_TRAINING_SIGNAL_ONLY"
            if ad and a_retained
            else "NO_SUPPORTED_IMPROVEMENT"
        )
        assert result == expected
        assert evidence_label("INCOMPLETE", **dict(zip(keys, bits, strict=True))) == "NOT_ASSESSED"


def test_f20_real_rollout_and_cross_process_restore(tmp_path) -> None:
    result = runner.g1_smoke(tmp_path)
    assert result["status"] == "PASS"
    assert result["second_update_equal"] is True
    assert result["first_rollout"] == {
        "nan_count": 0,
        "inf_count": 0,
        "illegal_actions": 0,
        "empty_mask_failures": 0,
    }
    assert result["parent_sha256_unchanged"] == runner._inputs()[0]["starting_champion"]["sha256"]


def test_f20_recovery_rejects_source_change_before_loading_weights(tmp_path) -> None:
    result = runner.g1_smoke(tmp_path)
    model, optimizer, _collector, _updater, config, _identity = runner._runtime()
    model_before = runner._digest(model.state_dict())
    optimizer_before = runner._digest(optimizer.state_dict())
    with pytest.raises(ValueError, match="identity"):
        load_f20_checkpoint(
            result["checkpoint"],
            model,
            optimizer,
            config,
            run_id="G1_A",
            target=524_288,
            source_hashes={"changed": "source"},
        )
    assert runner._digest(model.state_dict()) == model_before
    assert runner._digest(optimizer.state_dict()) == optimizer_before


def test_f20_exact_seed_progressions_and_budget_grid() -> None:
    assert progression_intersects(210_000_000, 1_000_003, 3, 211_000_003, 1, 1)
    assert not progression_intersects(210_000_000, 1_000_003, 3, 211_000_004, 1, 1)
    plan = make_seed_plan({210_000_000}, [], [], candidate_limit=1000)
    assert plan["TRAIN_r0"]["base"] == 210_000_001
    assert len({item["base"] for item in plan.values()}) == 10
    with pytest.raises(ValueError, match="cannot allocate"):
        make_seed_plan(set(range(210_000_000, 210_000_010)), [], [], candidate_limit=10)
    started = 100.0
    cycle = 60.0
    assert choose_target(started + 100, started, cycle, 1000, 1000) == 2_097_152
    assert choose_target(started + 8 * 3600, started, cycle, 1000, 1000) is None
    assert choose_target(started + 100, started, cycle, 1000, 8_000) is None


def test_f20_deadline_wrapper_preserves_observation_and_rng() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=7)
    actor = env.agent_selection
    original = env.observe(actor)
    assert env.state is not None
    before = env.state.rng.getstate()
    fake_collector = SimpleNamespace(lanes=[SimpleNamespace(env=env)])
    with collector_decision_deadline(fake_collector, time.time() + 30):
        assert runner._digest(env.observe(actor)) == runner._digest(original)
    assert "observe" not in env.__dict__
    assert env.state.rng.getstate() == before
    with pytest.raises(TimeoutError):
        with collector_decision_deadline(fake_collector, time.time() - 1):
            env.observe(actor)
    assert "observe" not in env.__dict__


def _formal_fixture(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "input_manifest.json", "seed_manifest.json"):
        shutil.copy2(runner.FORMAL_ROOT / name, root / name)
    manifest = runner.read_json(root / "manifest.json")
    start, end = runner.clock_seconds(manifest)
    now = datetime.now(UTC)
    manifest["started_at_utc"] = now.isoformat()
    manifest["deadline_at_utc"] = (now + timedelta(seconds=end - start)).isoformat()
    runner.atomic_json(root / "manifest.json", manifest)
    runner.freeze_source(root)


def test_f20_full_rollout_cross_process_recovery(tmp_path: Path) -> None:
    a, b = tmp_path / "continuous", tmp_path / "restarted"
    _formal_fixture(a)
    _formal_fixture(b)
    seed = 210_000_003
    continuous = runner.formal_run_segment(
        str(a), "r0A", 524_288, 4096, seed, True, time.time() + 300
    )
    assert continuous["added_samples"] == 4096
    first = runner.formal_run_segment(str(b), "r0A", 524_288, 2048, seed, True, time.time() + 300)
    assert first["added_samples"] == 2048
    command = [
        sys.executable,
        "-c",
        "import sys,time; from scripts.train_stage_f20 import formal_run_segment; "
        "formal_run_segment(sys.argv[1], 'r0A', 524288, 4096, 210000003, True, time.time()+300)",
        str(b),
    ]
    completed = subprocess.run(command, cwd=runner.ROOT, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr[-2000:]
    model_a, optimizer_a, collector_a, *_ = runner.formal_runtime(
        a, "r0A", 524_288, seed, pilot=True
    )
    model_b, optimizer_b, collector_b, *_ = runner.formal_runtime(
        b, "r0A", 524_288, seed, pilot=True
    )
    summary_a = runner._summary(model_a, optimizer_a, collector_a, {}, {})
    summary_b = runner._summary(model_b, optimizer_b, collector_b, {}, {})
    assert summary_a == summary_b
    assert runner.read_json(b / "pilot/r0A/progress.json")["updates"] == 2


def test_f20_parent_wave_owns_worker_and_commits_complete_update(tmp_path: Path) -> None:
    _formal_fixture(tmp_path)
    result = runner.run_wave(tmp_path, ("r0A",), 524_288, 2048, pilot=True)
    assert result["status"] == "PASS"
    assert result["runs"]["r0A"]["added_samples"] == 2048
    assert runner.read_json(tmp_path / "pilot/r0A/progress.json")["updates"] == 1
