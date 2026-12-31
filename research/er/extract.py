from base import ck, game
from visible import key, project, visible

from puerto_rico.core.catalog import BUILDING_CATALOG as CAT
from puerto_rico.core.catalog import GOODS_CATALOG
from puerto_rico.core.engine import apply_action, building_cost, legal_actions, new_game
from puerto_rico.core.enums import Good
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.core.scoring import final_scores, large_building_bonus, ranking_groups

GOODS = list(Good)
CASH = ["small_market", "large_market", "factory"]
BIG = [k.value for k, v in CAT.items() if v.is_large]
ECON = ("craftsman", "trader", "captain")


def stock(p):
    return [p.goods[g] for g in GOODS]


def on(p):
    return {b.kind.value for b in p.buildings if b.occupied}


def mines(p):
    return sum(q.colonists > 0 for q in p.quarries)


def costs(s, j, owner):
    p = s.players[j]
    return {
        k.value: max(0, c.cost - (owner == j) - min(c.quarry_discount_limit, mines(p)))
        for k, c in CAT.items()
        if k not in p.building_kinds
        and c.city_spaces <= p.empty_city_spaces
        and s.building_supply[k] > 0
    }


def active_bonus(p):
    kinds = on(p)
    result = {}
    for name in BIG:
        if name not in kinds:
            result[name] = 0
            continue
        if name == "guild_hall":
            result[name] = sum(
                (1 if b.kind.value.startswith("small_") else 2)
                for b in p.buildings
                if CAT[b.kind].is_production
            )
        elif name == "residence":
            result[name] = max(4, p.island_spaces_used - 5)
        elif name == "fortress":
            result[name] = p.total_colonists // 3
        elif name == "customs_house":
            result[name] = p.vp_chips_acquired // 4
        else:
            result[name] = sum(CAT[b.kind].category.value.endswith("violet") for b in p.buildings)
    ck(sum(result.values()) == large_building_bonus(p), "bonus")
    return result


def snap(p):
    return [p.doubloons, p.secret_vp, sum(CAT[b.kind].vp for b in p.buildings), *stock(p)]


def opportunity(s, j, owner, kind):
    p = s.players[j]
    if kind == "builder":
        return costs(s, j, owner)
    if kind == "trader":
        return [len(s.trading_house), list(s.trading_house), int("office" in on(p)), stock(p)]
    return None


