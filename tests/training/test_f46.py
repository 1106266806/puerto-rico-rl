"""F46 route equivalence, exact signs, budgets and context boundaries."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from scripts.f46_context import BUDGET_END, COMPUTE_END, SCOPE, require_stage
from scripts.f46_policy import FrozenSource, RoleSplitPolicy, make_conditions, source_pair
from scripts.f46_protocol import formal_budget
from scripts.f46_statistics import compare, independent, paired

from puerto_rico.core.enums import DecisionKind


class Fake:
    def __init__(self, action: Any = 0):
        self.calls = 0
        self.action = action
        self.device = "cpu"
        self.model = SimpleNamespace(training=False, parameters=lambda: [])

    def act(self, *args: Any) -> Any:
        self.calls += 1
        return self.action


def source(name: str, action: Any = 0) -> FrozenSource:
    return FrozenSource(name, "A" * 64, Fake(action))  # type: ignore[arg-type]


@pytest.mark.parametrize("kind", list(DecisionKind))
def test_one_call_and_no_other_source(kind: DecisionKind) -> None:
    h = source("H")
    c = source("s0C")
    p = RoleSplitPolicy(h, c)
    assert p.act({}, SimpleNamespace(kind=kind), (True, False)) == 0
    assert h.policy.calls == (1 if kind is DecisionKind.CHOOSE_ROLE else 0)  # type: ignore[attr-defined]
    assert c.policy.calls == (0 if kind is DecisionKind.CHOOSE_ROLE else 1)  # type: ignore[attr-defined]
    assert p.calls == 1 and sum(p.source_calls.values()) == 1


@pytest.mark.parametrize(
    "condition,pair",
    [("H", ("H", "H")), ("C0", ("s0C", "s0C")), ("HC1", ("H", "s1C")), ("CH2", ("s2C", "H"))],
)
def test_fixed_sources(condition: str, pair: tuple[str, str]) -> None:
    assert source_pair(condition) == pair


@pytest.mark.parametrize("name", ["K0", "HC3", "RandomBot", "E", ""])
def test_unknown_condition_refused(name: str) -> None:
    with pytest.raises(ValueError):
        source_pair(name)


@pytest.mark.parametrize("bad", [-1, 1, True, 0.0])
def test_illegal_return_refused(bad: Any) -> None:
    p = RoleSplitPolicy(source("H", bad), source("H", bad))
    with pytest.raises(ValueError):
        p.act({}, SimpleNamespace(kind=DecisionKind.CHOOSE_ROLE), (True, False))


def test_complete_conditions_and_identity_route() -> None:
    sources = {n: source(n) for n in ("H", "s0C", "s1C", "s2C")}
    p = make_conditions(sources)
    assert len(p) == 10 and p["HC2"].role_source is sources["H"]
    with pytest.raises(ValueError):
        make_conditions({"H": sources["H"]})


def test_exact_cancel_zero_and_independent_weights() -> None:
    rng = np.random.default_rng(33)
    x = np.zeros((3, 32, 4), dtype=np.int64)
    x[:, 0, :] = 1
    x[:, 1, :] = -1
    d = rng.integers(0, 32, (10000, 32))
    r = rng.integers(0, 3, (10000, 3))
    a = paired(x, d, r)
    b = independent(x, d, r)
    assert a["point"] == 0 and a["exact_sign"] == 0 and a["loo_sign_flips"] == 0
    assert compare(a, b)["status"] == "PASS"
    assert sum(v > 0 for v in a["leave_one_seed_out"]) == 1
    assert sum(v < 0 for v in a["leave_one_seed_out"]) == 1
    z = np.zeros_like(x)
    assert paired(z, d, r)["point"] == 0
    assert paired(-z, d, r)["loo_sign_flips"] == 0
    perm = np.arange(31, -1, -1)
    inv = np.argsort(perm)
    p = paired(x[:, perm, ::-1], inv[d], r)
    assert p["point"] == a["point"] and p["descriptive_95_ci"] == a["descriptive_95_ci"]


def test_nonzero_loo_boundary_and_error_path() -> None:
    d = np.zeros((10000, 32), dtype=np.int64)
    r = np.zeros((10000, 3), dtype=np.int64)
    x = np.zeros((3, 32, 4), dtype=np.int64)
    x[:, 0] = 2
    x[:, 1] = -1
    assert paired(x, d, r)["loo_sign_flips"] == 1
    with pytest.raises(ValueError, match=r"root.a\[0\].*expected=1.*actual=2.*error=1"):
        compare({"a": [1]}, {"a": [2]})


def test_one_budget_and_scope() -> None:
    b = formal_budget(BUDGET_END - 1, 1, 1, 6000)
    assert b["required_seconds"] == 25500 and b["fits"]
    assert not formal_budget(BUDGET_END + 1, 1, 1, 6000)["fits"]
    assert formal_budget(COMPUTE_END - 25500, 1, 1, 6000)["required_seconds"] == 25500
    for stage in ("PILOT", "TRAIN", "FORMAL_TRAINING", "CONFIRM"):
        with pytest.raises(ValueError):
            require_stage(SCOPE, stage)


def test_route_trace_keeps_middle_roles() -> None:
    from scripts.f46_trace import RoleCompleteSampler

    s = RoleCompleteSampler()
    for i in range(12):
        s.add("choose_role", i, np.zeros(3), (True,))
    assert len(s.finish()) == 12


@pytest.mark.parametrize(
    "field,value",
    [
        ("seed", 1),
        ("seed_index", True),
        ("focal_seats", [False, 1, 2, 3]),
        ("model_id", "CH9"),
        ("scope", "OLD_PROTOCOL"),
        ("model_binding", {}),
    ],
)
def test_bad_task_identity_refused(field: str, value: Any) -> None:
    from scripts.f46_evaluation import make_tasks, validate_task_set

    tasks = make_tasks("CAL")
    index = next(i for i, s in enumerate(tasks) if s["seed_index"] == 1)
    tasks[index] = {**tasks[index], field: value}
    with pytest.raises(ValueError):
        validate_task_set(tasks)


def test_missing_duplicate_and_ordered_tasks() -> None:
    from scripts.f46_evaluation import make_tasks, validate_task_set

    tasks = make_tasks("CAL")
    validate_task_set(tasks[::-1])
    for bad in (tasks[:-1], tasks + [tasks[0]]):
        with pytest.raises(ValueError):
            validate_task_set(bad)


def test_numeric_failure_still_publishes_history(monkeypatch: Any, tmp_path: Any) -> None:
    from scripts import f46_analysis as analysis
    from scripts import f46_run as m
    from scripts.f46_protocol import publish

    monkeypatch.setattr(m, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(m, "verify_source", lambda: None)
    monkeypatch.setattr(
        analysis,
        "independent_audit",
        lambda finish: (_ for _ in ()).throw(ValueError("synthetic numeric mismatch")),
    )
    called = []

    def history(**kwargs: Any) -> dict[str, Any]:
        called.append(True)
        return {"status": "PASS"}

    monkeypatch.setattr(m, "verify_history", history)
    # This isolated synthetic audit has its own bounded test lease, not an old live window.
    import time

    publish(tmp_path / "phase_schedule.json", dict(audit_finish_at=time.time() + 60))
    with pytest.raises(ValueError, match="final audit failed"):
        m.audit()
    assert called == [True]
    assert m.read(tmp_path / "independent_numeric_audit.json")["status"] == "FAIL"
    assert m.read(tmp_path / "history_audit.json")["status"] == "PASS"


def test_ieee_negative_zero_cannot_be_raw_integer_input() -> None:
    x = np.full((3, 32, 4), -0.0)
    d = np.zeros((10000, 32), dtype=np.int64)
    r = np.zeros((10000, 3), dtype=np.int64)
    with pytest.raises(ValueError):
        paired(x, d, r)
    assert compare({"zero": 0.0}, {"zero": -0.0})["status"] == "PASS"


def test_actual_complete_roles_replay_and_corrupt_sample_rejection() -> None:
    import copy
    import time

    from scripts.f46_trace import play_recorded_game, verify_replay
    from tests.training.validation_seeds import replay_seed

    labels = ("RandomBot0", "RandomBot1", "RandomBot2", "RandomBot3")
    trace = play_recorded_game(
        seed=replay_seed(),
        focal=0,
        labels=labels,
        policies={},
        deadline_at=time.time() + 120,
        trace_enabled=True,
        record_trace=True,
    )["trace"]
    expected = [
        r["step_index"]
        for r in trace["timeline"]
        if r["actor"] == 0 and r["decision_kind"] == "choose_role"
    ]
    actual = [r["step_index"] for r in trace["samples"] if r["decision_kind"] == "choose_role"]
    assert expected == actual and verify_replay(trace, time.time() + 120)["status"] == "PASS"
    duplicate = copy.deepcopy(trace)
    duplicate["samples"].append(duplicate["samples"][0])
    with pytest.raises(ValueError, match="duplicate fixed sample"):
        verify_replay(duplicate, time.time() + 120)
    missing = copy.deepcopy(trace)
    index = next(i for i, v in enumerate(missing["samples"]) if v["decision_kind"] == "choose_role")
    missing["samples"].pop(index)
    with pytest.raises(ValueError, match="sample set differs"):
        verify_replay(missing, time.time() + 120)


def test_atomic_publish_windows_long_temporary_name(tmp_path: Any) -> None:
    from scripts.f46_context import read
    from scripts.f46_protocol import publish, sha

    p = tmp_path
    for _ in range(5):
        p = p / ("nested_" + "x" * 45)
    p = p / "seat_0_started.json"
    assert len(str(p)) > 260
    publish(p, {"identity": 17})
    assert read(p) == {"identity": 17} and len(sha(p)) == 64
    with pytest.raises(FileExistsError):
        publish(p, {"identity": 18})
