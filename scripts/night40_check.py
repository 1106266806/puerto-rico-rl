"""Independent paired replay and receipt accounting for the sealed R40 evaluation."""

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from n09_random_evolver_audit import strategy
from night40_review import receipt, replay
from r40_ops import DIRS, encode, exclusive, guard, pair, read
from r40_plan import ELITE, require, sha


def verify_job(arg: tuple) -> list:
    label, offset, plans, models = arg
    out = []
    for i, plan in enumerate(plans, offset):
        guard()
        values = []
        for name in ("C2", "Elite"):
            g = receipt(f"confirm-{label}/{name}/{i:04}")
            require(
                g["weights"] == models[name][1] and g["spec"] == plan and plan["seat"] == i % 4,
                "model",
            )
            seat = i % 4
            others = [s for s in range(4) if s != seat]
            require(
                g["rows"] == {str(s): strategy(plan["namespace"], s) for s in others}, "opponents"
            )
            replay(g, False)
            groups = g["ranking_groups"]
            rank = next(j for j, t in enumerate(groups) if seat in t)
            values.append(
                [
                    12 // len(groups[0]) if rank == 0 else 0,
                    1 + sum(map(len, groups[:rank])),
                    int(rank == len(groups) - 1),
                    int(rank <= 1 and sum(map(len, groups[:rank])) <= 1),
                ]
            )
        out.append(values)
    return out


def verify() -> None:
    import numpy as np

    with exclusive(DIRS[0] / "controller.lock"):
        manifest = json.loads(read("inputs/schedule.json"))
        locked = json.loads(read("science/selection.json"))
        models = locked["models"]
        require(locked["winner"] == "C2" and models["Elite"][1] == ELITE, "selection")
        for key, digest in models.values():
            require(sha(read(key)) == digest, "export")
        official = json.loads(read("science/confirmation.json"))
        rng = np.random.default_rng(2026121701)
        totals: np.ndarray = np.zeros((20000, 2), dtype=np.int64)
        blocks = []
        with ProcessPoolExecutor(8) as pool:
            for j, c in enumerate("ABCD"):
                arr = []
                cases = manifest["plans"]["confirm-" + c]
                for offset in range(0, 512, 128):
                    guard(180)
                    fs = [
                        pool.submit(verify_job, (c, i, cases[i : i + 16], models))
                        for i in range(offset, offset + 128, 16)
                    ]
                    for f in fs:
                        arr.extend(f.result(timeout=180))
                batch = np.array(arr)
                for k, arm in enumerate(("challenger", "elite")):
                    ref = official["batches"][j][arm]
                    require(
                        ref["units"] == int(batch[:, k, 0].sum())
                        and ref["rank"] == batch[:, k, 1].mean()
                        and ref["last"] == batch[:, k, 2].mean(),
                        "counts",
                    )
                for s in range(4):
                    sample = batch[s::4, :, 0]
                    require(len(sample) == 128, "stratum")
                    for start in range(0, 20000, 250):
                        draws = rng.integers(128, size=(250, 128))
                        totals[start : start + 250] += sample[draws].sum(1)
                blocks.append(batch)
                print(c, "verified", flush=True)
        allcases = np.concatenate(blocks, axis=0)
        ci = np.quantile((totals[:, 0] - totals[:, 1]) / (2048 * 12), [0.025, 0.975])
        require(np.allclose(ci, official["ci"], atol=1e-12, rtol=0), "interval")
        counts = {}
        for k, name in enumerate(("C2", "Elite")):
            a = allcases[:, k, :]
            counts[name] = dict(
                share=float(a[:, 0].mean() / 12),
                rank=float(a[:, 1].mean()),
                last=float(a[:, 2].mean()),
                top2=float(a[:, 3].mean()),
                solo=float((a[:, 0] == 12).mean()),
                places=dict(Counter(map(str, a[:, 1]))),
            )
        pair(
            "review/recomputed.json",
            encode(dict(counts=counts, ci=ci.tolist(), pairs=len(allcases), verified_replays=4096)),
        )
        print(counts, ci, flush=True)


if __name__ == "__main__":
    verify()
