import copy

import numpy as np
from features import (
    GOODS,
    PAY,
    B,
    _economy,
    features,
    price,
    prod,
    rooms,
    sale,
)

import full_evolver_policy as f
from puerto_rico.core.model import BuildingInstance as Tile
from puerto_rico.rl.env import PuertoRicoEnv
from sprint_features import augment


def setup_board() -> tuple:
    env = PuertoRicoEnv()
    env.reset(seed=325)
    s = env.state
    return env, s, s.players[s.pending_decision.actor]


def test_private() -> None:
    env, s, p = setup_board()
    mask = env.action_mask()
    ids = f.legal_ids(mask)
    d = copy.deepcopy(s)
    d.plantation_deck.reverse()
    d.rng.seed(1)
    for r in d.players:
        if r.seat != p.seat:
            r.secret_vp += 10
            r.vp_chips_acquired += 10

    def base(t):
        return augment(t, None, mask, ids, f.encode(t, None, mask, ids))

    for x, y in zip(base(s), base(d), strict=True):
        np.testing.assert_array_equal(x, y)
    for arm in "ZTDF":
        x, y = features(s, None, ids, arm)
        u, v = features(d, None, ids[::-1], arm)
        np.testing.assert_array_equal(x, u)
        np.testing.assert_array_equal(y[: len(ids)], v[: len(ids)][::-1])
        assert np.isfinite(x).all() and np.isfinite(y).all()
        if arm == "Z":
            assert not x.any() and not y.any()


def test_trade() -> None:
    _, s, p = setup_board()
    q = s.players[(p.seat + 1) % 4]
    q.goods[GOODS[0]] = 1

    def best(r):
        return sale(s, r, _economy(r, s, rooms(s)[2]))

    assert best(p) == -1 and best(q) == 0
    x, _ = features(s, None, [], "D")
    assert x[2, 8] and x[1, 21]
    s.trading_house.extend(GOODS[:3])
    assert best(q) == -1
    q.buildings.append(Tile(B.OFFICE, 1))
    assert best(q) == 0
    s.trading_house.append(GOODS[3])
    assert best(q) == -1


def test_production() -> None:
    _, s, p = setup_board()
    p.plantations[0].colonists = 1
    g = next(g for g in GOODS if g.value == p.plantations[0].kind.value)
    p.buildings.append(Tile(B.SMALL_INDIGO_PLANT, 1))

    def output():
        return sum(prod(s, _economy(p, s, rooms(s)[2]), [])[0])

    assert output() == 1
    s.goods_supply[g] = 0
    assert output() == 0
    assert PAY == [0, 0, 1, 2, 3, 5]
    assert price(B.SMALL_MARKET, 2, True) == 0
    assert price(B.FACTORY, 8, False) == price(B.FACTORY, 3, False)
    assert price(B.FACTORY, 1, False) - price(B.FACTORY, 2, False) == 1


def test_projection_and_supply() -> None:
    from features import TARGET

    env, s, p = setup_board()
    ids = f.legal_ids(env.action_mask())
    for pos in range(4):
        s.role_selection_position = pos
        t = features(s, None, ids, "T")
        d = features(s, None, ids, "D")
        for u, v in zip(t, d, strict=True):
            np.testing.assert_array_equal(u[:, :8], v[:, :8])
        assert d[1].shape[1] == 32 and d[0][1, 18] == ((p.seat - s.governor) % 4 > pos)
    p.buildings.append(Tile(B.FACTORY, 0))
    assert features(s, None, ids, "F")[0][1, 14] == 0
    p.buildings[-1].colonists = 1
    assert features(s, None, ids, "F")[0][1, 14] == 1
    for kinds in range(1, 6):
        made = list(GOODS[:kinds])
        assert PAY[len(set(made + [made[0]]))] == PAY[kinds]
    assert B.FACTORY in TARGET


def test_swap() -> None:
    import actor
    import budget
    import loop
    import pytest

    spec = loop.fixed()
    assert len(budget.SLOTS) == 1440
    assert len(loop.train_order()) == 3072
    for a in spec:
        assert len(actor.models(tuple(map(tuple, spec[a])), a)) == 3
    for a, b in [("T0", "D0"), ("D0", "F0"), ("F0", "Z0"), ("P", "B10"), ("D0", "D1")]:
        with pytest.raises((ValueError, FileNotFoundError)):
            actor.models(tuple(map(tuple, spec[a])), b)
    with pytest.raises(ValueError):
        actor.models(tuple(map(tuple, spec["F0"][::-1])), "F0")


def test_orphan(tmp_path, monkeypatch) -> None:
    import land_ops as o

    ds = [tmp_path / "a", tmp_path / "b"]
    for v in (o, o.native):
        monkeypatch.setattr(v, "DIRS", ds)
    import gzip

    raw = gzip.compress(o.encode({"ok": True}), compresslevel=1, mtime=0)
    obj = "objects/" + o.sha(raw) + ".gz"
    o.native.once(ds[1] / obj, raw)
    assert o.fetch("a", True) is None
    o.pair(obj, raw)
    assert o.fetch("a", True) is None
    o.commit("a", {"ok": True})
    assert o.fetch("a", True) == {"ok": True}
