"""Regressions for Astra's P2 input, observer, schedule and transaction findings."""

import copy
from pathlib import Path

import numpy as np
import pytest
from scripts.expert_pool_admission import fixture

from puerto_rico.bots.expert_pool.observation import encode as old_encode
from puerto_rico.rl.expert_pool_p2 import CONTRACT, INPUT_CONTRACT, Lane, training_episode
from puerto_rico.rl.expert_pool_p2_observation import encode


@pytest.mark.parametrize("seat", range(4))
@pytest.mark.parametrize("total", (0, 1, 78, 79))
def test_only_san_juan_feature_changes(seat, total):
    env = fixture("mayor", seat)
    env._micro.expected_total = total
    # The capacity contract is isolated here; resource/semantic validity is tested
    # separately by existing Mayor fixtures. This is not a legal full-game claim.
    old, new = old_encode(env, seat), encode(env, seat)
    expected = old.entities.copy()
    rows = (expected[:, 0] == 16) & (expected[:, 4] == 3) & ~old.padding
    assert rows.sum() == 1
    expected[rows, 6] = 79
    np.testing.assert_array_equal(new.entities, expected)
    np.testing.assert_array_equal(new.flat, expected.reshape(-1))
    np.testing.assert_array_equal(new.action_mask, old.action_mask)
    np.testing.assert_array_equal(new.padding, old.padding)
    assert new.contract == INPUT_CONTRACT


@pytest.mark.parametrize("failure", ("total", "capacity", "target"))
def test_unknown_allocation_contract_refused(failure):
    env = fixture("mayor", 0)
    if failure == "total":
        env._micro.expected_total = 80
    else:
        targets = list(env._micro.targets)
        targets[-1] = ("san_juan", 100) if failure == "capacity" else ("unknown", 1)
        env._micro.targets = tuple(targets)
    with pytest.raises(ValueError):
        encode(env, 0)


def test_focal_present_before_first_advance(monkeypatch):
    from puerto_rico.rl import expert_pool_p2 as module

    observations = []
    monkeypatch.setattr(Lane, "_make_bots", lambda self: None)

    class Expert:
        def __init__(self, *args, **kwargs):
            self.entry = {"row": None}

    monkeypatch.setattr(module, "FrozenExpert", Expert)
    monkeypatch.setattr(Lane, "advance", lambda self: observations.append(self.focal))
    Lane(Path("unused"), training_episode(0, 17), "E6")
    assert len(observations) == 1 and isinstance(observations[0], Expert)


def test_focal_observes_all_boundaries_and_restores():
    root = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")
    lane = Lane(root, training_episode(0, 17), "E6")
    assert lane.focal.boundary == next(iter(lane.bots.values())).boundary
    restored = Lane.restore(root, copy.deepcopy(lane.snapshot()))
    assert restored.focal.snapshot() == lane.focal.snapshot()
    assert restored.frame()["input_contract"] == INPUT_CONTRACT


def test_old_lane_contract_refused():
    with pytest.raises(ValueError, match="contract"):
        Lane.restore(Path("unused"), {"input_contract": "expert-pool-observation-v1"})


def test_recovery_checks_values_rng_and_micro_not_pickle_aliases():
    import pickle

    from scripts.qualify_expert_pool_p2 import equal

    env = fixture("mayor", 0)
    serialized = pickle.dumps(env, protocol=5)
    restored = pickle.loads(serialized)
    equal(serialized, pickle.dumps(restored, protocol=5), "state/env")
    restored.state.rng.random()
    with pytest.raises(AssertionError):
        equal(serialized, pickle.dumps(restored, protocol=5), "state/env")


def test_trace_rejects_action_changes_and_ignores_alias_layout():
    from puerto_rico.rl.expert_pool_p2_train import transition_trace

    values = [1, 2]
    a = [{"actions": values, "extra": values}]
    b = [{"actions": [1, 2], "extra": [1, 2]}]
    assert transition_trace(a) == transition_trace(b)
    b[0]["actions"][0] = 3
    assert transition_trace(a) != transition_trace(b)


