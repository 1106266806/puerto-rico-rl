"""F39--F41 fixed protocol, genuine anchoring, trace and audit regressions."""

from __future__ import annotations

import copy
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import stage_f39_f41 as protocol
from scripts.f39_trace import FixedStateSampler, play_recorded_game, verify_replay
from scripts.f40_update import F40PPOUpdater, scale_uniform_anchor
from scripts.f41_audit import compare, independent_method
from scripts.f41_statistics import exploratory_method_summary, summarize
from scripts.stage_f21 import ProtocolViolation, read_json


@pytest.mark.parametrize("count", [0, 1, 4, 5, 8, 12])
def test_fixed_first_final_sampler(count):
    sampler = FixedStateSampler()
    encoded = np.arange(3, dtype=np.float32)
    for index in range(count):
        sampler.add("role", index, encoded, [True, False], 0, index)
    expected = sorted(set([*range(min(4, count)), *range(max(0, count - 4), count)]))
    assert [x["step_index"] for x in sampler.finish()] == expected
    encoded[:] = -999
    assert all(x["observation"] == [0.0, 1.0, 2.0] for x in sampler.finish())


def test_sampler_different_decisions_keep_independent_suffixes():
    sampler = FixedStateSampler()
    for i in range(24):
        sampler.add("role" if i % 2 else "build", i, np.zeros(2), [True], 0, 0)
    rows = sampler.finish()
    assert len(rows) == 16
    assert len({r["step_index"] for r in rows}) == 16
    assert [r["step_index"] for r in rows] == sorted(r["step_index"] for r in rows)


def test_true_nonzero_anchor_loss_and_gradient_double():
    import torch
    from scripts.stage_f30 import legal_log_probs, parent_policy_kl

    logits = torch.tensor([[0.8, -0.5, 1.2], [0.4, 0.9, -0.3]], requires_grad=True)
    mask = torch.tensor([[True, False, True], [True, True, False]])
    teacher = legal_log_probs(torch.tensor([[0.1, 7.0, 1.8], [1.6, -0.2, 9.0]]), mask).detach()
    kl = parent_policy_kl(logits, teacher, mask)
    c = scale_uniform_anchor(kl, 0.10)
    k = scale_uniform_anchor(kl, 0.20)
    cg = torch.autograd.grad(c, logits, retain_graph=True)[0]
    kg = torch.autograd.grad(k, logits)[0]
    assert kl.item() > 0.01 and cg.abs().sum().item() > 0
    assert torch.equal(kg, 2 * cg)
    assert k.item() == 2 * c.item()
    assert cg[~mask].abs().sum().item() == 0


@pytest.mark.parametrize("beta", [0, True, 0.3, float("nan"), float("inf")])
def test_wrong_anchor_beta_rejected(beta):
    with pytest.raises(ValueError):
        scale_uniform_anchor(1.0, beta)


def test_teacher_must_be_frozen_and_disjoint():
    import torch

    from puerto_rico.rl.ppo import PPOConfig

    model = torch.nn.Linear(3, 2)
    teacher = torch.nn.Linear(3, 2)
    optimizer = torch.optim.Adam(model.parameters())
    with pytest.raises(ValueError):
        F40PPOUpdater(model, PPOConfig(), optimizer, teacher, 0.1, 0.1)
    teacher.eval()
    teacher.requires_grad_(False)
    F40PPOUpdater(model, PPOConfig(), optimizer, teacher, 0.2, 0.2)
    with pytest.raises(ValueError):
        F40PPOUpdater(model, PPOConfig(), optimizer, teacher, 0.2, 0.1)


def data(seed=0):
    rng = np.random.default_rng(seed)
    ranks = {
        m: rng.integers(1, 5, (28, 32, 4)).astype(float) for m in ("P", "H", *protocol.RUN_IDS)
    }
    return ranks, {m: (v == 1).astype(float) for m, v in ranks.items()}


