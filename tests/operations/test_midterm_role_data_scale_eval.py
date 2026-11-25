from __future__ import annotations

from collections import Counter

import pytest
from experiment_ops.core import Refused
from finite_search import midterm_role_data_scale_eval as evaluation


def test_training_prefix_is_nested_balanced_and_new() -> None:
    plan = evaluation.make_plan()
    evaluation.audit_plan(plan)
    small = plan["TRAIN"][: evaluation.SMALL_ROOTS]
    assert {k: len(v) for k, v in plan.items()} == {"TRAIN": 256, "HOLDOUT": 192, "QUAL": 4}
    assert set(Counter((row["table_id"], row["focus"]) for row in small).values()) == {4}
    assert set(Counter((row["table_id"], row["focus"]) for row in plan["TRAIN"]).values()) == {16}
    assert set(
        Counter(
            (row["table_id"], row["focus"], row["round_band"]) for row in plan["HOLDOUT"]
        ).values()
    ) == {4}
    plan["TRAIN"][0], plan["TRAIN"][64] = plan["TRAIN"][64], plan["TRAIN"][0]
    with pytest.raises(Refused, match="small-set nesting"):
        evaluation.audit_plan(plan)


def test_scale_result_and_ppo_reference_are_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evaluation, "BOOTSTRAP_DRAWS", 25)
    rows = []
    for case in evaluation.make_plan()["HOLDOUT"]:
        different = case["focus"] % 2 == 0
        small, large = 0.0, 0.5 if different else 0.0
        rows.append(
            {
                "table_id": case["table_id"],
                "selected": {"small": 0, "large": 1 if different else 0, "ppo": 2, "old_q": 3},
                "candidate_count": 4 if different else 3,
                "methods": {
                    method: {"rank_reward": score, "tie_share": 0.0, "vp_margin": 0.0}
                    for method, score in (
                        ("small", small),
                        ("large", large),
                        ("ppo", 0.75),
                        ("old_q", 0.0),
                    )
                },
            }
        )
    result = evaluation.summarize({"seal_sha256": "a" * 64}, rows)
    assert result["primary"]["roots"] == 192
    assert result["primary"]["mean"] == 0.25
    assert result["same_choice_rate"] == 0.5
    assert result["scale_gain_supported"] is True
    assert result["practical_ppo_gain_supported"] is False
