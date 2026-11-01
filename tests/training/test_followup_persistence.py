"""Real on-disk immutable transactions, failed copies and new evaluation isolation."""

import json
import os

import pytest
import torch
from experiment_ops.core import Refused, checked, encoded, publish_bytes, sha
from scripts import followup_fresh_eval as fresh
from scripts import followup_work as work


@pytest.fixture
def stores(tmp_path, monkeypatch):
    roots = [tmp_path / "primary", tmp_path / "backup"]
    for root in roots:
        root.mkdir()
    m = dict(
        primary=str(roots[0]),
        backup=str(roots[1]),
        sources={"C0M": {"checkpoint_sha256": "a" * 64}},
    )

    def put(relative, value):
        data = encoded(value)
        for root in roots:
            publish_bytes(root / relative, data)
        checked(roots[1] / relative, sha(roots[0] / relative))

    def get(relative):
        a, b = [root / relative for root in roots]
        if not a.exists() and not b.exists():
            return None
        checked(b, sha(a))
        return json.loads(a.read_bytes())

    monkeypatch.setattr(work, "manifest", lambda: m)
    monkeypatch.setattr(work, "put", put)
    monkeypatch.setattr(work, "get", get)
    return roots


def test_idempotent_consecutive_and_conflicting_transactions(stores):
    state = {"group": "C0M", "updates": 64, "tensor": torch.tensor([2.0])}
    row = work.save("test", state, {})
    assert work.save("test", state, {}) == row
    assert torch.equal(work.load(row, backup=True)["tensor"], state["tensor"])
    for a, b in [(stores[0] / row["checkpoint"], stores[1] / row["checkpoint"])]:
        assert not os.path.samestat(a.stat(), b.stat())
    with pytest.raises(ValueError):
        work.save("test", dict(state, tensor=torch.tensor([3.0])), {})
    with pytest.raises(ValueError):
        work.save("test", dict(state, updates=66), {})
    following = work.save("test", dict(state, updates=65), {})
    assert following["previous_sha256"] == sha(stores[0] / "runs/test/receipts/0064.json")


def test_interrupted_copy_never_commits(stores, monkeypatch):
    def fail(*args):
        raise OSError("injected copy interruption")

    monkeypatch.setattr(work, "copy_verified", fail)
    with pytest.raises(OSError):
        work.save("test", {"group": "C0M", "updates": 64}, {})
    assert not (stores[0] / "runs/test/receipts").exists()
    assert len(list((stores[0] / "runs/test/checkpoints").glob("*.pt.gz"))) == 1


def test_corrupt_asset_rejected_without_repair(stores):
    row = work.save("test", {"group": "C0M", "updates": 64}, {})
    path = stores[1] / row["checkpoint"]
    path.write_bytes(b"corrupted")
    with pytest.raises(Refused):
        work.load(row, backup=True)
    assert path.read_bytes() == b"corrupted"


def test_fresh_rng_binding_isolated_from_old_lane():
    assert fresh.FreshLane._make_bots.__globals__["seed"] is work.seed
    assert work.Lane._make_bots.__globals__["seed"] is not work.seed
