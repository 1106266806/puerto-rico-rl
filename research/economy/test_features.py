import copy

import numpy as np
from features import (
    GOODS,
    PAY,
    B,
    Role,
    _economy,
    active_path,
    bonus,
    features,
    loads,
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
    for arm in "ZTDQFMVW":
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


def test_shipping_and_staff() -> None:
    _, s, p = setup_board()
    ship = s.cargo_ships[0]
    ship.good = GOODS[0]
    ship.load = ship.capacity
    p.goods[GOODS[0]] = 3
    assert loads(s, p)[0] == 0
    p.buildings.extend(
        [Tile(B.HARBOR, 1), Tile(B.WHARF, 1), Tile(B.UNIVERSITY, 1), Tile(B.FORTRESS, 0)]
    )
    assert active_path(s, p, _economy(p, s, rooms(s)[2]))
    x, _ = features(s, None, [], "W")
    assert x[1, 16:18].all() and x[1, 23] and not x[7, 18]
    assert bonus(p, B.FORTRESS, True) == p.total_colonists // 3
    s.available_roles.remove(Role.MAYOR)
    s.vp_supply = 1
    s.colonist_supply = 0
    y, _ = features(s, None, [], "W")
    assert not y[1, 22:24].any() and np.isclose(y[1, 26], 0.01)
