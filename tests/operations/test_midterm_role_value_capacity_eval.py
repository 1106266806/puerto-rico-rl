from __future__ import annotations

from collections import Counter

import pytest
from experiment_ops.core import Refused
from finite_search import midterm_role_value_capacity_eval as evaluation


def test_formal_roots_are_new_and_balanced_by_table_round_and_seat() -> None:
    plan = {key: evaluation.make_cases(key) for key in ("QUAL", "HOLDOUT")}
    evaluation.audit_plan(plan)
    assert {key: len(rows) for key, rows in plan.items()} == {"QUAL": 4, "HOLDOUT": 144}
    counts = Counter((row["table_id"], row["round_band"], row["focus"]) for row in plan["HOLDOUT"])
    assert len(counts) == 48 and set(counts.values()) == {3}
    plan["HOLDOUT"][0]["source_seed"] = plan["QUAL"][0]["source_seed"]
    with pytest.raises(Refused, match="preregistered split"):
        evaluation.audit_plan(plan)


def test_changed_subset_does_not_replace_the_all_root_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(evaluation, "BOOTSTRAP_DRAWS", 25)
    rows = []
    for case in evaluation.make_cases("HOLDOUT"):
        changed = case["focus"] == 0
        rows.append(
            {
                "table_id": case["table_id"],
                "selected": {"nonlinear": 1 if changed else 0, "ridge": 0, "ppo": 0},
                "reference_actions": [0, 1] if changed else [0],
                "methods": {
                    name: {
                        "rank_reward": 0.5 if name == "nonlinear" and changed else 0.0,
                        "tie_share": 0.0,
                        "vp_margin": 0.0,
                    }
                    for name in evaluation.METHODS
                },
            }
        )
    summary = evaluation.summarize({"seal_sha256": "a" * 64}, rows)
    assert summary["primary"]["mean"] == 0.125
    assert summary["primary"]["roots"] == 144
    assert summary["same_choice_rate"] == 0.75
    subset = summary["changed_choice_subsets"]["nonlinear_minus_ridge"]
    assert subset["roots"] == 36 and subset["mean"] == 0.5
