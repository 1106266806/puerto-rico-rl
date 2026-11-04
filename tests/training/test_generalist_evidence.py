"""Evidence publication, exact tie arithmetic and paired screening tests."""

import copy
import json

import numpy as np
import pytest
from scripts import generalist_analysis as analysis
from scripts import generalist_monitor as monitor
from scripts import generalist_ops as ops


def roots(monkeypatch, tmp_path):
    for name in ("PRIMARY", "BACKUP", "CONTROL"):
        monkeypatch.setattr(ops, name, tmp_path / name)
    monkeypatch.setattr(ops, "guard", lambda: None)


def test_status_updates_preserve_all_previous_scientific_evidence(monkeypatch, tmp_path):
    roots(monkeypatch, tmp_path)
    first = ops.put("control/status.json", dict(status="TRAINING", update=1))
    second = ops.put("control/status.json", dict(status="TRAINING", update=2))
    assert first != second
    assert ops.get("control/status.json")["update"] == 2
    for root in (ops.PRIMARY, ops.BACKUP):
        paths = list((root / "control/status_versions").glob("*.json"))
        assert len(paths) == 2
        assert sorted(json.loads(p.read_bytes())["update"] for p in paths) == [1, 2]
    ops.put("train/fixed.json", dict(update=1))
    with pytest.raises(RuntimeError, match="immutable"):
        ops.put("train/fixed.json", dict(update=2))


def test_monitor_stream_chain_detects_tampering(monkeypatch, tmp_path):
    monkeypatch.setattr(ops, "guard", lambda: None)
    journal = monitor.Journal(tmp_path / "monitor", dict(pid=1))
    for _ in range(2):
        journal.append(1, 8 * 2**30)
        journal.flush()
    assert monitor.audit(tmp_path)["samples"] == 2
    path = tmp_path / "monitor/samples.jsonl"
    lines = path.read_text().splitlines()
    row = json.loads(lines[-1])
    row["previous_sha256"] = "0" * 64
    lines[-1] = json.dumps(row)
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="chain"):
        monitor.audit(tmp_path)


def test_orphan_checkpoint_retry_uses_receipts_and_never_overwrites(monkeypatch, tmp_path):
    import torch

    roots(monkeypatch, tmp_path)
    original = ops.save

    def interrupted(name, value):
        original(name, value)
        raise RuntimeError("interrupted before receipt")

    monkeypatch.setattr(ops, "save", interrupted)
    state = dict(updates=0, model=dict(weight=torch.ones(2)))
    with pytest.raises(RuntimeError, match="before receipt"):
        ops.commit_state("MF", 0, state, {}, "Q")
    assert ops.latest("MF", 0, "Q") is None
    monkeypatch.setattr(ops, "save", original)
    row = ops.commit_state("MF", 0, copy.deepcopy(state), {}, "Q")
    assert row["update"] == 0
    assert len(list((ops.PRIMARY / "Q/MF/s0/checkpoints").glob("*.pkl.gz"))) == 2
    assert ops.latest("MF", 0, "Q")["sha256"] == row["sha256"]


def test_competition_rank_and_fractional_tie_win():
    for seat, rank, win in ((0, 1, 0.5), (1, 1, 0.5), (2, 3, 0), (3, 4, 0)):
        game = dict(
            spec=dict(seat=seat),
            ranking_groups=[[0, 1], [2], [3]],
            scores={"0": 40, "1": 40, "2": 32, "3": 20},
            rank=rank,
            win=win,
            state_hash="abc",
            trajectory=dict(
                terminal=dict(
                    rank=rank,
                    score=(40, 40, 32, 20)[seat],
                    state_hash="abc",
                    tie_resources=[0, 0, 0, 0],
                )
            ),
            terminal_rank=(1.0, 1.0, 0.0, -1.0)[seat],
        )
        assert analysis.metrics(game)["rank"] == rank
        game["rank"] = 99
        with pytest.raises(ValueError):
            analysis.metrics(game)


def test_hierarchical_analysis_and_selection_require_actual_strength(monkeypatch):
    published = {}
    monkeypatch.setattr(ops, "freeze_check", lambda: None)
    monkeypatch.setattr(
        analysis, "crossplay_summary", lambda: dict(games=192, diagnostic_only=True)
    )
    monkeypatch.setattr(ops, "put", lambda name, value: published.__setitem__(name, value))
    ranks = {"MF": 3.75, "MS": 3.5, "TF": 3.25, "TS": 2.25, "P": 3.0, "E6": 1.25, "Strategic": 2.75}

    def blocks(condition, mode, table):
        arm = "P" if condition in ("P0", "P1", "P2") else condition.split("_")[0]
        rank = ranks[arm]
        count = analysis.spec.scenarios(table, mode)
        return {
            key: np.full(count, value)
            for key, value in dict(
                rank=rank,
                win=0.4 if arm == "TS" else 0.1,
                score=40 - rank,
                margin_mean=-rank,
                margin_best=-rank - 2,
                margin_lowest=2 - rank,
            ).items()
        }

    monkeypatch.setattr(analysis, "blocks", blocks)
    analysis.analyze()
    assert published["analysis/selection.json"]["arm"] == "TS"
    result = published["analysis/summary.json"]
    assert result["mechanisms"]["TF_vs_MF"]["supported"]
    assert not result["practical"]["TF"]["eligible"]
    assert result["practical"]["TS"]["eligible"]
