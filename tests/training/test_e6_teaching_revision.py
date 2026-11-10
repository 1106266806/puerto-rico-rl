"""Regression checks for the rare-label fix and pinned sampling."""

from collections import Counter

import pytest
from scripts import e6_student_learning as bc
from scripts import e6_teaching_revision as rev
from scripts import e6_teaching_revision_work as work
from scripts import e6_teaching_work as legacy


def pool():
    normal = {bc.layer(kind): kind for kind in bc.KINDS}
    names = [normal.get(k, "choose_craftsman_bonus_good") for k in bc.LAYERS]
    labels = [
        dict(uid=f"{i:04}-{kind}", kind=kind, nonforced=True) for i in range(40) for kind in names
    ]
    labels.append(dict(uid="ffff-hacienda", kind="hacienda_option", nonforced=True))
    return labels


def test_rare_label_is_preserved_even_beyond_the_global_uid_cut():
    rows = pool()
    chosen = work.select_labels(rows, count=256, minimum=16)
    assert len({r["uid"] for r in chosen}) == 256
    assert Counter(r["kind"] for r in chosen)["hacienda_option"] == 1
    assert min(Counter(bc.layer(r["kind"]) for r in chosen).values()) >= 16
    assert work.select_labels(reversed(rows), count=256, minimum=16) == chosen
    with pytest.raises(ValueError, match="Duplicate eligible label"):
        work.select_labels(rows + [rows[-1]], count=256, minimum=16)


def test_pinned_cycle_balances_records_and_retains_seven_legacy_layers(monkeypatch):
    rows = pool()
    plan = work.shuffle_plan(rows, 1, "data-sha", "train")
    n = plan["other_count"]
    for cursor in range(0, 4000 - n, n):
        assert len(set(plan["draws"][cursor : cursor + n])) == n
    sampler = work.FrozenSampler(rows, 1, "data-sha", plan, "train")
    monkeypatch.setattr(legacy.ops, "seed", rev.parent.seed)
    original = legacy.Sampler(rows)
    draws = [
        r["uid"] for i in range(500) for r in sampler.batch(1, i) if bc.layer(r["kind"]) == "other"
    ]
    assert draws == plan["draws"]
    assert max(Counter(draws).values()) - min(Counter(draws).values()) <= 1
    for cursor in (0, n // 8, 100, 499):
        assert sampler.batch(1, cursor)[:56] == original.batch(1, cursor)[:56]
        assert (
            sampler.batch(1, cursor)[56:]
            == work.FrozenSampler(rows, 1, "data-sha", plan, "train").batch(1, cursor)[56:]
        )
    altered = plan | dict(draws=list(reversed(plan["draws"])))
    with pytest.raises(ValueError, match="registered plan"):
        work.FrozenSampler(rows, 1, "data-sha", altered, "train")


def test_revision_cannot_dispatch_fresh_collection():
    for stage in ("collect", "q-collect", "q-cold", "q-dev"):
        with pytest.raises(ValueError, match="Unregistered revision stage"):
            rev.validity(stage, [])
    assert rev.ops.CAPS["collect"] == rev.ops.CAPS["q_collect"] == 0