@pytest.mark.parametrize("seed", [2, 7, 17])
def test_independent_crossed_statistics(seed):
    ranks, first = data(seed)
    result = summarize(ranks, first)
    count = {"values": 0}
    compare(independent_method(ranks, first), result["method"], count)
    assert count["values"] > 40
    assert result["confirmation_status"] == "NOT_PLANNED"
    assert result["candidate_status"] == "NOT_SELECTED_BY_DESIGN"
    assert result["recommendation_role"] == "H"


@pytest.mark.parametrize("direction", [-1, 0, 1])
def test_paired_gain_direction_and_degenerate_interval(direction):
    c = np.full((3, 28, 32, 4), 2.0)
    k = c - direction
    cf = (c == 1).astype(float)
    kf = (k == 1).astype(float)
    result = exploratory_method_summary(c, k, cf, kf)
    assert result["overall_rank_K_minus_C"]["overall"] == direction
    assert result["overall_rank_K_minus_C"]["descriptive_95_ci"] == [direction, direction]


@pytest.mark.parametrize(
    "fault", ["missing_model", "missing_seat", "nan", "wrong_first", "fractional_rank"]
)
def test_invalid_dev_rejected(fault):
    ranks, first = data()
    if fault == "missing_model":
        ranks.pop("s2K")
    if fault == "missing_seat":
        ranks["s0K"] = ranks["s0K"][:, :, :3]
    if fault == "nan":
        ranks["s0K"][0, 0, 0] = np.nan
    if fault == "wrong_first":
        first["s0K"][0, 0, 0] = 1 - first["s0K"][0, 0, 0]
    if fault == "fractional_rank":
        ranks["s0K"][0, 0, 0] = 1.5
    with pytest.raises(ProtocolViolation):
        summarize(ranks, first)


def test_wrong_table_identity_rejected():
    rank = np.ones((3, 28, 32, 4))
    first = np.ones_like(rank)
    with pytest.raises(ProtocolViolation):
        exploratory_method_summary(rank, rank, first, first, tuple(reversed(protocol.OLD_TABLES)))


def test_fixed_single_factor_and_scale():
    assert protocol.TARGET_SAMPLES == 262144
    assert protocol.RUN_IDS == tuple(f"s{i}{a}" for i in range(3) for a in ("C", "K"))
    assert protocol.curriculum_identity("C") == protocol.curriculum_identity("K")
    a = protocol.objective("C")
    b = protocol.objective("K")
    changed = {k for k in a if a[k] != b[k]}
    assert changed == {
        "anchor_beta",
        "uniform_anchor_beta",
        "role_coefficient",
        "other_coefficient",
    }
    assert all(a[k] == 0.1 and b[k] == 0.2 for k in changed)
    assert protocol.experiment_spec()["confirm_seeds"] == 0


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), True])
def test_invalid_budget_inputs_rejected(bad):
    with pytest.raises(ProtocolViolation):
        protocol.required_seconds(bad, 9565.0, [25445.0] * 3, [], 6000.0)


def test_core_recording_on_off_and_two_replay_paths():
    from scripts.evaluate_stage_f21 import play_f21_game

    root = Path(__file__).resolve().parents[2]
    seed = read_json(
        root
        / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
        / "engineering_seed_scope/seed_manifest.json"
    )["namespaces"]["G1_REPLAY"]["base"]
    args = dict(
        seed=seed,
        focal=0,
        labels=("R", "R", "R", "R"),
        policies={},
        deadline_at=time.time() + 90,
        trace_enabled=True,
    )
    original = play_f21_game(**args)
    recorded = play_recorded_game(**args)
    disabled = play_recorded_game(**args, record_trace=False)
    assert {k: v for k, v in recorded.items() if k != "trace"} == original
    assert {k: v for k, v in disabled.items() if k != "trace"} == original
    trace = recorded["trace"]
    assert trace["semantic_actions"] and trace["action_ids"]
    assert verify_replay(trace, time.time() + 60)["status"] == "PASS"
    bad = copy.deepcopy(trace)
    bad["samples"][0]["observation"][0] += 1
    with pytest.raises(ProtocolViolation):
        verify_replay(bad, time.time() + 60)
    bad = copy.deepcopy(trace)
    bad["semantic_actions"].pop()
    with pytest.raises(ProtocolViolation):
        verify_replay(bad, time.time() + 60)
    bad = copy.deepcopy(trace)
    bad["samples"].pop()
    with pytest.raises(ProtocolViolation):
        verify_replay(bad, time.time() + 60)
    for field in ("timeline", "public_events", "end_conditions"):
        bad = copy.deepcopy(trace)
        bad[field] = []
        with pytest.raises(ProtocolViolation):
            verify_replay(bad, time.time() + 60)


