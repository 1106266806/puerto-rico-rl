"""Complete reachable decision domains and actual mid-micro cold restoration."""

import json
import os
from pathlib import Path

import pytest
from scripts.expert_pool_admission import (
    RESERVED,
    TRAIN,
    cold_restore,
    exercise,
    fixture,
    hidden_invariance,
)

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import DecisionKind


def record(result):
    target = os.environ.get("P0P1_ADMISSION_CASES")
    if target:
        root = Path(target)
        root.mkdir(parents=True, exist_ok=True)
        key = "_".join(str(result[k]) for k in ("fixture", "policy_id", "seat"))
        (root / f"{key}.json").write_text(json.dumps(result, sort_keys=True), encoding="utf-8")


@pytest.mark.parametrize("name", TRAIN + RESERVED)
@pytest.mark.parametrize("seat", range(4))
@pytest.mark.parametrize("scenario", ("hacienda", "university", "bonus", "wharf"))
def test_missing_domains_and_combined_wharf(name, seat, scenario):
    result = exercise(name, scenario, seat)
    assert result["legal"]
    record(result)


@pytest.mark.parametrize("name", TRAIN + RESERVED)
@pytest.mark.parametrize("seat", range(4))
@pytest.mark.parametrize("scenario", ("mayor", "storage"))
def test_mid_micro_cold_restore(name, seat, scenario):
    result = cold_restore(name, scenario, seat)
    assert result["cold_policy_loaded_from_backup"]
    record(result)


@pytest.mark.parametrize("name", TRAIN + RESERVED)
@pytest.mark.parametrize("seat", range(4))
def test_policy_hidden_field_isolation(name, seat):
    result = hidden_invariance(name, seat)
    assert result["hidden_fields_invariant"]
    record({"fixture": "hidden", **result})


@pytest.mark.parametrize("kind", (DecisionKind.WHARF_OPTION, DecisionKind.WHARF_SHIPMENT))
def test_legacy_wharf_decisions_are_not_live_v2_requests(kind):
    env = fixture("role", 0)
    env.state.pending_decision = DecisionRequest(actor=0, kind=kind, round_index=1)
    assert not any(env.action_mask())
    with pytest.raises(ValueError):
        env.step(115)
    record({"fixture": "legacy", "policy_id": kind.value, "seat": 0, "rejected": True})
