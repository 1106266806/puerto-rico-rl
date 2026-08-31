"""Fast contract tests for the Stage F.5 attribution diagnostics."""

from __future__ import annotations

from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import public_observation_digest
from puerto_rico.rl.stage_f5 import (
    ERROR_CATEGORIES,
    F5_CONTROL_ECOLOGIES,
    F5_LEARNER_IDS,
    F5_MAIN_ECOLOGIES,
    annotate_credit_delays,
    build_root_cause_ranking,
    classify_error,
    clustered_bootstrap_ci,
    decision_role_level,
    game_stage,
    make_public_record,
    observation_sufficiency_matrix,
    public_observation_audit,
    representation_difficulty,
    validate_public_record,
)


def test_stage_f5_ecology_and_error_taxonomy_contract() -> None:
    assert len(F5_MAIN_ECOLOGIES) == 6
    assert len(F5_CONTROL_ECOLOGIES) == 3
    assert len(ERROR_CATEGORIES) == 12
    assert ERROR_CATEGORIES[-1] == "D12_UNKNOWN_UNATTRIBUTED"


def test_stage_f5_decision_levels_cover_core_decisions() -> None:
    assert decision_role_level(DecisionKind.CHOOSE_ROLE) == "ROLE_SELECTION"
    assert decision_role_level(DecisionKind.CHOOSE_BUILDING_OR_PASS) == "BUILDER_ACTION"
    assert decision_role_level(DecisionKind.COLONIST_ALLOCATION) == "MAYOR_ACTION"
    assert decision_role_level(DecisionKind.CHOOSE_GOOD_OR_PASS) == "TRADER_ACTION"
    assert decision_role_level(DecisionKind.CHOOSE_SHIPMENT) == "CAPTAIN_ACTION"


def test_public_record_replays_and_does_not_materialize_hidden_fields() -> None:
    state = new_game(seed=314159)
    assert game_stage(state) == "EARLY"
    assert state.pending_decision is not None
    env = PuertoRicoEnv()
    env.state = state
    actor = state.pending_decision.actor
    observation = env.observe(actor)
    legal = [index for index, value in enumerate(env.action_mask(actor)) if value]
    first_action = legal[0]
    record = make_public_record(
        state=state,
        observation=observation,
        decision=state.pending_decision,
        legal_action_ids=legal,
        actions={learner: first_action for learner in F5_LEARNER_IDS},
        labels=("E", "D0", "SLD_v3", "QB_v3"),
        ecology="E1_S_OLD_SLD_QB",
        seed=314159,
        permutation_index=0,
        source="UNIT_TEST",
    )
    assert record["observation_digest"] == public_observation_digest(observation)
    assert validate_public_record(record)["status"] == "PASS"
    assert public_observation_audit([record])["status"] == "PASS"
    assert all(key not in record for key in ("secret_vp", "plantation_deck", "rng_state"))
    assert public_observation_audit([{**record, "features": {"rng_state": 1}}])["status"] == "FAIL"


def test_classification_marks_legal_production_pass_as_high_confidence() -> None:
    record = {
        "decision_kind": DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION.value,
        "role_level": "CRAFTSMAN_ACTION",
        "stage": "MID",
        "features": {"timing": {}},
        "actions": {
            "D0": {
                "action_id": 10,
                "semantic_action": {"action_type": "produce_goods"},
            },
            "StageF2_best": {
                "action_id": 11,
                "semantic_action": {"action_type": "pass_optional_action"},
            },
        },
    }
    result = classify_error(record, "StageF2_best")
    assert result["primary"] == ERROR_CATEGORIES[2]
    assert result["confidence"] == "HIGH"
    assert ERROR_CATEGORIES[9] in result["labels"]


def test_clustered_bootstrap_is_repeatable_and_preserves_cluster_grain() -> None:
    values = {"seed-1": [1.0, 2.0], "seed-2": [3.0, 4.0]}
    first = clustered_bootstrap_ci(values, replicates=80, seed=17)
    second = clustered_bootstrap_ci(values, replicates=80, seed=17)
    assert first == second
    assert first is not None
    assert first[0] <= 2.5 <= first[1]


def test_observation_audit_covers_d01_to_d11_and_marks_d10_high_burden() -> None:
    matrix = observation_sufficiency_matrix()
    assert [str(item["error"]).split(" ", 1)[0] for item in matrix] == [
        f"D{index:02d}" for index in range(1, 12)
    ]
    d10 = next(item for item in matrix if str(item["error"]).startswith("D10"))
    assert d10["sufficiency"] == "OBS_MISSING_SIGNAL"
    assert representation_difficulty(str(d10["sufficiency"]), str(d10["error"])) == "HIGH"


def test_root_cause_ranking_joins_observation_audit_by_error_code() -> None:
    category = ERROR_CATEGORIES[9]
    ranking = build_root_cause_ranking(
        [{"candidate": "StageF2_best", "category": category, "frequency": 0.5}],
        {
            "category_effects": {
                "StageF2_best": {
                    category: {
                        "metrics": {
                            "rank": {"value": 0.5},
                            "score_margin": {"value": -2.0, "ci95": [-3.0, -1.0]},
                        }
                    }
                }
            }
        },
        [{"candidate": "StageF2_best", "category": category, "error_lift": 0.1}],
    )
    assert ranking[0]["observation_sufficiency"] == "OBS_MISSING_SIGNAL"


def test_credit_delay_annotation_distinguishes_next_round_and_terminal_only() -> None:
    def event(round_number: int, produced: int) -> dict[str, object]:
        return {
            "round": round_number,
            "produced": produced,
            "sold": 0,
            "shipped": 0,
            "shipping_vp": 0,
            "trading_income": 0,
            "end_conditions": [],
        }

    rows = [
        {
            "state_id": "state-a",
            "continuation_seed": 7,
            "branch": "D0_action",
            "decision_round": 2,
            "round_event_summary": [event(2, 0), event(3, 1)],
        },
        {
            "state_id": "state-a",
            "continuation_seed": 7,
            "branch": "StageF2_best",
            "decision_round": 2,
            "round_event_summary": [event(2, 0), event(3, 2)],
        },
    ]
    annotated = annotate_credit_delays(rows)
    candidate = next(item for item in annotated if item["branch"] == "StageF2_best")
    assert candidate["first_measurable_consequence_round"] == 3
    assert candidate["credit_delay_bucket"] == "1 round"
