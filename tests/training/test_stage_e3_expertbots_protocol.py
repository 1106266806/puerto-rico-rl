"""Stage E.3 Expert Bot v3 and retention-protocol contract tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_bots import (
    GenericStrongPlayBot,
    HaciendaHospiceExpansionBotV3,
    QuarryBuildingBotV3,
    SingleLuxuryDiversifiedBotV3,
)
from puerto_rico.bots.expert_tactics import (
    CAPTAIN_DENIAL,
    ENDGAME_ACCELERATION,
    ENDGAME_DELAY,
    MAYOR_COLONIST_SWING,
    OPPONENT_THREAT,
    TRADE_LOCK,
    SharedTacticalLayer,
)
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.expert_v3 import (
    CALIBRATION_SUITES,
    EXPERT_BOT_LABELS,
    calibration_assignments,
    expert_pool_v3_manifest,
    validate_expert_pool_v3_registry,
)
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_e3_protocol import (
    CURRICULUM_BUCKETS,
    curriculum_bucket_assignments,
    evaluate_behavior_guards,
    run_protocol_dry_run,
    select_checkpoint_two_layer,
    validate_opponent_registry,
    validate_seed_manifests,
)


def _observation(seed: int = 62001) -> dict[str, Any]:
    state = new_game(seed=seed)
    return {key: value.copy() for key, value in policy_observation(state, state.governor).items()}


def _decision(kind: DecisionKind, *, role: Role | None = None) -> DecisionRequest:
    return DecisionRequest(actor=0, kind=kind, round_index=1, role=role, context={})


def test_t01_to_t06_are_named_and_conditional() -> None:
    observation = _observation()
    tendencies = GenericStrongPlayBot.tendencies
    decision = _decision(DecisionKind.CHOOSE_ROLE)
    action_id = ActionCodec.encode(ChooseRole(Role.CAPTAIN))
    components = SharedTacticalLayer.action_breakdown(observation, decision, action_id, tendencies)
    assert set(components) == {
        TRADE_LOCK,
        CAPTAIN_DENIAL,
        MAYOR_COLONIST_SWING,
        ENDGAME_ACCELERATION,
        ENDGAME_DELAY,
        OPPONENT_THREAT,
    }
    assert all(value >= 0.0 for value in components.values())


def test_v3_registry_and_track_a_isolation() -> None:
    assert validate_expert_pool_v3_registry()["status"] == "PASS"
    manifest = expert_pool_v3_manifest()
    assert manifest["formal_training_enabled"] is False
    assert manifest["track_a_opponent_pool_enabled"] is False
    assert tuple(manifest["labels"]) == EXPERT_BOT_LABELS
    assert validate_opponent_registry(pool_ready=True)["expert_bots_in_track_a"] is False


def test_v3_bots_expose_distinct_plans_and_score_generic_fallback() -> None:
    observation = _observation()
    state = new_game(seed=62002)
    assert state.pending_decision is not None
    mask = ActionCodec.legal_action_mask(state, state.pending_decision)
    bot = GenericStrongPlayBot()
    selected = bot.act(observation, state.pending_decision, mask)
    assert mask[selected]
    assert set(bot.last_explanation["generic_components"]) >= {
        "immediate_economic_value",
        "expected_vp_value",
        "future_economic_value",
        "strategy_synergy",
        "opponent_denial",
        "future_flexibility",
        "worker_efficiency",
        "role_opportunity_cost",
        "resource_waste",
        "endgame_value",
        "game_pace",
        "opponent_threat",
    }
    assert (
        len(
            {
                SingleLuxuryDiversifiedBotV3.primary_plan,
                QuarryBuildingBotV3.primary_plan,
                HaciendaHospiceExpansionBotV3.primary_plan,
            }
        )
        == 3
    )


def test_v3_marginal_and_large_building_values_are_dynamic() -> None:
    observation = _observation(62004)
    generic = GenericStrongPlayBot()
    opening_money_value = generic.money_marginal_value(observation)
    observation["global_features"][0] = 11
    late_money_value = generic.money_marginal_value(observation)
    assert late_money_value < opening_money_value

    observation["player_goods"][0, 0] = 2
    role_decision = _decision(DecisionKind.CHOOSE_ROLE)
    captain_id = ActionCodec.encode(ChooseRole(Role.CAPTAIN))
    assert generic.vp_conversion_value(observation, role_decision, captain_id) > 0.0

    quarry_bot = QuarryBuildingBotV3()
    residence_before = quarry_bot.large_building_expected_vp(observation, BuildingKind.RESIDENCE)
    corn_index = list(PlantationType).index(PlantationType.CORN)
    observation["island"][0, corn_index, 0] = 8
    residence_after = quarry_bot.large_building_expected_vp(observation, BuildingKind.RESIDENCE)
    assert residence_after > residence_before

    hhe = HaciendaHospiceExpansionBotV3()
    fortress_before = hhe._score_violet_building(observation, BuildingKind.FORTRESS)
    observation["players"][0, 11] = 8
    fortress_after = hhe._score_violet_building(observation, BuildingKind.FORTRESS)
    assert fortress_after > fortress_before


def test_v3_hidden_information_and_determinism_contract() -> None:
    state = new_game(seed=62003)
    assert state.pending_decision is not None
    decision = state.pending_decision
    first_observation = policy_observation(state, state.governor)
    mask = ActionCodec.legal_action_mask(state, decision)
    bot = HaciendaHospiceExpansionBotV3()
    first = bot.act(first_observation, decision, mask)
    state.players[(state.governor + 1) % 4].secret_vp = 91
    state.plantation_deck.reverse()
    second_observation = policy_observation(state, state.governor)
    assert all(
        (first_observation[key] == second_observation[key]).all() for key in first_observation
    )
    assert first == bot.act(second_observation, decision, mask)


def test_required_calibration_suites_and_seeds_are_disjoint() -> None:
    assert set(CALIBRATION_SUITES) == {
        "sld_vs_rrr",
        "sld_vs_sss",
        "qb_vs_rrr",
        "qb_vs_sss",
        "hhe_vs_rrr",
        "hhe_vs_sss",
        "sld_qb_hhe_r",
        "sld_qb_hhe_s",
        "sld_qb_hhe_d0",
    }
    assert len(calibration_assignments("sld_vs_rrr")) == 24
    assert len(calibration_assignments("sld_vs_sss")) == 4
    assert validate_seed_manifests()["status"] == "PASS"


def test_future_expert_bucket_requires_pool_ready_and_is_balanced() -> None:
    for bucket in CURRICULUM_BUCKETS:
        if bucket == "HUMAN_EXPERT_STYLES":
            try:
                curriculum_bucket_assignments(bucket)
            except ValueError:
                pass
            else:
                raise AssertionError("expert bucket must be gated before pool readiness")
        assignments = curriculum_bucket_assignments(bucket, pool_ready=True)
        assert assignments
        for label in set(CURRICULUM_BUCKETS[bucket]):
            counts = [
                sum(assignment[seat] == label for assignment in assignments) for seat in range(4)
            ]
            assert len(set(counts)) == 1


def test_behavior_guard_and_two_layer_checkpoint_selection() -> None:
    guards = evaluate_behavior_guards(
        {
            "sss_non_collapse": True,
            "random_historical_retention": True,
            "illegal_actions": 0,
            "determinism_pass": True,
            "recovery_pass": True,
            "conversion_rate": 1.0,
            "capacity_efficiency": 1.0,
            "pace_score": 1.0,
        },
        {"conversion_rate": 1.0, "capacity_efficiency": 1.0, "pace_score": 1.0},
    )
    assert guards["status"] == "PASS"
    selection = select_checkpoint_two_layer(
        [
            {
                "id": "best",
                "global_step": 12,
                "hard_gate": {"behavior": True},
                "strength_score": 0.7,
            },
            {
                "id": "latest",
                "global_step": 13,
                "hard_gate": {"behavior": False},
                "strength_score": 0.9,
            },
        ],
        latest_id="latest",
    )
    assert selection["status"] == "PASS"
    assert selection["selected"]["id"] == "best"
    assert selection["selected_is_latest"] is False


def test_protocol_dry_run_and_gitignore_contract() -> None:
    result = run_protocol_dry_run()
    assert result["status"] == "PASS"
    assert result["training_started"] is False
    assert result["checkpoint_written"] is False
    assert "runs/" in Path(".gitignore").read_text(encoding="utf-8")
