"""Synthetic accounting fixtures and small published-table checks. No games are generated."""

from __future__ import annotations

import pytest
from decisions import REPORT, TILE, label
from flow import new_goods, windows
from readback import JOINT, Row, get


def test_immediate_and_window_are_distinct() -> None:
    names = ["craftsman", "craftsman", "mayor", "captain", "captain", "craftsman"]
    p = [dict(role=k) for k in names]
    w = list(windows(p))
    assert len(w) == 3 and w[0][2] is p[1] and not w[0][3]
    assert w[1][2] is p[2] and w[1][3] == p[2:5]
    assert w[2][2] is None and w[2][3] == []


def test_ship_new_by_type() -> None:
    r: Row = dict(made=[[0, "corn", 3], [0, "sugar", 1], [1, "sugar", 2]], inv=[[2, 3, 0, 0, 1]])
    cap = [dict(ship=[[0, "corn", 4, 5, 0], [1, "corn", 2, 2, 0], [0, "sugar", 1, 1, 1]])]
    assert new_goods(r, cap, 0) == (3, 4)
    assert new_goods(r, [], 0) == (0, 0)
    with pytest.raises(ValueError, match="bounds"):
        new_goods(r, [dict(ship=[[0, "corn", 6, 7, 0]])], 0)


def test_duplicate_tile_and_pass() -> None:
    r = dict(kind=TILE, tiles=["sugar", "corn", "corn"])
    assert label(r, 18) == label(r, 19) == "corn"
    assert label(r, 16) == "quarry" and label(r, 112) == "pass"


@pytest.mark.parametrize("panel", JOINT)
def test_no_double_count(panel: str) -> None:
    t = get(REPORT / "totals.json")[panel]
    w = t["windows"]
    d = t["delta"]
    assert t["n"] == 152
    assert sum(r["n"] for r in t["direct"].values()) == 152
    assert sum(r["n"] for r in t["seat_order"].values()) == 152
    assert sum(w[a + "_diff"] for a in ("B10", "C10", "G", "A10")) == d["vp"]
    assert w["agree_delta"] + w["differ_delta"] == w["C10_diff"]
    assert d["vp"] == d["own_vp"] + d["other_vp"] == d["ship"] + d["privilege"] + d["harbor_points"]
    assert d["score"] == d["vp"] + d["face"] + d["bonus"]
    assert d["made"] == d["sold"] + d["ship"] + d["stock"] + d["lost"]
    assert d["other_vp"] == d["peer_vp"] + d["shared_vp"]


def test_identity_and_inputs() -> None:
    p = get(REPORT / "policy.json")
    j = p["tally"]["JRandom"]
    assert j[TILE]["n"] == 2998 and j[TILE]["different"] == 401
    assert j[TILE]["change_B"] == j[TILE]["change_C"] == 0
    assert p["first"]["all"]["n"] == 608
    assert sum(p["first"]["all"]["categories"].values()) == 608
    assert p["first"]["all"]["swapped"] == 0
    t = get(REPORT / "scalar.json")
    assert t["mismatches"] == 0 and t["n"] * len(p["order"]) == t["predictions"]


def test_ship_origin_and_timing() -> None:
    t = get(REPORT / "totals.json")["JRandom"]
    w = t["windows"]
    assert w["B_now_same"] == 46 and w["B_now"] == 52
    assert w["B_now_diff"] == w["B_now_vp"] - w["C_after_vp"] == 123
    assert w["B_now_diff"] == w["B_now_diff_agreed"] + w["B_now_diff_unique"]
    assert w["B_now_whole"] == 133 and w["C10_diff"] == -59
    assert w["C10_n"] == w["agree_n"] + w["differ_n"] == 417
    assert w["B_now"] <= w["B_opportunity"] <= w["C_next_B"] <= w["C10_n"]
