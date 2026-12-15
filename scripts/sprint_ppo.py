"""On-policy updates with parallel whole games, frozen prefixes and action-level audit."""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import full_evolver_games as jobs
import sprint_analysis as analysis
import sprint_core as core
import sprint_eval as ev
import sprint_play as play
import sprint_train as bc
from full_evolver_audit import audit
from n09_random_evolver import require
from scale_full_audit import ReplayBatch
from sprint_core import store

FILES = analysis.FILES + [
    "scripts/sprint_ppo.py",
    "scripts/scale_full_audit.py",
    "scripts/scale_full_games.py",
]
WIDTH = 16
train = bc.train


def prefix(j: int, parent: dict) -> dict:
    if not j:
        return dict(parent, arm="rollout")
    info = store.record(f"ppo/step{j:02d}")
    return dict(
        arm="rollout",
        run=core.RUN,
        features=parent["features"],
        sha=info["sha"],
        path=f"ppo/step{j:02d}.pt",
    )


def sample(job: tuple) -> tuple:
    p, spec = job
    game, batch = play.play(p, spec, True)
    blob = train.pack(batch)
    game["batch_sha"] = store.sha(blob)
    return game, blob


def key(plan: dict) -> str:
    return f"ppo/game{plan['index']:03d}"


def collect(pool: ProcessPoolExecutor, plans: list, spec: dict) -> tuple:
    require(len(plans) == WIDTH, "rollout group")
    todo = [(p, spec) for p in plans if not store.record(key(p))]
    for (p, _), result in zip(todo, pool.map(sample, todo, timeout=420), strict=True):
        game, blob = result
        store.pair(key(p) + ".pt", blob)
        store.record(key(p), game)
    games = []
    batch = []
    for p in plans:
        game = store.record(key(p))
        ev.check(game, p, spec)
        games.append(game)
        batch.append(train.restore(key(p) + ".pt", game["batch_sha"]))
    return games, batch


def run(workers: int, parent: dict, schedule: list) -> None:
    bc.device()
    import torch

    start = time.monotonic()
    net = play.model_for(parent).cuda()
    require(torch.count_nonzero(net.value.weight) == 0, "untrained value head")
    opt = torch.optim.AdamW(net.parameters(), lr=0.00003, weight_decay=0.01)
    with ProcessPoolExecutor(max_workers=workers, initializer=play.init) as pool:
        for j in range(len(schedule) // WIDTH):
            core.guard(True, 100)
            source = prefix(j, parent)
            unit = f"ppo/step{j + 1:02d}"
            info = store.record(unit)
            if info is None:
                games, batches = collect(pool, schedule[j * WIDTH : (j + 1) * WIDTH], source)
                core.guard(True, 30)
                stats = jobs.optimize(net, opt, batches, j)
                blob = train.pack(
                    dict(
                        model=train.weights(net),
                        optimizer=opt.state_dict(),
                        cpu_rng=torch.get_rng_state(),
                        cuda_rng=torch.cuda.get_rng_state(),
                    )
                )
                store.pair(unit + ".pt", blob)
                info = store.record(
                    unit,
                    dict(
                        index=j + 1,
                        sha=store.sha(blob),
                        previous=source["sha"],
                        mean_rank=mean(g["rank"] for g in games),
                        mean_reward=mean(g["reward"] for g in games),
                        **stats,
                    ),
                )
            require(info["previous"] == source["sha"] and info["index"] == j + 1, "chain")
            obj = train.restore(unit + ".pt", info["sha"])
            net.load_state_dict(obj["model"])
            opt.load_state_dict(obj["optimizer"])
            torch.set_rng_state(obj["cpu_rng"])
            torch.cuda.set_rng_state(obj["cuda_rng"])
            print(
                "PPO",
                (j + 1) * WIDTH,
                info["n"],
                info["steps"],
                round(info["mean_reward"], 3),
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
            if j + 1 in (4, 16):
                arm = "P" + str((j + 1) * WIDTH)
                store.record("candidates/" + arm, dict(prefix(j + 1, parent), arm=arm))
    store.record("ppo/done", dict(parent=parent, final=prefix(16, parent)))


def reader() -> None:
    core.setup()
    sys.path.insert(0, str(core.ROOT / "src"))
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)


def check_group(job: tuple) -> dict:
    import torch

    j, plans, source, info = job
    core.guard()
    model = play.model_for(source)
    games = []
    with play.features(source["features"]):
        for p in plans:
            game = store.record(key(p))
            ev.check(game, p, source)
            batch = train.restore(key(p) + ".pt", game["batch_sha"])
            check = ReplayBatch(model, p, batch)
            audit(game, p, source["sha"], "rollout", {}, check)
            require(check.j == game["choices"] and all(len(a) == check.j for a in batch), "traces")
            require(torch.equal(batch[-1], torch.full_like(batch[-1], game["reward"])), "targets")
            games.append(game)
    require(
        info["mean_rank"] == mean(g["rank"] for g in games)
        and info["mean_reward"] == mean(g["reward"] for g in games),
        "PPO outcomes",
    )
    require(
        info["n"] == sum(g["choices"] for g in games)
        and info["steps"] == 2 * ((info["n"] + 127) // 128),
        "PPO budget",
    )
    require(info["previous"] == source["sha"] and info["index"] == j + 1, "audit chain")
    require(store.sha(store.pair(f"ppo/step{j + 1:02d}.pt")) == info["sha"], "model")
    return dict(
        **info,
        ranks=[g["rank"] for g in games],
        rewards=[g["reward"] for g in games],
        hashes=[g["state_hash"] for g in games],
    )


def verify(workers: int, parent: dict, schedule: list) -> None:
    require(store.record("ppo/done") == dict(parent=parent, final=prefix(16, parent)), "done")
    work = [
        (
            j,
            schedule[j * WIDTH : (j + 1) * WIDTH],
            prefix(j, parent),
            store.record(f"ppo/step{j + 1:02d}"),
        )
        for j in range(16)
    ]
    with ProcessPoolExecutor(max_workers=workers, initializer=reader) as pool:
        results = list(pool.map(check_group, work, timeout=420))
    store.record("audit/ppo", dict(parent=parent, steps=results))
    print(
        "verified",
        len(results) * WIDTH,
        "PPO games",
        sum(r["n"] for r in results),
        "decisions",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(1 <= args.workers <= 10, "workers")
    screen = store.record("screen")
    parent = screen["winner"]
    require(analysis.best(screen["results"], analysis.BASE) == parent["arm"], "BC selection")
    require(parent == store.record("candidates/" + parent["arm"]), "BC identity")
    schedule = core.schedule()["ppo"]
    core.freeze("ppo", FILES, dict(parent=parent, plans=schedule, width=WIDTH))
    if args.verify:
        verify(args.workers, parent, schedule)
    else:
        run(args.workers, parent, schedule)


if __name__ == "__main__":
    main()