def test_real_native_self_deadline_f41(tmp_path: Any) -> None:
    import subprocess
    import sys

    from scripts import training_process_safety as native

    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time;from scripts.f38_native_deadline import arm_native_deadline;"
            "arm_native_deadline(time.time()+.35);time.sleep(20)",
        ]
    )
    identity = native.identity(child.pid)
    assert identity is not None
    assert child.wait(timeout=10) == 124
    assert native.identity(identity.pid) != identity


def test_real_private_job_reaps_worker_after_owner_exit_f41(tmp_path: Any) -> None:
    import json
    import subprocess
    import sys
    import time

    from scripts import training_process_safety as native

    script = tmp_path / "job_owner.py"
    record = tmp_path / "child.json"
    script.write_text(
        """import json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,os.getcwd())
from scripts.f41_maintenance import JobScope
from scripts import training_process_safety as native
job=JobScope()
child=subprocess.Popen(
    [sys.executable,'-c','import time;time.sleep(90)'],
    creationflags=subprocess.CREATE_NO_WINDOW|4)
identity=native.identity(child.pid)
Path(sys.argv[1]).write_text(json.dumps({'pid':identity.pid,'ticks':identity.created_ticks}))
job.assign_and_resume(child)
os._exit(0)
""",
        encoding="utf-8",
    )
    result = subprocess.run([sys.executable, str(script), str(record)], timeout=15)
    assert result.returncode == 0
    row = json.loads(record.read_text())
    finish = time.time() + 5
    while native.identity(row["pid"]) is not None and time.time() < finish:
        time.sleep(0.05)
    actual = native.identity(row["pid"])
    assert actual is None or actual.created_ticks != row["ticks"]


def test_real_driver_report_failure_is_reaped(tmp_path, monkeypatch):
    import sys

    from scripts import f41_night as night
    from scripts import training_process_safety as native

    monkeypatch.setattr(night, "BASE", tmp_path)
    code = night.log_command(
        [sys.executable, "-c", "raise SystemExit(7)"], "report_failure_probe", 10
    )
    row = read_json(tmp_path / "report_failure_probe_native.json")
    assert code == 7
    actual = native.identity(row["pid"])
    assert actual is None or actual.created_ticks != row["created_ticks"]
    assert read_json(tmp_path / "report_failure_probe_result.json")["exit_code"] == 7


def test_real_driver_timeout_is_reaped(tmp_path, monkeypatch):
    import sys

    from scripts import f41_night as night
    from scripts import training_process_safety as native

    monkeypatch.setattr(night, "BASE", tmp_path)
    with pytest.raises(TimeoutError):
        night.log_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], "backup_timeout_probe", 0.25
        )
    row = read_json(tmp_path / "backup_timeout_probe_native.json")
    actual = native.identity(row["pid"])
    assert actual is None or actual.created_ticks != row["created_ticks"]


