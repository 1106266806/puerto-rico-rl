"""Recompute registered comparisons from matched table receipts. No policy training."""

from __future__ import annotations

import random
import sys
from collections import Counter
from statistics import mean
from typing import Any

import sprint_analysis as analysis
import sprint_arena as arena
import sprint_core as core
import sprint_crosscheck as cross
import sprint_extra as extra
import sprint_stats as stats
from n09_random_evolver import require
from sprint_core import store

sys.path.insert(0, str(core.ROOT / "src"))

COMPARISONS = [("S", "B"), ("S", "N")]
SWAPS = [("R", "B"), ("O", "B"), ("S", "R"), ("S", "O")]
MAIN = ["S", "B", "N", "D"]
MODELS = {
    "S": "名次加权模仿 · Elite",
    "B": "132 局示范 + 32 局 PPO",
    "D": "52 局示范 + 32 局 PPO",
    "N": "历史策略 N09_P",
    "E": "随机 Evolver 1.52",
    "Plain": "原特征扩量",
    "Public": "增加可见特征",
    "Elite": "按名次加权",
    "Repeat": "独立种子复现 Public",
    "P64": "Elite + 64 局 PPO",
    "P256": "Elite + 256 局 PPO",
    "Pair": "单次干预偏好学习",
    "Distill": "三教师蒸馏",
    "R": "仅选角换用 S",
    "O": "仅选角保留 B",
}


def required(key: str) -> dict:
    result = store.record(key)
    require(isinstance(result, dict), "missing " + key)
    return result


def outcome(game: dict) -> dict:
    scores = game["scores"]
    seat = game["spec"]["seat"]
    vp = scores[str(seat)]
    return dict(
        rank=game["rank"], win=game["win"], vp=vp, margin=vp - (sum(scores.values()) - vp) / 3
    )


