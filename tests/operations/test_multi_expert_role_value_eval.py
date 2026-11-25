from __future__ import annotations

import hashlib
import time
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

import pytest
from experiment_ops.core import Deadline, Refused, encoded, publish
from f21_lr_retention.storage import commit
from finite_search import multi_expert_role_value_eval as evaluation
from finite_search.midterm_role_q_collect import ROUND_TARGETS, _opponents
from finite_search.public import PublicMemory, SearchContext

from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl.env import PuertoRicoEnv


def _root(case: evaluation.Row) -> evaluation.Row:
    env = PuertoRicoEnv()
    for seed in range(40):
        observation, _ = env.reset(seed=seed)
        if env.agent_selection == case["focus"]:
            break
    else:
        raise AssertionError("fixture does not include the requested seat")
    features = {key: value.tolist() for key, value in observation.items()}
    round_number = ROUND_TARGETS[case["round_band"]]
    features["global_features"][0] = round_number
    memory = PublicMemory(env.observe_structured(0))
    context = asdict(SearchContext.capture(memory, tuple(features["action_mask"]), "choose_role"))
    context["visible"]["round"] = round_number
    return {
        **{key: value for key, value in case.items() if key != "source_seed"},
        "context": context,
        "observation": features,
        "legal_actions": list(range(7)),
    }


