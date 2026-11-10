"""Pairing, trigger validation, and whole-game inference contracts."""

from collections import Counter
from copy import deepcopy

import numpy as np
import pytest
from scripts import e6_one_intervention as runner
from scripts.e6_one_intervention_score import summarize
from scripts.e6_one_intervention_work import validate_pair


def test_registered_d2_and_d8_have_exact_combination_counts(monkeypatch):
    monkeypatch.setattr(runner, "inherited_games", set)
    plan = runner.plan()
    assert plan["pairs"] == 864
    for table, multiplicity, choices in (("D2", 18, 2), ("D8", 2, 18)):
        blocks = [rows for rows in plan["dev"] if rows[0]["table"] == table]
        counts = Counter(tuple(sorted(rows[0]["opponents"])) for rows in blocks)
        assert len(counts) == choices and set(counts.values()) == {multiplicity}
        for rows in blocks:
            assert [r["seat"] for r in rows] == list(range(4))
            assert len({r["seed"] for r in rows}) == 1
    assert not (
        {q["scene"]["seed"] for q in plan["qualification"]}
        & {s["seed"] for block in plan["dev"] for s in block}
    )
    with pytest.raises(ValueError, match="Unregistered"):
        runner.validity("train", [])


def test_untriggered_pairs_remain_in_estimator_and_d2_guard_is_separate():
    v = np.zeros((2, 36, 3, 4, 3), dtype=np.int64)
    triggers = np.zeros(v.shape[:-1], dtype=np.bool_)
    triggers[:, :18] = True
    v[:, :18, :, :, 0] = 6
    outcome = summarize(v, triggers, 19)
    assert outcome["combined"][0] == pytest.approx(1)
    assert outcome["triggered"] == 432
    assert outcome["status"] == "ONE_INTERVENTION_ADMITTED"
    v[0, :18, :, :, 0], v[1, :18, :, :, 0] = -9, 18
    outcome = summarize(v, triggers, 19)
    assert outcome["gates"]["effect"]
    assert not outcome["gates"]["d2_margin_guard"]
    v[1, 18, 0, 0, 0] = 1
    with pytest.raises(ValueError, match="zero contrast"):
        summarize(v, triggers, 19)


def test_observer_and_no_trigger_have_same_trajectory_but_live_must_trigger_first():
    mark = dict(
        action_index=0, p_action={"role": "builder"}, rng_before="before", rng_after="after"
    )
    base = dict(
        result=dict(spec={}, replay_verified=True, actions=[mark["p_action"]]),
        queries=0,
        trigger=None,
        probes=[mark],
        final_rng="done",
        final_opponents={0: "a"},
        teacher_trace=[],
    )
    observer = deepcopy(base)
    observer.update(queries=1, teacher_trace=[dict(action_index=0, disagreed=True)])
    validate_pair(base, observer, observer_only=True)
    with pytest.raises(ValueError, match="first eligible"):
        validate_pair(base, observer)
    guided = deepcopy(observer)
    guided["trigger"] = mark | dict(e_action={"role": "trader"}, teacher_uid="uid", queries=1)
    guided["result"]["actions"] = [guided["trigger"]["e_action"]]
    validate_pair(base, guided)
    guided["probes"][0]["rng_after"] = "changed"
    with pytest.raises(ValueError, match="Paired streams"):
        validate_pair(base, guided)