def arena_stats(games: list[dict]) -> dict:
    """Bootstrap whole four-game seed groups, never individual games."""
    import numpy as np

    require(
        len(games) == 192 and [g["spec"]["group"] for g in games] == [i // 4 for i in range(192)],
        "group ordering",
    )

    def summary(items: list) -> dict:
        ranks = [g["rank"] for g in items]
        return dict(
            n=len(items),
            rank=mean(ranks),
            first=mean(x["win"] for x in items),
            margin=mean(x["margin"] for x in items),
            vp=mean(x["vp"] for x in items),
            ranks=[ranks.count(i) for i in range(1, 5)],
        )

    arms = {}
    for a in ("S", "B", "N", "E"):
        records = [g["grades"][a] for g in games]
        require(
            Counter(g["seat"] for g in records) == dict.fromkeys(range(4), 48), "rotation balance"
        )
        arms[a] = dict(
            summary(records),
            by_seat=[summary([x for x in records if x["seat"] == s]) for s in range(4)],
        )
    rng = random.Random(20261225)
    sel = np.fromiter((rng.randrange(48) for _ in range(20000 * 48)), dtype=int).reshape(20000, 48)
    comparisons = {}
    for a, b in COMPARISONS:
        deltas = (
            np.asarray([g["grades"][b]["rank"] - g["grades"][a]["rank"] for g in games])
            .reshape(48, 4)
            .mean(axis=1)
        )
        gain = float(deltas.mean())
        lo, hi = np.quantile(deltas[sel].mean(axis=1), [0.0125, 0.9875], method="linear").tolist()
        comparisons[a + "_vs_" + b] = dict(
            gain=gain,
            ci=[lo, hi],
            outcomes=[int((np.sign(deltas) == v).sum()) for v in (1, 0, -1)],
            expand=gain >= 0.10 and lo > 0,
            **{k + "_gain": arms[a][k] - arms[b][k] for k in ("first", "vp", "margin")},
        )
    return dict(arms=arms, comparisons=comparisons, groups=48)


def direct() -> tuple:
    obj = required("arena/done")
    policies = arena.policies()
    require(obj["policies"] == policies, "arena identity")
    rows = []
    for game, p, sha in zip(obj["games"], arena.plans(), obj["hashes"], strict=True):
        arena.check(game, p, policies)
        require(game["state_hash"] == sha, "arena terminal hash")
        rows.append(
            dict(
                index=p["index"],
                group=p["group"],
                case=p["case"],
                seed=str(p["seed"]),
                lineup=p["lineup"],
                row=next(iter(game["rows"].values())),
                grades=game["grades"],
                terminal=sha,
            )
        )
    return arena_stats(obj["games"]), rows


def transfer() -> tuple:
    tables = {}
    records = []
    for k, (table, plans) in enumerate(extra.plans().items()):
        cases = [dict(spec=p) for p in plans]
        for arm in ("S", "B", "N"):
            root = f"extra/{table}/{arm}"
            policy = extra.identity(arm)
            done = required(root + "/done")
            require(done["policy"] == policy, "transfer policy")
            for p, case, sha in zip(plans, cases, done["hashes"], strict=True):
                g = required(f"{root}/{p['index']:04d}")
                extra.check(g, p, policy)
                require(g["state_hash"] == sha, "transfer terminal hash")
                case[arm] = g
                records.append(flat(table, arm, g))
        tables[table] = stats.compare(cases, COMPARISONS, 20261221 + k, alpha=0.05 / 4)
        print("verified", table, "on", len(cases), "matched scenarios", flush=True)
    return tables, records


def flat(split: str, arm: str, game: dict) -> dict:
    p = game["spec"]
    return dict(
        split=split,
        index=p["index"],
        seed=str(p["seed"]),
        seat=p["seat"],
        arm=arm,
        **outcome(game),
        terminal=game["state_hash"],
    )


TEXT = {
    "settler": "开拓者",
    "mayor": "市长",
    "builder": "建筑师",
    "craftsman": "工匠",
    "trader": "商人",
    "captain": "船长",
    "prospector": "淘金者",
    "quarry": "采石场",
    "corn": "玉米",
    "indigo": "靛蓝",
    "sugar": "糖",
    "tobacco": "烟草",
    "coffee": "咖啡",
    "small_indigo_plant": "小靛蓝厂",
    "large_indigo_plant": "大靛蓝厂",
    "small_sugar_mill": "小糖厂",
    "large_sugar_mill": "大糖厂",
    "tobacco_storage": "烟草厂",
    "coffee_roaster": "咖啡烘焙厂",
    "small_market": "小市场",
    "large_market": "大市场",
    "hacienda": "庄园",
    "construction_hut": "建筑工棚",
    "hospice": "救济院",
    "office": "办公室",
    "small_warehouse": "小仓库",
    "large_warehouse": "大仓库",
    "factory": "工厂",
    "university": "大学",
    "harbor": "港口",
    "wharf": "私人码头",
    "residence": "住宅",
    "customs_house": "海关",
    "city_hall": "市政厅",
    "fortress": "要塞",
    "guild_hall": "公会大厅",
    "choose_role": "选角",
    "choose_building_or_pass": "建造",
    "choose_plantation_or_quarry": "选地",
    "choose_good_or_pass": "交易",
    "choose_shipment": "装船",
    "storage_plan": "留货",
    "colonist_allocation": "派工",
    "choose_craftsman_production": "生产",
    "choose_craftsman_bonus_good": "生产奖励",
    "wharf_option": "使用私人码头",
    "wharf_shipment": "私人码头装运",
    "pass_optional_action": "跳过",
    "produce_goods": "生产",
    "use_university": "使用大学",
    "use_hacienda": "使用庄园",
    "use_hospice": "使用救济院",
    "hacienda_option": "庄园",
    "hospice_option": "救济院",
    "university_option": "大学",
}


def label(state: Any, action: dict) -> str:
    typ = action["action_type"]
    if typ == "choose_plantation":
        if action["take_quarry"]:
            return "采石场"
        tile = action["plantation"] or str(state.face_up_plantations[action["market_index"]])
        return (
            TEXT[tile]
            + "田"
            + (
                f"（位置 {action['market_index'] + 1}）"
                if action["market_index"] is not None
                else ""
            )
        )
    if typ == "submit_colonist_allocation":
        player = state.players[state.current_actor]

        def target(key: str) -> str:
            area, idx = key.split(":")
            if area == "quarry":
                return "采石场" + str(int(idx) + 1)
            if area in ("building", "plantation"):
                slots = player.buildings if area == "building" else player.plantations
                return TEXT[slots[int(idx)].kind.value] + (
                    "田" + str(int(idx) + 1) if area == "plantation" else ""
                )
            return key

        return "、".join(f"{target(key)}×{n}" for key, n in action["placements"] if n) or "无派工"
    if "goods_by_type" in action:
        return "、".join(f"{TEXT[g]}×{n}" for g, n in action["goods_by_type"] if n) or "不保留"
    if "good" in action:
        return {
            "ship_goods": "船 " + str(action.get("ship_id")) + " · ",
            "use_wharf": "私人码头 · ",
        }.get(typ, "") + TEXT[action["good"]]
    key = action.get("role", action.get("building", typ))
    return TEXT.get(key, key)


def divergence(plan: dict, old: dict, new: dict) -> dict | None:
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.replay import action_from_dict

    state = new_game(seed=plan["seed"])
    for idx, (b, s) in enumerate(zip(old["actions"], new["actions"], strict=True)):
        if b != s:
            d = state.pending_decision
            require(d.actor == plan["seat"], "opponent diverged before focal")
            key = d.kind.value
            return dict(
                round=state.round_index,
                kind=TEXT.get(key, key),
                old=label(state, b),
                new=label(state, s),
                step=idx + 1,
                domain=key,
            )
        apply_action(state, action_from_dict(b))
    require(old["state_hash"] == new["state_hash"], "equal replay, changed terminal")
    return None


def primary() -> tuple:
    result = required("result")
    cases, policies = analysis.verified("blind", MAIN)
    require(policies == result["policies"], "main identity")
    require(stats.compare(cases, analysis.FINAL, analysis.SEED) == result["results"], "main data")
    records = []
    view = []
    for case in cases:
        spec = case["spec"]
        i = spec["index"]
        if i % 32 == 0:
            core.guard()
        full = {}
        for a in MAIN:
            if a in ("S", "B"):
                g = required(f"blind/{a}/{i:04d}")
                require(
                    g["state_hash"] == case[a]["state_hash"] and g["spec"] == spec,
                    "unaligned actions",
                )
                full[a] = g
            records.append(flat("blind", a, case[a]))
        rows = case["B"]["rows"]
        view.append(
            dict(
                index=i,
                seed=str(spec["seed"]),
                seat=spec["seat"],
                rows=[rows[key] for key in sorted(rows)],
                **{a: outcome(case[a]) for a in MAIN},
                divergence=divergence(spec, full["B"], full["S"]),
            )
        )
    return result["results"], view, records


def additional(group: str) -> tuple:
    """Reconstruct the paired family and verify which tables are aliases of primary runs."""
    summary = required(group + "/done")
    if group == "ablate":
        arms = cross.GROUP + ["B"]
        contrasts = cross.PAIRS
        seed = 20261228
        aliases = {required("selection")["winner"]["arm"]: "S", "B": "B"}
    else:
        require(group == "switch", "unknown group")
        arms = ["R", "O", "S", "B"]
        contrasts = SWAPS
        seed = 20261229
        aliases = {"S": "S", "B": "B"}
    cases = [dict(spec=p) for p in core.schedule()["blind"]]
    rows = []
    for a in arms:
        games = required(f"{group}/{a}/done")["games"]
        for c, g in zip(cases, games, strict=True):
            require(g["spec"] == c["spec"] and g["replay_verified"], "extra game identity")
            c[a] = g
            if a not in aliases:
                rows.append(flat(group, a, g))
        if a in aliases:
            source = required("audit/blind/" + aliases[a])["games"]
            for old, g in zip(source, games, strict=True):
                require(
                    all(
                        old[k] == g[k]
                        for k in ("weights", "state_hash", "rank", "win", "scores", "rows")
                    ),
                    "shared primary arm changed",
                )
    result = stats.compare(cases, contrasts, seed)
    require(result == summary["results"], "post-lock comparison")
    return result, rows
