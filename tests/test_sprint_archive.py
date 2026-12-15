"""Independent checks of paired comparisons and the portable evidence reader."""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pytest
from scripts import sprint_recheck as audit
from scripts import sprint_stats as stats


def sample() -> list[dict]:
    """A four-seat paired fixture with a shared first on the challenger arm."""
    cases = []
    for i in range(8):
        seat = i % 4
        other = [(seat + j) % 4 for j in (1, 2, 3)]
        spec = dict(index=i, seed=i + 42, namespace=f"sample-{i}", seat=seat)
        row = {str(k): k + 50 for k in other}
        scores = {str(seat): 40, **{str(k): 40 - j for j, k in enumerate(other)}}
        game = dict(rows=row, scores=scores, spec=spec, replay_verified=True)
        ref = dict(
            game,
            arm="B",
            weights="ref",
            rank=2,
            win=0,
            ranking_groups=[[other[0]], [seat], other[1:]],
        )
        new = dict(
            game,
            arm="S",
            weights="new",
            rank=1,
            win=0.5,
            ranking_groups=[[seat, other[0]], other[1:]],
        )
        cases.append(dict(spec=spec, B=copy.deepcopy(ref), S=copy.deepcopy(new)))
    return cases


def test_paired_shares_and_order() -> None:
    cases = sample()
    d = stats.compare(cases, [("S", "B")], 13, draws=40)
    assert d == stats.compare(cases[::-1], [("S", "B")], 13, draws=40)
    assert d["arms"]["S"]["first"] == 0.5
    assert d["arms"]["S"]["ranks"] == [8, 0, 0, 0]
    result = d["comparisons"]["S_vs_B"]
    assert result["gain_by_seat"] == [1, 1, 1, 1]
    assert result["ci"] == [1, 1]
    assert result["outcomes"] == [8, 0, 0]
    assert result["expand"] is True


@pytest.mark.parametrize(
    "fault", ["opponent", "seed", "policy", "share", "seat", "replay", "alias"]
)
def test_fails_closed_on_invalid_match(fault: str) -> None:
    cases = sample()
    if fault == "opponent":
        cases[0]["S"]["rows"]["1"] += 1
    if fault == "seed":
        for g in (cases[0], cases[0]["S"], cases[0]["B"]):
            g["spec"]["seed"] = 43
    if fault == "policy":
        cases[-1]["B"]["weights"] = "changed"
    if fault == "share":
        cases[0]["S"]["win"] = 1
    if fault == "seat":
        cases.pop()
    if fault == "replay":
        cases[1]["B"]["replay_verified"] = False
    if fault == "alias":
        for c in cases:
            c["S"]["weights"] = "ref"
    with pytest.raises(ValueError):
        stats.compare(cases, [("S", "B")], 13, draws=20)


def test_standalone_reader_keeps_60_bit_seeds() -> None:
    seed = "814328341798296988"
    assert audit.game_seed("blind", 0) == audit.game_seed("switch", 0) == seed
    assert int(float(seed)) != int(seed)
    data = dict(seed=seed, seat="0", rank="1", win="0.5", vp="42", margin="1.0", terminal="3" * 64)
    assert audit.parse_row(data, "blind", 0, "S").first == 0.5
    with pytest.raises(ValueError):
        audit.parse_row(dict(data, seed=str(int(float(seed)))), "blind", 0, "S")


def test_missing_archive_row_fails(tmp_path: Path) -> None:
    broken = tmp_path / "empty.csv"
    broken.write_text("split,index,seed,seat,arm,rank,win,vp,margin,terminal\n", encoding="utf8")
    with pytest.raises(ValueError, match="complete rows"):
        audit.read_csv(broken)


def test_verify_uses_game_groups_and_detects_zero_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "DRAWS", 1030)
    values = np.array(
        [[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], [1.0, 1.0, 0.0, 0.0, -1.0, -1.0, 2.0, 2.0]]
    )
    assert audit.intervals(values, 42, 2, False) == [[0.0, 0.0], [0.5, 0.5]]
    assert audit.intervals(values, 42, 2, True)[1][0] < 0.5
    assert audit.intervals(values, 42, 2, True)[1][1] > 0.5


def test_joint_leader_settlement_must_conserve_shares() -> None:
    row = audit.Row
    arms = dict(
        S=[row(0, 1, 0.5, 45, 5, "a" * 64)],
        B=[row(1, 1, 0.5, 45, 5, "a" * 64)],
        E=[row(2, 3, 0, 40, -5 / 3, "a" * 64)],
        N=[row(3, 4, 0, 35, -25 / 3, "a" * 64)],
    )
    audit.arena_consistency(arms)
    arms["S"][0] = row(0, 1, 1, 45, 5, "a" * 64)
    with pytest.raises(ValueError, match="split win"):
        audit.arena_consistency(arms)
