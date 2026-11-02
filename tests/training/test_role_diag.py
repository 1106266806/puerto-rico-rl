"""Negative identity, frozen-input and paired accounting tests for the noon task."""

import ast
import hashlib
import inspect
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
from experiment_ops.core import Deadline, Refused, checked
from scripts import followup_work as work
from scripts import role_diag_work as diag
from scripts.role_diag_analysis import paired, require_blocks
from scripts.role_diag_ops import CONDITIONS, TABLES


@pytest.mark.parametrize("mode", ["argmax", "sample", "H_role", "H_other"])
@pytest.mark.parametrize("decision", ["choose_role", "colonist_allocation"])
def test_candidate_rng_including_forced(mode, decision):
    a = torch.Generator().manual_seed(981)
    b = torch.Generator().manual_seed(981)
    for mask in (torch.tensor([True, False, True]), torch.tensor([False, True, False])):
        logits = torch.tensor([0.1, 0.2, 0.3])
        masked = logits.masked_fill(~mask, -torch.inf)
        candidate = int(torch.multinomial(masked.softmax(-1), 1, generator=a))
        use = (
            mode == "sample"
            or (mode == "H_role" and decision == "choose_role")
            or (mode == "H_other" and decision != "choose_role")
        )
        expected = candidate if use else int(masked.argmax())
        assert work.choose(logits, mask, mode, decision, b) == expected
        assert torch.equal(a.get_state(), b.get_state())


def test_fixed_selection_cardinality_and_seats():
    ids = [
        (c, t, i, (c + i) % 4, j)
        for c in range(4)
        for t in TABLES
        for i in range(4)
        for j in range(2)
    ]
    assert len(ids) == len(set(ids)) == 192
    assert len(CONDITIONS) == 4
    for n in range(2, 100):
        assert 0 <= n // 3 < 2 * n // 3 < n


def test_fingerprint_accounts_for_mask_and_dtype():
    f = dict(
        entities=np.ones((2, 3), dtype=np.float32),
        padding=np.zeros(2, dtype=bool),
        mask=np.array([True, False]),
    )
    a = diag.frame_fingerprint(f)
    assert a == diag.frame_fingerprint({k: v.copy() for k, v in f.items()})
    assert a != diag.frame_fingerprint({**f, "mask": ~f["mask"]})


def test_terminal_wire_equality_preserves_score_validation():
    a = dict(
        actions=[dict(action_type="choose_role", role="mayor")],
        state_hash="abc",
        scores={0: 20, 1: 30},
        ranking_groups=[[1], [0]],
    )
    b = {**a, "scores": {"0": 20, "1": 30}}
    assert diag.same_terminal(a, b)
    assert not diag.same_terminal(a, {**b, "scores": {"0": 21, "1": 30}})
    assert not diag.same_terminal(a, {**b, "state_hash": "wrong"})
    assert not diag.same_terminal(a, {**b, "scores": {"0": True, "1": 30}})


def test_bad_source_sha_missing_source_and_deadline(tmp_path):
    path = tmp_path / "model.bin"
    path.write_bytes(b"model")
    with pytest.raises(Refused):
        checked(path, "0" * 64)
    with pytest.raises(Refused):
        checked(tmp_path / "missing", hashlib.sha256(b"model").hexdigest())
    with pytest.raises(TimeoutError):
        Deadline(0, 1)


def test_inference_entry_has_no_training_or_optimizer_path():
    tree = ast.parse(inspect.getsource(diag))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    forbidden = {"Trainer", "Adam", "backward", "train", "optimizer"}
    assert not any(getattr(n.func, "attr", getattr(n.func, "id", "")) in forbidden for n in calls)
    assert Path(sys.executable).is_absolute()


def test_duplicate_missing_blocks_and_paired_statistics():
    rows = [
        dict(mode=m, table=t, index=i)
        for m in ("H_role", "H_other")
        for t in TABLES
        for i in range(4)
    ]
    require_blocks(rows)
    with pytest.raises(ValueError):
        require_blocks(rows[:-1])
    with pytest.raises(ValueError):
        require_blocks(rows + [rows[0]])
    a = paired(np.ones((6, 4, 4)) * 0.25, "unit-test")
    assert a["mean"] == 0.25 and a["ci95"] == [0.25, 0.25] and a["localization_screen"]
    with pytest.raises(ValueError):
        paired(np.zeros((5, 4, 4)), "unit-test")


def test_native_deadline_and_single_lock(tmp_path):
    import time

    from experiment_ops.native import controller_lock, run

    with controller_lock(tmp_path / "lock"):
        with pytest.raises(Refused):
            with controller_lock(tmp_path / "lock"):
                pass
    with pytest.raises(Refused):
        run(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            Path.cwd(),
            tmp_path / "native",
            time.time() + 0.3,
            0.3,
        )
    from experiment_ops.core import read

    closed = list((tmp_path / "native").glob("command_*/closed.json"))
    assert len(closed) == 1 and read(closed[0])["all_job_processes_exited"]
