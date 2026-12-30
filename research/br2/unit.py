# ruff: noqa: E402, I001
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "br"))
from concurrent.futures import ProcessPoolExecutor

import play

from land_ops import (
    DIRS,
    ID,
    WIN,
    G,
    encode,
    get,
    guard,
    gzip,
    json,
    math,
    native,
    os,
    pack,
    pair,
    psutil,
    random,
    raw,
    read,
    require,
    save,
    sha,
    time,
    unpack,
)


def digest(domain, j, i, k):
    return sha(encode([ID, WIN, domain, j, i, k]))


def plans(domain, j, i, n, rows):
    def one(q):
        def seed(k):
            return int(digest(domain, j, q, k)[:15], 16)

        return dict(
            domain=domain,
            rep=j,
            index=q,
            seat=q % 4,
            seed=seed("opening"),
            sampling_seed=seed("sample"),
            namespace=digest(domain, j, q, "bots"),
            lineup=[random.Random(seed(k)).choice(rows) for k in range(3)],
        )

    return [one(q) for q in range(i, i + n)]


def schedule():
    rows = get("inputs.json")["train"]
    out = {}
    seen = set()
    for d, count, m in [
        ("train", 512, 3),
        ("eval", 256, 3),
        ("check", 16, 1),
        ("compare", 4, 1),
        ("recover", 144, 1),
        ("fault", 16, 1),
    ]:
        for j in range(1, m + 1):
            xs = plans(d, j, 0, count, rows)
            out[d + str(j)] = xs
            for x in xs:
                require(x["seed"] not in seen, "collision")
                seen.add(x["seed"])
    return out


def exists(name):
    return any((p / name).exists() for p in DIRS)


def fetch(key):
    ref = key + ".ref"
    if not exists(ref):
        return None
    if not (DIRS[0] / ref).exists():
        data = (DIRS[1] / ref).read_bytes()
        require(json.loads(data)["key"] == key, "partial")
        body = read(key + ".gz")
        require(sha(body) == json.loads(data)["sha"], "partial object")
        pair(ref, data)
    r = get(ref)
    body = read(key + ".gz")
    require(r["key"] == key and r["sha"] == sha(body), "ref")
    v = json.loads(gzip.decompress(body))
    if "model" in v:
        raw(v["model"])
    return v


def commit(key, v, interrupt=False):
    h = pair(key + ".gz", gzip.compress(encode(v), compresslevel=1, mtime=0))
    r = encode(dict(key=key, sha=h))
    if interrupt:
        native.once(DIRS[1] / (key + ".ref"), r)
        sys.exit(73)
    pair(key + ".ref", r)
    require(encode(fetch(key)) == encode(v), "commit")


def opt_start():
    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    require(torch.cuda.mem_get_info()[0] >= 1.5 * G, "VRAM")


def update(h, t, groups, games, shuffle, live=None):
    import torch
    from ppo import optimize, restore, snapshot

    net, opt, c = live or restore(raw(h), 1, "C", 384 + t)
    require(c["cursor"] == 10240 + 16 * t and len(opt.param_groups) == 2, "source")
    for b, g in zip(groups, games, strict=True):
        require(
            len(b[-1]) == g["choices"] and torch.equal(b[-1], torch.full_like(b[-1], g["win"])),
            "reward",
        )
    require(torch.cuda.mem_get_info()[0] >= 1.5 * G, "VRAM")
    report = optimize(net, opt, groups, shuffle)
    require(
        report["n"] == sum(g["choices"] for g in games)
        and report["steps"] == 2 * math.ceil(report["n"] / 128),
        "steps",
    )
    data = snapshot(net, opt, c, report, h, "C", shuffle)
    new = unpack(data)
    require(not new["bonus"] and new["parent"] == h and new["cursor"] == c["cursor"] + 16, "child")
    return data, report, (net, opt, new)


def tasks(spec):
    d, j, t, a, h = spec
    testing = d in ("eval", "compare")
    n = 4 if testing else 16
    cases = get("schedule.json")[d + str(j)][t * n : (t + 1) * n]
    require(len(cases) == n, "count")
    if testing:
        return [
            (p, label, v, b, False)
            for p in cases
            for label, v in zip("OGS", h, strict=True)
            for b in ("Q", "C")
        ]
    return [(p, a, h, "R" if a == "G" else "Q", True) for p in cases]


def unit(key, spec, w):
    guard(True)
    require(not exists(key + ".ref"), "duplicate")
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    d, j, t, a, h = spec
    args = tasks(spec)
    with ProcessPoolExecutor(w, initializer=play.init) as pool:
        guard(True)
        save(
            key + (".retry.sent" if key == "train/1/G/013" else ".sent"),
            dict(spec=spec, count=len(args), workers=w),
        )
        results = list(pool.map(play.play, args, timeout=650))
    games = [g for g, _ in results]
    require(
        all(
            g["replay_verified"] and g["spec"] == p and g["weight"] == v and g["table"] == b
            for g, (p, label, v, b, s) in zip(games, args, strict=True)
        ),
        "games",
    )
    save(key + ".done", dict(count=len(games), digest=sha(encode(games))))
    v = dict(games=games, spec=spec)
    guard()
    if args[0][-1]:
        opt_start()
        groups = [unpack(b) for _, b in results]
        shuffle = int(digest(d, j, t, "shuffle")[:15], 16)
        data, report, _ = update(h, t, groups, games, shuffle)
        model = pair("models/" + sha(data) + ".pt", data)
        v.update(model=model, report=report, shuffle=shuffle)
        if d == "recover" and "live" in key:
            pair(key + ".samples", pack(groups))
    commit(key, v, d == "fault")


def continuous():
    from land_review import equal

    opt_start()
    live = None
    for t in range(9):
        key = f"recover/live/{t}"
        v = fetch(key)
        data, r, live = update(
            v["spec"][-1], t, unpack(read(key + ".samples")), v["games"], v["shuffle"], live
        )
        equal(unpack(data), unpack(raw(v["model"])))
        equal(v["report"], r)
    save("continuous.json", dict(equal=9))


if __name__ == "__main__":
    native.ORIGIN = float(get("window.json")["origin"])
    if sys.argv[1] == "reviewprobe":
        import numpy as np
        from review import replay

        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        for a in fetch("compare/1")["games"]:
            replay(a)
        from statistics_br import bootstrap

        bootstrap(np.zeros((3, 4, 64, 6)), 200)
    elif sys.argv[1] == "reviewall":
        import runpy

        runpy.run_module("statistics_br", run_name="__main__")
    elif sys.argv[1] == "continuous":
        continuous()
    elif sys.argv[1] == "testjob":
        import subprocess

        child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(40)"])
        print("tree", os.getpid(), child.pid, flush=True)
        time.sleep(40)
    else:
        unit(*json.loads(sys.argv[1]))
