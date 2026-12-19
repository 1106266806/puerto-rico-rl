"""Decompose previously sealed games into roles. Only recorded actions can advance state."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation/mix1219"))
from verify import BASE, CUP, JOINT, Readback, get, receipts, rows_in, verify  # noqa: E402

from puerto_rico.core.enums import Good  # noqa: E402
from puerto_rico.core.replay import state_hash  # noqa: E402

__all__ = [
    "BASE",
    "BC",
    "GOODS",
    "JOINT",
    "OUT",
    "ROOT",
    "Readback",
    "Row",
    "digest",
    "get",
    "load",
    "save",
    "select",
    "state_hash",
    "verify",
]

OUT = ROOT / "runs/mix321"
Row = dict[str, Any]
BC = ("B10", "C10")
GOODS = tuple(Good)


def select(block: int) -> list[Row]:
    """Joint tables and the B/C paired replacements. Keep the original row identities."""
    group = f"set{block:02d}"
    cert = get(BASE / "audit" / (group + ".json"))
    path = CUP / group
    verify(
        hashlib.sha256((path / "commit.json").read_bytes()).hexdigest() == cert["commit"], "receipt"
    )
    rows = receipts(path)
    picked = []
    for z in rows:
        rows_in(z)
        p = z["spec"]
        if p["group"] in JOINT or p["candidate"] in BC:
            verify(z["verified"] and p["uid"] in cert["items"], "uncertified")
            picked.append(z)
    verify(len(picked) == 48, "subset")
    return picked


def inventory(st: Any) -> list[list[int]]:
    return [[p.goods[g] for g in GOODS] for p in st.players]


def start(st: Any, step: int) -> Row:
    return dict(
        step=step,
        turn=st.round_index,
        who=st.pending_decision.actor,
        legal=sorted(r.value for r in st.available_roles),
        inv=inventory(st),
        land=[
            [[a.kind.value, a.colonists] for a in p.plantations + p.quarries] for p in st.players
        ],
        city=[[[b.kind.value, b.colonists] for b in p.buildings] for p in st.players],
        ships=[[s.good.value if s.good else "", s.remaining_capacity] for s in st.cargo_ships],
        made=[],
        ship=[],
        sold=[],
        build=[],
        take=[],
    )


def digest(z: Row) -> Row:
    p = z["spec"]
    env: Any = Readback()
    env.reset(seed=p["seed"])
    phases: list[Row] = []
    for step, a in enumerate(z["actions"]):
        st = env.state
        if st.pending_decision.kind.value == "choose_role":
            phases.append(start(st, step))
        role = phases[-1]
        off = st.event_sequence
        env.step(a)
        for e in env.state.events[off:]:
            t = e.event_type.value
            if t == "role_chosen":
                verify(role["who"] == e.actor and e.role.value in role["legal"], "chooser")
                role.update(role=e.role.value, coins=e.bonus_collected)
            elif t == "goods_produced":
                role["made"].extend([e.player, g.value, n] for g, n in e.goods)
            elif t == "goods_shipped":
                role["ship"].append(
                    [e.player, e.good.value, e.quantity, e.victory_points, e.ship_id]
                )
            elif t == "good_sold":
                role["sold"].append([e.player, e.good.value, e.doubloons])
            elif t == "building_built":
                role["build"].append([e.player, e.building.value, e.cost_paid])
            elif t == "plantation_taken":
                role["take"].append([e.player, e.plantation.value, e.from_market])
    verify(
        env.terminated and not env.truncated and state_hash(env.state) == z["terminal"], "terminal"
    )
    verify(len(phases) == 4 * z["rounds"], "missing phase")
    final = inventory(env.state)
    chips = [0] * 4
    for j, r in enumerate(phases):
        net = [v[:] for v in r["inv"]]
        for u, g, n in r["made"]:
            net[u][GOODS.index(g)] += n
        for u, g, _ in r["sold"]:
            net[u][GOODS.index(g)] -= 1
        for u, g, n, v, _ in r["ship"]:
            net[u][GOODS.index(g)] -= n
            har = any(b == "harbor" and cnt for b, cnt in r["city"][u])
            priv = int(u == r["who"] and "priv" not in r)
            if priv:
                r["priv"] = u
            verify(n + priv + int(har) == v, "vp decomposition")
            chips[u] += v
        after = phases[j + 1]["inv"] if j + 1 < len(phases) else final
        r["lost"] = []
        for u in range(4):
            for k, g in enumerate(GOODS):
                n = net[u][k] - after[u][k]
                if n:
                    verify(n > 0 and r["role"] == "captain", "inventory balance")
                    r["lost"].append([u, g.value, n])
    verify(chips == [b[1] for b in z["board"]], "chip balance")
    return dict(
        uid=p["uid"],
        i=p["i"],
        group=p["group"],
        seats=p["seats"],
        focal=p["candidate"],
        phases=phases,
        final=final,
        board=z["board"],
        groups=z["groups"],
        gov=z["governor"],
    )


def save(kind: str, block: int, rows: list[Any]) -> None:
    path = OUT / f"{kind}{block:02d}.json.gz"
    raw = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(gzip.compress(raw, compresslevel=1, mtime=0))
    verify(gzip.decompress(tmp.read_bytes()) == raw, "write")
    tmp.replace(path)


def load(kind: str, block: int) -> list[Row]:
    rows: list[Row] = json.loads(gzip.decompress((OUT / f"{kind}{block:02d}.json.gz").read_bytes()))
    return rows


def run(block: int) -> int:
    rows = [digest(z) for z in select(block)]
    save("phases", block, rows)
    return block


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=5) as pool:
        for b in pool.map(run, range(38)):
            print("verified phase block", b, flush=True)
