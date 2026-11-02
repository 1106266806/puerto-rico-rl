"""Every fixed table and known slow stratum must remain in the risk budget."""

import copy

from scripts import role_value_ops as ops
from scripts.role_value_production import initial_todo, risk_seconds


def profile():
    return dict(
        collect=dict.fromkeys(ops.TABLES, 10.0),
        branches={t: 100.0 if t == "T5" else 20.0 for t in ops.TABLES},
        evaluation=dict.fromkeys(ops.TABLES, 10.0),
        train=25.0,
    )


def test_full_risk_uses_worst_cost_in_each_complete_stratum():
    p, todo = profile(), initial_todo()
    raw = 6 * 8 * 10 + (5 * 32 * 20 + 32 * 100) + 6 * 72 * 10 + 6 * 25 + 1200
    assert risk_seconds(p, todo) == 1.5 * raw + 3600
    assert sum(todo["collect"].values()) * 4 == 192
    assert sum(todo["branches"].values()) == 192
    assert sum(todo["evaluation"].values()) * 4 == 1728


def test_slower_observation_can_only_raise_remaining_risk():
    p, todo = profile(), initial_todo()
    before = risk_seconds(p, todo)
    p["branches"]["T5"] = 200.0
    assert risk_seconds(p, todo) > before
    after = copy.deepcopy(todo)
    after["branches"]["T5"] -= 1
    assert risk_seconds(p, after) == risk_seconds(p, todo) - 1.5 * 200
