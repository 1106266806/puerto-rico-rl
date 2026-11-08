"""The registered G1 quotas require matching, and repeats are not new roots."""

import copy

import pytest
from scripts.e6_student_guidance_selection import KINDS, infer, match_roots


def candidates():
    rows = []
    for parent in range(3):
        for k, kind in enumerate(KINDS):
            for seat in range(4):
                for repeat in range(2):
                    group = k * 8 + seat * 2 + repeat
                    rows.append(
                        dict(
                            uid=f"{parent}{group:063x}",
                            parent=parent,
                            kind=kind,
                            seat=seat,
                            scene_group=group,
                            semantic_sequence=1,
                        )
                    )
    return rows


def test_quota_matching_is_outcome_blind_and_scene_unique():
    rows = candidates()
    # First slot is attracted to the only group available to another slot.
    extra = dict(rows[0], uid="0" * 64, scene_group=1)
    rows[0]["uid"] = "f" * 64
    rows.append(extra)
    selected = match_roots(rows)
    assert len(selected) == len({(r["parent"], r["scene_group"]) for r in selected}) == 96
    altered = copy.deepcopy(rows)
    for i, row in enumerate(altered):
        row["future_score"] = 999999 * (i % 2)
    assert [r["uid"] for r in selected] == [r["uid"] for r in match_roots(altered[::-1])]
    with pytest.raises(ValueError, match="COVERAGE_INSUFFICIENT"):
        match_roots(candidates()[:-1])


def test_clustered_inference_keeps_fixed_repeats_and_rejects_duplicates():
    rows = []
    for root, candidate in enumerate(candidates()):
        for repeat in range(4):
            rows.append(
                dict(
                    root=root,
                    repeat=repeat,
                    parent=candidate["parent"],
                    kind=candidate["kind"],
                    uid=candidate["uid"],
                    E=dict(margin=1.0, rank=1, win=1),
                    P=dict(margin=0.0, rank=2, win=0),
                )
            )
    result = infer(rows, 123)
    assert result["status"] == "G1_ADMITTED"
    assert result["point"]["margin"] == 1.0
    assert result["margin_ci95"] == pytest.approx([1.0, 1.0])
    with pytest.raises(ValueError, match="incomplete or duplicate"):
        infer(rows[:-1] + [rows[0]], 123)
