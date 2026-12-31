"""Turn-indexed factual ledgers. Labels are attached only after an observed purchase."""

from collections import defaultdict

import base as b
from extract import BIG, CASH, CAT, ECON, GOODS
from visible import HIGH


def one(r, emit, add, case, count):
    i, a, j = r["i"], r["a"], r["j"]
    phases = r["ph"]
    buys = r["buys"]
    income = r["income"]
    staff = r["staff"]
    keys = {x[0]: x[3] for x in r["features"]}
    board = r["board"]
    own = board[j]
    rivals = [q for q in range(4) if q != j]
    best = max((board[q][0], board[q][4]) for q in rivals)
    strongest = [q for q in rivals if (board[q][0], board[q][4]) == best]

    def line(table, *args):
        emit(table, [i, a, j, *args])

    def example(name, ok, ix, t, detail):
        case(name, ok, [i, a, j, phases[t]["rd"], ix, t, detail])

    def label(asset, name, ix, t, y):
        if a in "PZQ":
            add(asset, name, i, j, a, ix, phases[t]["rd"], keys[ix], y)

    def find(role, lo):
        return next((t for t in range(lo, len(phases)) if phases[t]["role"] == role), None)

    def net(values):
        v = values[j]
        rest = [values[k] for k in rivals]
        avg = sum(rest) / 3
        top = max(rest)
        champ = sum(values[k] for k in strongest) / len(strongest)
        return [v, avg, top, champ, v - avg, v - top, v - champ]

    builders = [t for t, h in enumerate(phases) if h["role"] == "builder"]
    last = builders[-1] if builders else -1
    first_big = True
    byname = {x["name"]: x for x in buys}
    opportunities = defaultdict(list)
    roles = defaultdict(list)
    both = []
    assign = {}
    sales = []
    shipments = []
    for ix, t, kind, z, opts in r["actions"]:
        h = phases[t]
        rd = h["rd"]
        line(
            "opportunity",
            ix,
            t,
            rd,
            h["trigger"],
            kind,
            z,
            opts,
            len(opts),
            int(z["action_type"] == "pass_optional_action"),
        )
        if kind == "choose_role":
            for op in opts:
                role = op["role"]
                roles[role].append((ix, t, len(opts) > 1, z["role"] == role))
        if kind == "choose_building_or_pass":
            for nm, c in h["afford"].items():
                opportunities[nm].append((ix, t, rd, c, z.get("building") == nm))
            if all(k in h["afford"] for k in ["large_market", "factory"]):
                both.append([ix, t, z.get("building")])
            example("build_skip", z["action_type"] == "pass_optional_action", ix, t, z)
        if kind == "university_option":
            assign[t] = z["action_type"] == "use_university"
    for role, obs in roles.items():
        line(
            "role_options",
            role,
            len(obs),
            sum(x[2] for x in obs),
            sum(x[2] and x[3] for x in obs),
            sum(x[3] for x in obs),
        )
    for t, h in enumerate(phases):
        for e in h["sales"]:
            if e[1] == j:
                sales.append((t, e))
        for e in h["ships"]:
            if e[1] == j:
                shipments.append((t, e))
        if h["role"] == "builder":
            at = h.get("at", h.get("prior_at", h["pre"]))
            missed = sorted(set(h["pre"]) - set(at))
            line(
                "build_turn",
                h["ix"],
                t,
                h["rd"],
                h["turn"],
                int(h["turn"] is None),
                h.get("balance", h["after"][j][0]),
                h["pre"],
                at,
                h.get("afford", {}),
                missed,
                h["taken"],
                h["trigger"],
                h.get("keys", {}),
            )
            example("auto_builder", h["turn"] is None, h["ix"], t, h["turn"])

    def flow(name):
        return [(t, n) for _, t, _, src, n in income if src == name]

    allbig = []
    effects = {}
    for bi, x in enumerate(buys):
        ix, t, n, c = x["ix"], x["t"], x["name"], x["cost"]
        states = [(k, u, how, n in active) for k, u, how, active, _ in staff if k >= ix]
        first = next((k for k, u, how, on in states if on), None)
        changes = [
            (k, u, how, on)
            for m, (k, u, how, on) in enumerate(states)
            if m and on != states[m - 1][3]
        ]
        occupied = int(n in phases[-1]["endOn"])
        active_mayor = [
            u for k, u, how, on in changes if on and how == "submit_colonist_allocation"
        ]
        rem = [u for u in builders if u > t]
        mayor = [h for h in phases[t + 1 :] if h["role"] == "mayor"]
        rights = [v for v in roles["mayor"] if v[1] > t and v[2]]
        gain = flow(n) if n in CASH else []
        triggers = len(gain) if n in CASH else None
        bonus = r["bonus"].get(n, 0)
        effects[n] = [sum(v for _, v in gain), x["face"], bonus]
        if n in BIG:
            group = "first_big" if first_big else "later_big"
            first_big = False
            immediate = int(assign.get(t, False))
            b.ck((t in assign) == bool(x["univ"]), "university")
            state = (
                "occupied"
                if occupied
                else "no_mayor"
                if not mayor
                else "withdrawn"
                if first is not None
                else "never"
            )
            mech = int(keys[ix][2] == 1 and keys[ix][3] == 0)
            line(
                "big",
                ix,
                t,
                x["rd"],
                n,
                c,
                group,
                x["trigger"],
                x["fills"],
                mech,
                x["univ"],
                immediate,
                len(mayor),
                sum(y["owner"] == j for y in mayor),
                len(rights),
                first,
                active_mayor,
                changes,
                occupied,
                4,
                bonus,
                state,
            )
            allbig.append((t, x, occupied, bonus))
            for sub in [group] + (
                [group + "_instant"] if immediate else [group + "_no_univ"] if not x["univ"] else []
            ):
                for task, y in [
                    ("mayor", int(bool(mayor))),
                    ("occupied", occupied),
                    ("bonus", bonus),
                ]:
                    label(sub, task, ix, t, y)
            example("mayor", bool(mayor), ix, t, [n, len(mayor), occupied, bonus])
            example("staff", occupied, ix, t, [n, state, bonus])
            triggers = occupied
        if n in CASH:
            next_cut = rem[0] if rem else -1
            for cutoff, stop in [("next", next_cut), ("last", last), ("end", len(phases))]:
                relevant = [
                    u
                    for u in range(t + 1, stop)
                    if phases[u]["role"] == ("craftsman" if n == "factory" else "trader")
                ]
                active = [u for u in relevant if n in phases[u]["active"]]
                amount = sum(v for u, v in gain if u < stop)
                recovered = int(amount >= c) if c else None
                reason = (
                    "free"
                    if not c
                    else "paid"
                    if recovered
                    else "no_builder"
                    if stop <= t
                    else "time"
                    if n == "factory" and 5 * len(relevant) < c
                    else "staff"
                    if n == "factory" and 5 * len(active) < c
                    else "yield"
                )
                line(
                    "cash",
                    ix,
                    t,
                    x["rd"],
                    n,
                    c,
                    cutoff,
                    stop,
                    len(relevant),
                    len(active),
                    sum(u < stop for u, _ in gain),
                    amount,
                    recovered,
                    reason,
                    int(not rem),
                    int(bool(rem) and all(phases[u]["turn"] is None for u in rem)),
                    next(
                        (u for u, _ in gain if u < stop and sum(v for q, v in gain if q <= u) >= c),
                        None,
                    )
                    if c
                    else None,
                )
                label(n, "cash_" + cutoff, ix, t, amount)
                if c:
                    label(n, "paid_" + cutoff, ix, t, recovered)
                if c and cutoff == "last":
                    example(n, recovered, ix, t, [c, amount, reason])
            label(n, "hits", ix, t, len(gain))
            for u in range(t + 1, len(phases)):
                y = phases[u]
                if y["role"] != ("craftsman" if n == "factory" else "trader"):
                    continue
                earned = sum(v for pos, v in gain if pos == u)
                if n == "factory":
                    reason = (
                        "inactive"
                        if n not in y["active"]
                        else "paid"
                        if earned
                        else "decline"
                        if y["turn"] is not None and not y["normal"]
                        else "supply_or_order"
                        if y["potential"] > y.get("atKinds", 0)
                        else "few_lines"
                    )
                    context = [
                        x["kinds"],
                        y["potential"],
                        y.get("atKinds", 0),
                        y["normal"],
                        (j - y["owner"]) % 4,
                    ]
                else:
                    context = y.get("at", y.get("prior_at", y["pre"]))
                    size, store, office, stock = context
                    can = [g.value for g, num in zip(GOODS, stock, strict=True) if num]
                    reason = (
                        "inactive"
                        if n not in y["active"]
                        else "office"
                        if earned and any(e[1] == j and e[2] in store for e in y["sales"])
                        else "paid"
                        if earned
                        else "empty"
                        if not can
                        else "full"
                        if size == 4
                        else "pass"
                        if y["turn"] is not None
                        else "duplicate"
                    )
                line(
                    "triggers", ix, t, n, u, y["ix"], int(y["owner"] == j), reason, earned, context
                )
        if n == "harbor":
            valid = [(u, e) for u, e in shipments if u > t and e[-1]]
            triggers = len(valid)
            label(n, "points", ix, t, triggers)
            label(n, "hits", ix, t, triggers)
            example(n, triggers > 0, ix, t, triggers)
            for u, y in enumerate(phases[t + 1 :], t + 1):
                if y["role"] == "captain":
                    num = sum(q == u for q, _ in valid)
                    reason = (
                        "inactive"
                        if n not in y["active"]
                        else "shipped"
                        if num
                        else "no_goods"
                        if not sum(y["before"][j][3:])
                        else "blocked_before_turn"
                        if y["potential"]
                        else "no_slot"
                    )
                    line(
                        "triggers",
                        ix,
                        t,
                        n,
                        u,
                        y["ix"],
                        int(y["owner"] == j),
                        reason,
                        num,
                        [y["potential"], y["before"][j][3:]],
                    )
        if n == "hospice":
            use = [k for k, u, how, _, _ in staff if k > ix and how == "use_hospice"]
            triggers = len(use)
            opts = [k for k, u, kind, z, pos in r["actions"] if k > ix and kind == "hospice_option"]
            line(
                "hospice",
                ix,
                t,
                x["rd"],
                first,
                opts,
                use,
                occupied,
                int(x["rd"] <= 4),
                sum(y["role"] == "settler" for y in phases[t + 1 :]),
            )
            example(n, bool(use), ix, t, [first, opts, use])
        prod = CAT[n].production_good
        if prod:
            goods = [
                (u, e[2][prod.value])
                for u, y in enumerate(phases[t + 1 :], t + 1)
                for e in y["prod"]
                if e[1] == j and not e[3] and prod.value in e[2] and n in y["active"]
            ]
            triggers = len(goods)
            first_prod = goods[0][0] if goods else None
            first_sale = next(
                (
                    u
                    for u, e in sales
                    if first_prod is not None and u > first_prod and e[2] == prod.value
                ),
                None,
            )
            line(
                "line",
                ix,
                t,
                n,
                prod.value,
                first_prod,
                first_sale,
                sum(z for u, z in goods),
                phases[first_prod]["before"][j][3 + GOODS.index(prod)] if goods else None,
            )
        line(
            "purchases",
            ix,
            t,
            x["rd"],
            n,
            bi,
            c,
            x["face"],
            x["size"],
            x["trigger"],
            first,
            occupied,
            triggers,
            len(rem),
            len(phases) - 1 - t,
            bonus,
            x["mine"],
            changes,
        )
        x["occupied"] = occupied
        x["triggers"] = triggers
        x["first"] = first
    for name in CAT:
        n = name.value
        o = opportunities[n]
        x = byname.get(n, {})
        line(
            "building",
            n,
            len(o),
            int(bool(o)),
            o[0][0] if o else None,
            int(o[0][-1]) if o else None,
            int(bool(x)),
            int(bool(x and buys[0] == x)),
            x.get("cost"),
            x.get("rd"),
            x.get("first"),
            x.get("occupied"),
            x.get("triggers"),
        )
        count(n, o, x, buys)
    line(
        "mix",
        both[:1],
        [[z["name"], z["ix"]] for z in buys if z["name"] in CASH],
        next(
            (e[1] for e in income if e[3] in ("sale", "small_market", "large_market", "trader")),
            None,
        ),
    )
    for ix, t, k in r["ore"]:
        saves = [
            (x["ix"], x["mine"][k - 1], int(x["bal"] == x["cost"] and x["mine"][k - 1]))
            for x in buys
            if x["t"] > t and len(x["mine"]) >= k
        ]
        amount = sum(v for _, v, _ in saves)
        line(
            "quarry",
            ix,
            t,
            phases[t]["rd"],
            k,
            len(saves),
            amount,
            sum(v for _, _, v in saves),
            saves,
        )
        label("quarry", "saved", ix, t, amount)
        label("quarry", "hits", ix, t, amount)
        example("quarry", amount > 0, ix, t, [k, amount])
    reinvest(r, effects, line, example)
    role_windows(r, allbig, net, line, example, label)
    for ix, t, g, ship, alt, legal, before, typ in r["cargo"]:
        stop = find("craftsman", t + 1) or len(phases)
        for rich in sorted(HIGH):
            idx = GOODS.index(rich)
            if not before[idx] and g != rich:
                continue
            retained = phases[t]["after"][j][3 + idx]
            sale = next((u for u, e in sales if t < u < stop and e[2] == rich), None)
            line(
                "shipping",
                ix,
                t,
                phases[t]["rd"],
                g,
                ship,
                typ,
                alt,
                legal,
                rich,
                before[idx],
                retained,
                sale,
                int(phases[t]["owner"] == j),
                int(legal == 1 and g == rich and before[idx] == 1),
            )
            if g != rich:
                example("keep_" + rich, sale is not None, ix, t, [before[idx], retained, sale])
    return [r["share"], r["rank"], r["last"], (4 * own[0] - sum(x[0] for x in board)) / 3, *own[:4]]


