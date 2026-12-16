"""Independent FCT review from raw semantic records, plus ledger and denominator checks."""

import json
from concurrent.futures import ProcessPoolExecutor

from n09_random_evolver_audit import strategy
from night40_review import replay
from r40_ops import DIRS, encode, exclusive, guard, pair, read, sha
from r40_plan import require
from r40_session import load


def verify(item: tuple) -> list:
    t, name, offset, plans, digest = item
    rows = []
    for i, p in enumerate(plans, offset):
        g = load(f"FCT/study/{t}/{name}/{i:04}")
        require(g["spec"] == p and g["weights"] == digest, "lock")
        seat = i % 4
        if t in list("ABCD"):
            require(
                g["rows"] == {str(s): strategy(p["namespace"], s) for s in range(4) if s != seat},
                "rows",
            )
        replay(g, False)
        top = g["ranking_groups"][0]
        rows.append(12 // len(top) if seat in top else 0)
    return rows


def run() -> None:
    import numpy as np

    with exclusive(DIRS[0] / "controller.lock"):
        study = json.loads(read("FCT/results.json"))
        plans = json.loads(read("FCT/plan.json"))["plans"]
        lock = json.loads(read("FCT/lock.json"))
        models = lock["models"]
        require(lock["sequence"] == ["Elite", "S", "M", "L", "N"], "order")
        rng = np.random.default_rng(2026121703)
        draws: np.ndarray = np.zeros((20000, 5), dtype=np.int64)
        with ProcessPoolExecutor(8) as pool:
            for j, t in enumerate(["A", "B", "C", "D", "E6", "Strategic"]):
                scores = []
                for name in lock["sequence"]:
                    guard(180)
                    spec = models[name]
                    require(sha(read(spec[0])) == spec[1], "weights")
                    jobs = [
                        (t, name, i, plans[t][i : i + 16], spec[1])
                        for i in range(0, len(plans[t]), 16)
                    ]
                    values = sum(pool.map(verify, jobs, timeout=180), [])
                    summary = study["batches"][j] if j < 4 else study["transfer"][t]
                    require(
                        sum(values) == summary[name]["units"] and len(values) == summary[name]["n"],
                        "batch",
                    )
                    scores.append(values)
                print(t, "verified", flush=True)
                if j < 4:
                    for seat in range(4):
                        values = np.asarray(scores).T[seat::4]
                        idx = rng.integers(128, size=(20000, 128))
                        for column in range(5):
                            draws[:, column] += values[idx, column].sum(1)
        e, s, m, longer, n = draws.T / (12 * 2048)
        for k, x in {
            "duration": (longer + n - s - m) / 2,
            "mix": (m + n - s - longer) / 2,
            "interaction": n - m - longer + s,
            "M-S": m - s,
            "L-S": longer - s,
            "N-S": n - s,
            "M-Elite": m - e,
            "L-Elite": longer - e,
            "N-Elite": n - e,
        }.items():
            require(
                np.allclose(
                    np.percentile(x, [2.5 / 9, 2.5, 97.5, 100 - 2.5 / 9]),
                    study["intervals"][k]["ci"],
                    rtol=0,
                    atol=1e-12,
                ),
                "interval",
            )
        ledger = {}
        for path in (DIRS[0] / "FCT").rglob("*"):
            if path.is_file():
                name = path.relative_to(DIRS[0]).as_posix()
                ledger[name] = sha(read(name))
                if name.endswith(".ref"):
                    h = json.loads(read(name))["sha"]
                    target = "objects/" + h + ".gz"
                    require(sha(read(target)) == h, "receipt")
                    ledger[target] = h
        for i in range(1, 4):
            origin = load(f"science/C{i}/step128")["model"][1]
            for j in range(128):
                d = load(f"FCT/study/L{i}/step{j + 1:03}")
                require(
                    d["parent"] == origin
                    and d["rep"] == i
                    and [g["spec"] for g in d["games"]] == plans[f"train{i}"][j * 16 : j * 16 + 16],
                    "chain",
                )
                path, origin = d["model"]
                require(sha(read(path)) == origin, "training")
                ledger[path] = origin
        print(
            pair(
                "FCT/verified.json",
                encode(
                    dict(sha256=ledger, n_ci=np.percentile(n, [2.5, 97.5]).tolist(), replays=11520)
                ),
            ),
            flush=True,
        )


if __name__ == "__main__":
    run()
