"""Expand Report301 with distinct historical expert trajectories, keeping its dev set."""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess

import full_evolver_train as train
import n09_random_evolver as pilot
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy

store = train.store
RUN = "FULL_EVOLVER_SCALE_02"
ROLE = "N09_RANDOM_EVOLVER_ROLE_CLONE_01"
FILES = [
    "prompts/prompt229_FULL_TRANSFORMER_SCALE.md",
    "scripts/scale_full_evolver.py",
    "scripts/n09_random_evolver_audit.py",
]
BASE = "ccca88329d58777560227825f265173a4f8483bb0835465cd17265153a5dcd87"


def old_bytes(run: str, name: str) -> bytes:
    p, q = [base / run / name for base in store.ROOTS]
    raw = q.read_bytes()
    require(not p.samefile(q) and p.read_bytes() == raw, "source copy " + name)
    return raw


def old(run: str, name: str) -> dict:
    return json.loads(gzip.decompress(old_bytes(run, name + ".json.gz")))


def spec(run: str, split: str, i: int) -> dict:
    def key(label: str) -> str:
        return hashlib.sha256(f"{run}/{split}/{label}/{i}".encode()).hexdigest()

    plan = dict(index=i, seat=i % 4, seed=int(key("game")[:15], 16), namespace=key("pool"))
    if run == RUN and split == "ppo":
        plan["sampling_seed"] = int(key("sample")[:15], 16)
    return plan


class Expanded:
    size = 144
    split = 132

    def __init__(self) -> None:
        first = pilot.receipt(store.ROOTS, "manifest")
        second = old(ROLE, "match/manifest")
        third = old(train.RUN, "schedule")
        require(
            second["commit"] == "425eaf50fbe8616337fbeccf2510609de3039c9c"
            and third["code"] == "e2d5cf9a0b2ac6eb3352782c72f98cc45e1bb322",
            "prior code",
        )
        for k in ("ui", "assets", "policy"):
            require(first[k] == second[k] == third[k], "identity " + k)
        require(store.sha(old_bytes(train.RUN, "ppo/step08.pt")) == BASE, "D weights")
        self.sources = [(pilot.DOMAIN, f"games/{i:03d}", pilot.spec(i)) for i in range(64)]
        more = []
        for run, split, count, pattern, plans in [
            (ROLE, "match", 24, "match/{:02d}A", second["schedule"]),
            (train.RUN, "test", 24, "test/{:02d}A", third["schedule"]["test"]),
            (train.RUN, "ppo", 32, "ppo/game{:02d}rollout", third["schedule"]["ppo"]),
        ]:
            require(plans == [spec(run, split, i) for i in range(count)], "original schedule")
            more.extend((run, pattern.format(i), plan) for i, plan in enumerate(plans))
        self.sources[52:52] = more
        self.plans()

    def plans(self) -> dict:
        schedule = {s: [spec(RUN, s, i) for i in range(n)] for s, n in (("ppo", 128), ("test", 24))}
        data = [p for _, _, p in self.sources]
        total = data + schedule["ppo"] + schedule["test"]
        for key in ("namespace", "seed"):
            require(len({p[key] for p in total}) == 296, "overlap " + key)
        for group, n in [
            (data[:132], 33),
            (data[132:], 3),
            (schedule["ppo"], 32),
            (schedule["test"], 6),
        ]:
            require(
                all(sum(p["seat"] == s for p in group) == n for s in range(4)), "seat imbalance"
            )
        return schedule

    def game(self, i: int) -> tuple:
        run, path, plan = self.sources[i]
        game = old(run, path)
        expected = {str(j): strategy(plan["namespace"], j) for j in range(4) if j != plan["seat"]}
        require(
            game["replay_verified"] and game["spec"] == plan and game["rows"] == expected,
            "teacher source",
        )
        if run != pilot.DOMAIN:
            require(game["arm"] == ("rollout" if path.startswith("ppo/") else "A"), "arm")
        return game, plan

    def examples(self, i: int) -> tuple:
        return train.replay_examples(*self.game(i))

    def verify(self, arrays: list, ends: list, n: int) -> None:
        identity = old(train.RUN, "bc/identity")
        require(ends[51] == 16977 and len(arrays[0]) - n == 3995, "original counts")
        require(
            [store.sha(a[: ends[51]].tobytes() + a[n:].tobytes()) for a in arrays]
            == identity["inputs"],
            "original features or labels changed",
        )
        store.record(
            "bc/sources", dict(sources=self.sources, split=self.split, original=identity["inputs"])
        )


def main() -> None:
    train.init()
    store.RUN = RUN
    from experiment_ops.native import controller_lock

    with controller_lock(store.ROOTS[1] / RUN):
        commit = pilot.source(ROOT, train.FILES + FILES)
        require(store.record("bc/done") is None, "already trained")
        prior = store.record("bc/identity")
        if prior:
            subprocess.run(
                ["git", "diff", "--exit-code", prior["code"], commit, "--", *train.FILES, *FILES],
                cwd=ROOT,
                check=True,
                timeout=30,
            )
            commit = prior["code"]
        train.fit(commit, Expanded())


if __name__ == "__main__":
    main()
