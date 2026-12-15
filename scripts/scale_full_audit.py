"""Independent trace, sampling, model identity and stratified matched analysis."""

from __future__ import annotations

import json
import random
import subprocess
import sys
from collections import Counter
from statistics import mean
from typing import Any

import scale_full_evolver as scale
import scale_full_games as games302
from full_evolver_audit import audit
from full_evolver_train import ROOT, restore, store
from n09_random_evolver import require


class ReplayBatch:
    """Check the sampled action and PPO targets against each pre-action state."""

    def __init__(self, net: Any, plan: dict, batch: list) -> None:
        import torch

        self.net = net
        self.rng = torch.Generator().manual_seed(plan["sampling_seed"])
        self.batch = batch
        self.j = 0

    def __call__(self, data: tuple, choice: int) -> None:
        import torch

        j = self.j
        x, k, e, y, old, value, _ = self.batch
        inputs = [torch.from_numpy(a) for a in data]
        for a, t in zip(inputs, (x, k, e), strict=True):
            require(torch.equal(a, t[j]), "pre-action observation")
        with torch.inference_mode():
            logits, v = self.net(*[a[None] for a in inputs])
            sample = torch.multinomial(logits.softmax(1), 1, generator=self.rng).item()
            require(choice == sample == y[j].item(), "sampled action")
            require(logits.log_softmax(1)[0, choice].item() == old[j].item(), "log probability")
            require(v[0].item() == value[j].item(), "value")
        self.j += 1


def contrasts(cases: list[dict]) -> dict:
    import numpy as np

    rng = random.Random(20261217)
    indices = np.array([rng.randrange(6) for _ in range(10000 * 24)]).reshape(10000, 4, 6)
    sels = np.arange(4)[None, :, None] + indices * 4
    results = {}
    for parent, child in (("D", "C"), ("B", "C"), ("D", "B")):
        gains = np.array([c[parent]["rank"] - c[child]["rank"] for c in cases])
        lo, hi = np.quantile(gains[sels].mean((1, 2)), [0.05 / 6, 1 - 0.05 / 6], method="linear")
        results[child + "_vs_" + parent] = dict(
            gain=float(gains.mean()),
            ci=[lo, hi],
            outcomes=[int((np.sign(gains) == i).sum()) for i in (1, 0, -1)],
            expand=bool(gains.mean() >= 0.10 and lo > 0),
        )
    return results


def main() -> None:
    store.low_priority()
    verify()


def verify() -> None:
    store.RUN = scale.RUN
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    from full_evolver_policy import Policy

    torch.set_num_threads(1)
    surface = store.record("schedule")
    files = scale.train.FILES + scale.FILES + games302.jobs.EXTRA + games302.Comparison.files
    code = scale.pilot.source(
        ROOT, files + ["scripts/full_evolver_audit.py", "scripts/scale_full_audit.py"]
    )
    subprocess.run(
        ["git", "diff", "--exit-code", surface["code"], code, "--", *files],
        cwd=ROOT,
        timeout=30,
        check=True,
    )
    bc = store.record("bc/done")
    require(games302.Comparison().plans() == surface["schedule"], "registration")
    best = min(bc["history"], key=lambda r: r["dev_ce"])
    require(best == bc["best"] and best["sha"] == surface["bc"], "selection")
    require(
        [r["epoch"] for r in bc["history"]] == list(range(1, 17)) and bc["params"] == 186562,
        "BC budget",
    )
    for item in bc["history"]:
        require(store.sha(store.pair(item["path"])) == item["sha"], "BC digest")
        require(
            store.sha(store.pair(f"bc/resume{item['epoch']:02d}.pt")) == item["resume_sha"],
            "optimizer digest",
        )
    tag = best["sha"]
    net = Policy().eval()
    net.load_state_dict(restore(best["path"], tag))
    summaries = []
    for j in range(1, 33):
        store.protect()
        unit = f"ppo/step{j:02d}"
        info = store.record(unit)
        require(info["previous"] == tag and info["index"] == j, "PPO chain")
        require(store.sha(store.pair(unit + ".pt")) == info["sha"], "PPO digest")
        games = []
        for i in range(4 * j - 4, 4 * j):
            p = f"ppo/game{i:02d}rollout"
            game = store.record(p)
            plan = surface["schedule"]["ppo"][i]
            batch = restore(p + ".pt", game["batch_sha"])
            verify = ReplayBatch(net, plan, batch)
            audit(game, plan, tag, "rollout", {}, verify)
            require(
                verify.j == game["choices"] and all(len(t) == verify.j for t in batch), "trace size"
            )
            require(
                torch.equal(batch[-1], torch.full_like(batch[-1], game["reward"])), "reward targets"
            )
            games.append(game)
        require(info["n"] == sum(r["choices"] for r in games), "rollout sizes")
        require(info["mean_rank"] == mean(r["rank"] for r in games), "training rank")
        require(info["mean_reward"] == mean(r["reward"] for r in games), "training return")
        tag = info["sha"]
        net.load_state_dict(restore(unit + ".pt", tag)["model"])
        require(info["steps"] == 2 * ((info["n"] + 127) // 128), "optimizer step count")
        summaries.append(info)
        if j % 8 == 0:
            print("verified PPO games", 4 * j, flush=True)
    require(
        store.record("ppo/locked") == dict(sha=tag, source=best["sha"], updates=32),
        "final checkpoint",
    )
    tags = dict(D=scale.BASE, B=summaries[7]["sha"], C=tag)
    require(tags == store.record("test/identities"), "test weights")
    models = {k: Policy().eval() for k in "DBC"}
    models["D"].load_state_dict(games302.reference())
    models["B"].load_state_dict(restore("ppo/step08.pt", tags["B"])["model"])
    models["C"].load_state_dict(restore("ppo/step32.pt", tag)["model"])
    cases = []
    for i in range(24):
        store.protect()
        row = {
            a: audit(
                store.record(f"test/{i:02d}{a}"), surface["schedule"]["test"][i], tags[a], a, models
            )
            for a in "DBC"
        }
        if not row["C"]["changes"]:
            require(row["C"]["hash"] == row["B"]["hash"], "unexplained divergence")
        row["spec"] = surface["schedule"]["test"][i]
        cases.append(row)
        if i % 8 == 7:
            print("verified triples", i + 1, flush=True)

    def aggregate(k):
        return dict(
            **{name: mean(c[k][name] for c in cases) for name in ("first", "rank", "vp", "margin")},
            ranks=[sum(c[k]["rank"] == j for c in cases) for j in range(1, 5)],
        )

    summary = {k: aggregate(k) for k in "DBC"}
    changed = sum((Counter(c["C"]["changes"]) for c in cases), Counter())
    counts = sum((Counter(c["C"]["counts"]) for c in cases), Counter())
    results = dict(
        arms=summary,
        comparisons=contrasts(cases),
        changed=dict(changed),
        counts=dict(counts),
        changed_games=sum(bool(c["C"]["changes"]) for c in cases),
    )
    print(json.dumps(results, indent=2))
    body = dict(
        tags=tags, bc=bc, ppo=summaries, code=surface["code"], outcomes=results, cases=cases
    )
    store.record("verified", body)
    (ROOT / "reports/evidence/report302_scale.json").write_text(
        json.dumps(body, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
