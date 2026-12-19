"""Recheck sealed mixed-table receipts offline, without invoking a model or controller."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import psutil  # noqa: E402

from n09_random_evolver_audit import strategy  # noqa: E402
from puerto_rico.core.catalog import BUILDING_CATALOG  # noqa: E402
from puerto_rico.core.replay import state_hash  # noqa: E402
from puerto_rico.core.scoring import large_building_bonus  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402

CODE = "PR_MIX_1219_V1"
BASE = ROOT / "runs" / CODE
CUP = BASE / "cup"
OLD = ("First", "Legacy", "Strategic", "Quarry")
FOCAL = ("N0", "A10", "B10", "C10")
MAIN = ("EEE", "EER", "EEH", "ERH")
JOINT = ("JE6", "JRandom", "JOld", "JN0")
OUT = BASE / "audit"


def verify(t: bool, msg: str) -> None:
    if not t:
        raise ValueError(msg)


def sha(x: bytes) -> str:
    return hashlib.sha256(x).hexdigest()


def get(path: Path) -> Any:
    return json.loads(path.read_bytes())


def key(i: int, s: str) -> str:
    return sha(f"{CODE}/cup/{i}/{s}".encode())


def table_check(p: dict[str, Any]) -> None:
    i = p["i"]
    seats = p["seats"]
    group = p["group"]
    joint = group in JOINT
    verify(group in MAIN + JOINT, "unknown league")
    verify(p["domain"] == "cup" and len(seats) == 4, "identity")
    verify(p["seed"] == int(key(i, "joint" if joint else "deck")[:15], 16), "deck")
    verify(p["namespace"] == key(i, "jointpool" if joint else "pool"), "namespace")
    verify(p["random_seed"] == int(key(i, "jointR" if joint else "random")[:15], 16), "random")
    legacy = OLD[(i + i // 4) % 4]
    if joint:
        guest = group[1:]
        verify(seats[(i + 3) % 4] == (legacy if guest == "Old" else guest), "guest")
        verify(set(seats) > set(FOCAL[1:]) and p["candidate"] == "joint", "joint")
    else:
        f = p["candidate"]
        verify(f in FOCAL and p["seat"] == i % 4 and seats[i % 4] == f, "focal")
        other = list(seats)
        other.pop(i % 4)
        verify(
            sorted(other) == sorted({"R": "Random", "H": legacy, "E": "E"}[a] for a in group),
            "lineup",
        )


def rows_in(record: dict[str, Any]) -> None:
    p = record["spec"]
    table_check(p)
    evo = {
        str(j): 6 if b == "E6" else strategy(p["namespace"], j)
        for j, b in enumerate(p["seats"])
        if b in ("E", "E6")
    }
    streams = {j: int(sha(f"battle-evolver:{p['namespace']}:{j}".encode())[:6], 16) for j in evo}
    verify(record["rows"] == evo and record["streams"] == streams, "workbook identities")
    verify(len(set(evo.values())) == len(evo), "duplicate profiles")


def ranking(board: list[list[int]]) -> list[list[int]]:
    scores = [(v[0], v[4]) for v in board]
    return [[j for j, v in enumerate(scores) if v == k] for k in sorted(set(scores), reverse=True)]


class Readback(PuertoRicoEnv):
    """No policy reads this replay. Preserve the codec, legal masks and core step."""

    def _metadata(self) -> dict[str, Any]:
        return {}

    def observe(self, player_id: int) -> dict[str, Any]:
        self._ensure_micro()
        return {}


def audit(record: dict[str, Any]) -> dict[str, Any]:
    rows_in(record)
    p = record["spec"]
    env = Readback()
    env.reset(seed=p["seed"])
    rng = random.Random(p["random_seed"])
    random_steps = random_multi = passes = pass_allowed = 0
    for a in record["actions"]:
        who = p["seats"][env.agent_selection]
        if who in ("Random", "First"):
            mask = env.action_mask()
            legal = [j for j, m in enumerate(mask) if m]
            if who == "Random":
                random_steps += 1
                random_multi += int(len(legal) > 1)
                pass_allowed += int(112 in legal and len(legal) > 1)
                passes += int(a == 112 and len(legal) > 1)
                verify(legal[rng.randrange(len(legal))] == a, "random action")
            else:
                verify(legal[0] == a, "first legal")
        env.step(a)
    st = env.state
    if st is None:
        raise ValueError("empty match")
    verify(env.terminated and not env.truncated and record["verified"], "not terminal")
    verify(
        env.ruleset_version == "basic-4p-v2"
        and env.action_schema_version == 3
        and env.observation_schema_version == 2,
        "protocol",
    )
    verify(
        state_hash(st) == record["terminal"]
        and st.initial_governor == record["governor"]
        and st.round_index == record["rounds"],
        "end state",
    )
    stats: list[Counter[str]] = [Counter() for _ in range(4)]
    chooser = -1
    for event in st.events:
        e: Any = event
        t = e.event_type.value
        if t == "role_chosen":
            chooser = e.actor
            stats[chooser]["role_" + e.role.value] += 1
            stats[chooser]["role_coins"] += e.bonus_collected
            if e.role.value == "trader":
                stats[chooser]["trader_net3"] += 3 * e.bonus_collected
        elif t == "goods_produced":
            stats[e.player]["production"] += sum(n for _, n in e.goods)
        elif t == "goods_shipped":
            stats[e.player]["vp"] += e.victory_points
            stats[e.player]["shipped"] += e.quantity
            if chooser != e.player:
                stats[e.player]["follow_vp"] += e.victory_points
        elif t == "good_sold":
            stats[e.player]["sales"] += e.doubloons
            stats[chooser]["trader_net3"] += e.doubloons * (3 if e.player == chooser else -1)
        elif t == "building_built":
            stats[e.player]["buildings"] += 1
            stats[e.player]["printed"] += BUILDING_CATALOG[e.building].vp
            if stats[e.player]["buildings"] == 1:
                stats[e.player]["market_first"] = int(e.building.value == "small_market")
    for k, u in enumerate(st.players):
        z = stats[k]
        v = large_building_bonus(u)
        expected = [
            z["vp"] + z["printed"] + v,
            z["vp"],
            z["printed"],
            v,
            u.doubloons + u.total_goods,
        ]
        verify(expected == record["board"][k] and z["vp"] == u.secret_vp, "score")
    verify(ranking(record["board"]) == record["groups"] == env.ranking_groups, "ties")
    return dict(
        stats=stats,
        steps=len(record["actions"]),
        random_steps=random_steps,
        random_multi=random_multi,
        passes=passes,
        pass_allowed=pass_allowed,
    )


def receipts(d: Path) -> list[dict[str, Any]]:
    manifest = get(d / "commit.json")
    hashed = manifest["hashes"]
    plans = get(d / "dispatch.json")
    verify(len(hashed) == len(plans) == len(list(d.glob("*.json.gz"))) == 80, "block size")
    verify(set(hashed) == {p["uid"] for p in plans}, "keys")
    data = []
    for p in plans:
        f = d / (p["uid"] + ".json.gz")
        raw = f.read_bytes()
        verify(sha(raw) == hashed[p["uid"]], "receipt checksum")
        row = json.loads(gzip.decompress(raw))
        verify(row["spec"] == p, "wrong case")
        data.append(row)
    return data


def readback(d: Path) -> dict[str, Any]:
    checks = sha((d / "commit.json").read_bytes())
    path = OUT / (d.name + ".json")
    if not path.exists():
        start = time.monotonic()
        doc = {r["spec"]["uid"]: audit(r) for r in receipts(d)}
        payload = json.dumps(dict(commit=checks, items=doc), sort_keys=True, separators=(",", ":"))
        tmp = path.with_suffix(".part")
        with tmp.open("x", encoding="utf-8") as f:
            f.write(payload)
        tmp.rename(path)
        print(d.name, len(doc), round(time.monotonic() - start, 2), flush=True)
    obj = get(path)
    verify(obj["commit"] == checks and len(obj["items"]) == 80, "stale readback")
    facts: dict[str, Any] = obj["items"]
    return facts


if __name__ == "__main__":
    psutil.Process().nice(psutil.IDLE_PRIORITY_CLASS)
    OUT.mkdir(parents=True, exist_ok=True)
    for commit in sorted(CUP.glob("set*/commit.json")):
        verify(psutil.virtual_memory().available > 6 * 2**30, "memory")
        readback(commit.parent)
