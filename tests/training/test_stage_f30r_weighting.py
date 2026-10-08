"""Full-rollout weighting, immutable telemetry, and long-run quantity regressions."""

from __future__ import annotations

import copy
import dataclasses
from pathlib import Path

import pytest
from scripts import stage_f30r as p
from scripts import train_stage_f30r as r
from scripts.stage_f21 import ProtocolViolation
from scripts.train_stage_f20 import _digest
from tests.training.test_stage_f30r_training import instrument_root, lease


def test_weights_hand_calculation_and_minibatch_partition() -> None:
    torch = r.require_torch()
    flags = torch.tensor([True, False, False, False, False, False, False, False, False, False])
    weights = p.rollout_anchor_weights(flags, 4.0)
    assert weights.mean().item() == pytest.approx(1, abs=1e-6)
    assert weights[0].item() == pytest.approx(4 / 1.3)
    assert weights[1].item() == pytest.approx(1 / 1.3)
    assert (weights[0] / weights[1]).item() == 4
    assert not weights.requires_grad
    values = torch.arange(10, dtype=torch.float32)
    joined = (weights * values).mean()
    partitioned = sum(
        (weights[start : start + 2] * values[start : start + 2]).mean() * 0.2
        for start in range(0, 10, 2)
    )
    assert joined.item() == pytest.approx(partitioned.item())
    incorrect = sum(
        (p.rollout_anchor_weights(flags[start : start + 2], 4.0) * values[start : start + 2]).mean()
        * 0.2
        for start in range(0, 10, 2)
    )
    assert incorrect.item() != pytest.approx(joined.item())
    assert torch.equal(p.rollout_anchor_weights(flags, 1.0), torch.ones(10))


@pytest.mark.parametrize("present", [True, False])
def test_all_or_no_role_weights_are_one(present: bool) -> None:
    torch = r.require_torch()
    flags = torch.full((2048,), present)
    assert torch.equal(p.rollout_anchor_weights(flags, 4.0), torch.ones(2048))


@pytest.mark.parametrize("bad", ["empty", "shape", "dtype", "bool_weight", "nan", "coefficient"])
def test_weights_reject_wrong_inputs(bad: str) -> None:
    torch = r.require_torch()
    flags = torch.ones(4, dtype=torch.bool)
    weight = 4.0
    if bad == "empty":
        flags = flags[:0]
    elif bad == "shape":
        flags = flags.reshape(2, 2)
    elif bad == "dtype":
        flags = flags.float()
    elif bad == "bool_weight":
        weight = True
    elif bad == "nan":
        weight = float("nan")
    else:
        weight = 2.0
    with pytest.raises(ValueError):
        p.rollout_anchor_weights(flags, weight)


def test_per_row_kl_and_weighted_gradient() -> None:
    torch = r.require_torch()
    teacher = torch.tensor([[2.0, 0.0, 1000.0], [0.0, 1.0, 1000.0]], requires_grad=True)
    logits = torch.zeros((2, 3), requires_grad=True)
    mask = torch.tensor([[True, True, False], [True, True, False]])
    reference = p.legal_log_probs(teacher, mask)
    rows = p.parent_kl_rows(logits, reference, mask)
    assert rows.mean().item() == p.parent_policy_kl(logits, reference, mask).item()
    weights = p.rollout_anchor_weights(torch.tensor([True, False]), 4.0)
    (weights * rows).mean().backward()
    probs = reference.detach().exp()[:, :2]
    expected = weights[:, None] * (torch.full_like(probs, 0.5) - probs) / 2
    assert torch.allclose(logits.grad[:, :2], expected, atol=1e-7)
    assert not logits.grad[:, 2].any() and teacher.grad is None


def test_role_sidecar_matches_real_decision_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from puerto_rico.core.decisions import DecisionKind

    root = instrument_root(tmp_path / "kinds")
    runtime = r.build_runtime(root, "s0W", "INSTRUMENT")
    collector = runtime["collector"]
    sidecar = r.RoleSidecar(512, 4)
    observed = []
    kinds = {}
    for index, lane in enumerate(collector.lanes):
        original = lane.env.step

        def step(action, *, lane=lane, index=index, original=original):
            if lane.env.agent_selection == lane.ppo_seat:
                kinds[index] = lane.env.state.pending_decision.kind
            return original(action)

        monkeypatch.setattr(lane.env, "step", step)

    def hook(step, env_index, lane, observation, row, reward, done):
        decision = kinds[env_index]
        sidecar.hook(step, env_index, lane, observation, row, reward, done)
        observed.append((step * 4 + env_index, decision == DecisionKind.CHOOSE_ROLE))

    collector.sample_hook = hook
    buffer, _ = collector.collect()
    flags = sidecar.verify(buffer)
    expected = dict(observed)
    assert flags.sum() > 0
    assert all(bool(flags[i]) == expected[i] for i in range(2048))


