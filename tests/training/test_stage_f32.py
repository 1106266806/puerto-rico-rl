"""F32 scientific loss, starts, bank sampling, budget and independent statistics."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from scripts import f32_rehearsal as bank
from scripts import stage_f32 as p
from scripts import train_stage_f32 as runner
from scripts.f32_statistics import MODEL_ORDER, independent_audit, summarize_arrays
from scripts.stage_f21 import ProtocolViolation, read_json
from scripts.stage_f30 import legal_log_probs, parent_policy_kl
from scripts.train_stage_f20 import _digest

from puerto_rico.rl.ppo import PPOConfig, require_torch


def config() -> PPOConfig:
    return PPOConfig(
        **{
            **read_json(runner.ROOT / "configs/ppo_stage_f32.json"),
            "hidden_dims": (128, 128),
            "eval_seeds": tuple(range(63)),
        }
    )


@pytest.mark.parametrize("arm", ("U", "K", "T"))
def test_loss_and_gradients(arm: str) -> None:
    torch = require_torch()
    teacher = torch.tensor([[2.0, 0.0, 1000.0], [0.0, 1.0, 1000.0]], requires_grad=True)
    learner = torch.zeros((2, 3), requires_grad=True)
    rehearsal = torch.ones((2, 3), requires_grad=True)
    mask = torch.tensor([[True, True, False], [True, True, False]])
    reference = legal_log_probs(teacher, mask)
    result = bank.auxiliary_loss(arm, learner, reference, mask, rehearsal, reference, mask)
    expected = (0.20 if arm == "K" else 0.10) * parent_policy_kl(learner, reference, mask)
    if arm == "T":
        expected += 0.10 * parent_policy_kl(rehearsal, reference, mask)
    torch.testing.assert_close(result, expected)
    result.backward()
    assert teacher.grad is None
    assert not learner.grad[:, 2].any()
    assert (rehearsal.grad is not None) == (arm == "T")


def test_single_legal_and_missing_bank() -> None:
    torch = require_torch()
    mask = torch.tensor([[True, False]])
    learner = torch.zeros((1, 2), requires_grad=True)
    reference = legal_log_probs(learner.detach(), mask)
    loss = bank.auxiliary_loss("U", learner, reference, mask)
    loss.backward()
    assert loss.item() == 0 and not learner.grad.any()
    with pytest.raises(ValueError):
        bank.auxiliary_loss("T", learner, reference, mask)
    with pytest.raises(ValueError):
        bank.auxiliary_loss("R", learner, reference, mask)


@pytest.mark.parametrize("replicate", range(5))
def test_real_initial_and_readonly_identity(replicate: int) -> None:
    torch = require_torch()
    path, digest = bank.start_checkpoint(replicate)
    old = path.read_bytes(), path.stat().st_mtime_ns
    original = torch.load(path, map_location="cpu", weights_only=False)
    model, optimizer, payload = bank.fork_f31_u(path, digest, config(), 12345)
    assert _digest(model.state_dict()) == _digest(original["model_state"])
    assert _digest(optimizer.state_dict()) == _digest(original["optimizer_state"])
    assert payload["global_env_steps"] == 2872864 and payload["update_count"] == 1409
    rng = torch.get_rng_state().clone()
    readonly = bank.load_readonly(path, digest, config())
    assert torch.equal(rng, torch.get_rng_state())
    assert _digest(readonly.state_dict()) == _digest(model.state_dict())
    assert not any(parameter.requires_grad for parameter in readonly.parameters())
    assert (path.read_bytes(), path.stat().st_mtime_ns) == old
    with pytest.raises(ValueError, match="config mismatch"):
        bank.load_readonly(path, digest, dataclasses.replace(config(), learning_rate=3e-4))


def test_sampling_is_independent_and_hierarchical() -> None:
    torch = require_torch()
    hierarchy = [
        [
            np.arange(table * 100 + game * 10, table * 100 + game * 10 + game + 1)
            for game in range(4)
        ]
        for table in range(22)
    ]
    np_before = np.random.get_state()
    torch_before = torch.get_rng_state().clone()
    a = bank.rehearsal_indices(hierarchy, 999, 0)
    assert np.array_equal(a, bank.rehearsal_indices(hierarchy, 999, 0))
    assert not np.array_equal(a, bank.rehearsal_indices(hierarchy, 999, 1))
    np_after = np.random.get_state()
    assert (
        np_before[0] == np_after[0]
        and np.array_equal(np_before[1], np_after[1])
        and np_before[2:] == np_after[2:]
    )
    assert torch.equal(torch_before, torch.get_rng_state())
    seen = {int(v) // 100 for v in a}
    assert seen == set(range(22))
    with pytest.raises(ValueError):
        bank.rehearsal_indices(hierarchy[:21], 1, 0)


def test_fixed_inventory_deadlines_and_barriers() -> None:
    from scripts.evaluate_stage_f32 import EXPECTED_SHARDS

    assert EXPECTED_SHARDS == {"CALIBRATION": 840, "EVALUATION": 28224, "INSTRUMENT": 168}
    assert len(p.RUN_IDS) == 15 and [len(w) for w in p.WAVES] == [4, 4, 4, 3]
    assert len(MODEL_ORDER) == 21 and p.TARGET_SAMPLES * 15 == 3932160
    assert p.next_barrier(p.TARGET_SAMPLES, dict.fromkeys(p.RUN_IDS, 0), []) == 65536
    with pytest.raises(ProtocolViolation):
        p.next_barrier(p.TARGET_SAMPLES, {**dict.fromkeys(p.RUN_IDS, 0), "s0T": 131072}, [])
    window = {**p.execution_window(1e9, 1e9 + 259200), "window_id": "0001"}
    schedule = p.phase_schedule(window, [100.0] * 9)
    assert schedule["g5_reserve_seconds"] == 9000
    assert schedule["evaluation_finish_at"] == window["production_finish_at"] - 12600
    assert schedule["validation_finish_at"] == window["production_finish_at"] - 3600
    with pytest.raises(ValueError):
        p.execution_window(1e9, 1e9 + 259202)


def test_full_shape_independent_statistics_and_corruption() -> None:
    rng = np.random.default_rng(22)
    ranks = rng.integers(1, 5, (21, 28, 48, 4)).astype(float)
    first = (ranks == 1).astype(float)
    scores = rng.normal(size=ranks.shape)
    margins = rng.normal(size=ranks.shape)
    result = summarize_arrays(ranks, first, scores, margins)
    audit = independent_audit(ranks, first, scores, margins, result)
    assert audit["status"] == "PASS" and audit["intervals_checked"] > 1000
    assert result["primary_ci_level"] == 0.975
    result["comparisons"]["T_minus_U"]["retention_rank"] = (999.0, (0.0, 1.0))
    with pytest.raises(ProtocolViolation):
        independent_audit(ranks, first, scores, margins, result)
    with pytest.raises(ProtocolViolation):
        summarize_arrays(ranks[:20], first, scores, margins)


def test_status_missing_is_readonly(tmp_path: Path) -> None:
    absent = tmp_path / "absent"
    assert runner.status(absent)["status"] == "NOT_STARTED" and not absent.exists()


def test_full_validation_preserves_archived_fixture_directory_guard() -> None:
    for stage in ("G1", "G5"):
        command = runner.validation_commands(stage)[0]
        base = Path(command[command.index("--basetemp") + 1])
        assert base.parts[0] == "runs" and base.parts[1].startswith("f27_f32_")
        assert "tests.training.f27_legacy_web_compat" in command


def test_real_full_rollout_uniform_equivalence_and_teacher_preservation(tmp_path: Path) -> None:
    import copy

    from scripts.stage_f31 import F31PPOUpdater
    from scripts.train_stage_f31 import RoleSidecar, build_runtime
    from tests.training.test_stage_f31_training import instrument_root

    torch = require_torch()
    runtime = build_runtime(instrument_root(tmp_path / "fixture"), "s0U", "INSTRUMENT")
    path, _ = bank.start_checkpoint(0)
    payload = torch.load(path, map_location="cpu", weights_only=False)
    runtime["model"].load_state_dict(payload["model_state"])
    runtime["optimizer"].load_state_dict(payload["optimizer_state"])
    sidecar = RoleSidecar(512, 4)
    runtime["collector"].sample_hook = sidecar.hook
    buffer, _ = runtime["collector"].collect()
    flags = sidecar.verify(buffer)
    assert buffer.flattened()["actions"].shape == (2048,)
    old_model = copy.deepcopy(runtime["model"])
    old_optimizer = torch.optim.Adam(old_model.parameters(), lr=p.LEARNING_RATE)
    old_optimizer.load_state_dict(copy.deepcopy(runtime["optimizer"].state_dict()))
    old_reference = copy.deepcopy(runtime["reference"])
    old_updater = F31PPOUpdater(old_model, runtime["config"], old_optimizer, old_reference, 0.10)
    updater = p.F32PPOUpdater(
        runtime["model"],
        runtime["config"],
        runtime["optimizer"],
        runtime["reference"],
        "U",
        {},
        123,
    )
    rng = torch.get_rng_state().clone()
    old_updater.update(buffer, flags, 0.0)
    torch.set_rng_state(rng)
    result = updater.update(buffer, flags, 0.0)
    assert result["rehearsal_samples"] == 0
    assert _digest(old_model.state_dict()) == _digest(runtime["model"].state_dict())
    assert _digest(old_optimizer.state_dict()) == _digest(runtime["optimizer"].state_dict())
    assert _digest(old_reference.state_dict()) == _digest(runtime["reference"].state_dict())


def test_bank_schema_rejects_debug_and_broken_provenance() -> None:
    from puerto_rico.rl.action_codec import ActionCodec

    arrays = {
        "observations": np.zeros(
            (
                4,
                __import__(
                    "puerto_rico.rl.ppo", fromlist=["policy_input_size"]
                ).policy_input_size(),
            ),
            dtype=np.float32,
        ),
        "masks": np.ones((4, ActionCodec.action_space_size), dtype=bool),
        "parent_logp": np.full(
            (4, ActionCodec.action_space_size),
            -np.log(ActionCodec.action_space_size),
            dtype=np.float32,
        ),
        "game": np.arange(4, dtype=np.int32),
        "kind": np.zeros(4, dtype=np.int32),
        "actions": np.zeros(4, dtype=np.int64),
    }
    bank.validate_arrays(arrays, 4)
    with pytest.raises(ProtocolViolation):
        bank.validate_arrays({**arrays, "hidden_deck": np.zeros(4)}, 4)
    with pytest.raises(ProtocolViolation):
        bank.validate_arrays({**arrays, "game": np.zeros(4, dtype=np.int32)}, 4)


def test_fixed_window_refuses_implicit_start(tmp_path: Path) -> None:
    root = tmp_path / "new"
    root.mkdir()
    with pytest.raises(ProtocolViolation, match="explicit 72-hour"):
        runner.ensure_window(root, None, False)
    assert not (root / "manifest.json").exists()


def test_statistics_rank_sign_and_start_pairing() -> None:
    from scripts.f32_statistics import gains

    values = np.full((21, 28, 48, 4), 3.0)
    for i in range(5):
        values[MODEL_ORDER.index(f"START_s{i}")] = 2 + i / 10
        values[MODEL_ORDER.index(f"s{i}T")] = 1 + i / 10
    result = gains(values)
    assert np.allclose(result["T_minus_START"], 1.0)
    assert np.allclose(result["T_minus_U"][0], 2.0)


def test_native_ownership_functions_retain_verified_behavior() -> None:
    import ast

    old = ast.parse((runner.ROOT / "scripts/train_stage_f31.py").read_text(encoding="utf-8"))
    new = ast.parse((runner.ROOT / "scripts/train_stage_f32.py").read_text(encoding="utf-8"))
    names = (
        "process_start",
        "process_running",
        "process_children",
        "terminate_registered",
        "register_descendants",
        "reap_registered",
    )

    class Normalize(ast.NodeTransformer):
        def visit_Constant(self, node):
            if isinstance(node.value, str):
                node.value = node.value.replace("F32", "F31").replace("f32", "f31")
            return node

    for name in names:
        before = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == name)
        after = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == name)
        assert ast.dump(before) == ast.dump(Normalize().visit(after)), name


def test_recorder_copies_visible_input_and_delegates_once() -> None:
    from puerto_rico.rl.env import PuertoRicoEnv

    class Delegate:
        calls = 0

        def act(self, observation, decision, mask):
            self.calls += 1
            return int(np.flatnonzero(mask)[0])

    env = PuertoRicoEnv()
    env.reset(seed=2232)
    actor = env.agent_selection
    observation, mask = env.observe(actor), env.action_mask(actor)
    policy = Delegate()
    recording = bank.RecordingPolicy(policy)
    recording.act(observation, env.state.pending_decision, mask)
    assert policy.calls == 1 and len(recording.rows) == 1
    assert set(recording.rows[0]) == {"observations", "masks", "kind", "actions"}
