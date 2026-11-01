"""Final inventories reject every unregistered asymmetric file."""

import pytest
from scripts.followup_delivery import expected_equal


def test_exact_replica_sets():
    expected_equal({"model", "log"}, {"log", "model"})
    with pytest.raises(ValueError):
        expected_equal({"model", "orphan"}, {"model"})
    with pytest.raises(ValueError):
        expected_equal({"model"}, {"model", "extra"})