def test_push_quota_survives_new_claim_calls(tmp_path, monkeypatch):
    from scripts import train_stage_f40 as runner
    from scripts.f41_backup_budget import claim_push_attempt

    monkeypatch.setattr(
        runner, "active_window", lambda root: {"network_finish_at": time.time() + 120}
    )
    monkeypatch.setattr(runner, "window_hash", lambda root: "A" * 64)
    first = claim_push_attempt(tmp_path, "source")
    assert first["attempt"] == 1
    assert claim_push_attempt(tmp_path, "report")["attempt"] == 2
    assert claim_push_attempt(tmp_path, "extra") is None
    assert read_json(tmp_path / "backup_attempts/push_01.json") == first


def test_shadow_is_detached_and_does_not_advance_rng():
    import random
    from types import SimpleNamespace

    import torch
    from scripts.f39_trace import shadow_samples

    class TinyPolicy(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.layer = torch.nn.Linear(3, 4)

        def forward(self, observations):
            logits = self.layer(observations)
            return logits, logits.sum(dim=1) * 0

    h = TinyPolicy().eval()
    c = TinyPolicy().eval()
    policies = {
        "H": SimpleNamespace(model=h, device="cpu"),
        "C": SimpleNamespace(model=c, device="cpu"),
    }
    trace = {
        "samples": [
            {
                "step_index": 0,
                "decision_kind": "test",
                "round_index": 1,
                "observation": [0.1, 0.2, 0.3],
                "legal_mask": [True, False, True, False],
                "action_id": 0,
            }
        ]
    }
    rng = torch.get_rng_state().clone()
    python_rng = random.getstate()
    before = {
        name: {k: v.clone() for k, v in policy.model.state_dict().items()}
        for name, policy in policies.items()
    }
    result = shadow_samples(trace, policies, time.time() + 10)
    assert torch.equal(rng, torch.get_rng_state()) and random.getstate() == python_rng
    assert result[0]["legal_ids"] == [0, 2]
    assert all(p.grad is None for policy in policies.values() for p in policy.model.parameters())
    assert all(
        torch.equal(v, before[name][k])
        for name, policy in policies.items()
        for k, v in policy.model.state_dict().items()
    )


def test_real_H_recording_matches_existing_evaluator():
    from scripts.evaluate_stage_f21 import play_f21_game
    from scripts.f39_assets import ASSET_ROOT, H_PATH, H_SHA
    from scripts.stage_f20 import file_sha256

    from puerto_rico.rl.crossplay import load_model_policies

    assert file_sha256(H_PATH) == H_SHA
    policies = load_model_policies(
        [
            {
                "id": "E",
                "checkpoint": str(H_PATH),
                "config": str(ASSET_ROOT / "configs/ppo_stage_f32.json"),
            }
        ]
    )
    root = Path(__file__).resolve().parents[2]
    seed = (
        read_json(
            root
            / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
            / "engineering_seed_scope/seed_manifest.json"
        )["namespaces"]["G1_REPLAY"]["base"]
        + 1
    )
    args = dict(
        seed=seed,
        focal=0,
        labels=("E", "R", "R", "R"),
        policies=policies,
        deadline_at=time.time() + 90,
        trace_enabled=True,
    )
    baseline = play_f21_game(**args)
    recorded = play_recorded_game(**args)
    assert {k: v for k, v in recorded.items() if k != "trace"} == baseline
    assert verify_replay(recorded["trace"], time.time() + 60)["status"] == "PASS"
    bad = copy.deepcopy(recorded["trace"])
    bad["engine_version"] = "incorrect"
    with pytest.raises(ProtocolViolation):
        verify_replay(bad, time.time() + 60)


@pytest.mark.parametrize("role", ["H", "P"])
def test_invalid_baseline_first_rejected(role):
    ranks, first = data()
    first[role][0, 0, 0] = 0.5
    with pytest.raises(ProtocolViolation):
        summarize(ranks, first)


def test_nomination_and_confirmation_entrypoints_rejected(tmp_path):
    from scripts.evaluate_stage_f41 import freeze_confirmation, select_new_candidate

    for fn in (select_new_candidate, freeze_confirmation):
        with pytest.raises(ProtocolViolation):
            fn(tmp_path)
