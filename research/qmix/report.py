"""Recount saved results independently, retaining both legs on each draw."""

from __future__ import annotations

import csv
import gzip
import json
import os
from collections import Counter
from typing import Any

os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
import numpy as np  # noqa: E402
from run import OUT, ROOT, SELF, check, encode, h, once, plans  # noqa: E402

NAMES = [
    ["Q", "C10", "A10", "B10"],
    ["Q", "C10", "B10", "E6"],
    ["Q", "C10", "B10", "Random"],
    ["Q", "C10", "E-low", "E-high"],
    ["Q", "C10", "E", "Old"],
]
FIELDS = "share sole rank top2 last total chips buildings bonus".split()
CONTRAST = "ahead tied behind margin first_delta rank_delta".split() + [
    "chips_delta",
    "buildings_delta",
    "bonus_delta",
]
DEST = ROOT / "reports/evidence/qmix1228"


def verify(plan: list[dict[str, Any]]) -> None:
    check(len(plan) == 250 and len({p["uid"] for p in plan}) == 250, "size")
    for field in ("seed", "namespace", "random_seed"):
        check(len({p[field] for p in plan}) == 125, field)
    streams = []
    for a, b in zip(plan[::2], plan[1::2], strict=True):
        seats = [{"Q": "C10", "C10": "Q"}.get(x, x) for x in a["seats"]]
        check(dict(a, uid=a["uid"][:-1] + "1", leg=1, seats=seats) == b, "swap")
        check(len(set(a["expected"].values())) == len(a["expected"]), "pool")
        streams.extend(a["streams"].values())
    check(len(streams) == len(set(streams)), "streams")
    for g in range(1, 6):
        games = [p["seats"] for p in plan if p["group"] == g]
        for x in ["Q", "C10"]:
            check(
                sorted(Counter(s.index(x) for s in games).values()) == [12, 12, 13, 13], "balance"
            )
        check(sum(s.index("Q") < s.index("C10") for s in games) == 25, "order")
        check(
            sorted(Counter((s.index("Q") - s.index("C10")) % 4 for s in games).values())
            in ([16, 17, 17], [16, 16, 18]),
            "offset",
        )
    check(
        sorted(Counter(x for s in games for x in s if x not in ("Q", "C10", "E")).values())
        == [12, 12, 12, 14],
        "legacy",
    )


def metrics(board: list[list[int]], j: int) -> list[float]:
    keys = [(b[0], b[4]) for b in board]
    k = keys[j]
    rank = 1 + sum(v > k for v in keys)
    check(sum(board[j][1:4]) == k[0], "components")
    return [
        float(rank == 1) / keys.count(k),
        int(rank == 1 and keys.count(k) == 1),
        rank,
        int(rank <= 2),
        int(k == min(keys)),
        *board[j][:4],
    ]


