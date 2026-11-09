"""Boundary and outcome-blind matching regressions for the new coverage entry."""

from __future__ import annotations

from collections import Counter

import pytest
from scripts import e6_coverage_control as control
from scripts import e6_coverage_g1 as g1
from scripts import e6_coverage_ops as ops


def test_registered_indices_preserve_parent_scene_and_seat():
    assert [g1.coordinates(i) for i in (383, 384, 767, 768, 1535)] == [
        (0, 2, 127),
        (1, 0, 128),
        (1, 2, 255),
        (2, 0, 256),
        (3, 2, 511),
    ]
    specs = [g1.specification(i) for i in range(g1.TOTAL)]
    assert len({(r["parent"], r["episode"]) for r in specs}) == 1536
    assert len({r["seed"] for r in specs}) == 384
    for b in range(4):
        assert Counter((r["parent"], r["seat"]) for r in specs[b * 384 : (b + 1) * 384]) == {
            (p, s): 32 for p in range(3) for s in range(4)
        }
    for invalid in (-1, 1536, True, 0.0):
        with pytest.raises(ValueError, match="unregistered"):
            g1.coordinates(invalid)
    sample = specs[384]
    g1.CoverageGame.validate_scene(sample)
    for mutation in ({"parent": 2}, {"stream": "old/G/0/0"}, {"seat": False}):
        with pytest.raises(ValueError, match="Coverage scene"):
            g1.CoverageGame.validate_scene(sample | mutation)


def test_coverage_rechecks_complete_blocks_with_frozen_quotas():
    rows = [
        dict(
            uid=f"{p}-{kind}-{seat}-{rep}",
            kind=kind,
            parent=p,
            seat=seat,
            scene_group=8 * k + 2 * seat + rep,
            semantic_sequence=1,
        )
        for p in range(3)
        for k, kind in enumerate(g1.KINDS)
        for seat in range(4)
        for rep in range(2)
    ]
    short = rows[:-1]
    receipt, roots = g1.coverage(short, 0, 384)
    assert receipt["capacity"] == [32, 32, 31] and roots is None
    last = rows[-1] | {"scene_group": 63}
    receipt, roots = g1.coverage([*short, last], 1, 768)
    assert receipt["capacity"] == [32, 32, 32] and roots is not None
    blind = [row | {"outcome": -i} for i, row in enumerate([last, *reversed(short)])]
    assert [r["uid"] for r in g1.coverage(blind, 1, 768)[1]] == [r["uid"] for r in roots]
    assert g1.coverage(short, 3, 1536)[1] is None
    with pytest.raises(ValueError, match="incomplete block"):
        g1.coverage(rows, 0, 383)
    with pytest.raises(ValueError, match="Duplicate"):
        g1.coverage([*rows, rows[0]], 0, 384)


def test_phase_rejects_missing_games_and_unapproved_blocks(monkeypatch):
    monkeypatch.setattr(ops, "existing", lambda name: False)
    monkeypatch.setattr(ops, "get", lambda name: dict(status="MATCHED", completed=384))
    with pytest.raises(ValueError, match="game is missing"):
        control.check_phase("collect", [1])
    with pytest.raises(ValueError, match="block transition"):
        control.check_phase("collect", [384])
    with pytest.raises(ValueError, match="paired result"):
        control.check_phase("score", [])
    for stage, indices in (("collect", [1536]), ("paired", [0, 4]), ("d0", [])):
        with pytest.raises(ValueError, match="Unregistered"):
            control.validate(stage, indices)


def test_qualification_reservation_refuses_sixty_fifth(monkeypatch):
    monkeypatch.setattr(ops, "reserved", lambda: [{"ordinal": i} for i in range(1, 65)])
    with pytest.raises(ValueError, match="budget exhausted"):
        ops.reserve(0, "qual-live")