def _scores() -> evaluation.Row:
    return {
        "ppo": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "e6_direct": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "expert_direct": [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "v1_q": [0.0] * 7,
    }


def _batch(case: evaluation.Row, root: evaluation.Row, repeat: int) -> evaluation.Row:
    focus = case["focus"]
    opponents = [seat for seat in range(4) if seat != focus]
    labels = []
    for action in root["legal_actions"]:
        order = [focus, *opponents] if action == 2 else [*opponents, focus]
        labels.append(
            {
                "action_id": action,
                "role": FOUR_PLAYER_ROLES[action].value,
                "root_id": case["root_id"],
                "replicate": repeat,
                "ranking_groups": [[seat] for seat in order],
                "final_scores": {str(seat): 4 - index for index, seat in enumerate(order)},
                "end_conditions": ["fixture"],
                "actions": [[focus, action]],
                "state_hash": "a" * 64,
                "rank_reward": 1.0 if action == 2 else -1.0,
                "vp_margin": 1.0 if action == 2 else -3.0,
                "tie_share": 1.0 if action == 2 else 0.0,
            }
        )
    policy_seed = evaluation.label_seed(case, repeat, "opponents")
    return {
        "root_id": case["root_id"],
        "replicate": repeat,
        "world_seed": evaluation.label_seed(case, repeat, "world"),
        "world_hash": "d" * 64,
        "opponent_stream": policy_seed,
        "opponents": _opponents(case["table_id"], focus, case["rotation"], policy_seed),
        "blind_sha256": hashlib.sha256(encoded(root)).hexdigest(),
        "labels": labels,
    }


def _make_seal() -> tuple[list[evaluation.Row], dict[str, evaluation.Row], evaluation.Row]:
    cases = evaluation.make_split(train_per_table=12)["HOLDOUT"]
    roots = {case["root_id"]: _root(case) for case in cases}
    rows = [
        evaluation.prediction_row(
            root,
            _scores(),
            {
                "all_roles_matched": lambda _obs, _actions: [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0],
            },
        )
        for root in roots.values()
    ]
    seal = evaluation.seal_predictions(
        cases,
        rows,
        design_sha256="a" * 64,
        identities={name: "c" * 64 for name in (*evaluation.FROZEN_BASELINES, "all_roles_matched")},
        primary_contrasts=[("all_roles_matched", "ppo")],
    )
    return cases, roots, seal


def test_matched_allocation_requires_equal_unique_usage() -> None:
    cases = evaluation.make_split(train_per_table=24)
    assert [len(cases[key]) for key in ("TRAIN", "HOLDOUT", "QUAL")] == [96, 96, 4]
    assert len({row["source_seed"] for rows in cases.values() for row in rows}) == 196
    legal = {"one": [0, 1, 2, 3]}
    nominees = {"one": {"ppo": 0, "e6_direct": 0, "expert_direct": 1}}
    allocation = {
        "e6_only": {"one": [[0, rep] for rep in range(4)]},
        "multi_teacher": {"one": [[action, rep] for action in (0, 1) for rep in range(2)]},
        "all_roles_matched": {"one": [[action, 0] for action in range(4)]},
        "all_roles_full": {"one": [[action, rep] for action in range(4) for rep in range(4)]},
    }
    receipt = evaluation.audit_training_budget(
        legal, nominees, allocation, samples_per_root=4, generated_repeats=4
    )
    assert receipt["terminal_labels"] == {
        "e6_only": 4,
        "multi_teacher": 4,
        "all_roles_matched": 4,
        "all_roles_full": 16,
    }
    allocation["all_roles_matched"]["one"][3] = [0, 1]
    with pytest.raises(Refused, match="budget or action coverage"):
        evaluation.audit_training_budget(
            legal, nominees, allocation, samples_per_root=4, generated_repeats=4
        )


def test_fit_plan_audit_counts_distinct_labels_separately_from_pairs() -> None:
    legal = [0, 1, 2, 3]
    masks = {
        "e6_only": [[rep, 0, 1] for rep in range(4)],
        "multi_teacher": [[0, 0, 1], [1, 0, 2], [2, 1, 2], [3, 0, 1]],
        "all_roles_matched": [[0, 0, 1], [1, 1, 2], [2, 2, 3], [3, 0, 3]],
        "all_roles_full": [[rep, *pair] for rep in range(4) for pair in combinations(legal, 2)],
    }
    plan = {
        "complement": "E1973",
        "matched_labels_per_root": 8,
        "excluded_ppo_e6_agree": [],
        "rows": [{"root_id": "train", "legal_actions": legal, "repeat_count": 4, "masks": masks}],
        "coverage": {
            arm: {
                "distinct_action_repeat_labels": 16 if arm == "all_roles_full" else 8,
                "paired_targets": len(mask),
            }
            for arm, mask in masks.items()
        },
    }
    source = [
        {
            "blind": {"root_id": "train", "split": "TRAIN", "legal_actions": legal},
            "proposals": {"ppo": 0, "E6": 1, "E1973": 2},
            "repeats": 4,
        }
    ]
    check = evaluation.audit_training_plan(plan, source)
    assert check["terminal_labels"]["all_roles_full"] == 16
    plan["coverage"]["all_roles_full"]["distinct_action_repeat_labels"] = 24
    with pytest.raises(Refused, match="reported training coverage"):
        evaluation.audit_training_plan(plan, source)


def test_holdout_recovers_unproposed_best_and_refuses_changed_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(evaluation, "BOOTSTRAP_DRAWS", 25)
    cases, roots, seal = _make_seal()

    def read_root(case: evaluation.Row) -> evaluation.Row:
        return roots[case["root_id"]]

    def read_repeat(case: evaluation.Row, repeat: int) -> evaluation.Row:
        return _batch(case, read_root(case), repeat)

    result = evaluation.evaluate_holdout(
        seal,
        cases,
        design_sha256="a" * 64,
        read_root=read_root,
        read_repeat=read_repeat,
    )
    assert result["all_best_unproposed"]["roots"] == 96
    assert result["overall"]["stability_4plus4"]["concordance"] == 1.0
    assert result["overall"]["methods"]["all_roles_matched"]["rank_reward"] == 1.0
    assert result["paired_differences"]["all_roles_matched_minus_ppo"]["rank_reward"][
        "interval"
    ] == [2.0, 2.0]
    case = cases[0]
    batch = read_repeat(case, 0)
    batch["labels"][2]["rank_reward"] = -1
    with pytest.raises(Refused, match="terminal metrics"):
        evaluation.verify_label_batch(case, read_root(case), batch, 0)
    corrupt = {**seal, "seal_sha256": "f" * 64}
    with pytest.raises(Refused, match="prediction seal"):
        evaluation.evaluate_holdout(
            corrupt,
            cases,
            design_sha256="a" * 64,
            read_root=read_root,
            read_repeat=read_repeat,
        )


def test_admission_checks_two_copies_and_rejects_preexisting_holdout_truth(tmp_path: Path) -> None:
    cases, _, seal = _make_seal()
    primary = tmp_path / "primary"
    backup = tmp_path / "backup"
    manifest = {"primary": str(primary), "backup": str(backup), "binding": "e" * 64}
    key = "holdout-predictions"
    data = primary / "main" / key / "data.json"
    publish(data, seal)
    commit(manifest, data.parent, {"data.json": data}, {"key": key}, Deadline(time.time() + 30, 30))
    attempt = evaluation.first_holdout_attempt(
        manifest, cases, design_sha256="a" * 64, seal_key=key
    )
    assert attempt["seal_sha256"] == seal["seal_sha256"]
    publish(backup / "main/label-runs/HOLDOUT/unregistered/0/data.json", {})
    with pytest.raises(Refused, match="before the first admitted"):
        evaluation.first_holdout_attempt(manifest, cases, design_sha256="a" * 64, seal_key=key)
