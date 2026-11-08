"""Keep native stale bytes on adoption; retire closed plans on rejection only."""

import pytest
from scripts.e6_student_intent import boundary, produce, settle, validate


def test_role_boundary_records_closure_without_cleaning_native_vm():
    owner = produce("chosen", "settler", (1, 0, 3))
    assert not boundary(owner, (1, 0, 3))["closed"]
    closed = boundary(owner, (1, 1, 17))
    assert closed["closed"] and not owner["closed"]
    kept, clear = settle(closed, True, "choose_role", "choose_role", False, False)
    assert kept["closed"] and not clear
    kept, clear = settle(closed, False, "choose_role", "choose_role", False, False)
    assert kept is None and clear


def test_intermediate_rejection_keeps_live_plan_but_skipped_consumer_retires_it():
    owner = produce("chosen", "settler", (1, 0, 3))
    kept, clear = settle(owner, False, "hacienda_option", "pass_optional_action", False, False)
    assert kept == owner and not clear
    kept, clear = settle(owner, False, "hacienda_option", "use_hacienda", False, True)
    assert kept is None and clear
    kept, clear = settle(owner, True, "hacienda_option", "use_hacienda", False, True)
    assert kept["closed"] and not clear


def test_early_returning_native_consumer_can_keep_bytes_but_opportunity_is_closed():
    owner = produce("chosen", "builder", (1, 0, 3))
    kept, clear = settle(
        owner, True, "choose_building_or_pass", "pass_optional_action", False, False
    )
    assert kept["closed"] and not clear
    kept, clear = settle(kept, False, "storage_plan", "submit_storage_plan", False, False)
    assert kept is None and clear
    with pytest.raises(ValueError):
        validate({"uid": "missing provenance"})
