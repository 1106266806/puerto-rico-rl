"""Resource recovery classification and original-limit admission checks."""

import pytest
from scripts.generalist_resource_wait import pressure_cause, ready, start_headroom

GIB = 2**30


def test_observed_peak_plus_original_reserve():
    assert start_headroom(int(4.96865 * GIB)) == 11 * GIB
    assert not ready(11 * GIB - 1, {"C": 20 * GIB, "D": 40 * GIB, "F": 20 * GIB}, 11 * GIB)
    assert ready(11 * GIB, {"C": 20 * GIB, "D": 40 * GIB, "F": 20 * GIB}, 11 * GIB)


def test_external_pressure_not_tree_overflow():
    failure = dict(
        status="FAIL",
        errors=["MemoryError('full native Job tree resource trip')"],
        maximum_tree_rss=5 * GIB,
        minimum_system_free=6 * GIB - 1,
    )
    assert pressure_cause(failure) == "external_system_memory_pressure"
    with pytest.raises(ValueError):
        pressure_cause({**failure, "maximum_tree_rss": 6 * GIB + 1})
    with pytest.raises(ValueError):
        pressure_cause({**failure, "minimum_system_free": 6 * GIB})
