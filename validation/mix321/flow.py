"""Accounting measures for matched opening-level summaries of Mix1219."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from typing import Any

from readback import BC, GOODS, Row, verify

from puerto_rico.core.enums import Role

C = Counter[str]


def windows(phases: list[Row]) -> Iterator[tuple[int, Row, Row | None, list[Row]]]:
    for j, r in enumerate(phases):
        if r["role"] != "craftsman":
            continue
        k = j + 1
        while k < len(phases) and phases[k]["role"] != "craftsman":
            k += 1
        yield j, r, phases[j + 1] if j + 1 < len(phases) else None, phases[j + 1 : k]


def vp(r: Row, u: int) -> int:
    return sum(t[3] for t in r["ship"] if t[0] == u)


def new_goods(r: Row, following: Sequence[Row], u: int) -> tuple[int, int]:
    """Bounds for newly produced barrels shipped before any intervening production."""
    made: Counter[str] = Counter()
    shipped: Counter[str] = Counter()
    for a, g, n in r["made"]:
        if a == u:
            made[g] += n
    for rr in following:
        for a, g, n, _, _ in rr["ship"]:
            if a == u:
                shipped[g] += n
    lo = sum(max(0, shipped[g] - r["inv"][u][j]) for j, g in enumerate(GOODS))
    hi = sum(min(shipped[g], made[g]) for g in GOODS)
    verify(0 <= lo <= hi <= sum(shipped.values()), "new shipment bounds")
    return lo, hi


def seat(z: Row, options: list[Row], u: int) -> C:
    c: C = Counter()
    c["first"] = (u in z["groups"][0]) / len(z["groups"][0])  # type: ignore[assignment]
    c["rounds"] = len(z["phases"]) // 4
    for k, v in zip(("score", "vp", "face", "bonus", "end_assets"), z["board"][u], strict=True):
        c[k] = v
    c["stock"] = sum(z["final"][u])
    c["start_corn"] = int(z["phases"][0]["land"][u][0][0] == "corn")
    for r, o in zip(z["phases"], options, strict=True):
        verify(r["who"] == o["chooser"] and r["step"] == o["step"], "phase alignment")
        role = r["role"]
        own = r["who"] == u
        early = r["turn"] <= 4
        c["phase_" + role] += 1
        if own:
            verify(o["role_coins"][role] == r["coins"], "role bonus")
            c[role] += 1
            c["coins"] += r["coins"]
            c["early_" + role] += int(early)
            for name in r["legal"]:
                c["legal_" + name] += 1
            if role == "trader":
                c["trade_net3"] += 3 * r["coins"] + sum(
                    (3 if a == u else -1) * m for a, g, m in r["sold"]
                )
        if role == "craftsman":
            c["staff_corn"] += sum(n for g, n in r["land"][u] if g == "corn")
            c["factory_cash"] += sum(m for a, m in o["funds"] if a == u)
            for a, yes, _ in o["make"]:
                if a == u:
                    c["can_make"] += 1
                    c["accept"] += int(yes)
        if role == "captain":
            c["privilege"] += int(r.get("priv") == u)
            c["own_vp" if own else "other_vp"] += vp(r, u)
            caller = z["seats"][r["who"]]
            source = "self" if own else ("peer" if caller in BC else "shared")
            c[source + "_calls"] += 1
            c[source + "_vp"] += vp(r, u)
            c[source + "_stock"] += sum(r["inv"][u])
            c[source + "_barrels"] += sum(t[2] for t in r["ship"] if t[0] == u)
            c["successful_first"] += int(bool(r["ship"]) and r["ship"][0][0] == u)
        for k in ("made", "ship", "sold", "lost", "build", "take"):
            for t in r[k]:
                if t[0] != u:
                    continue
                value = t[2] if k in ("made", "ship", "lost") else 1
                c[k] += value
                c[k + "_" + t[1]] += value
                if k == "sold":
                    c["sales"] += t[2]
                if k == "ship" and t[4] is None:
                    c["private_wharf"] += t[2]
                if k == "build" and c["build"] == 1:
                    c["market_first"] = int(t[1] == "small_market")
                if k == "take" and t[1] == "corn":
                    c["early_corn"] += int(early)
                    c["self_corn" if own else "follow_corn"] += 1
        for a, m, pick, q in o["tiles"]:
            if a != u or "corn" not in m:
                continue
            c["offered"] += 1
            c["own_offer" if own else "follow_offer"] += 1
            c["early_offer"] += int(early)
            c["quarry_instead"] += int(pick == "quarry")
            c["early_quarry_instead"] += int(early and pick == "quarry")
            c["corn_taken"] += int(pick == "corn")
            c["both_offered"] += int(q)
    c["harbor_points"] = c["vp"] - c["ship"] - c["privilege"]
    c["other_ship"] = c["ship"] - c["ship_corn"]
    c["other_made"] = c["made"] - c["made_corn"]
    verify(c["vp"] == c["own_vp"] + c["other_vp"] and c["harbor_points"] >= 0, "VP")
    verify(c["other_vp"] == c["shared_vp"] + c["peer_vp"], "follow balance")
    verify(c["made"] == c["ship"] + c["sold"] + c["lost"] + c["stock"], "goods")
    return c


def get_flow(z: Row, options: list[Row], policy: dict[int, Row]) -> dict[str, Any]:
    seats = z["seats"]
    who = [t if t in ("A10", *BC) else "G" for t in seats]
    verify(len(set(who)) == 4, "four distinct seats")
    b, c = map(who.index, BC)
    stats = {t: seat(z, options, u) for u, t in enumerate(who)}
    delta = stats["B10"].copy()
    delta.subtract(stats["C10"])
    wh: C = Counter()

    def gap(r: Row) -> int:
        return vp(r, b) - vp(r, c)

    for r in z["phases"]:
        if r["role"] == "captain":
            wh["by_captain_" + who[r["who"]]] += gap(r)
        if who[r["who"]] in BC:
            verify(policy[r["step"]]["kind"] == "choose_role", "missing role")
    for _, r, nxt, follow in windows(z["phases"]):
        prod = who[r["who"]]
        caps = [t for t in follow if t["role"] == "captain"]
        diff = sum(gap(t) for t in caps)
        first = gap(caps[0]) if caps else 0
        immediate = bool(nxt and nxt["role"] == "captain")
        directly = bool(nxt and immediate and nxt["who"] == b)
        offered = bool(nxt and nxt["who"] == b and "captain" in nxt["legal"])
        if prod == "B10":
            wh["B_agree"] += int(policy[r["step"]]["top"][4] == 3)
            if nxt and nxt["who"] == c and "captain" in nxt["legal"]:
                wh["C_opportunity"] += 1
                if immediate:
                    wh["C_now"] += 1
                    wh["C_now_diff"] += gap(nxt)
        if prod == "C10":
            pick = policy[r["step"]]["top"][0]
            match = "agree" if pick == 3 else "differ"
            wh["alternative_" + list(Role)[pick].value] += 1
            wh["C_next_" + (nxt["role"] if nxt else "end")] += 1
            wh["C_next_B"] += int(bool(nxt and nxt["who"] == b))
            wh[match + "_n"] += 1
            wh[match + "_delta"] += diff
            wh[match + "_first"] += first
            wh[match + "_now"] += int(directly)
            wh["C_first_B"] += int(bool(caps and caps[0]["who"] == b))
            if nxt and offered:
                take = policy[nxt["step"]]["top"][4] == 5
                wh["B_opportunity"] += 1
                wh["C_in_B_seat"] += int(take)
                if directly:
                    wh["B_now"] += 1
                    wh["B_now_same"] += int(take)
                    wh["B_now_vp"] += vp(nxt, b)
                    wh["C_after_vp"] += vp(nxt, c)
                    wh["B_now_diff"] += gap(nxt)
                    wh["B_now_whole"] += diff
                    wh[match + "_now_diff"] += gap(nxt)
                    wh["B_now_diff_agreed" if take else "B_now_diff_unique"] += gap(nxt)
                    for u in (b, c):
                        lo, hi = new_goods(r, [nxt], u)
                        wh["now_lo_" + who[u]] += lo
                        wh["now_hi_" + who[u]] += hi
                        wh["now_ship_" + who[u]] += sum(t[2] for t in nxt["ship"] if t[0] == u)
        wh[prod + "_n"] += 1
        wh[prod + "_diff"] += diff
        wh[prod + "_first"] += first
        wh[prod + "_none"] += int(not caps)
        if immediate and nxt:
            wh[prod + "_immediate_n"] += 1
            wh[prod + "_immediate_diff"] += gap(nxt)
        for u in (b, c):
            s = prod + "_" + who[u]
            wh[s + "_made"] += sum(t[2] for t in r["made"] if t[0] == u)
            wh[s + "_vp"] += sum(vp(t, u) for t in caps)
            wh[s + "_corn"] += sum(t[2] for t in r["made"] if t[0] == u and t[1] == "corn")
            lo, hi = new_goods(r, caps, u)
            wh[s + "_lo"] += lo
            wh[s + "_hi"] += hi
    verify(sum(wh[a + "_diff"] for a in who) == delta["vp"], "all chips accounted")
    verify(sum(wh["by_captain_" + a] for a in who) == delta["vp"], "captain breakdown")
    verify(wh["agree_delta"] + wh["differ_delta"] == wh["C10_diff"], "all C productions")
    return dict(
        uid=z["uid"],
        i=z["i"],
        group=z["group"],
        offset=(b - c) % 4,
        seats=stats,
        delta=delta,
        windows=wh,
    )
