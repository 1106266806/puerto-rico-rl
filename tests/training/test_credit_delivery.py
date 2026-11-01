"""The only set exception is the explicitly preserved uncommitted negative fixture."""

import pytest
from scripts.credit_delivery import ORPHAN, check_difference


def test_exact_declared_fault_fixture_is_the_only_exception() -> None:
    check_difference({"normal", ORPHAN}, {"normal"})


@pytest.mark.parametrize(
    "a,b",
    [
        ({"normal", ORPHAN, "new_missing"}, {"normal"}),
        ({"normal", ORPHAN}, {"normal", "unexpected_backup"}),
        ({"normal"}, {"normal"}),
    ],
)
def test_unknown_missing_or_changed_fixture_layout_refused(a: set[str], b: set[str]) -> None:
    with pytest.raises(ValueError):
        check_difference(a, b)
