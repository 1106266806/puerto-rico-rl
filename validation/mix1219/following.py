"""Exploratory readback of joint games. No additional policy actions."""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil
from verify import BASE, CUP, FOCAL, JOINT, Readback, get, receipts, sha, verify

from puerto_rico.core.replay import state_hash

DIR = BASE / "following"
NAMES = (*FOCAL[1:], "Guest")
Row = dict[str, Any]


def phases(z: Row) -> list[Row]:
    p = z["spec"]
    seat = [t if t in NAMES else "Guest" for t in p["seats"]]
    verify(len(set(seat)) == 4, "joint")
    env = Readback()
    env.reset(seed=p["seed"])
    for a in z["actions"]:
        env.step(a)
    verify(env.state is not None and state_hash(env.state) == z["terminal"], "state")
    result: list[Row] = []
    unavailable: set[str] = set()
    r = 0
    if env.state is None:
        raise ValueError("incomplete")
    for event in env.state.events:
        e: Any = event
        if e.event_type.value == "role_chosen":
            if r != e.round_index:
                unavailable.clear()
                r = e.round_index
            verify(e.role.value not in unavailable, "repeated role")
            result.append(
                dict(
                    round=r,
                    chooser=seat[e.actor],
                    role=e.role.value,
                    captain_free="captain" not in unavailable,
                    sales=[0] * 4,
                    chips=[0] * 4,
                    made=[0] * 4,
                )
            )
            unavailable.add(e.role.value)
        elif e.event_type.value == "goods_shipped":
            result[-1]["chips"][NAMES.index(seat[e.player])] += e.victory_points
        elif e.event_type.value == "good_sold":
            result[-1]["sales"][NAMES.index(seat[e.player])] += e.doubloons
        elif e.event_type.value == "goods_produced":
            result[-1]["made"][NAMES.index(seat[e.player])] += sum(n for _, n in e.goods)
    verify(len(result) == 4 * z["rounds"], "incomplete round")
    for j, x in enumerate(seat):
        verify(sum(y["chips"][NAMES.index(x)] for y in result) == z["board"][j][1], "VP")
    return result


def turns(z: Row) -> list[Row]:
    roles = phases(z)
    ans = []
    for j, r in enumerate(roles):
        if r["role"] != "craftsman":
            continue
        follow = []
        for rr in roles[j + 1 :]:
            if rr["role"] == "craftsman":
                break
            follow.append(rr)
        after = roles[j + 1] if j + 1 < len(roles) else None
        item = dict(
            chooser=r["chooser"],
            made=r["made"],
            round=r["round"],
            next=after["role"] if after else "end",
            actor=after["chooser"] if after else None,
            available=bool(after and after["captain_free"]),
            calls=[w["chooser"] for w in follow if w["role"] == "captain"],
        )
        for metric in ("chips", "sales"):
            item[metric] = [sum(a[metric][i] for a in follow) for i in range(4)]
        ans.append(item)
    return ans


def read(d: Path) -> Row:
    folder = DIR / (d.name + ".json")
    commit = sha((d / "commit.json").read_bytes())
    if not folder.exists():
        rows = {z["spec"]["uid"]: turns(z) for z in receipts(d) if z["spec"]["group"] in JOINT}
        tmp = folder.with_suffix(".part")
        tmp.write_text(
            json.dumps(dict(commit=commit, items=rows), separators=(",", ":")), encoding="utf-8"
        )
        tmp.rename(folder)
    saved: Row = get(folder)
    verify(saved["commit"] == commit and len(saved["items"]) == 16, "different batch")
    return saved


def stats(blocks: int) -> Row:
    games = {}
    for j in range(blocks):
        batch = get(DIR / f"set{j:02d}.json")
        verify(
            batch["commit"] == sha((CUP / f"set{j:02d}" / "commit.json").read_bytes()), "mismatch"
        )
        games.update(batch["items"])
    verify(len(games) == 16 * blocks, "count")
    result: Row = {}
    for model in FOCAL[1:]:
        windows = [r for x in games.values() for r in x if r["chooser"] == model]
        count = len(windows)
        verify(count > 0, "production")
        turn: Row = dict(
            n=count, per_game=count / len(games), next=Counter(r["next"] for r in windows)
        )
        turn["response"] = {}
        for who in NAMES:
            chance = [r for r in windows if r["actor"] == who and r["available"]]
            turn["response"][who] = [sum(r["next"] == "captain" for r in chance), len(chance)]
        for field in ("chips", "made", "sales"):
            turn[field] = {
                x: sum(w[field][j] for w in windows) / count for j, x in enumerate(NAMES)
            }
        result[model] = turn
    return result


if __name__ == "__main__":
    psutil.Process().nice(psutil.IDLE_PRIORITY_CLASS)
    DIR.mkdir(parents=True, exist_ok=True)
    sealed = sorted(CUP.glob("set*/commit.json"))
    for d in sealed:
        verify(psutil.virtual_memory().available > 6 * 2**30, "memory")
        t = time.monotonic()
        read(d.parent)
        if time.monotonic() - t > 0.1:
            print(d.parent.name, round(time.monotonic() - t, 2), flush=True)
    if "--final" in sys.argv:
        verify(get(CUP / "done.json")["blocks"] == len(sealed), "final")
        print(json.dumps(stats(len(sealed))))