def reinvest(r, effects, line, example):
    j = r["j"]
    ph = r["ph"]
    lots = [[-1, -1, 0, "initial", 3]] + r["income"]
    pool = [x[-1] for x in lots]
    credit = defaultdict(lambda: [0.0, 0.0, 0.0])
    for x in r["buys"]:
        need = x["cost"]
        ix = x["ix"]
        n = x["name"]
        if not need:
            line("funding", ix, n, -1, "free", 0, *effects[n])
        for k, (i, _t, _rd, src, _v) in enumerate(lots):
            if need <= 0 or i >= ix:
                break
            amt = min(need, pool[k])
            if amt:
                pool[k] -= amt
                need -= amt
                parts = [amt * xv / x["cost"] for xv in effects[n]]
                line("funding", ix, n, k, src, amt, *parts)
                for q, z in enumerate(parts):
                    credit[k][q] += z
        b.ck(not need, "funding")
    b.ck(sum(pool) == ph[-1]["after"][j][0], "fifo")
    for k, (ix, t, rd, src, value) in enumerate(lots):
        u = next((pos for pos in range(max(0, t), len(ph)) if ph[pos]["role"] == "builder"), None)
        h = ph[u] if u is not None else {}
        opts = h.get("afford", {})
        actual = next((x for x in r["buys"] if x["t"] == u), None)
        bal = h.get("balance")
        gap = [n for n, c in opts.items() if bal - value < c]
        critical = int(actual is not None and actual["name"] in gap)
        state = (
            "no_builder"
            if not h
            else "auto"
            if h["turn"] is None
            else "decline"
            if not actual
            else "gap"
            if critical
            else "buy"
        )
        if ix >= 0:
            example(
                "reinvest", critical, ix, t, [src, value, state, actual["ix"] if actual else None]
            )
        line(
            "money",
            k,
            ix,
            t,
            rd,
            src,
            value,
            u,
            state,
            bal,
            gap,
            actual["ix"] if actual else None,
            actual["name"] if actual else None,
            actual["occupied"] if actual else None,
            critical,
            value - pool[k],
            *credit[k],
        )


