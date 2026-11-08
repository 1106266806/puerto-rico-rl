"""Fixed scene pairing and supervision quota controls."""

from collections import Counter

import pytest

from scripts.e6_student_data import scene, select_labels
from scripts.e6_student_learning import LAYERS, layer


def test_collection_uses_four_equal_tables_and_four_seat_blocks():
    schedule = [scene("train", 0, 0, i) for i in range(128)]
    assert set(Counter(s["table"] for s in schedule).values()) == {32}
    assert set(Counter(s["seat"] for s in schedule).values()) == {32}
    for i in range(0, 128, 4):
        block = schedule[i : i + 4]
        assert len({s["seed"] for s in block}) == 1
        assert len({tuple(s["opponents"]) for s in block}) == 1
        assert [s["seat"] for s in block] == list(range(4))
    assert scene("train", 0, 0, 0) == scene("train", 0, 0, 0)
    assert scene("train", 0, 0, 0)["seed"] != scene("train", 1, 0, 0)["seed"]
    assert scene("train", 0, 0, 0)["seed"] != scene("G", 0, 0, 0)["seed"]
    assert scene("train", 0, 0, 0)["seed"] != scene("train", 0, 1, 0)["seed"]


def test_selection_never_fills_missing_layer_with_duplicate_or_forced_rows():
    kinds = [
        "choose_role",
        "choose_plantation_or_quarry",
        "colonist_allocation",
        "choose_building_or_pass",
        "choose_good_or_pass",
        "choose_shipment",
        "storage_plan",
        "hacienda_option",
    ]
    candidates = [dict(uid=str(i), kind=k, nonforced=True) for i, k in enumerate(kinds)]
    selected = select_labels(candidates, count=8, minimum=1)
    assert {layer(r["kind"]) for r in selected} == set(LAYERS)
    broken = [dict(r) for r in candidates]
    broken[0]["nonforced"] = False
    with pytest.raises(ValueError, match="COVERAGE"):
        select_labels(broken, count=8, minimum=1)
    with pytest.raises(ValueError, match="duplicate"):
        select_labels(candidates + [dict(candidates[0])], count=8, minimum=1)
