"""Exact paired repair population, sample weights and conservative success gates."""

from __future__ import annotations

import copy
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import Deadline, Refused, publish, sha
from f21_mixed_repair import protocol, statistics, storage
from f21_mixed_repair.training import course_samples


def test_registered_population_and_budget() -> None:
    assert len(protocol.keys("DEV")) * 4 == 960
    assert len(protocol.keys("HOLDOUT")) * 4 == 3840
    assert len(protocol.keys("qualification", qualified=True)) * 4 == 384
    assert len(protocol.MODELS) == 10
    assert 6 * protocol.SCIENCE["updates"] * 2048 == 786432
    assert protocol.SCIENCE["lane_tables"] == {"C": ["S"] * 4, "M": ["S", "S", "M2", "E"]}


def test_storage_uses_measured_future_population_without_spending_reserve() -> None:
    from f21_mixed_repair.control import required_storage

    assert required_storage("qualification") == 4 * 1024**3
    assert required_storage("main", 8 * 1024**2) == 8 * 1024**2 * 384 * 1.5 + 4 * 1024**3
    with pytest.raises(Refused):
        required_storage("main", 0)


@pytest.mark.parametrize("updates", [0, 1, 9, 64])
def test_sample_weights_are_learner_samples(updates: int) -> None:
    assert course_samples("M", updates) == {
        "S": 1024 * updates,
        "M2": 512 * updates,
        "E": 512 * updates,
    }
    assert course_samples("C", updates) == {"S": 2048 * updates, "M2": 0, "E": 0}


@pytest.mark.parametrize("arm", ["C", "M"])
def test_slotted_course_lane_constructs_and_restores_without_dynamic_fields(arm: str) -> None:
    from f21_mixed_repair.training import CourseLane, CourseRollout
    from ops_reliability.training import collector_snapshot, restore_collector

    from puerto_rico.rl.ppo import PPOConfig

    config = PPOConfig(num_envs=4, rollout_steps=512)
    first = CourseRollout(None, config, "qualification", 0, arm)
    first.audit()
    second = CourseRollout(None, config, "qualification", 0, arm)
    restore_collector(second, collector_snapshot(first))
    second.audit()
    assert all(type(lane) is CourseLane for lane in second.lanes)
    assert [lane.table for lane in second.lanes] == protocol.SCIENCE["lane_tables"][arm]


def test_unrelated_failure_is_not_a_planned_crash(tmp_path: Path) -> None:
    from f21_mixed_repair.qualification import require_planned_failure

    d = tmp_path / "unrelated"
    publish(d / "stdout.log", {"error": "AttributeError: missing lane field"})
    with pytest.raises(Refused):
        require_planned_failure({"directory": str(d), "exit_code": 2}, "before_commit")
    d = tmp_path / "registered"
    publish(d / "stdout.log", {"error": "Refused('planned before-commit interruption')"})
    require_planned_failure({"directory": str(d), "exit_code": 2}, "before_commit")


@pytest.mark.parametrize("table", ["M2", "U"])
def test_balanced_table_orders(table: str) -> None:
    assert sorted(Counter(protocol.order(table, i) for i in range(24)).values()) == [4] * 6
    assert len(set(protocol.order(table, i) for i in range(6))) == 6
    assert protocol.TABLES["U"] not in (
        protocol.TABLES["M2"],
        protocol.TABLES["E"],
        protocol.TABLES["S"],
    )


def test_new_streams_are_paired_and_nonoverlapping() -> None:
    streams = {
        protocol.training_game_seed(d, r, lane, e)
        for d in ("main", "qualification")
        for r in range(3)
        for lane in range(4)
        for e in range(100)
    }
    assert len(streams) == 2400
    assert not streams.intersection(
        protocol.game_seed(s, i) for s in protocol.SPLITS for i in range(6)
    )
    for domain in ("main", "qualification"):
        assert len({protocol.training_seed(domain, r) for r in range(3)}) == 3