def extract(i, a):
    g, expected = game(i, a)
    s = new_game(seed=g["spec"]["seed"])
    j = g["spec"]["seat"]
    p = s.players[j]
    phases = []
    actions = []
    income = []
    buys = []
    ore = []
    cargo = []
    features = []
    staff = []
    events = []
    money = [3] * 4
    chips = [0] * 4
    goods = [[0] * 5 for _ in range(4)]

    def add(source, n, who, t):
        money[who] += n
        if who == j and n:
            income.append([ix, t, ph["rd"], source, n])
        ph["cash"][who] += n

    def end():
        ph["after"] = [snap(x) for x in s.players]
        ph["endOn"] = sorted(on(p))
        for seat, x in enumerate(s.players):
            ck(
                money[seat] == x.doubloons
                and chips[seat] == x.secret_vp
                and goods[seat] == stock(x),
                ("ledger", i, a, ix, seat, money[seat], x.doubloons, goods[seat], stock(x)),
            )

    for ix, raw in enumerate(g["actions"]):
        z = action_from_dict(raw)
        d = s.pending_decision
        actor = d.actor
        kind = d.kind.value
        typ = z.action_type.value
        who = s.players[actor]
        if kind == "choose_role":
            if phases:
                end()
            t = len(phases)
            owner = actor
            role = z.role.value
            ph = dict(
                ix=ix,
                rd=s.round_index,
                owner=owner,
                role=role,
                trigger=int(bool(s.triggered_end_conditions)),
                before=[snap(x) for x in s.players],
                cash=[0] * 4,
                active=sorted(on(p)),
                sales=[],
                ships=[],
                prod=[],
                waste=[],
                bonus=0,
                turn=None,
                pre=opportunity(s, j, owner, role),
                taken=[],
                normal=0,
            )
            phases.append(ph)
            if role == "captain" or role == "craftsman":
                v = visible(s, j)
                pr = project(v, j)
                ph["potential"] = pr["ship"] if role == "captain" else pr["kinds"]
                if role == "craftsman" and actor == j:
                    features.append([ix, t, "production", key(pr, "production"), pr])
        if actor == j and kind not in ("colonist_allocation", "storage_plan"):
            legal = legal_actions(s, j)
            matches = z in legal
            if typ == "choose_plantation" and not z.take_quarry:
                matches = any(
                    (z.market_index is None or x.market_index == z.market_index)
                    and (z.plantation is None or x.plantation == z.plantation)
                    for x in legal
                    if hasattr(x, "plantation") and not x.take_quarry
                )
            ck(matches, (ix, kind, z, legal))
            actions.append([ix, t, kind, raw, [action_to_dict(x) for x in legal]])
            if kind in (
                "choose_building_or_pass",
                "choose_good_or_pass",
                "choose_craftsman_production",
            ):
                ph["turn"] = ix
                ph["at"] = opportunity(s, j, owner, role)
            if kind == "choose_building_or_pass":
                opts = {
                    x.building.value: building_cost(s, j, x.building)
                    for x in legal
                    if hasattr(x, "building")
                }
                ck(opts == {k: v for k, v in ph["at"].items() if v <= p.doubloons}, "candidates")
                ph.update(afford=opts, balance=p.doubloons, discount=mines(p))
                view = project(visible(s, j), j)
                ph["keys"] = {k: key(view, k, c) for k, c in opts.items()}
                if typ == "build_building":
                    name = z.building.value
                    c = opts[name]
                    spec = CAT[z.building]
                    features.append([ix, t, name, ph["keys"][name], view])
                    zero = max(0, spec.cost - (owner == j))
                    saved = [
                        int(k <= spec.quarry_discount_limit and k <= zero)
                        for k in range(1, mines(p) + 1)
                    ]
                    ck(sum(saved) == zero - c, "mine price")
                    buys.append(
                        dict(
                            ix=ix,
                            t=t,
                            rd=s.round_index,
                            name=name,
                            cost=c,
                            face=spec.vp,
                            size=spec.city_spaces,
                            mine=saved,
                            bal=p.doubloons,
                            univ=int(
                                "university" in on(p) and (s.colonist_supply + s.colonist_ship) > 0
                            ),
                            fills=int(p.empty_city_spaces == spec.city_spaces),
                            trigger=view["trigger"],
                            kinds=view["kinds"],
                        )
                    )
            if kind == "choose_plantation_or_quarry" and getattr(z, "take_quarry", False):
                view = project(visible(s, j), j)
                features.append([ix, t, "quarry", key(view, "quarry"), view])
                ore.append([ix, t, len(p.quarries) + 1])
            if typ in ("ship_goods", "use_wharf"):
                options = [x.good.value for x in legal if hasattr(x, "good")]
                cargo.append(
                    [
                        ix,
                        t,
                        z.good.value,
                        getattr(z, "ship_id", None),
                        len(set(options)) > 1,
                        len(legal),
                        stock(p),
                        typ,
                    ]
                )
            if kind == "choose_craftsman_production":
                ph["normal"] = int(typ == "produce_goods")
                ph["atKinds"] = project(visible(s, j), j)["kinds"]
        if (
            role in ("builder", "trader")
            and actor != j
            and ph["turn"] is None
            and (actor - owner) % 4 < (j - owner) % 4
        ):
            ph["prior"] = ix
        start = len(s.events)
        active = on(who)
        apply_action(s, z)
        if typ == "submit_storage_plan":
            keep = stock(who)
            lost = [x - y for x, y in zip(goods[actor], keep, strict=True)]
            ck(min(lost) >= 0, "waste")
            goods[actor] = keep
            ph["waste"].append([ix, actor, lost, keep])
        for e in s.events[start:]:
            k = e.event_type.value
            if k == "role_chosen":
                ph["bonus"] = e.bonus_collected
                add("role", e.bonus_collected, actor, t)
                if role == "prospector":
                    add("prospector", 1, actor, t)
            if k == "building_built":
                money[e.player] -= e.cost_paid
                ph["taken"].append([ix, e.player, e.building.value, e.cost_paid])
                if e.player == j:
                    ck(buys[-1]["cost"] == e.cost_paid, "paid")
            if k == "goods_produced":
                for good, n in e.goods:
                    goods[e.player][GOODS.index(good)] += n
                extra = kind == "choose_craftsman_bonus_good"
                amount = (
                    [0, 0, 1, 2, 3, 5][len(e.goods)] if not extra and "factory" in active else 0
                )
                add("factory", amount, e.player, t)
                ph["prod"].append([ix, e.player, dict(e.goods), extra, amount])
            if k == "good_sold":
                goods[e.player][GOODS.index(e.good)] -= 1
                parts = [
                    ("sale", GOODS_CATALOG[e.good].trading_price),
                    ("trader", int(e.player == owner)),
                    ("small_market", int("small_market" in active)),
                    ("large_market", 2 * int("large_market" in active)),
                ]
                ck(sum(n for _, n in parts) == e.doubloons, "sale")
                for source, n in parts:
                    add(source, n, e.player, t)
                ph["sales"].append([ix, e.player, e.good.value, e.doubloons])
            if k == "goods_shipped":
                goods[e.player][GOODS.index(e.good)] -= e.quantity
                privilege = int(
                    owner == e.player and not any(row[1] == owner for row in ph["ships"])
                )
                harbor = int("harbor" in active)
                ck(e.quantity + privilege + harbor == e.victory_points, "harbor")
                ph["ships"].append(
                    [ix, e.player, e.good.value, e.quantity, e.ship_id, privilege, harbor]
                )
            if k == "victory_points_earned":
                chips[e.player] += e.amount
            if k == "game_end_triggered":
                events.append([ix, t, e.condition])
        if actor == j and typ in (
            "use_university",
            "submit_colonist_allocation",
            "use_hospice",
            "build_building",
        ):
            staff.append([ix, t, typ, sorted(on(p)), mines(p)])
        if role in ("builder", "trader") and ph.get("prior") == ix:
            ph["prior_at"] = opportunity(s, j, owner, role)
    end()
    ck(s.game_over and state_hash(s) == g["state_hash"], "hash")
    score = final_scores(s.players)
    groups = ranking_groups(s.players, score)
    board = []
    for x in s.players:
        total = score[x.seat]
        face = sum(CAT[b.kind].vp for b in x.buildings)
        board.append(
            [total, x.secret_vp, face, large_building_bonus(x), x.doubloons + x.total_goods]
        )
        ck(total == sum(board[-1][1:4]), "score")
    w = int(j in groups[0]) / len(groups[0])
    rank = 1 + sum(
        len(group) for group in groups[: next(pos for pos, x in enumerate(groups) if j in x)]
    )
    ck(
        groups == [list(x) for x in g["ranking_groups"]]
        and {str(k): v for k, v in score.items()} == g["scores"]
        and w == g["win"]
        and rank == g["rank"]
        and abs(sum(1 / len(groups[0]) for _ in groups[0]) - 1) < 1e-12,
        "rank",
    )
    ck(
        [round(w * 12), int(w == 1), rank, int(j in groups[-1]), 4 * score[j] - sum(score.values())]
        == expected,
        "old check",
    )
    return dict(
        i=i,
        a=a,
        j=j,
        board=board,
        rank=rank,
        last=int(j in groups[-1]),
        share=w,
        hash=g["state_hash"],
        ph=phases,
        actions=actions,
        buys=buys,
        ore=ore,
        staff=staff,
        income=income,
        cargo=cargo,
        features=features,
        bonus=active_bonus(p),
        signals=events,
    )
