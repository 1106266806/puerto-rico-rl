"""Scientific pairing, inference boundaries and exact mixed-table audit universe."""

from __future__ import annotations

import ast
import copy
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import Deadline, Refused, publish, sha
from f21_mixed_robustness import protocol, statistics, storage


def test_exact_cardinality_and_expert_priority_subset() -> None:
    assert len(protocol.keys("DEV")) * 4 == 840
    assert len(protocol.keys("HOLDOUT")) * 4 == 12600
    assert len(protocol.keys("qualification", qualified=True)) * 4 == 360
    assert len(protocol.keys("HOLDOUT", ("E",))) * 4 == 2520
    assert len(set(protocol.keys("HOLDOUT"))) == 3150
    assert protocol.SCIENCE["updates"] == protocol.SCIENCE["samples"] == 0


@pytest.mark.parametrize("table", ("M1", "M2", "M3"))
def test_balanced_actual_opponent_orders(table: str) -> None:
    counts = Counter(protocol.order(table, i) for i in range(90))
    assert sorted(counts.values()) == ([30] * 3 if table == "M1" else [15] * 6)
    assert Counter(protocol.order(table, i) for i in range(6)) == {
        k: v // 15 for k, v in counts.items()
    }


def test_expert_order_is_the_original_frozen_reference() -> None:
    assert all(protocol.order("E", i) == ("SLD_v3", "QB_v3", "HHE_v3") for i in range(90))


def test_random_streams_pair_across_models_but_not_tables_seats_or_domains() -> None:
    streams = {
        protocol.random_seed(split, table, i, seat, slot)
        for split in protocol.SPLITS
        for table in protocol.TABLES
        for i in range(6)
        for seat in range(4)
        for slot in range(3)
    }
    assert len(streams) == 3 * 5 * 6 * 4 * 3
    assert len({protocol.game_seed(s, i) for s in protocol.SPLITS for i in range(6)}) == 18
    with pytest.raises(Refused):
        protocol.game_seed("HOLDOUT", 90)


def test_no_training_dispatch_optimizer_or_gradient_api() -> None:
    for name in ("science.py", "worker.py", "control.py", "qualification.py"):
        tree = ast.parse((Path("f21_mixed_robustness") / name).read_text(encoding="utf8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in ("backward", "step_optimizer", "update_minibatch")
            if isinstance(node, ast.Name):
                assert node.id not in ("PPOUpdater", "Adam", "AdamW", "SharedPPORollout")


def test_same_source_deadline_and_science_cannot_be_relaxed(tmp_path: Path) -> None:
    m: dict[str, Any] = {
        "schema": 1,
        "protocol": protocol.PROTOCOL,
        "science": copy.deepcopy(protocol.SCIENCE),
        "domain": "main",
        "window": dict(protocol.WINDOW),
    }
    for mutate in (
        lambda: m["science"].update(holdout_seeds=89),
        lambda: m["window"].update(hard_end=protocol.WINDOW["hard_end"] + 1),
    ):
        mutate()
        path = tmp_path / (str(time.time_ns()) + ".json")
        publish(path, m)
        with pytest.raises(Refused):
            protocol.load(path, sha(path))
        m["science"] = copy.deepcopy(protocol.SCIENCE)


def data(tables: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "model": name,
            "table": table,
            "seed_index": i,
            "seat": seat,
            "rank": 2 if name == "F21" else 1,
            "joint_first": int(name != "F21"),
            "score_margin": -1 if name == "F21" else 0,
        }
        for name, table, i in protocol.keys("HOLDOUT", tables)
        for seat in range(4)
    ]


def test_crossed_statistics_sign_margins_and_paired_reference() -> None:
    result = statistics.summarize(data(("E",)), "HOLDOUT", ("E",))
    effect = result["effects"]["A_vs_F21/rank/E"]
    assert effect["gain"] == 1 and effect["ci95"] == [1, 1]
    assert result["gates"]["A_retention/E"]
    assert result["effects"]["B_vs_A/rank/E"]["gain"] == 0
    assert result["paired_evaluation_seed_blocks"] == 90


@pytest.mark.parametrize("change", ("missing", "duplicate", "extra"))
def test_statistics_refuses_nonexact_keys(change: str) -> None:
    rows = data(("E",))
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows[-1] = rows[0]
    else:
        rows.append(dict(rows[0], table="unregistered"))
    with pytest.raises(Refused):
        statistics.summarize(rows, "HOLDOUT", ("E",))


def test_backup_first_transaction_and_tampered_mirror(tmp_path: Path) -> None:
    m = {
        "primary": str(tmp_path / "p"),
        "backup": str(tmp_path / "b"),
        "domain": "qualification",
        "binding": "b" * 64,
    }
    d = storage.directory(m, "qualification", "F21", "E", 0)
    publish(d / "games.json", {"rows": []})
    storage.commit(
        m, d, {"games.json": d / "games.json"}, {"case": "test"}, Deadline(time.time() + 30)
    )
    assert storage.verify(m, d)["identity"]["binding"] == m["binding"]
    mirror = Path(m["backup"]) / d.relative_to(Path(m["primary"]))
    assert (mirror / "receipts" / (sha(d / "receipt.json") + ".json")).is_file()
    (mirror / "games.json").write_bytes(b"corrupt")
    with pytest.raises(Refused):
        storage.verify(m, d)
