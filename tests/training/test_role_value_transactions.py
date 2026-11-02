"""Real independent-replica and corrupt-resume rejection checks."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
from experiment_ops.core import Refused, io
from scripts import role_value_ops as ops
from scripts import role_value_work as work


def test_cold_blob_has_independent_replicas_and_detects_corruption(tmp_path, monkeypatch):
    locations = dict(primary=str(tmp_path / "main"), backup=str(tmp_path / "backup"))
    monkeypatch.setattr(ops, "manifest", lambda: locations)
    value = dict(integer=0, boolean=False, nested=[(1, 2), b"typed bytes"])
    row = ops.save_blob("state/checkpoint.gz", value)
    assert ops.load_blob(row) == value
    assert ops.load_blob(row, backup=False) == value
    bad = copy.deepcopy(row)
    bad["sha256"] = "0" * 64
    with pytest.raises(Refused):
        ops.load_blob(bad)
    io(Path(locations["backup"]) / row["path"]).write_bytes(b"truncated")
    with pytest.raises(Refused):
        ops.load_blob(row)


def test_t5_never_enters_dataset_or_normalization(monkeypatch):
    seen = []

    def payload(relative):
        seen.append(relative)
        assert "/T5/" not in relative
        if relative.startswith("collection"):
            return dict(
                roots=[
                    dict(hidden=[float(s)] * 128, logits=[0.0] * 7, legal=[0, 1]) for s in range(4)
                ]
            )
        return dict(
            records=[
                dict(role=a, game=dict(terminal_rank=float(a))) for _ in range(4) for a in (0, 1)
            ]
        )

    monkeypatch.setattr(work, "payload", payload)
    data = work.dataset("A")
    assert len(data["rows"]) == 160
    assert data["mean"].shape == (128,)
    assert data["mean"][0] == 1.5
    assert all(r["table"] != "T5" for r in data["rows"])
    assert len(seen) == 5 * 8 * 5
