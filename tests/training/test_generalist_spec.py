"""Scientific schedule and generation identity regressions."""

import copy
from collections import Counter

import pytest

from puerto_rico.rl import generalist_spec as spec


def reference(u):
    return dict(sha256=str(u) * 64, committed=True, update=u)


def test_four_seat_quota_and_no_holdout_training():
    bindings = {}
    rows = [
        spec.episode(i, "MF", 0, "Q", dict(current=None, history=[], version=0), bindings)
        for i in range(320)
    ]
    counts = Counter(r["table"] for r in rows)
    assert counts == dict(strong=40, history=80, mixed_e=40, current=80, old_m=40, mixed=40)
    assert sum(any(x in spec.E for x in r["opponents"]) for r in rows) == 80
    for g in range(80):
        block = rows[g * 4 : g * 4 + 4]
        assert [r["seat"] for r in block] == [0, 1, 2, 3]
        assert len({r["seed"] for r in block}) == 1
        assert all(r["opponents"] == block[0]["opponents"] for r in block)
        assert not {"E59", "E469", "E1611", "E1239"}.intersection(block[0]["opponents"])


def test_group_binding_survives_pool_switch_and_checkpoint_roundtrip():
    snapshots = {str(u): reference(u) for u in (32, 48)}
    bindings = {}
    previous = spec.episode(12, "MS", 1, "Q", spec.pool("MS", 32, snapshots), bindings)
    restored = copy.deepcopy(bindings)
    following = spec.episode(13, "MS", 1, "Q", spec.pool("MS", 48, snapshots), restored)
    assert following["pool_version"] == 32
    assert following["opponents"] == previous["opponents"]
    new = spec.episode(28, "MS", 1, "Q", spec.pool("MS", 48, snapshots), restored)
    assert new["pool_version"] == 48
    assert new["opponents"] == [reference(48)] * 3


def test_pool_has_no_latest_or_uncommitted_fallback():
    with pytest.raises(ValueError, match="uncommitted"):
        spec.pool("TS", 32, {})
    snapshots = {str(u): reference(u) for u in (32, 48, 64, 80)}
    p = spec.pool("TS", 80, snapshots)
    assert p["current"] == reference(80)
    assert p["history"] == [reference(u) for u in (32, 48, 64)]
    assert spec.pool("TF", 80, {}) == dict(current=None, history=[], version=0)


def test_pairing_and_new_random_domains():
    for index in range(100):
        kwargs = dict(s=2, domain="Q", generations=dict(current=None, history=[], version=0))
        assert spec.episode(index, "MF", bindings={}, **kwargs) == spec.episode(
            index, "MS", bindings={}, **kwargs
        )
        assert spec.episode(index, "TF", bindings={}, **kwargs) == spec.episode(
            index, "TS", bindings={}, **kwargs
        )
    assert spec.seed("train", "game", 0, 1) != spec.seed("Q", "game", 0, 1)


def test_evaluation_matrix_and_four_seat_pairing():
    assert sum(spec.scenarios(f"D{i}") * 4 for i in range(1, 9)) == 352
    assert 17 * 352 + 12 * 2 * 4 * 4 * 4 + 3 * 16 * 4 == 7712
    assert 17 * 352 + 15 * 2 * 4 * 4 * 4 + 3 * 16 * 4 == 8096
    assert sum(spec.scenarios(f"X{i}") * 4 for i in range(1, 4)) * 7 == 3584
    for i in range(1, 9):
        for mode in ("H_role", "sample", "argmax"):
            block = [spec.evaluation(f"D{i}", 0, s, mode) for s in range(4)]
            assert len({r["seed"] for r in block}) == 1
            assert all(r["opponents"] == block[0]["opponents"] for r in block)