def recount() -> tuple[list[dict[str, Any]], Any]:
    plan = plans()
    verify(plan)
    lock = json.loads((OUT / "freeze.json").read_bytes())
    check(
        lock["script"] == h(SELF.read_bytes())
        and lock["plan"] == h(encode(plan))
        and lock["assets"] == h((OUT / "assets.json").read_bytes()),
        "freeze",
    )
    check(
        len(list(OUT.glob("*.json.gz"))) == len(list((OUT / "receipts").iterdir())) == 250,
        "receipts",
    )
    data = []
    rows = []
    for p in plan:
        uid = p["uid"]
        raw = (OUT / (uid + ".json.gz")).read_bytes()
        check(h(raw) == (OUT / "receipts" / uid).read_text(), "receipt")
        r = json.loads(gzip.decompress(raw))
        check(
            r["verified"]
            and r["actions"]
            and r["spec"] == p
            and r["assets"] == lock["assets"]
            and r["rows"] == p["expected"]
            and r["streams"] == p["streams"],
            uid,
        )
        board = r["board"]
        keys = [(b[0], b[4]) for b in board]
        check(
            [sorted(s) for s in r["groups"]]
            == [
                [j for j, v in enumerate(keys) if v == key]
                for key in sorted(set(keys), reverse=True)
            ],
            "rank",
        )
        row: dict[str, Any] = {
            k: p[k] for k in ("uid", "group", "i", "leg", "seed", "random_seed", "namespace")
        }
        row.update(
            governor=r["governor"],
            rounds=r["rounds"],
            steps=len(r["actions"]),
            terminal=r["terminal"],
            sha256=h(raw),
            assets=r["assets"],
        )
        table = {}
        for j, x in enumerate(p["seats"]):
            label = x
            if x == "E" and p["group"] == 4:
                label = "E-low" if j == p["seats"].index("E") else "E-high"
            if p["group"] == 5 and x not in ("Q", "C10", "E"):
                label = "Old"
            table[label] = metrics(board, j)
            for k, v in dict(
                player=x,
                slot=label,
                evolver=r["rows"].get(str(j)),
                stream=r["streams"].get(str(j)),
                tie_break=board[j][4],
                **dict(zip(FIELDS, table[label], strict=True)),
            ).items():
                row[f"s{j}_{k}"] = v
        check(abs(sum(v[0] for v in table.values()) - 1) < 1e-10, "shares")
        q, c = table["Q"], table["C10"]
        contrast = [int(q[2] < c[2]), int(q[2] == c[2]), int(q[2] > c[2])] + [
            q[k] - c[k] for k in (5, 0, 2, 6, 7, 8)
        ]
        row.update(zip(CONTRAST, contrast, strict=True))
        rows.append(row)
        data.append([table[x] for x in NAMES[p["group"] - 1]] + [contrast])
    return rows, np.array(data).reshape(5, 25, 2, 5, 9)


def summarize(data: Any) -> dict[str, Any]:
    rng = np.random.default_rng(12282026)
    # Each bootstrap draw samples 25 pairs per group, maintaining equal weights.
    pair = data.mean(axis=2)
    boot = np.stack(
        [rng.multinomial(25, [0.04] * 25, size=20000) @ x.reshape(25, -1) / 25 for x in pair]
    ).reshape(5, 20000, 5, 9)
    means = pair.mean(axis=1)

    def stat(v: float, s: Any) -> list[float]:
        return [float(v), *np.percentile(s, [2.5, 97.5]).tolist()]

    out: dict[str, Any] = {}
    for g in range(6):
        m = means[g] if g < 5 else means.mean(axis=0)
        b = boot[g] if g < 5 else boot.mean(axis=0)
        names = NAMES[g] if g < 5 else ["Q", "C10", "guest1", "guest2"]
        out[f"G{g + 1}" if g < 5 else "overall"] = {
            name: {
                k: stat(m[j, col], b[:, j, col])
                for col, k in enumerate(CONTRAST if j == 4 else FIELDS)
            }
            for j, name in enumerate([*names, "Q-C10"])
        }
    out["comparisons"] = {}
    for name, a, b0, c, d in [
        ("Q G3-G1", 2, 0, 0, 0),
        ("Q G3-G2", 2, 0, 1, 0),
        ("B10 G3-G2", 2, 2, 1, 2),
        ("B10 G3-G1", 2, 2, 0, 3),
        ("B10-Q G3", 2, 2, 2, 0),
        ("B10-C10 G3", 2, 2, 2, 1),
    ]:
        out["comparisons"][name] = stat(
            means[a, b0, 0] - means[c, d, 0], boot[a, :, b0, 0] - boot[c, :, d, 0]
        )
    return out


if __name__ == "__main__":
    rows, data = recount()
    result = summarize(data)
    DEST.mkdir(exist_ok=True, parents=True)
    for file in ["plan.json", "assets.json", "freeze.json"]:
        once(DEST / file, (OUT / file).read_bytes())
    once(DEST / "summary.json", json.dumps(result, ensure_ascii=False, indent=2).encode())
    with (DEST / "games.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(result["comparisons"])
    for k, v in list(result.items())[:6]:
        print(
            k,
            [(x, round(m["share"][0] * 100, 2)) for x, m in list(v.items())[:4]],
            v["Q-C10"]["margin"],
        )
