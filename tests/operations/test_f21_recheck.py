"""Inference-only recheck task, statistical and publication boundary regressions."""

from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path

import pytest
from experiment_ops.core import Deadline, Refused, read, sha
from f21_recheck import behavior, protocol, statistics, storage


def test_task_universe_and_pairing() -> None:
    assert len(protocol.keys("DEV")) == 180
    assert len(protocol.keys("HOLDOUT")) == 2160
    assert len(set(protocol.keys("HOLDOUT"))) == 2160
    assert len(protocol.keys("HOLDOUT", ("E",))) * 4 == 2880
    assert len(protocol.keys("qualification", qualified=True)) * 4 == 288
    counts = Counter(protocol.order("M2", i) for i in range(72))
    assert len(counts) == 6 and set(counts.values()) == {12}
    seeds = [{protocol.game_seed(s, i) for i in range(n)} for s, n in protocol.SPLITS.items()]
    assert all(not a & b for i, a in enumerate(seeds) for b in seeds[i + 1 :])
    assert protocol.game_seed("HOLDOUT", 0) > 23_000_000_000_023


@pytest.mark.parametrize(
    "split,index", [("HOLDOUT", 72), ("DEV", 6), ("qualification", -1), ("other", 0), ("DEV", True)]
)
def test_bad_seed_refused(split: str, index: int) -> None:
    with pytest.raises(Refused):
        protocol.game_seed(split, index)


@pytest.mark.parametrize("tables", [(), ("E", "E"), ("U",)])
def test_bad_tables_refused(tables: tuple[str, ...]) -> None:
    with pytest.raises(Refused):
        protocol.keys("DEV", tables)


def data(tables: tuple[str, ...]) -> list[dict]:
    result = []
    for name, t, i in protocol.keys("HOLDOUT", tables):
        for seat in range(4):
            rank = 1 if name.endswith("M") else 3
            result.append(
                {
                    "model": name,
                    "table": t,
                    "seed_index": i,
                    "seat": seat,
                    "rank": rank,
                    "joint_first": int(rank == 1),
                    "score_margin": 0 if rank == 1 else -10,
                }
            )
    return result


def test_partial_expert_stage_and_full_gate() -> None:
    expert = statistics.summarize(data(("E",)), "HOLDOUT", ("E",))
    assert expert["gates"]["expert_retained"]
    assert "bounded_repair_success" not in expert["gates"]
    full = statistics.summarize(data(("E", "M2", "S")), "HOLDOUT", ("E", "M2", "S"))
    assert full["gates"]["bounded_repair_success"]
    assert full["statistics_seed"] == 2026103001
    assert full["independent_numeric_audit"]
    assert full["effects"]["M_vs_C/rank/M2"]["gain"] == 2
    assert full["effects"]["M_vs_C/joint_first/M2"]["gain"] == 1


@pytest.mark.parametrize("mode", ["duplicate", "missing", "extra"])
def test_stats_requires_exact_keys(mode: str) -> None:
    rows = data(("E",))
    if mode == "duplicate":
        rows[-1] = copy.deepcopy(rows[0])
    elif mode == "missing":
        rows.pop()
    else:
        rows.append(copy.deepcopy(rows[0]))
    with pytest.raises(Refused):
        statistics.summarize(rows, "HOLDOUT", ("E",))


def test_backup_address_and_payload_integrity(tmp_path: Path) -> None:
    m = {
        "primary": str(tmp_path / "P"),
        "backup": str(tmp_path / "B"),
        "domain": "main",
        "binding": "b",
    }
    d = storage.directory(m, "HOLDOUT", "F21", "E", 0)
    d.mkdir(parents=True)
    f = d / "games.json"
    f.write_text("{}", encoding="utf8")
    storage.commit(m, d, {"games.json": f}, {"model": "F21"}, Deadline(4_000_000_000))
    target = (
        tmp_path
        / "B/main/evaluation/HOLDOUT/F21_E_000/receipts"
        / (sha(d / "receipt.json") + ".json")
    )
    assert read(target) == storage.verify(m, d)
    f.write_text("bad", encoding="utf8")
    with pytest.raises(Refused):
        storage.verify(m, d)


def test_behavior_pooled_opportunities_and_fixed_examples() -> None:
    rows = [
        {
            "model": "s0M",
            "table": "E",
            "seed_index": i,
            "seat": 0,
            "rank": 1,
            "state_hash": "h",
            "behavior": {
                "counts": {"games": 1, "role_opportunity/captain": n, "role_chosen/captain": 1}
            },
        }
        for i, n in enumerate((2, 8))
    ]
    r = behavior.aggregate(rows)
    assert r["groups"]["s0M/E/all"]["role_opportunity/captain"] == 10
    assert r["groups"]["s0M/E/all"]["role_chosen/captain"] == 2
    assert len(r["examples"]) == 1 and r["examples"][0]["seed_index"] == 0


def test_no_training_dispatch_or_optimizer() -> None:
    root = Path(__file__).resolve().parents[2] / "f21_recheck"
    text = "\n".join(p.read_text("utf8") for p in root.glob("*.py"))
    assert "optimizer.step(" not in text and "PPOUpdater(" not in text
    assert '--kind", "train' not in text
