"""Audit the random-pool role trial by replaying and resampling complete pairs."""

from __future__ import annotations

import json
import random
import sys
from statistics import mean
from typing import Any

import n09_evolver_clone as clone
from n09_evolver_clone_match import spec
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy


def check_game(i: int, arm: str) -> dict[str, Any]:
    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.action_codec import ActionCodec

    game = clone.record(f"match/{i:02d}{arm}")
    plan = spec(i)
    s = plan["seat"]
    require(game["arm"] == arm and game["spec"] == plan, "paired identity")
    rows = {str(j): strategy(plan["namespace"], j) for j in range(4) if j != s}
    require(game["rows"] == rows, "strategy draw")
    state = new_game(seed=plan["seed"])
    roles = changes = 0
    for item in game["actions"]:
        act = action_from_dict(item)
        dec = state.pending_decision
        if dec.actor == s and dec.kind == DecisionKind.CHOOSE_ROLE:
            if arm == "B":
                orig, actual = game["choices"][roles]
                require(actual == ActionCodec.encode(act), "incorrect recorded choice")
                require(
                    orig in {ActionCodec.encode(x) for x in legal_actions(state, s)}, "parent mask"
                )
                changes += int(orig != actual)
            roles += 1
        apply_action(state, act)
    require(len(game["choices"]) == (roles if arm == "B" else 0), "choice count")
    require(state.game_over and state_hash(state) == game["state_hash"], "terminal hash")
    scores = state.final_scores
    require({str(k): v for k, v in scores.items()} == game["scores"], "scores")
    groups = state.ranking_groups
    rank = 1
    for group in groups:
        if s in group:
            break
        rank += len(group)
    win = int(s in groups[0]) / len(groups[0])
    require(rank == game["rank"] and win == game["win"], "finish")
    return dict(
        rank=rank,
        first=win,
        vp=scores[s],
        margin=scores[s] - (sum(scores.values()) - scores[s]) / 3,
        roles=roles,
        changes=changes,
        hash=game["state_hash"],
    )


def interval(data: list[dict]) -> list[float]:
    import numpy as np

    rng = random.Random(clone.SEED)
    blocks = np.array([[x["gain"] for x in data if x["seat"] == s] for s in range(4)])
    require(blocks.shape == (4, 6), "balanced pairs")
    draws = np.array([rng.randrange(6) for _ in range(10000 * 24)]).reshape(10000, 4, 6)
    return np.quantile(
        blocks[np.arange(4)[None, :, None], draws].mean(axis=(1, 2)),
        [0.025, 0.975],
        method="linear",
    ).tolist()


def main() -> None:
    clone.low_priority()
    sys.path.insert(0, str(ROOT / "src"))
    trained = clone.record("trained")
    manifest = clone.record("match/manifest")
    require(manifest["schedule"] == [spec(i) for i in range(clone.N)], "test schedule")
    require(manifest["checkpoint"] == trained["sha256"], "model")
    best = min(trained["history"], key=lambda item: item["dev_ce"])
    require(best["epoch"] == trained["best"] and best["sha256"] == trained["sha256"], "selection")
    for info in trained["history"]:
        require(info == clone.record(f"metric/epoch{info['epoch']:02d}"), "metric")
        require(
            info["sha256"] == clone.sha(clone.pair(f"model/epoch{info['epoch']:02d}.pt")), "model"
        )
    cases = []
    for i in range(clone.N):
        a, b = check_game(i, "A"), check_game(i, "B")
        if b["changes"] == 0:
            require(a["hash"] == b["hash"], "unexplained divergence")
        cases.append(dict(i=i, seat=i % 4, A=a, B=b, gain=a["rank"] - b["rank"]))
    ci = interval(cases)
    gain = mean(x["gain"] for x in cases)
    result = {
        name: {k: mean(x[name][k] for x in cases) for k in ("rank", "first", "vp", "margin")}
        for name in "AB"
    }
    result.update(
        gain=gain,
        ci95=ci,
        eligible=gain >= 0.10 and ci[0] > 0,
        improved=sum(x["gain"] > 0 for x in cases),
        same=sum(x["gain"] == 0 for x in cases),
        worse=sum(x["gain"] < 0 for x in cases),
        changes=sum(x["B"]["changes"] for x in cases),
        roles=sum(x["B"]["roles"] for x in cases),
        games_changed=sum(x["B"]["changes"] > 0 for x in cases),
    )
    print(json.dumps(result, indent=2))
    body = dict(trained=trained, result=result, match=manifest["commit"], cases=cases)
    clone.record("audited", body)
    (ROOT / "reports/evidence/report300_clone.json").write_text(
        json.dumps(body, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
