"""Serialized schedule equality must preserve every predeclared scientific field."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from scripts import p2_domain_audit as audit
from scripts.p2_json_validation import durable_monitor, install_validation, json_spec


@pytest.fixture
def installed(monkeypatch):
    # Undo installation after each test; no global change leaks into other tests.
    monkeypatch.setattr(audit, "evaluation_episode", audit.evaluation_episode)
    monkeypatch.setattr(audit, "audit_evaluation", audit.audit_evaluation)
    factory = audit.evaluation_episode
    install_validation()
    return factory


def fixture_rows(factory):
    rows = {}
    for table in range(1, 7):
        for index in range(12):
            games = []
            for seat in range(4):
                games.append(
                    {
                        "spec": json_spec(factory, "dev", f"T{table}", index, seat),
                        "ranking_groups": [[0], [1], [2], [3]],
                        "rank": seat + 1,
                        "win": float(seat == 0),
                        "replay_verified": True,
                        "actions": [{"test_fixture": True}],
                        "state_hash": "a" * 64,
                        "scores": {str(i): i for i in range(4)},
                        "micro_actions": 1,
                    }
                )
            key = f"eval/A_pilot_0/T{table}/{index:02}.json"
            rows[key] = {
                "run": "A_pilot_0",
                "split": "dev",
                "table": f"T{table}",
                "index": index,
                "games": games,
            }
    return json.loads(json.dumps(rows))


def test_frozen_tuple_and_persisted_array_are_same_schedule(installed):
    rows = fixture_rows(installed)
    result = audit.audit_evaluation("A_pilot_0", "dev", rows.get)
    assert result["games"] == 288 and result["blocks"] == 72
    source = installed("dev", "T1", 0, 0)
    assert type(source["opponents"]) is tuple
    assert {
        k: v for k, v in json_spec(installed, "dev", "T1", 0, 0).items() if k != "opponents"
    } == {k: v for k, v in source.items() if k != "opponents"}


@pytest.mark.parametrize(
    "field", ["seed", "seat", "episode", "table", "stream", "opponents", "type", "extra"]
)
def test_schedule_substitution_still_rejected(installed, field):
    rows = fixture_rows(installed)
    spec = rows["eval/A_pilot_0/T1/00.json"]["games"][0]["spec"]
    if field == "opponents":
        spec[field] = list(reversed(spec[field]))
    elif field == "type":
        spec["episode"] = False  # Python False == 0 must not hide an identity change.
    elif field == "extra":
        spec[field] = 1
    elif isinstance(spec[field], int):
        spec[field] += 1
    else:
        spec[field] += "_wrong"
    with pytest.raises(ValueError, match="JSON schedule/type substitution"):
        audit.audit_evaluation("A_pilot_0", "dev", rows.get)


@pytest.mark.parametrize(
    "field", ["rank", "win", "replay_verified", "state_hash", "scores", "actions"]
)
def test_original_auditor_checks_are_retained(installed, field):
    rows = fixture_rows(installed)
    game = rows["eval/A_pilot_0/T1/00.json"]["games"][0]
    game[field] = {
        "rank": 4,
        "win": 0,
        "replay_verified": False,
        "state_hash": "bad",
        "scores": {},
        "actions": [],
    }[field]
    with pytest.raises(ValueError):
        audit.audit_evaluation("A_pilot_0", "dev", rows.get)


def test_sample_is_durable_before_monitor_returns(tmp_path: Path):
    stopped = threading.Event()
    result = []
    thread = threading.Thread(target=lambda: result.append(durable_monitor(tmp_path, stopped)))
    thread.start()
    limit = time.monotonic() + 10
    while (
        not (tmp_path / "resources.jsonl").exists()
        or (tmp_path / "resources.jsonl").stat().st_size == 0
    ):
        assert time.monotonic() < limit
        time.sleep(0.01)
    assert json.loads((tmp_path / "resources.jsonl").read_text().splitlines()[0])["tree_rss"] > 0
    assert thread.is_alive()
    stopped.set()
    thread.join(3)
    assert result[0]["samples"] >= 1 and len(result[0]["raw_sha256"]) == 64
