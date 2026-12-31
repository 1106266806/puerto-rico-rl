from copy import deepcopy

import base as b
import driver as d
from analysis import build
from audit import compare
from main import data
from predict import bootstrap, table
from visible import key, project


def negative():
    p = dict(
        seat=0,
        secret_vp=1,
        selected_role=None,
        goods={"corn": 1},
        quarries=[],
        plantations=[],
        buildings=[],
    )
    v = dict(
        players=[dict(p, seat=k) for k in range(4)],
        events=[],
        role_availability=dict.fromkeys(
            ["mayor", "craftsman", "builder", "captain", "trader"], True
        ),
        vp_supply=20,
        colonist_supply=20,
        goods_supply={},
        trading_house=[],
        cargo_ships=[],
    )
    v["round"] = 17
    w = deepcopy(v)
    w["players"][2]["secret_vp"] = 999
    w["players"].reverse()
    w["plantation_deck"] = [1, 2]
    w["future"] = 1
    b.ck(project(v, 0) == project(w, 0), "private")
    x = project(v, 0)
    z = key(x, "residence", 7)
    w["future"] = 0
    b.ck(z == key(project(w, 0), "residence", 7) == [16, 3, 3, 1, 1], "future")
    v["players"][0]["buildings"] = [dict(kind="small_market", colonists=0)] * 10
    v["role_availability"]["mayor"] = False
    b.ck(key(project(v, 0), "residence", 7) == [16, 3, 1, 0, 1], "finish")
    rows = [(i, i % 4, 0, "Q", 0, 2, z, i % 2) for i in range(20)]
    for f in range(4):
        changed = [(*r[:-1], 1 - r[-1] if r[1] == f else r[-1]) for r in rows]
        b.ck([x[1] for x in table(rows, f)] == [x[1] for x in table(changed, f)], "leak")
        b.ck(next(table(rows, f))[1][0] == sum(r[-1] for r in rows if r[1] != f) / 15, "smooth")
    b.ck(bootstrap({0: [[1.0], [1.0]], 1: [[0.0], [0.0]]}, 27301, 100) == [[0.5, 0.5]], "resample")


def validate():
    negative()
    counts = {}
    seen = set()
    for u, start in enumerate((0, 1024, 2016)):
        src = data(f"qual/{u}/1")
        counts[u] = dict(build(None, src, False))
        for r in src:
            j = r["j"]
            ph = r["ph"]
            if any(y["trigger"] for y in ph):
                seen.add("after_end")
            if any(
                x["size"] == 2 and x["name"] not in ph[-1]["endOn"] and x["face"] == 4
                for x in r["buys"]
            ):
                seen.add("empty")
            if any(h["role"] == "builder" and h["turn"] is None for h in ph):
                seen.add("auto")
            if any(x[3]["action_type"] == "pass_optional_action" for x in r["actions"]):
                seen.add("skip")
            if any(sum(y[1] == j for y in h["ships"]) >= 2 for h in ph):
                seen.add("multiple")
            if any(e[3] == 0 for h in ph for e in h["sales"]):
                seen.add("zero")
            if any(
                not any(x["role"] == "builder" for x in ph[t + 1 :]) for _, t, *_ in r["income"]
            ):
                seen.add("no_builder")
        name = f"drill/independent{u}"
        d.one(name, u, start, 1, 3)
        for x, y in zip(src[:3], data(name), strict=True):
            compare(x, y)
    b.ck(len(seen) == 7, seen)
    b.save(
        "admit.json",
        dict(
            cases=sorted(seen),
            checks=counts,
            negative=True,
            unit=96,
            primary="first_big mayor Q",
            sensitivity="exclude mechanical",
            reference=b.sha(b.dual("definition.json")),
            commands=["test_er.py", "driver.py qual", "driver.py drill"],
        ),
    )
    print("passed", seen, flush=True)


if __name__ == "__main__":
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with b.controller_lock(b.D):
        validate()
        b.ck(min(d.cold()) / b.G >= 6, "probe")
        if not d.exists("analysis_probe.json"):
            b.save("analysis_probe.json", d.supervise("probe", "analysis_probe"))
