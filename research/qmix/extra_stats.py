"""Recheck both G1 batches, replay the extension and resample by independent deck."""

from __future__ import annotations

import csv
import gzip
import json
import time
from typing import Any

import numpy as np
import psutil
from extend import BASE, DEST, NEW, SCRIPT, schedule
from replay import AuditEnv
from report import CONTRAST, FIELDS, metrics
from run import END, ROOT, G, check, encode, h, once

from puerto_rico.core.replay import state_hash
from puerto_rico.core.scoring import large_building_bonus

NAMES = ["Q", "C10", "A10", "B10"]


def audit() -> None:
    old = ROOT / "runs/PR_QMIX_1228_V1"
    previous = json.loads((BASE / "plan.json").read_bytes())
    extra = schedule()
    rawplan = encode(extra)
    check(h(rawplan) == "41748f16170d7849b8a4214dcfe131b6b7316b3f30658070f46e58005fc36099", "plan")
    check(rawplan == (NEW / "plan.json").read_bytes(), "disk plan")
    check(
        len(list(NEW.glob("*.json.gz"))) == len(list((NEW / "receipts").iterdir())) == 200,
        "receipts",
    )
    lock = json.loads((NEW / "freeze.json").read_bytes())
    assets = (BASE / "assets.json").read_bytes()
    check(
        lock["assets"] == h(assets)
        and assets == (NEW / "assets.json").read_bytes()
        and lock["script"] == h(SCRIPT.read_bytes())
        and lock["plan"] == h(rawplan),
        "freeze",
    )
    rows = []
    values = []
    actions = 0
    for i, p in enumerate(previous[:50] + extra):
        if psutil.virtual_memory().available < 4.5 * G:
            raise SystemExit(42)
        check(time.time() < END - 10, "deadline")
        path = old if i < 50 else NEW
        uid = p["uid"]
        raw = (path / (uid + ".json.gz")).read_bytes()
        check(h(raw) == (path / "receipts" / uid).read_text(), "hash")
        rec = json.loads(gzip.decompress(raw))
        check(rec["spec"] == p and rec["verified"] and rec["assets"] == h(assets), "identity")
        board = rec["board"]
        if i >= 50:
            env = AuditEnv()
            env.reset(seed=p["seed"])
            if env.state is None:
                raise ValueError("reset")
            for a in rec["actions"]:
                env.step(a)
            actions += len(rec["actions"])
            check(
                env.terminated and not env.truncated and state_hash(env.state) == rec["terminal"],
                "replay",
            )
            for j, player in enumerate(env.state.players):
                total = env.final_scores[j]
                chips = player.secret_vp
                bonus = large_building_bonus(player)
                check(
                    board[j]
                    == [
                        total,
                        chips,
                        total - chips - bonus,
                        bonus,
                        player.doubloons + player.total_goods,
                    ],
                    "board",
                )
        row: dict[str, Any] = dict(
            batch="old" if i < 50 else "extra",
            uid=uid,
            seed=p["seed"],
            governor=rec["governor"],
            rounds=rec["rounds"],
            steps=len(rec["actions"]),
            terminal=rec["terminal"],
            sha256=h(raw),
            assets=rec["assets"],
        )
        table = []
        for name in NAMES:
            j = p["seats"].index(name)
            m = metrics(board, j)
            table.append(m)
            check(
                m[2]
                == 1
                + sum(
                    len(group)
                    for group in rec["groups"][
                        : next(idx for idx, group in enumerate(rec["groups"]) if j in group)
                    ]
                ),
                "rank",
            )
            row[name + "_seat"] = j
            row[name + "_tie_break"] = board[j][4]
            row.update({name + "_" + k: v for k, v in zip(FIELDS, m, strict=True)})
        q, c = table[:2]
        delta = [int(q[2] < c[2]), int(q[2] == c[2]), int(q[2] > c[2])] + [
            q[k] - c[k] for k in (5, 0, 2, 6, 7, 8)
        ]
        row.update(zip(CONTRAST, delta, strict=True))
        rows.append(row)
        values.append(table + [delta])
        if (i + 1) % 50 == 0:
            print(i + 1, actions, flush=True)
    check(len({r["seed"] for r in rows}) == 225, "distinct")
    DEST.mkdir(parents=True, exist_ok=True)
    for name in ("plan.json", "assets.json", "freeze.json"):
        once(DEST / name, (NEW / name).read_bytes())
    for filename, subset in [("combined.csv", rows), ("extra.csv", rows[50:])]:
        with (DEST / filename).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(subset)
    result = stats(np.array(values))
    once(
        DEST / "summary.json",
        json.dumps(dict(actions=actions, unique=225, results=result), indent=2).encode(),
    )
    for k, v in result.items():
        print(k, [v[x]["share"][0] for x in NAMES], v["Q-C10"]["first_delta"])


def stats(x: Any) -> dict[str, Any]:
    rng = np.random.default_rng(12282027)

    def draws(a: Any) -> Any:
        n = len(a)
        return (rng.multinomial(n, [1 / n] * n, size=20000) @ a.reshape(n, -1) / n).reshape(
            -1, 5, 9
        )

    a = draws(x[:50].reshape(25, 2, 5, 9).mean(axis=1))
    b = draws(x[50:])
    out = {}
    for k, v, t in [("old", x[:50], a), ("extra", x[50:], b), ("combined", x, 0.2 * a + 0.8 * b)]:
        lo, hi = np.percentile(t, [2.5, 97.5], axis=0)
        data = np.stack([v.mean(axis=0), lo, hi], axis=2)
        out[k] = {
            name: dict(zip(FIELDS if j < 4 else CONTRAST, data[j].tolist(), strict=True))
            for j, name in enumerate([*NAMES, "Q-C10"])
        }
    return out
