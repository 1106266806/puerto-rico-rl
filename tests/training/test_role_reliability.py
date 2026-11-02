"""Exact selection, domain isolation and paired sensitivity contracts."""

from __future__ import annotations

import copy

import pytest
from scripts import role_reliability_ops as ops
from scripts.role_reliability_analysis import independent, summarize_state


def records():
    rows = []
    for r in range(4):
        for a in (0, 1, 6):
            groups = [[0], [1], [2], [3]] if (a == 1) == (r < 2) else [[1], [0], [2], [3]]
            rows.append(
                dict(
                    repeat=r,
                    role=a,
                    game=dict(
                        scores={"0": 20 + a, "1": 30, "2": 10, "3": 0},
                        ranking_groups=groups,
                        rank=1 if groups[0] == [0] else 2,
                        terminal_rank=1 if groups[0] == [0] else 1 / 3,
                    ),
                )
            )
    return rows


def test_fixed_sample_and_seed_domains():
    selected = ops.selected()
    assert len(selected) == len(set(selected)) == 48
    for t in ops.TABLES:
        assert [s for table, _, s in selected if table == t] == [0, 0, 1, 1, 2, 2, 3, 3]
    seeds = [ops.seed(d, t, i, s, r) for d in ("A", "Q") for t, i, s in selected for r in range(4)]
    assert len(set(seeds)) == len(seeds)


def test_result_json_boundary_preserves_values_and_source():
    original = {
        "scores": {0: 21, 1: 30, 2: 10, 3: 0},
        "ranking_groups": [[1], [0], [2], [3]],
        "terminal_rank": 1 / 3,
        "actions": [{"quantity": 3}],
    }
    canonical = ops.canonical_game(original)
    assert canonical["scores"] == {"0": 21, "1": 30, "2": 10, "3": 0}
    assert original["scores"][0] == 21
    assert canonical["ranking_groups"] == original["ranking_groups"]
    assert canonical["terminal_rank"] == original["terminal_rank"]
    assert canonical["actions"] == original["actions"]


def test_exact_candidate_and_integer_margin():
    root = dict(legal=[0, 1, 6], greedy=0, seat=0)
    c = ops.candidates(root, records())
    assert c["R2"] == 1
    assert c["R4"] == 1  # exact tie must use minimum ID, excluding greedy
    assert c["M4"] == 6


@pytest.mark.parametrize("kind", ["missing", "duplicate", "unknown"])
def test_bad_continuations_rejected(kind):
    rows = records()
    if kind == "missing":
        rows.pop()
    elif kind == "duplicate":
        rows.append(copy.deepcopy(rows[0]))
    else:
        rows[0]["role"] = 5
    with pytest.raises(ValueError):
        ops.candidates(dict(legal=[0, 1, 6], greedy=0, seat=0), rows)


def test_independent_selection_and_pairing():
    root = dict(legal=[0, 1, 6], greedy=0, seat=0)
    row = dict(**root, table="T1", index=0, candidates=ops.candidates(root, records()))
    result = summarize_state(row, records(), records())
    check = independent(row, records(), records())
    for n, values in check.items():
        for k, value in values.items():
            assert result["differences"][n][k] == pytest.approx(value, abs=1e-12)


def test_all_tied_is_uninformative():
    rows = records()
    for row in rows:
        row["game"].update(
            ranking_groups=[[0, 1, 2, 3]],
            terminal_rank=1,
            rank=1,
            scores={str(s): 20 for s in range(4)},
        )
    root = dict(legal=[0, 1, 6], greedy=0, seat=0)
    row = dict(**root, table="T1", index=0, candidates=ops.candidates(root, rows))
    result = summarize_state(row, rows, rows)
    assert result["all_reward_tied"]
    assert all(d["uninformative"] for d in result["diagnostics"].values())


def test_competition_rank_differs_from_dense_group_reward():
    rows = records()
    for row in rows:
        row["game"].update(ranking_groups=[[1, 2], [0], [3]], terminal_rank=0, rank=3)
    root = dict(legal=[0, 1, 6], greedy=0, seat=0)
    row = dict(**root, table="T1", index=0, candidates=ops.candidates(root, rows))
    independent(row, rows, rows)
    result = summarize_state(row, rows, rows)
    assert result["outcomes"]["R2"]["rank"] == 3
    assert result["outcomes"]["R2"]["reward"] == 0


def test_float_ties_do_not_affect_exact_ranking():
    rows = records()
    for row in rows:
        row["game"].update(ranking_groups=[[1], [0], [2], [3]], terminal_rank=1 / 3, rank=2)
    c = ops.candidates(dict(legal=[0, 1, 6], greedy=0, seat=0), rows)
    assert c["R2"] == c["R4"] == 1


def test_transaction_roundtrip_and_repeated_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "PRIMARY", tmp_path / "main")
    monkeypatch.setattr(ops, "BACKUP", tmp_path / "backup")
    value = {"actions": [1, 2], "terminal": True}
    ops.commit("units/example.json.gz", value, 1.0)
    assert ops.unit("units/example.json.gz") == value
    ops.commit("units/example.json.gz", value, 2.0)
    assert ops.get("receipts/units/example.json.gz.json")["seconds"] == 1.0
    with pytest.raises(ValueError, match="changed"):
        ops.commit("units/example.json.gz", {"actions": []}, 2.0)


@pytest.mark.parametrize("damage", ["sha", "missing", "identity"])
def test_corrupt_transaction_rejected(tmp_path, monkeypatch, damage):
    monkeypatch.setattr(ops, "PRIMARY", tmp_path / "main")
    monkeypatch.setattr(ops, "BACKUP", tmp_path / "backup")
    ops.commit("units/example.json.gz", {"actions": []}, 1.0)
    if damage == "sha":
        (ops.BACKUP / "units/example.json.gz").write_bytes(b"damaged")
    elif damage == "missing":
        (ops.BACKUP / "receipts/units/example.json.gz.json").unlink()
    else:
        receipt = ops.get("receipts/units/example.json.gz.json")
        receipt["payload"] = "wrong"
        from experiment_ops.core import encoded

        for base in (ops.PRIMARY, ops.BACKUP):
            (base / "receipts/units/example.json.gz.json").write_bytes(encoded(receipt))
    with pytest.raises((ValueError, FileNotFoundError, RuntimeError)):
        ops.unit("units/example.json.gz")