def test_long_scale_eight_fairness_levels_and_budget() -> None:
    assert p.TARGET_SAMPLES // p.SAMPLES_PER_UPDATE == 256
    assert p.PILOT_SAMPLES // p.SAMPLES_PER_UPDATE == 16
    assert 6 * p.TARGET_SAMPLES == 3_145_728
    assert 6 * p.PILOT_SAMPLES // p.SAMPLES_PER_UPDATE == 96
    levels = []
    for level in range(65_536, 524_289, 65_536):
        cursors = dict.fromkeys(p.RUN_IDS, levels[-1] if levels else 0)
        assert p.next_barrier(p.TARGET_SAMPLES, cursors, levels) == level
        levels.append(level)
    assert len(levels) == 8
    assert (
        p.next_barrier(p.TARGET_SAMPLES, dict.fromkeys(p.RUN_IDS, p.TARGET_SAMPLES), levels) is None
    )
    estimate = p.budget_estimate(2000, [1000, 2000, 14896.900481])
    assert estimate["estimated_train_seconds"] == 32_000


def test_pilot_uses_sixteen_updates_and_last_eight_timing() -> None:
    values = [1.0] * 8 + [20.0] * 4 + [1.0] * 4
    receipts = [dict(rollout_seconds=v, update_seconds=0.0, checkpoint_seconds=0.0) for v in values]
    waves = [
        dict(
            status="PASS",
            unknown_checkpoint_seconds=False,
            wall_seconds=102.0,
            acks={run: receipts for run in wave},
        )
        for wave in p.WAVES
    ]
    assert r.pilot_cycle_seconds(waves) == 356.0
    bad = copy.deepcopy(waves)
    bad[0]["acks"][p.RUN_IDS[0]] = receipts[:8]
    with pytest.raises(ProtocolViolation):
        r.pilot_cycle_seconds(bad)
    for stage in ("G1", "G5"):
        commands = r.validation_commands(stage)
        assert any(f"f30r_{stage.lower()}" in part for cmd in commands for part in cmd)
        assert "tests/training/test_stage_f30r_weighting.py" in next(
            c for c in commands if "format" in c
        )


def test_all_eight_milestone_files_are_immutable(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "milestones")
    identity = dataclasses.replace(
        r.recovery_identity(root, "s0W", "INSTRUMENT"),
        run_kind="FORMAL",
        target_samples=p.TARGET_SAMPLES,
    )
    store = r.GenerationStore(root / "formal/s0W", identity)
    source = store.generation_path(1)
    source.parent.mkdir(parents=True)
    source.write_bytes(b"isolated milestone publication test")
    digest = r.file_sha256(source)
    for level in range(p.SEGMENT_SAMPLES, p.TARGET_SAMPLES + 1, p.SEGMENT_SAMPLES):
        current = dict(
            added_samples=level,
            relative_path=source.relative_to(store.run_dir).as_posix(),
            sha256=digest,
        )
        store._ensure_milestone({"current": current})
        path = store.run_dir / f"milestone_{level:09d}.pt"
        before = path.read_bytes(), path.stat().st_mtime_ns
        store._ensure_milestone({"current": current})
        assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    assert len(list(store.run_dir.glob("milestone_*.pt"))) == 8
    with pytest.raises(ProtocolViolation):
        store._ensure_milestone({"current": {**current, "sha256": "0" * 64}})


def test_all_update_metrics_survive_checkpoint_pruning_and_tamper_refused(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "pruning", target=8192)
    runtime = r.build_runtime(root, "s0W", "INSTRUMENT")
    for before in range(0, 8192, 2048):
        r.execute_one_update(runtime, lease(root, "s0W", before))
    store = runtime["store"]
    assert len(list((store.run_dir / "checkpoints").glob("update_*.pt"))) == 2
    original = []
    for i in range(1, 5):
        receipt = r.read_json(store.receipt_path(i))
        p.validate_update_metrics(receipt["update_metrics"])
        assert receipt["update_metrics_sha256"] == r.sha256_json(receipt["update_metrics"])
        original.append(store.receipt_path(i).read_bytes())
    store.reconcile()
    assert original == [store.receipt_path(i).read_bytes() for i in range(1, 5)]
    bad = r.read_json(store.receipt_path(1))
    bad["update_metrics"]["entropy"] += 1
    r.atomic_json(store.receipt_path(1), bad)
    with pytest.raises(ProtocolViolation, match="chain"):
        store.reconcile()


def test_nullable_telemetry_is_only_for_absent_classes(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "nulls")
    runtime = r.build_runtime(root, "s0U", "INSTRUMENT")
    r.execute_one_update(runtime, lease(root, "s0U", 0))
    metrics = r.read_json(runtime["store"].receipt_path(1))["update_metrics"]
    for key in ("entropy", "parent_kl_after_role", "weighted_parent_kl_after"):
        bad = copy.deepcopy(metrics)
        bad[key] = None
        with pytest.raises(ProtocolViolation):
            p.validate_update_metrics(bad)
    bad = copy.deepcopy(metrics)
    bad["role_samples"] = 0
    bad["other_samples"] = 2048
    bad["parent_kl_before_role"] = bad["parent_kl_after_role"] = None
    p.validate_update_metrics(bad)


def test_objective_identity_refuses_changed_weights_before_loading(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "identity")
    identity = r.recovery_identity(root, "s0U", "INSTRUMENT")
    for changes in (
        {"role_weight": 4.0},
        {"other_weight": 2.0},
        {"normalization": "MINIBATCH_MEAN_ONE"},
        {"role_definition": "BUILDER"},
    ):
        with pytest.raises(ProtocolViolation):
            dataclasses.replace(identity, **changes).validate()
    before = _digest(identity)
    assert before == _digest(r.recovery_identity(root, "s0U", "INSTRUMENT"))
