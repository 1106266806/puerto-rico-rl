import pytest
from scripts import e6_midterm_continue as midterm


def proof():
    return {
        "status": "PASS_SALVAGED_PREFIX",
        "scientific_status": "INCOMPLETE_STOPPED_UNSEALED",
        "manifest": midterm.MANIFEST,
        "freeze": midterm.FREEZE,
        "dispatch_allowed": False,
        "exit_proof": {"status": "PASS", "survivors": []},
        "counts": {"continuation": 172, "evaluation": 0, "qualification": 60, "fit": 0, "test": 0},
        "qualified_pair_indices": list(midterm.label_schedule())[:86],
    }


def test_prefix_and_next_unit_remain_fixed():
    cases = list(midterm.label_schedule())
    assert len(cases) == len(set(cases)) == 2304
    assert cases[86] == (14, 4)
    assert len(midterm.inherited_tickets(proof())) == 86


def test_rejects_live_owner_or_shifted_prefix():
    value = proof()
    value["exit_proof"]["survivors"] = [1]
    with pytest.raises(ValueError, match="shutdown"):
        midterm.inherited_tickets(value)
    value = proof()
    value["qualified_pair_indices"][-1] = (14, 4)
    with pytest.raises(ValueError, match="prefix"):
        midterm.inherited_tickets(value)
