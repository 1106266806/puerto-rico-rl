from __future__ import annotations

from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    candidate_input_width,
)
from puerto_rico.rl.stage_f11 import (
    F11_ARMS,
    F11_MILESTONES,
    F11_PARENT_GLOBAL_STEP,
    F11_PARENT_SHA256,
    f11_seed_for,
    make_f11_contract,
    validate_f11_contract,
)


def test_f11_contract_is_authorized_and_step_matched() -> None:
    contract = make_f11_contract()
    validation = validate_f11_contract(contract)
    assert validation["status"] == "PASS"
    assert tuple(contract["training"]["order"]) == F11_ARMS
    assert tuple(contract["training"]["milestones"]) == F11_MILESTONES
    assert contract["parent"]["global_step"] == F11_PARENT_GLOBAL_STEP
    assert contract["parent"]["sha256"] == F11_PARENT_SHA256


def test_f11_candidate_widths_and_seed_namespace_are_frozen() -> None:
    arms = make_f11_contract()["arms"]
    assert arms["A_V2"]["input_width"] == 447
    assert arms["B_C11"]["candidate_id"] == C11_CANDIDATE_ID
    assert arms["B_C11"]["input_width"] == candidate_input_width(C11_CANDIDATE_ID)
    assert arms["C_C9"]["candidate_id"] == C9_CANDIDATE_ID
    assert arms["C_C9"]["input_width"] == candidate_input_width(C9_CANDIDATE_ID)
    first = f11_seed_for("F10_TRAIN_PAIRED", 0)
    second = f11_seed_for("F10_TRAIN_PAIRED", 1)
    assert first == 130_000_000
    assert second - first == 1_000_003
