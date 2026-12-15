"""Select on audited development rows only, then report the registered comparisons."""

from __future__ import annotations

import argparse
import json
from statistics import mean

import sprint_audit as audit
import sprint_core as core
import sprint_eval as ev
import sprint_stats as stats
import sprint_train as train
from n09_random_evolver import require
from sprint_core import store

FILES = list(
    dict.fromkeys(
        audit.FILES + train.FILES + ["scripts/sprint_analysis.py", "scripts/sprint_stats.py"]
    )
)
BASE = list(train.ARMS)
PPO = ["P64", "P256"]
SEED = 20261218
FINAL = [("S", "B"), ("S", "N"), ("B", "D")]


def verified(split: str, arms: list[str]) -> tuple:
    plans = core.schedule()[split]
    cases = [dict(spec=p) for p in plans]
    policies = {}
    for arm in arms:
        root = split + "/" + arm
        data = store.record("audit/" + root)
        policy = ev.identity(arm, split)
        require(
            data and data["policy"] == policy and data["n"] == len(plans),
            "incomplete audit " + root,
        )
        require(
            store.record(root + "/done") == dict(policy=policy, hashes=data["hashes"]),
            "receipts " + root,
        )
        require(len(data["games"]) == len(plans), "game count")
        policies[arm] = policy
        for index, (case, game) in enumerate(zip(cases, data["games"], strict=True)):
            ev.check(game, case["spec"], policy)
            require(game["state_hash"] == data["hashes"][index], "terminal hash")
            case[arm] = game
    return cases, policies


def best(summary: dict, arms: list[str]) -> str:
    def key(name):
        a = summary["arms"][name]
        return a["rank"], -a["first"], -a["margin"], name

    return min(arms, key=key)


def compute(stage: str, extra: list[str]) -> None:
    core.setup()
    core.guard(seconds=30)
    if stage == "final":
        require(store.record("selection") and not extra, "winner not locked")
        split, arms, contrasts, path = "blind", ["S", "B", "N", "D"], FINAL, "result"
    else:
        split = "dev"
        arms = BASE + ["B"]
        contrasts = [
            ("Public", "Plain"),
            ("Elite", "Public"),
            ("Repeat", "Public"),
            ("Plain", "B"),
            ("Public", "B"),
        ]
        if stage == "bc":
            require(not extra, "BC only")
            path = "screen"
        elif stage == "selection":
            parent = store.record("screen")["winner"]["arm"]
            require(all(a.isalnum() for a in extra), "extra names")
            arms = arms + PPO + extra
            contrasts = contrasts + [(a, parent) for a in PPO + extra]
            path = "selection"
        else:
            raise ValueError(stage)
    require(len(set(arms)) == len(arms), "unique names")
    core.freeze(
        "summary/" + stage,
        FILES,
        dict(split=split, arms=arms, contrasts=contrasts, seed=SEED, draws=20000),
    )
    cases, policies = verified(split, arms)
    results = stats.compare(cases, contrasts, SEED)
    for new, ref in contrasts:
        row = results["comparisons"][new + "_vs_" + ref]
        delta = [c[ref]["rank"] - c[new]["rank"] for c in cases]
        require(
            abs(mean(delta) - row["gain"]) < 1e-12 and sum(row["outcomes"]) == len(delta),
            "contrast check",
        )
    out = dict(
        results=results, split=split, arms=arms, policies=policies, seed=SEED, contrasts=contrasts
    )
    if split == "dev":
        winner = best(results, [a for a in arms if a != "B"])
        out["winner"] = policies[winner]
        print("selected", winner, policies[winner]["sha"], flush=True)
    store.record(path, out)
    print(
        json.dumps(
            {k: {m: v for m, v in r.items() if m != "by_seat"} for k, r in results["arms"].items()}
        )
    )
    print(json.dumps(results["comparisons"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("bc", "selection", "final"))
    parser.add_argument("--extra", nargs="*", default=[])
    args = parser.parse_args()
    compute(args.stage, args.extra)
