"""Resume a verified committed prefix once; keep complete-snapshot requirements intact."""

import pytest
from scripts.role_value_production import initial_todo
from scripts.role_value_resume import remaining


def test_adopted_prefix_is_not_budgeted_or_counted_twice():
    todo = initial_todo()
    adopted = dict(a=dict(kind="collect", table="T1"), b=dict(kind="branches", table="T1"))
    r = remaining(todo, adopted, set())
    assert (r["collect"]["T1"], r["branches"]["T1"]) == (7, 31)
    todo["collect"]["T1"] -= 1
    assert remaining(todo, adopted, {"a"}) == r
    todo["branches"]["T1"] -= 1
    assert remaining(todo, adopted, {"a", "b"}) == r
    assert todo["training"] == 6 and sum(todo["evaluation"].values()) == 432


def test_negative_resume_counter_refused():
    todo = initial_todo()
    todo["collect"]["T1"] = 0
    with pytest.raises(ValueError, match="twice"):
        remaining(todo, {"a": dict(kind="collect", table="T1")}, set())
