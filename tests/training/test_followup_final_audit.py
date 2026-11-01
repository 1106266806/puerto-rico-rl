"""Role probabilities and conditional paired-scene intervals are independently scoped."""

from scripts.followup_final_audit import paired, role_summary


def test_chosen_and_greedy_preferences_are_distinct():
    rows = [
        dict(
            action=1,
            greedy_action=3,
            legal=[1, 3],
            pmax=0.6,
            normalized_entropy=0.9,
            near_tie=False,
            exact_tie=False,
        ),
        dict(
            action=3,
            greedy_action=3,
            legal=[3],
            pmax=1,
            normalized_entropy=None,
            near_tie=None,
            exact_tie=None,
        ),
    ]
    r = role_summary(rows)
    assert r["chosen"] == {"1": 1, "3": 1} and r["greedy"] == {"3": 2}
    assert r["available"] == {"1": 1, "3": 2} and r["normalized_entropy_mean"] == 0.9


def test_paired_main_six_excludes_auxiliary_tables():
    r = paired([[0.125] * 4 for _ in range(6)] + [[100] * 4] * 2, "unit-test")
    assert r["mean"] == 0.125 and r["blocks"] == [0.125] * 4 and r["ci95"] == [0.125, 0.125]
