"""Read-only R40 audit. All diagnostics are descriptive, after the policy was frozen."""

import gzip
import json
from collections import Counter, defaultdict
from dataclasses import replace
from typing import Any

from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseRole,
    SubmitColonistAllocation,
    SubmitStoragePlan,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import DecisionKind, Good
from puerto_rico.core.events import GoodsShipped
from puerto_rico.core.model import BuildingInstance
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus
from r40_ops import DIRS, encode, guard, pair, read
from r40_plan import require, sha


def receipt(key: str) -> dict:
    ref = json.loads(read("science/" + key + ".ref"))
    raw = read("objects/" + ref["sha"] + ".gz")
    require(ref["at"] < ref["end"] and sha(raw) == ref["sha"], "dual hash")
    return json.loads(gzip.decompress(raw))


def economy(p: Any, supply: dict) -> tuple:
    fields = Counter(t.kind.value for t in p.plantations)
    active = Counter(t.kind.value for t in p.plantations if t.colonists)
    slots: Counter = Counter()
    staffed: Counter = Counter()
    for b in p.buildings:
        spec = BUILDING_CATALOG[b.kind]
        if spec.production_good:
            slots[spec.production_good] += spec.colonist_slots
            staffed[spec.production_good] += b.colonists
    cap = {g: min(fields[g], supply[g], fields[g] if g == Good.CORN else slots[g]) for g in Good}
    have = sum(min(active[g], supply[g], active[g] if g == Good.CORN else staffed[g]) for g in Good)
    return cap, have


def snapshot(players: list, chips: list) -> list:
    return [
        (
            chips[p.seat] + sum(BUILDING_CATALOG[b.kind].vp for b in p.buildings),
            p.doubloons,
            sum(p.goods.values()),
        )
        for p in players
    ]


def replay(g: dict, detail: bool = True) -> tuple:
    seat = g["spec"]["seat"]
    st = new_game(seed=g["spec"]["seed"])
    p = st.players[seat]
    ctr: Counter = Counter()
    roles: Counter = Counter()
    lost: Counter = Counter()
    inventories = {}
    chips = [0] * 4
    tracking = None

    def finish() -> None:
        if tracking is None:
            return
        role, before = tracking
        after = snapshot(st.players, chips)
        roles[role + "/n"] += 1
        for j, name in enumerate(("points", "coins", "goods")):
            dif = [a[j] - b[j] for a, b in zip(after, before, strict=True)]
            roles[role + "/" + name] += dif[seat]
            roles[role + "/others_" + name] += sum(dif) - dif[seat]

    for item in g["actions"]:
        a = action_from_dict(item)
        if not detail:
            apply_action(st, a)
            continue
        actor = st.current_actor
        rnd = st.round_index
        if isinstance(a, ChooseRole):
            finish()
            tracking = (a.role.value, snapshot(st.players, chips)) if actor == seat else None
        if actor == seat:
            if isinstance(a, SubmitStoragePlan):
                lost[rnd] += sum(p.goods.values()) - sum(q for _, q in a.goods_by_type)
            if isinstance(a, SubmitColonistAllocation):
                cap, _ = economy(p, st.goods_supply)
                workers = p.total_colonists + st.phase_context["mayor_received"][seat]
                corn = min(workers, cap[Good.CORN])
                maximum = corn + min((workers - corn) // 2, sum(cap.values()) - cap[Good.CORN])
                ctr["mayor"] += 1
                ctr["positive_capacity"] += int(maximum > 0)
            if st.pending_decision.kind == DecisionKind.CHOOSE_BUILDING_OR_PASS:
                ctr["builder"] += 1
                large = [
                    x
                    for x in legal_actions(st, seat)
                    if isinstance(x, BuildBuilding)
                    and BUILDING_CATALOG[x.building].city_spaces == 2
                ]
                if large:
                    ctr["large_legal"] += 1
                    ctr["large_taken"] += int(a in large)
                    current = large_building_bonus(p)
                    ctr["conditional_bonus"] += max(
                        large_building_bonus(
                            replace(p, buildings=[*p.buildings, BuildingInstance(x.building, 1)])
                        )
                        - current
                        for x in large
                    )
        start = len(st.events)
        apply_action(st, a)
        for event in st.events[start:]:
            if isinstance(event, GoodsShipped):
                chips[event.player] += event.victory_points
        if actor == seat and isinstance(a, SubmitColonistAllocation):
            _, made = economy(p, st.goods_supply)
            ctr["capacity_short"] += int(made < maximum)
            ctr["capacity_gap"] += max(0, maximum - made)
        inventories[rnd] = sum(p.goods.values())
    require(
        st.game_over
        and state_hash(st) == g["state_hash"]
        and st.ranking_groups == g["ranking_groups"]
        and st.final_scores == {int(k): v for k, v in g["scores"].items()},
        "semantic mismatch",
    )
    if detail:
        finish()
        require(chips[seat] == p.secret_vp, "shipping recall")
        ctr["end_stock"] = sum(p.goods.values())
        ctr["prior_stock"] = inventories.get(max(inventories) - 1, 0)
        ctr["late_lost"] = sum(lost[i] for i in [max(inventories) - 1, max(inventories)])
        ctr["actual_large"] = large_building_bonus(p)
        ctr["gap"] = max(st.final_scores.values()) - st.final_scores[seat]
        ctr["close2"] = int(g["rank"] == 2 and ctr["gap"] <= 2)
        ctr["n"] = 1
    return ctr, roles


def block(arg: tuple) -> dict:
    label, begin, end = arg
    counts: dict = defaultdict(Counter)
    role: dict = defaultdict(Counter)
    hashes = []
    for i in range(begin, end):
        guard()
        g = receipt(f"{label}/{i:04}")
        c, r = replay(g)
        rank = str(g["rank"])
        counts[rank].update(c)
        role[rank].update(r)
        hashes.append(g["state_hash"])
    return dict(counts=counts, roles=role, hash=sha(encode(hashes)), label=label, begin=begin)


def review() -> None:
    from concurrent.futures import ProcessPoolExecutor

    from scripts.night_recovery import exclusive

    with exclusive(DIRS[0] / "controller.lock"):
        require(json.loads(read("ops/p02/observer/closed.json"))["empty"], "active")
        jobs = [
            (label, i, i + 32)
            for label, n in (("screen", 2048), ("selected", 1024), ("control", 1024))
            for i in range(0, n, 32)
        ]
        results = []
        with ProcessPoolExecutor(8) as pool:
            for i in range(0, len(jobs), 8):
                guard(180)
                fs = [pool.submit(block, j) for j in jobs[i : i + 8]]
                for f in fs:
                    data = f.result(timeout=180)
                    pair("review/" + data["label"] + str(data["begin"]) + ".json", encode(data))
                    results.append(data)
                print(len(results), flush=True)
        counts: dict = defaultdict(Counter)
        roles: dict = defaultdict(Counter)
        for obj in results:
            for rank, c in obj["counts"].items():
                counts[rank].update(c)
            for rank, c in obj["roles"].items():
                roles[rank].update(c)
        pair("review/diagnostics.json", encode(dict(counts=counts, roles=roles)))


if __name__ == "__main__":
    review()
