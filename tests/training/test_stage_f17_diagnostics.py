from __future__ import annotations

from scripts import diagnose_stage_f17 as diagnostics

from puerto_rico.rl.action_codec import ActionCodec


def _plantation_row(index: int, g1_type: str, g1_action: int) -> dict[str, object]:
    features = {
        name: float(index if name == "offer_sugar_count" else index % 4)
        for name in diagnostics.SETTLER_FEATURE_NAMES
    }
    return {
        "state_id": f"f17-test:{index}",
        "public_features": features,
        "models": {
            "VANILLA": {
                "top_action": 17,
                "top_semantic": {"plantation_type": "sugar"},
            },
            "G1": {
                "top_action": g1_action,
                "top_semantic": {"plantation_type": g1_type},
            },
        },
    }


def test_f17_action_schema_mapping_is_stable() -> None:
    for action_id in diagnostics.MAPPING_IDS:
        assert ActionCodec.encode(ActionCodec.decode(action_id)) == action_id


def test_f17_classifier_uses_semantic_plantation_type_and_is_deterministic() -> None:
    rows = [
        _plantation_row(index, "corn", 19)
        for index in range(10)
    ] + [
        _plantation_row(index + 100, "sugar", 20)
        for index in range(10)
    ]
    concentration = {"vanilla_dominant_type": "sugar"}
    first = diagnostics._classifier(rows, concentration)
    second = diagnostics._classifier(rows, concentration)
    assert first == second
    assert first["status"] == "PASS"
    assert first["positive_states"] == 10
    assert first["negative_states"] == 10
    assert first["balanced_accuracy"]["n"] == 5
    assert first["top_coefficients"]


def test_f17_downstream_coverage_is_explicitly_noncausal() -> None:
    assert "not evidence of zero causal effect" in diagnostics.DOWNSTREAM_COVERAGE_NOTE
