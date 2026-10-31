"""Repeated commit identity and cumulative progress retention regressions."""

from pathlib import Path

import pytest
import torch
from scripts import expert_pool_p2 as domain
from scripts.p2_transactions import fingerprint

from puerto_rico.rl.expert_pool_p2 import CONTRACT, INPUT_CONTRACT


def test_exact_fingerprint_detects_small_parameter_changes():
    a = {"model": torch.tensor([1.0]), "cursor": (0, False)}
    b = {"cursor": (0, False), "model": torch.tensor([1.0])}
    assert fingerprint(a) == fingerprint(b)
    b["model"][0] += 1e-6
    assert fingerprint(a) != fingerprint(b)
    assert fingerprint(0) != fingerprint(False)


def test_engineering_seed_override_cannot_enter_production():
    with pytest.raises(ValueError, match="forbidden in production"):
        domain.training({"domain_namespace": "production"}, "A_pilot_0", 1, run_seed_override=0)


@pytest.mark.parametrize("defect", ("missing", "hash", "overrun", "valid"))
def test_evaluation_requires_bound_complete_timing(tmp_path, monkeypatch, defect):
    monkeypatch.setattr(domain, "CONTROL", tmp_path / "control")
    m = {"primary": str(tmp_path / "a"), "backup": str(tmp_path / "b")}
    key = "eval/A/pressure/00.json"
    domain.put(m, key, {"games": []})
    if defect != "missing":
        domain.put(
            m,
            "eval_timing/A/pressure/00.json",
            {
                "evaluation_sha256": "wrong"
                if defect == "hash"
                else domain.sha(tmp_path / "a" / key),
                "seconds_with_startup_amortization": 301 if defect == "overrun" else 15,
            },
        )
    if defect == "valid":
        assert domain.evaluated(m, key) == {"games": []}
    else:
        with pytest.raises(ValueError, match="timing receipt"):
            domain.evaluated(m, key)


def test_duplicate_commit_and_old_progress_retirement(tmp_path, monkeypatch):
    monkeypatch.setattr(domain, "CONTROL", tmp_path / "control")
    m = {"primary": str(tmp_path / "a"), "backup": str(tmp_path / "b"), "revision_sha256": "a" * 64}
    state = {
        "contract": CONTRACT,
        "input_contract": INPUT_CONTRACT,
        "updates": 0,
        "partial": [],
        "phase": "COLLECTING",
    }
    first = domain.commit_once(m, "A", state, {})
    assert domain.commit_once(m, "A", dict(state), {}) == first
    with pytest.raises(ValueError, match="conflicting"):
        domain.commit_once(m, "A", {**state, "phase": "wrong"}, {})
    for update in range(1, 5):
        state["updates"] = update - 1
        domain.save_progress(m, "A", dict(state), "ROLLOUT_READY")
        state["updates"] = update
        domain.save(m, "A", dict(state), {})
    assert domain.latest(m, "A")["updates"] == 4
    assert domain.progress_latest(m, "A") is None
    receipts = list((Path(m["primary"]) / "runs/A/receipts").glob("*.json"))
    assert len(receipts) == 5
