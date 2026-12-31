import csv
import gzip
import time
from collections import Counter, defaultdict

import base as b
import numpy as np
from ledger import one
from main import data
from predict import bootstrap, evaluate

HEAD = {
    "games": "share rank last margin total chips face bonus board hash signals",
    "opportunity": "action phase round triggered decision chosen alternatives count passed",
    "building": "asset opportunities eligible first_action chosen_first bought first_purchase cost round first_staff active hits",
    "mix": "simultaneous order first_sale",
    "role_options": "role legal options picked_optional picked",
    "build_turn": "action phase round turn auto balance before candidates affordable preempted taken triggered keys",
    "purchases": "action phase round asset serial cost face spaces triggered first_staff active triggers remaining_builders remaining_roles reward savings changes",
    "big": "action phase round asset cost group triggered fills mechanical university immediate mayors own_mayor opportunities first_staff mayor_entries changes active face reward status",
    "cash": "action phase round asset cost cutoff stop opportunities staffed hits amount paid reason no_builder auto_only first_payback",
    "triggers": "action phase asset relevant event active_choice reason amount context",
    "hospice": "action phase round first_staff options uses active early settlers",
    "line": "action phase asset good production sale quantity old_stock",
    "quarry": "action phase round tier staffed saved decisive savings",
    "funding": "action asset lot source paid income face reward",
    "money": "lot action phase round source value builder status balance gaps purchase asset active critical spent income face reward",
    "phases": "action phase round role owner bonus cash before after production sales ships waste purchases",
    "windows": "action phase round role owner window length start stop absolute cash change chips face sold shipped",
    "production": "action phase round owner player stop initial output sold shipped waste final first_sale first_ship first_rich reach10 economic chooser role repeated missed",
    "trade": "action phase round owner status bonus earnings own mean highest strongest net vs_highest vs_strongest large active reward critical short",
    "shipping": "action phase round good ship type alternate legal rich before kept sale own forced_last",
    "features": "action phase asset X",
    "labels": "action asset target value",
    "oof": "index arm seat action asset target fold round observed A B C loss_A loss_B loss_C back_A back_B back_C",
    "errors": "asset target arm rows openings sum A B C back_A back_B back_C B_C A_C A_B sufficient",
    "coverage": "arm asset target fold seat period rows",
    "calibration": "arm asset target method bin rows forecast actual",
    "examples": "type success index arm seat round action phase detail",
    "folds": "index seat fold",
}
GLOBAL = {"errors", "coverage", "calibration", "oof", "examples", "folds"}


def heading(k):
    return ([] if k in GLOBAL else ["index", "arm", "seat"]) + HEAD[k].split()


def unpack(v):
    return b.enc(v).decode() if isinstance(v, (tuple, dict, list)) else v


class Output:
    def __init__(self, path):
        self.handles = {}
        self.writers = {}
        self.path = path
        self.n = Counter()
        if path:
            path.mkdir(parents=True, exist_ok=False)
            for k in HEAD:
                f = (
                    gzip.open(
                        path / (k + ".csv.gz"), "wt", encoding="utf8", newline="", compresslevel=1
                    )
                    if k != "games"
                    else (path / "games.csv").open("w", encoding="utf-8-sig", newline="")
                )
                self.handles[k] = f
                self.writers[k] = csv.writer(f)
                self.writers[k].writerow(heading(k))

    def write(self, k, row):
        b.ck(len(row) == len(heading(k)), (k, len(row), len(heading(k))))
        self.n[k] += 1
        if self.path:
            self.writers[k].writerow([unpack(v) for v in row])

    def close(self):
        for f in self.handles.values():
            f.close()


def build(path, source, full):
    out = Output(path)
    wr = out.write
    folds = b.dual("folds.bin")
    plans = b.get("plans.json")
    for i, f in enumerate(folds):
        wr("folds", [i, plans[i]["seat"], f])
    bank = defaultdict(list)
    examples = {}
    building = defaultdict(Counter)
    stats = defaultdict(dict)
    seen = set()

    def case(k, ok, line):
        if line[1] != "Q":
            return
        ix = (k, int(bool(ok)))
        if ix not in examples or (line[0], line[4]) < (examples[ix][0], examples[ix][4]):
            examples[ix] = line

    def add(asset, label, i, j, a, ix, rd, x, y):
        bank[asset, label].append((i, folds[i], j, a, ix, rd, x, y))
        wr("labels", [i, a, j, ix, asset, label, y])

    for r in source:
        i, a, j = r["i"], r["a"], r["j"]
        b.ck((i, a) not in seen and plans[i]["seat"] == j, "duplicate")
        seen.add((i, a))

        def count(n, o, x, buys, arm=a):
            c = building[arm, n]
            c.update(
                dict(
                    games=1,
                    options=len(o),
                    eligible=int(bool(o)),
                    chosen_first=int(bool(o and o[0][-1])),
                    bought=int(bool(x)),
                    first=int(bool(x and buys[0] == x)),
                    cost=x.get("cost", 0),
                    rd=x.get("rd", 0),
                    ever=int(x.get("first") is not None),
                    active=x.get("occupied", 0),
                    known=int(x.get("triggers") is not None),
                    hits=x.get("triggers") or 0,
                )
            )

        for ix, t, n, x, _v in r["features"]:
            wr("features", [i, a, j, ix, t, n, x])
        y = one(r, wr, add, case, count)
        stats[a][i] = y
        wr("games", [i, a, j, *y, r["board"], r["hash"], r["signals"]])
        if len(seen) % 1536 == 0:
            print("derived", len(seen), flush=True)
    for k, v in sorted(examples.items()):
        wr("examples", [*k, *v])
    if full:
        b.ck(len(seen) == 18432 and len(building) == 207, "full")
        for a in b.ORDER:
            b.ck(len(stats[a]) == 2048, "arm")
        results = evaluate(bank, wr)
        score = {a: np.mean([stats[a][i] for i in range(2048)], axis=0).tolist() for a in b.ORDER}
        pairs = defaultdict(list)
        for i, p in enumerate(plans):
            pairs[p["seat"]].append(
                np.concatenate(
                    [np.subtract(stats[x][i], stats[y][i]) for x, y in ["QZ", "ZP", "QP"]]
                )
            )
        ci = bootstrap(pairs, 27302)
        meta = dict(
            scores=score,
            main=results,
            intervals=ci,
            counts=out.n,
            buildings={a + "/" + n: dict(z) for (a, n), z in building.items()},
        )
        (path / "results.json").write_bytes(b.enc(meta))
    out.close()
    return out.n


def source():
    for u in range(3):
        for t in range(64):
            b.ck(time.time() < b.DRAIN, "time")
            yield from data(f"work/{u}/{t:02}")


def main():
    b.ck(b.get("extracted.json")["work"] == 18432, "complete")
    path = b.D / "scratch" / str(time.time_ns())
    build(path, source(), True)
    manifest = {}
    for p in path.iterdir():
        k = "tables/" + p.name
        manifest[k] = b.put(k, p.read_bytes())
    b.save("tables.json", manifest)


if __name__ == "__main__":
    main()