def role_windows(r, big, net, line, example, label):
    ph = r["ph"]
    j = r["j"]
    for t, h in enumerate(ph):
        role = h["role"]
        owner = h["owner"]
        ix = h["ix"]
        rd = h["rd"]
        line(
            "phases",
            ix,
            t,
            rd,
            role,
            owner,
            h["bonus"],
            h["cash"],
            h["before"],
            h["after"],
            h["prod"],
            h["sales"],
            h["ships"],
            h["waste"],
            h["taken"],
        )
        if role not in ECON:
            continue
        nextprod = next((u for u in range(t + 1, len(ph)) if ph[u]["role"] == "craftsman"), len(ph))
        econ = next((u for u in range(t + 1, len(ph)) if ph[u]["role"] in ECON), None)
        for kind, lo, hi in [
            ("current", t, t + 1),
            ("next", t + 1, min(len(ph), t + 2)),
            ("three", t + 1, min(len(ph), t + 4)),
            ("economy", econ, econ + 1 if econ is not None else None),
            ("production", t, nextprod),
        ]:
            if lo is None or lo >= hi:
                line(
                    "windows",
                    ix,
                    t,
                    rd,
                    role,
                    owner,
                    kind,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                )
                continue
            v = ph[lo:hi]
            cash = [sum(x["cash"][q] for x in v) for q in range(4)]
            delta = [
                [v[-1]["after"][q][k] - v[0]["before"][q][k] for q in range(4)] for k in range(3)
            ]
            values = [net(z) for z in [cash, *delta]]
            line(
                "windows",
                ix,
                t,
                rd,
                role,
                owner,
                kind,
                len(v),
                lo,
                hi,
                [cash, *delta],
                *values,
                int(any(x["sales"] for x in v)),
                int(any(x["ships"] for x in v)),
            )
            if role == "craftsman" and owner == j and kind == "production":
                label("production", "cash", ix, t, values[0][4])
                label("production", "chips", ix, t, values[2][4])
                example("production", values[0][4] > 0, ix, t, [values[0][4], values[2][4]])
            if role == "captain" and owner == j and kind == "current":
                example("sailing", values[2][4] > 0, ix, t, values[2])
        if role == "trader":
            money = [0] * 4
            for _k, q, _good, v in h["sales"]:
                money[q] = v
            money[owner] += h["bonus"]
            z = net(money)
            sold = any(x[1] == j for x in h["sales"])
            follow = next(((u, x, on, bonus) for u, x, on, bonus in big if t < u <= t + 3), None)
            state = (
                "solo"
                if sold and len(h["sales"]) == 1
                else "sold"
                if sold
                else "pass"
                if h["turn"] is not None
                else "auto"
            )
            line(
                "trade",
                ix,
                t,
                rd,
                owner,
                state,
                h["bonus"],
                money,
                *z,
                follow[1]["ix"] if follow else None,
                follow[2] if follow else None,
                follow[3] if follow else None,
                int(follow[1]["bal"] - money[j] < follow[1]["cost"]) if follow else None,
                len(ph) - t - 1 < 3,
            )
            if owner == j:
                example("trade", z[4] > 0, ix, t, [state, z[4]])
        if role == "craftsman":
            v = ph[t:nextprod]
            sell = [e for h2 in v for e in h2["sales"]]
            ship = [e for h2 in v for e in h2["ships"]]
            rich = min([(e[0], e[1], e[2]) for e in sell + ship if e[2] in HIGH], default=None)
            reach = []
            for q in range(4):
                for k in range(t, nextprod):
                    if ph[k]["before"][q][0] + ph[k]["cash"][q] >= 10:
                        reach.append([k, q])
                        break
            for q in range(4):
                begin = h["before"][q][3:]
                end = v[-1]["after"][q][3:]
                made = [sum(e[2].get(g, 0) for e in h["prod"] if e[1] == q) for g in GOODS]
                sales = [sum(e[1] == q and e[2] == g for e in sell) for g in GOODS]
                ships = [sum(e[3] for e in ship if e[1] == q and e[2] == g) for g in GOODS]
                waste = [
                    sum(e[2][k] for h2 in v for e in h2["waste"] if e[1] == q) for k in range(5)
                ]
                b.ck(
                    [begin[k] + made[k] - sales[k] - ships[k] - waste[k] for k in range(5)] == end,
                    "goods",
                )
                line(
                    "production",
                    ix,
                    t,
                    rd,
                    owner,
                    q,
                    nextprod,
                    begin,
                    made,
                    sales,
                    ships,
                    waste,
                    end,
                    next((e[0] for e in sell if e[1] == q), None),
                    next((e[0] for e in ship if e[1] == q), None),
                    rich,
                    sorted(reach),
                    econ,
                    ph[econ]["owner"] if econ is not None else None,
                    ph[econ]["role"] if econ is not None else None,
                    int(nextprod == t + 1 and nextprod < len(ph)),
                    int(sum(end) > 0 and not sum(sales)),
                )