def test_real_scheduler_consumes_global_prefix_with_unequal_game_lengths():
    from puerto_rico.rl.expert_pool_p2_train import Trainer

    trainer = Trainer.__new__(Trainer)
    trainer.run_seed, trainer.next_episode = 17, 4
    actual = []
    for done in (
        (True, False, False, False),
        (True, True, False, True),
        (False, False, True, False),
        (True, True, True, True),
    ):
        assignments = trainer.assign_episodes([{"done": d} for d in done])
        actual.extend(spec for worker in assignments for _, spec in sorted(worker.items()))
    assert actual == [training_episode(i, 17) for i in range(4, 13)]
    # The same lane receives different table families when other lanes finish too.
    assert trainer.next_episode == 13
    restored = Trainer.__new__(Trainer)
    restored.run_seed, restored.next_episode = 17, trainer.next_episode
    assert restored.assign_episodes([{"done": True}] * 4) == trainer.assign_episodes(
        [{"done": True}] * 4
    )


def test_transaction_reads_do_not_repair_and_counters_exact(tmp_path, monkeypatch):
    from scripts import expert_pool_p2 as domain

    monkeypatch.setattr(domain, "CONTROL", tmp_path / "control")
    m = {
        "primary": str(tmp_path / "primary"),
        "backup": str(tmp_path / "backup"),
        "revision_sha256": "a" * 64,
    }
    state = {
        "contract": CONTRACT,
        "input_contract": INPUT_CONTRACT,
        "updates": 0,
        "partial": [],
        "phase": "COLLECTING",
    }
    first = domain.save(m, "A", state, {})
    assert domain.load(m, first) == state
    domain.save_progress(m, "A", state, "controlled-interruption")
    assert domain.progress_latest(m, "A")["updates"] == 0
    assert domain.latest(m, "A")["samples"] == 0
    domain.save(m, "A", {**state, "updates": 1}, {})
    assert domain.latest(m, "A")["samples"] == 2048
    assert domain.progress_latest(m, "A") is None
    with pytest.raises(ValueError, match="nonconsecutive"):
        domain.save(m, "A", {**state, "updates": 1}, {})
    mirror = tmp_path / "backup/runs/A/receipts/0001.json"
    mirror.unlink()
    with pytest.raises(ValueError, match="duplicate"):
        domain.latest(m, "A")
    assert not mirror.exists()


@pytest.mark.parametrize(
    "point",
    ("checkpoint_written", "primary_published", "backup_published", "receipt_0", "receipt_1"),
)
def test_interrupted_publication_never_invents_a_completed_update(tmp_path, monkeypatch, point):
    from scripts import expert_pool_p2 as domain

    monkeypatch.setattr(domain, "CONTROL", tmp_path / "control")

    def fail(current):
        if current == point:
            raise OSError("controlled writer interruption")

    m = {
        "primary": str(tmp_path / "primary"),
        "backup": str(tmp_path / "backup"),
        "revision_sha256": "a" * 64,
        "_fault": fail,
    }
    state = {
        "contract": CONTRACT,
        "input_contract": INPUT_CONTRACT,
        "updates": 0,
        "partial": [],
        "phase": "COLLECTING",
    }
    with pytest.raises(OSError):
        domain.save(m, "A", state, {})
    # A published initialization can never count as trained samples. One receipt
    # alone fails closed until an explicit audited repair completes the duplicate.
    try:
        row = domain.latest(m, "A")
    except ValueError:
        row = None
    assert row is None or row["samples"] == 0


def test_explicit_single_duplicate_repair_preserves_corrupt_evidence(tmp_path, monkeypatch):
    from experiment_ops.core import Refused, io, sha
    from scripts import expert_pool_p2 as domain

    monkeypatch.setattr(domain, "CONTROL", tmp_path / "control")
    m = {
        "primary": str(tmp_path / "primary"),
        "backup": str(tmp_path / "backup"),
        "revision_sha256": "a" * 64,
    }
    state = {
        "contract": CONTRACT,
        "input_contract": INPUT_CONTRACT,
        "updates": 0,
        "partial": [],
        "phase": "COLLECTING",
    }
    row = domain.save(m, "A", state, {})
    backup = Path(m["backup"]) / row["checkpoint"]
    backup.write_bytes(b"controlled damage")
    damaged = sha(backup)
    with pytest.raises(Refused):
        domain.latest(m, "A")
    domain.repair_duplicate(m, row["checkpoint"], row["checkpoint_sha256"])
    assert io(backup.with_name(backup.name + ".damaged_" + damaged)).is_file()
    assert domain.load(m, domain.latest(m, "A"), backup=True) == state
    for root in domain.roots(m):
        (root / row["checkpoint"]).write_bytes(b"both damaged")
    with pytest.raises(ValueError, match="no verified"):
        domain.repair_duplicate(m, row["checkpoint"], row["checkpoint_sha256"])
