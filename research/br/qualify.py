from control import avail, base, floor, paused, run, tiers, watch

from land_ops import DIRS, get, native, raw, require, save, time, unpack
from unit import exists, fetch


def qualify():
    from land_review import equal

    h = get("inputs.json")["C"][0]
    qualified: dict[str, dict] = {"train": {}, "eval": {}}
    for phase in qualified:
        last = 0
        prev = 1
        for w in tiers:
            demand = max(base(w), 4.5 + last * w / prev)
            if avail() < demand:
                print("defer", phase, w, demand, avail(), flush=True)
                break
            keys = []
            for a in ["G", "S"] if phase == "train" else ["E"]:
                if a == "E":
                    key = f"compare/{w}"
                    spec = [
                        "compare",
                        1,
                        0,
                        a,
                        [h, fetch("check/1/G")["model"], fetch("check/1/S")["model"]],
                    ]
                else:
                    key = f"check/{w}/{a}"
                    spec = ["check", 1, 0, a, h]
                v = run(key, spec, w)
                ref = fetch(key.replace(f"/{w}", "/1", 1))
                require(v["games"] == ref["games"], "trace equivalence")
                if a != "E":
                    equal(unpack(raw(v["model"])), unpack(raw(ref["model"])))
                    equal(v["report"], ref["report"])
                keys.append(get(key + ".ok"))
            last = max(m["peak"] for m in keys)
            prev = w
            qualified[phase][str(w)] = dict(
                peak=last,
                seconds=sum(m["elapsed"] for m in keys),
                floor=floor(w, last),
                low=min(m["low"] for m in keys),
            )
        require(qualified[phase], "minimum")
    save("tiers.json", qualified)
    print(qualified, flush=True)


def recover():
    from land_review import equal

    q = get("tiers.json")["train"]
    for branch in ["live", "cold"]:
        h = get("inputs.json")["C"][0]
        for i in range(9):
            while not paused():
                allowed = [int(w) for w, m in q.items() if m["floor"] <= avail()]
                if allowed:
                    break
                time.sleep(30)
            require(not paused(), "pause")
            w = min(allowed, key=lambda w: q[str(w)]["seconds"])
            a = "GS"[i % 2]
            v = run(f"recover/{branch}/{i}", ["recover", 1, i, a, h], w)
            h = v["model"]
            if branch == "cold":
                r = fetch(f"recover/live/{i}")
                require(r["games"] == v["games"] and r["report"] == v["report"], "cold")
                equal(unpack(raw(h)), unpack(raw(r["model"])))
        if branch == "live" and not exists("continuous.json"):
            watch("continuous", "continuous")
    save("recovery.json", dict(cold=9, live=get("continuous.json")))


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        if not exists("tiers.json"):
            qualify()
        recover()
