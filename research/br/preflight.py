import re

from study import Resource

from land_ops import DIRS, ID, ROOTS, G, get, native, raw, read, require, save, sha, unpack
from unit import fetch


def historical():
    seeds = {r["seed"] for ss in get("schedule.json").values() for r in ss}
    audit = {}
    for root in ROOTS[0].glob("PR_*"):
        if root.name == ID:
            continue
        for pattern in (
            "*/*schedule*.json",
            "*/*plan*.json",
            "*/*scenario*.json",
            "*/perf/scenarios.json",
            "*/*seed*.json",
            "*/inputs/*schedule*.json",
        ):
            for p in root.glob(pattern):
                if not p.is_file():
                    continue
                data = p.read_bytes()
                numbers = set(
                    map(int, re.findall(rb"(?<![0-9a-zA-Z])[0-9]{1,20}(?![0-9a-zA-Z])", data))
                )
                require(not numbers.intersection(seeds), "old seed collision")
                audit[p.relative_to(ROOTS[0]).as_posix()] = [sha(data), len(numbers)]
    require(len(audit) >= 8, "historical")
    save("historical.json", audit)
    return audit


def audit_resources():
    from land_review import equal

    save(
        "repair/01.json",
        dict(
            reason="Initial engineering cold snapshot not sampled over ten seconds. "
            "Verify new per-pool gate on exact probes with Job and dual recovery.",
            quota="fault",
            original=16,
            additional=40,
            limit=192,
            keys=["fault/train", "fault/eval"],
            source=sha(read("tiers.json")),
        ),
    )
    for phase, reference in [("train", "check/1/G"), ("eval", "compare/1")]:
        r = fetch(reference)
        key = "fault/" + phase
        v = Resource(phase).submit(key, r["spec"])
        require(v["games"] == r["games"], "gate trajectories")
        if phase == "train":
            equal(unpack(raw(v["model"])), unpack(raw(r["model"])))
        z = get(key + ".cold")
        require(len(z["samples"]) == 11 and min(z["samples"]) >= G * z["threshold"], "ten seconds")
        require(get(key + ".ok")["empty"], "job")
        require(fetch(key) == v, "duplicate")
    save("gate.json", dict(count=40, passed=True))


def proof():
    for section, n in [("check", 160), ("compare", 120), ("recover", 288), ("fault", 56)]:
        counted = 0
        for path in (DIRS[0] / section).rglob("*.reserve"):
            k = path.relative_to(DIRS[0]).as_posix()[:-8]
            g = fetch(k)
            size = len(g["games"])
            require(
                get(k + ".reserve")["count"]
                == get(k + ".sent")["count"]
                == get(k + ".done")["count"]
                == size
                and get(k + ".ok")["empty"],
                "ledger",
            )
            counted += size
        require(counted == n, "engineering")
        print(section, counted, flush=True)


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        print(len(historical()), "historical", flush=True)
        audit_resources()
        proof()
        from time import sleep

        from control import avail, watch

        samples = []
        for i in range(11):
            if i:
                sleep(1)
            samples.append(avail())
        require(min(samples) >= 6, "review cold")
        if not (DIRS[0] / "reviewproof.json").exists():
            save("reviewproof.json", watch("reviewprobe", "reviewprobe"))
