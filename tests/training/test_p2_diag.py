import json

import numpy as np
import pytest
import torch
from scripts.p2_diag import CONDITIONS, choose, seed, validate_game
from scripts.p2_diag_analysis import investment_gate
from scripts.p2_diag_monitor import Journal, audit
from scripts.p2_native import WindowBudget


def test_commit_counts_only_receipts_and_rejects_backup_conflict(tmp_path):
    import time

    from experiment_ops.core import sha
    from scripts.p2_diag import put, read_block

    m = dict(
        protocol="fixture",
        primary=str(tmp_path / "p"),
        backup=str(tmp_path / "b"),
        window=dict(writer_end=time.time() + 30),
    )
    payload = "attempts/eval/A_init_argmax/T1/00_fixture.json"
    value = dict(condition="A_init_argmax", table="T1", index=0, games=[])
    fingerprint = put(m, payload, value)
    with pytest.raises(FileNotFoundError):
        read_block(m, "A_init_argmax", "T1", 0)
    receipt = "eval/A_init_argmax/T1/00.receipt.json"
    put(
        m,
        receipt,
        dict(protocol="fixture", payload=payload, sha256=fingerprint, seconds_with_save=1),
    )
    row, _ = read_block(m, "A_init_argmax", "T1", 0)
    assert row == value
    assert sha(tmp_path / "p" / receipt) == sha(tmp_path / "b" / receipt)
    # Read-only audit must reject, never silently reconstruct a backup.
    (tmp_path / "b" / payload).write_text("corrupt")
    with pytest.raises(Exception, match="SHA mismatch"):
        read_block(m, "A_init_argmax", "T1", 0)
    assert (tmp_path / "b" / payload).read_text() == "corrupt"


def test_write_interruption_keeps_orphan_and_no_commit(monkeypatch, tmp_path):
    import time

    from scripts import p2_diag as module

    original = module.publish_bytes
    m = dict(
        protocol="fixture",
        primary=str(tmp_path / "p"),
        backup=str(tmp_path / "b"),
        window=dict(writer_end=time.time() + 30),
    )

    def fail_backup(path, data):
        if str(path).startswith(m["backup"]):
            raise OSError("copy interrupted")
        original(path, data)

    monkeypatch.setattr(module, "publish_bytes", fail_backup)
    with pytest.raises(OSError):
        module.put(m, "attempts/unit01.json", dict(state="complete"))
    assert (tmp_path / "p/attempts/unit01.json").exists()
    assert not (tmp_path / "p/eval/unit01.receipt.json").exists()


def test_writer_cutoff_before_any_write(tmp_path):
    from scripts.p2_diag import put

    m = dict(primary=str(tmp_path / "p"), backup=str(tmp_path / "b"), window=dict(writer_end=0))
    with pytest.raises(TimeoutError):
        put(m, "x.json", {})
    assert not (tmp_path / "p").exists()


def test_json_boundary_preserves_schedule_and_rejects_substitution(tmp_path):
    spec = dict(opponents=("E6", "E6", "E59"), seat=0, seed=123)
    game = dict(
        spec=spec,
        replay_verified=True,
        actions=[{}],
        state_hash="a" * 64,
        ranking_groups=[[1], [0], [2], [3]],
        rank=2,
        win=0,
        scores={0: 10, 1: 20, 2: 5, 3: 0},
    )
    path = tmp_path / "game.json"
    path.write_text(json.dumps(game))
    validate_game(json.loads(path.read_text()), spec)
    wrong = json.loads(path.read_text())
    wrong["spec"]["seed"] = 124
    with pytest.raises(ValueError, match="schedule"):
        validate_game(wrong, spec)


def test_legal_argmax_matches_existing_expression():
    logits = torch.tensor([5.0, 3.0, 3.0, 100.0])
    mask = torch.tensor([False, True, True, False])
    assert (
        choose(logits, mask, "argmax", None)
        == int(logits.masked_fill(~mask, -torch.inf).argmax())
        == 1
    )


def test_sampling_rng_isolated_restorable_and_masked():
    logits = torch.zeros(4)
    mask = torch.tensor([True, False, True, False])
    a = torch.Generator().manual_seed(seed("test"))
    state = a.get_state()
    first = [choose(logits, mask, "sample", a) for _ in range(500)]
    torch.rand(1000)
    a.set_state(state)
    assert first == [choose(logits, mask, "sample", a) for _ in range(500)]
    assert set(first) == {0, 2}
    assert 180 < first.count(0) < 320


def test_gate_requires_both_arms_and_all_constraints():
    cubes = {c: np.full((6, 4, 4), 3.0) for c in CONDITIONS}
    for arm in "AB":
        cubes[f"{arm}_final_sample"][:] = 2.5
    assert investment_gate(cubes)["eligible"]
    cubes["B_final_argmax"][:] = 3.2
    assert not investment_gate(cubes)["eligible"]
    cubes["B_final_argmax"][:] = 3.0
    cubes["B_final_sample"][:, 2:, :] = 3.5
    assert not investment_gate(cubes)["eligible"]


def test_journal_survives_missing_final_flush_and_refuses_gaps(tmp_path):
    j = Journal(tmp_path / "monitor", dict(pid=123, created_ticks="12345"), interval=0)
    j.append(100, 10 * 2**30)
    j.append(200, 10 * 2**30)
    # No normal exit/result file: persisted segments still independently auditable.
    assert audit(tmp_path)["samples"] == 2
    (tmp_path / "monitor/00000000.json").unlink()
    with pytest.raises(ValueError, match="chain"):
        audit(tmp_path)


def test_journal_write_failure_is_not_pass(monkeypatch, tmp_path):
    from scripts import p2_diag_monitor as module

    def fail(*a):
        raise OSError("injected disk error")

    monkeypatch.setattr(module, "publish", fail)
    with pytest.raises(OSError):
        Journal(tmp_path, {}, interval=0).append(100, 10 * 2**30)


def test_window_clock_rollback_cannot_restore_time(monkeypatch):
    import scripts.p2_native as module

    monkeypatch.setattr(module.time, "time", lambda: 100.0)
    monkeypatch.setattr(module.time, "monotonic", lambda: 10.0)
    b = WindowBudget(110.0)
    monkeypatch.setattr(module.time, "time", lambda: 1.0)
    monkeypatch.setattr(module.time, "monotonic", lambda: 21.0)
    with pytest.raises(TimeoutError):
        b.check()