def synthetic() -> list[dict[str, Any]]:
    return [
        dict(
            model=name,
            table=table,
            seed_index=i,
            seat=seat,
            rank=1 if name.endswith("M") else 2,
            joint_first=int(name.endswith("M")),
            score_margin=0,
        )
        for name, table, i in protocol.keys("HOLDOUT")
        for seat in range(4)
    ]


def test_crossed_parent_pairing_and_joint_gates() -> None:
    result = statistics.summarize(synthetic(), "HOLDOUT", tuple(protocol.TABLES))
    assert result["effects"]["M_vs_C/rank/M2"]["gain"] == 1
    assert result["effects"]["M_vs_A/rank/M2"]["ci95"] == [1, 1]
    assert result["gates"]["bounded_repair_success"]
    assert result["paired_evaluation_seed_blocks"] == 24
    assert result["independent_training_pairs"] == 3


def test_expert_loss_cannot_be_hidden_by_m2_gain() -> None:
    data = synthetic()
    for row in data:
        if row["table"] == "E" and row["model"].endswith("M"):
            row.update(rank=4, joint_first=0)
    result = statistics.summarize(data, "HOLDOUT", tuple(protocol.TABLES))
    assert result["gates"]["primary_repair_signal"]
    assert not result["gates"]["expert_retained"]
    assert not result["gates"]["bounded_repair_success"]


@pytest.mark.parametrize("kind", ["missing", "extra", "duplicate"])
def test_numeric_audit_rejects_nonexact_universe(kind: str) -> None:
    data = synthetic()
    if kind == "missing":
        data.pop()
    elif kind == "extra":
        data.append(dict(data[0], table="not_registered"))
    else:
        data[-1] = data[0]
    with pytest.raises(Refused):
        statistics.summarize(data, "HOLDOUT", tuple(protocol.TABLES))


def test_immutable_protocol_and_cutoff(tmp_path: Path) -> None:
    m: dict[str, Any] = {
        "schema": 1,
        "protocol": protocol.PROTOCOL,
        "science": copy.deepcopy(protocol.SCIENCE),
        "domain": "main",
        "window": dict(protocol.WINDOW),
    }
    for key in ("updates", "holdout_seeds"):
        bad = copy.deepcopy(m)
        bad["science"][key] += 1
        path = tmp_path / (key + ".json")
        publish(path, bad)
        with pytest.raises(Refused):
            protocol.load(path, sha(path))
    bad = copy.deepcopy(m)
    bad["window"]["hard_end"] += 1
    path = tmp_path / "cutoff.json"
    publish(path, bad)
    with pytest.raises(Refused):
        protocol.load(path, sha(path))


def test_backup_receipt_is_content_addressed(tmp_path: Path) -> None:
    m = {
        "primary": str(tmp_path / "p"),
        "backup": str(tmp_path / "b"),
        "domain": "qualification",
        "binding": "f" * 64,
    }
    d = storage.directory(m, "qualification", "F21", "E", 0)
    publish(d / "games.json", {"rows": []})
    storage.commit(
        m, d, {"games.json": d / "games.json"}, {"case": "test"}, Deadline(time.time() + 30)
    )
    assert storage.verify(m, d)["identity"]["binding"] == m["binding"]
    mirror = Path(m["backup"]) / d.relative_to(Path(m["primary"]))
    assert (mirror / "receipts" / (sha(d / "receipt.json") + ".json")).is_file()
    (mirror / "games.json").write_bytes(b"bad")
    with pytest.raises(Refused):
        storage.verify(m, d)


def test_exact_inventory_rejects_hidden_extra_transaction(tmp_path: Path) -> None:
    m = {
        "primary": str(tmp_path / "p"),
        "backup": str(tmp_path / "b"),
        "domain": "qualification",
        "binding": "f" * 64,
    }
    publish(storage.run_root(m) / "evaluation/rogue/receipt.json", {})
    with pytest.raises(Refused):
        storage.exact(m, qualified=True)
