from __future__ import annotations

from collections import Counter

import pytest
from experiment_ops.core import Refused
from finite_search import midterm_role_override_eval as evaluation
from finite_search.midterm_role_q_eval import make_split as prior_split
from finite_search.multi_expert_role_value_eval import make_split as multi_split


def _crossfit() -> tuple[list[evaluation.Row], list[evaluation.Row], list[evaluation.Row]]:
    sources = {row["root_id"]: row for row in evaluation.training_sources()}
    folds = evaluation.make_folds()
    fits, oof = [], []
    for group in folds:
        fold = group["fold"]
        digest = str(fold) * 64
        fits.append(
            {"fold": fold, "fit_root_ids": group["training_root_ids"], "model_sha256": digest}
        )
        for index, root in enumerate(group["validation_root_ids"]):
            oof.append(
                {
                    "root_id": root,
                    "table_id": sources[root]["table_id"],
                    "fold": fold,
                    "model_sha256": digest,
                    "ppo": 0,
                    "full_q": 1,
                    "gap": 0.01 * (index + 1),
                    "reward_delta": -0.25 if index < 12 else 0.5,
                }
            )
    return folds, fits, oof


def test_new_sources_and_crossfit_exclude_prior_holdouts() -> None:
    holdout = evaluation.make_cases("HOLDOUT")
    quals = evaluation.make_cases("QUAL")
    seeds = {row["source_seed"] for row in holdout + quals}
    prior = {row["source_seed"] for row in prior_split() + prior_split(qualification=True)}
    prior |= {r["source_seed"] for group in multi_split(train_per_table=12).values() for r in group}
    assert len(seeds) == 148 and not seeds & prior
    assert set(Counter((r["table_id"], r["round_band"], r["focus"]) for r in holdout).values()) == {
        3
    }
    groups, fits, oof = _crossfit()
    evaluation.audit_crossfit(groups, fits, oof)
    fits[0]["fit_root_ids"] = [*fits[0]["fit_root_ids"], groups[0]["validation_root_ids"][0]]
    with pytest.raises(Refused, match="validation, non-TRAIN or duplicate"):
        evaluation.audit_crossfit(groups, fits, oof)


def test_gate_selects_real_out_of_fold_gains_and_excludes_non_training_sources() -> None:
    _, _, rows = _crossfit()
    gate = evaluation.calibrate_threshold(rows)
    assert gate["mode"] == "threshold"
    assert gate["chosen"]["change_rate"] == 0.5
    assert gate["chosen"]["mean_reward_gain"] == 0.25
    rows[0]["root_id"] = evaluation.make_cases("HOLDOUT")[0]["root_id"]
    with pytest.raises(Refused, match="TRAIN source inventory"):
        evaluation.calibrate_threshold(rows)


def test_primary_counts_retained_choices_as_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evaluation, "BOOTSTRAP_DRAWS", 25)
    rows = []
    for case in evaluation.make_cases("HOLDOUT"):
        modified = case["focus"] == 0
        rows.append(
            {
                "table_id": case["table_id"],
                "modified": modified,
                "candidate_count": 2,
                "split_half": {"non_tied_agreement": 1.0},
                "methods": {
                    "ppo": {"rank_reward": 0.0, "vp_margin": 0.0},
                    "full_q": {"rank_reward": 0.5, "vp_margin": 4.0},
                    "override": {
                        "rank_reward": 0.5 if modified else 0.0,
                        "vp_margin": 4.0 if modified else 0.0,
                    },
                },
            }
        )
    result = evaluation.summarize({"seal_sha256": "a" * 64}, rows)
    assert result["roots"] == 144
    assert result["override_rate"] == 0.25
    assert result["primary_override_minus_ppo"]["mean"] == 0.125
    assert result["modified_subset_override_minus_ppo"]["mean"] == 0.5
    assert result["auxiliary_override_minus_full_q"]["mean"] == -0.375
    assert result["continuations"] == 2304
