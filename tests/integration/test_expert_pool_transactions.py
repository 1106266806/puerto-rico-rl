"""Actual duplicate, damaged and interrupted transaction handling, without games."""

import json
from pathlib import Path

import pytest
from scripts.expert_pool_p0p1 import commit, existing

from puerto_rico.bots.expert_pool.assets import verify


def roots(tmp_path):
    return {"primary": str(tmp_path / "primary"), "backup": str(tmp_path / "backup")}


def test_duplicate_dispatch_returns_committed_result(tmp_path):
    m = roots(tmp_path)
    assert commit(m, "fixture/a", {"value": 73}) == {"value": 73}
    assert commit(m, "fixture/a", {"value": 73}) == {"value": 73}
    with pytest.raises(ValueError, match="differs"):
        commit(m, "fixture/a", {"value": 99})
    assert len(list((tmp_path / "primary").rglob("receipt.json"))) == 1


def test_corrupted_payload_never_accepted(tmp_path):
    m = roots(tmp_path)
    commit(m, "fixture/a", {"value": 73})
    receipt = json.loads((tmp_path / "primary/results/fixture/a/receipt.json").read_text())
    (tmp_path / "backup" / receipt["data"]).write_text("{}")
    with pytest.raises(RuntimeError):
        existing(m, "fixture/a")


def test_partial_receipt_publication_restores_same_payload(tmp_path):
    m = roots(tmp_path)
    commit(m, "fixture/a", {"value": 73})
    p = tmp_path / "primary/results/fixture/a/receipt.json"
    fingerprint = p.read_bytes()
    p.unlink()
    assert existing(m, "fixture/a") == {"value": 73}
    assert p.read_bytes() == fingerprint


def test_uncommitted_attempt_not_counted(tmp_path):
    m = roots(tmp_path)
    p = Path(m["primary"]) / "results/fixture/a/attempt_incomplete.json"
    p.parent.mkdir(parents=True)
    p.write_text("partial")
    assert existing(m, "fixture/a") is None


def test_incompatible_asset_schema_rejected(tmp_path):
    p = tmp_path / "control/expert_manifest.json"
    p.parent.mkdir()
    p.write_text(
        json.dumps({"schema": 1, "ruleset": "basic-4p-v1", "action_schema": 3, "files": {}})
    )
    with pytest.raises(ValueError, match="schema/ruleset"):
        verify(tmp_path)
