"""Recompute complete-game and matched statistics without the training loop."""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from collections.abc import Callable
from statistics import mean

import full_evolver_games as jobs
from full_evolver_train import ROOT, RUN, SEED, restore, store
from n09_random_evolver import require
from n09_random_evolver_audit import strategy


def audit(
    game: dict, plan: dict, tag: str, arm: str, models: dict, verify_choice: Callable | None = None
) -> dict:
    import torch

    import full_evolver_policy as f
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    seat = plan["seat"]
    expected = {str(j): strategy(plan["namespace"], j) for j in range(4) if j != seat}
    require(game["spec"] == plan and game["weights"] == tag and game["arm"] == arm, "identity")
    require(game["rows"] == expected and game["replay_verified"], "opponents")
    state = new_game(seed=plan["seed"])
    decisions = Counter()
    changes = Counter()
    trace = []
    for item in game["actions"]:
        action = action_from_dict(item)
        d = state.pending_decision
        if d.actor == seat and arm != "A":
            macro = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
            micro = f.Codec.begin_micro(state, d) if macro else None
            for a in f.micro_ids(micro, action):
                mask = (
                    f.Codec.micro_action_mask(micro) if macro else f.Codec.legal_action_mask(state)
                )
                ids = f.legal_ids(mask)
                require(a in ids, "illegal focal move")
                trace.append(a)
                if len(ids) > 1:
                    decisions[d.kind.value] += 1
                    if verify_choice is not None:
                        verify_choice(f.encode(state, micro, mask, ids), ids.index(a))
                    if arm in models:
                        inputs = [
                            torch.from_numpy(t[None]) for t in f.encode(state, micro, mask, ids)
                        ]
                        with torch.inference_mode():
                            select = ids[models[arm](*inputs)[0].argmax(1).item()]
                            require(select == a, "checkpoint choice mismatch")
                            if arm == "C" and ids[models["B"](*inputs)[0].argmax(1).item()] != a:
                                changes[d.kind.value] += 1
                if macro:
                    decoded = f.Codec.apply_micro_action(micro, a)
            if macro:
                require(decoded == action, "composite")
        apply_action(state, action)
    if arm != "A":
        require(trace == game["focal_ids"], "micro trace")
    require(state.game_over and state_hash(state) == game["state_hash"], "replay")
    scores = state.final_scores
    require({str(k): v for k, v in scores.items()} == game["scores"], "scores")
    groups = state.ranking_groups
    require([list(g) for g in groups] == game["ranking_groups"], "groups")
    rank = 1
    for group in groups:
        if seat in group:
            break
        rank += len(group)
    win = int(seat in groups[0]) / len(groups[0])
    require(rank == game["rank"] and win == game["win"], "ranks")
    margin = scores[seat] - (sum(scores.values()) - scores[seat]) / 3
    if arm == "rollout":
        require(game["choices"] == sum(decisions.values()), "batch size")
        reward = (2.5 - rank) / 1.5 + 0.25 * max(-1.0, min(1.0, margin / 20))
        require(abs(reward - game["reward"]) < 1e-10, "terminal reward")
    return dict(
        rank=rank,
        first=win,
        vp=scores[seat],
        margin=margin,
        hash=game["state_hash"],
        counts=dict(decisions),
        changes=dict(changes),
    )


def contrasts(cases: list[dict]) -> dict:
    import numpy as np

    rng = random.Random(SEED)
    indices = np.array([rng.randrange(6) for _ in range(10000 * 24)]).reshape(10000, 4, 6)
    sels = np.arange(4)[None, :, None] + indices * 4
    results = {}
    for parent, child in (("A", "C"), ("B", "C"), ("A", "B")):
        gains = np.array([c[parent]["rank"] - c[child]["rank"] for c in cases])
        lo, hi = np.quantile(gains[sels].mean((1, 2)), [0.0125, 0.9875], method="linear")
        results[child + "_vs_" + parent] = dict(
            gain=float(gains.mean()),
            ci=[lo, hi],
            outcomes=[int((np.sign(gains) == i).sum()) for i in (1, 0, -1)],
            expand=bool(gains.mean() >= 0.10 and lo > 0) if child == "C" else None,
        )
    return results


def main() -> None:
    store.low_priority()
    store.RUN = RUN
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    from full_evolver_policy import Policy

    torch.set_num_threads(1)
    surface = store.record("schedule")
    bc = store.record("bc/done")
    require(jobs.plans() == surface["schedule"], "registration")
    best = min(bc["history"], key=lambda r: r["dev_ce"])
    require(best == bc["best"] and best["sha"] == surface["bc"], "selection")
    for item in bc["history"]:
        require(store.sha(store.pair(item["path"])) == item["sha"], "BC digest")
    tag = best["sha"]
    summaries = []
    for j in range(1, 9):
        store.protect()
        unit = f"ppo/step{j:02d}"
        info = store.record(unit)
        require(info["previous"] == tag and info["index"] == j, "PPO chain")
        require(store.sha(store.pair(unit + ".pt")) == info["sha"], "PPO digest")
        games = []
        for i in range(4 * j - 4, 4 * j):
            p = f"ppo/game{i:02d}rollout"
            game = store.record(p)
            require(store.sha(store.pair(p + ".pt")) == game["batch_sha"], "rollout digest")
            audit(game, jobs.spec("ppo", i), tag, "rollout", {})
            games.append(game)
        require(info["n"] == sum(r["choices"] for r in games), "rollout sizes")
        require(info["mean_rank"] == mean(r["rank"] for r in games), "training rank")
        require(info["mean_reward"] == mean(r["reward"] for r in games), "training return")
        tag = info["sha"]
        summaries.append(info)
    require(tag == store.record("ppo/locked")["sha"], "final checkpoint")
    models = {k: Policy().eval() for k in "BC"}
    models["B"].load_state_dict(restore(best["path"], best["sha"]))
    models["C"].load_state_dict(restore("ppo/step08.pt", tag)["model"])
    tags = dict(A="N09_P", B=best["sha"], C=tag)
    cases = []
    for i in range(24):
        store.protect()
        row = {
            a: audit(store.record(f"test/{i:02d}{a}"), jobs.spec("test", i), tags[a], a, models)
            for a in "ABC"
        }
        if not row["C"]["changes"]:
            require(row["C"]["hash"] == row["B"]["hash"], "unexplained divergence")
        cases.append(row)
        if i % 8 == 7:
            print("verified triples", i + 1, flush=True)

    def aggregate(k):
        return dict(
            **{name: mean(c[k][name] for c in cases) for name in ("first", "rank", "vp", "margin")},
            ranks=[sum(c[k]["rank"] == j for c in cases) for j in range(1, 5)],
        )

    summary = {k: aggregate(k) for k in "ABC"}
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
    body = dict(bc=bc, ppo=summaries, code=surface["code"], outcomes=results, cases=cases)
    store.record("verified", body)
    (ROOT / "reports/evidence/report301_full_transformer.json").write_text(
        json.dumps(body, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
