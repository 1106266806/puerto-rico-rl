from __future__ import annotations

from scripts import diagnose_stage_f16 as diagnostics


def _role_model(top_role: str) -> dict[str, object]:
    roles = {
        role: {
            "action_id": diagnostics.ROLE_ACTIONS[role],
            "available": True,
            "masked_logit": 0.0,
            "probability": 1.0 / len(diagnostics.ROLE_NAMES),
            "rank": index + 1,
            "top_role_indicator": int(role == top_role),
        }
        for index, role in enumerate(diagnostics.ROLE_NAMES)
    }
    roles[top_role]["probability"] = 0.8
    roles[top_role]["rank"] = 1
    return {
        "top_action": diagnostics.ROLE_ACTIONS[top_role],
        "top_role": top_role,
        "top_probability": 0.8,
        "top_two_gap": 0.6,
        "entropy": 0.5,
        "value": 0.0,
        "roles": roles,
    }


def _role_row(vanilla: str, g1: str, index: int) -> dict[str, object]:
    features = {name: float(index) for name in diagnostics.FEATURE_NAMES}
    return {
        "state_id": f"test:{index}",
        "learner_seat": index % 4,
        "actor": index % 4,
        "round": 1,
        "round_bucket": "early_1_3",
        "public_features": features,
        "public_state": {
            "governor_relation": {
                "is_governor": False,
                "distance": 1,
                "next_round_actor_is_governor": False,
            }
        },
        "models": {
            model: _role_model(
                vanilla if model == "VANILLA" else g1 if model == "G1" else "builder"
            )
            for model in diagnostics.CONTROLLED_MODELS
        },
    }


def test_f16_round_bucket_boundaries_are_stable() -> None:
    assert diagnostics._round_bucket(1) == "early_1_3"
    assert diagnostics._round_bucket(3) == "early_1_3"
    assert diagnostics._round_bucket(4) == "mid_4_6"
    assert diagnostics._round_bucket(6) == "mid_4_6"
    assert diagnostics._round_bucket(7) == "late_7_plus"


def test_f16_public_information_filter_rejects_hidden_fields() -> None:
    assert diagnostics._public_info_violations({"own_vp_visible": 4}) == []
    violations = diagnostics._public_info_violations(
        {"players": [{"secret_vp": 8}], "debug": {"plantation_deck": ["corn"]}}
    )
    assert violations == ["root.players[0].secret_vp", "root.debug.plantation_deck"]


def test_f16_confusion_matrix_preserves_direction() -> None:
    rows = [_role_row("mayor", "builder", 0), _role_row("builder", "builder", 1)]
    result = diagnostics._confusion(rows, "VANILLA", "G1")
    assert result["matrix"]["mayor"]["builder"] == 1
    assert result["matrix"]["builder"]["builder"] == 1


def test_f16_public_classifier_is_deterministic_and_interpretable() -> None:
    rows = []
    for index in range(12):
        rows.append(_role_row("settler", "builder", index))
        rows.append(_role_row("mayor", "prospector", index + 100))
    first = diagnostics._diagnostic_logistic(rows)
    second = diagnostics._diagnostic_logistic(rows)
    assert first == second
    assert first["status"] == "PASS"
    assert first["balanced_accuracy"]["n"] == 5
    assert first["top_coefficients"]


def test_f16_f15_role_signal_reproduction_is_protected() -> None:
    result = diagnostics._f15_reproduction()
    assert result["status"] == "PASS"
    assert result["m3_g1_vs_vanilla_top1_mismatch"] == 0.534
    assert result["role_states"] == 431
