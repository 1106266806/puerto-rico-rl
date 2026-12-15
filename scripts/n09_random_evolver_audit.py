"""Audit all 64 pilot games and emit a compact, reproducible table for Report299."""

from __future__ import annotations

import collections
import hashlib
import json
import random
import struct
import sys
from pathlib import Path
from typing import Any

from n09_random_evolver import COUNT, DOMAIN, ROOT, UX_COMMIT, limit_cpu, receipt, require, spec

ROOTS = (Path("D:/PuertoRicoArtifacts"), ROOT / "PuertoRicoArtifactBackup")
METRICS = ("first_share", "rank", "vp", "vp_margin")


def strategy(namespace: str, seat: int) -> int:
    """Recompute the per-seat VB draw independently of the game adapter."""
    value = hashlib.sha256(f"battle-evolver:{namespace}:{seat}".encode()).digest()
    seed = int.from_bytes(value[:3], "big")
    bits = struct.unpack("<I", struct.pack("<f", -seed - 1))[0]
    state = (bits + (bits >> 24)) % 2**24
    for _ in range(seat + 2):
        state = (state * 0x43FD43FD + 0xC39EC3) % 2**24
    return 6 + int(struct.unpack("<f", struct.pack("<f", 2000 * state / 2**24))[0])


def audit(index: int) -> dict[str, Any]:
    from puerto_rico.core.actions import ChoosePlantation
    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.replay import action_from_dict, state_hash

    plan = spec(index)
    s = plan["seat"]
    data = receipt(ROOTS, f"games/{index:03d}")
    if not data or not data["replay_verified"] or data["spec"] != plan:
        raise ValueError(f"missing or different game {index}")
    expected = {str(j): strategy(plan["namespace"], j) for j in range(4) if j != s}
    require(data["rows"] == expected, "Evolver strategy sample")
    state = new_game(seed=plan["seed"])
    offered = taken = 0
    for action in data["actions"]:
        decoded = action_from_dict(action)
        decision = state.pending_decision
        if decision and decision.context.get("hacienda_used"):
            # v1 suppressed this legal v2 option after taking a Hacienda tile.
            offered += ChoosePlantation(take_quarry=True) in legal_actions(state, decision.actor)
            taken += isinstance(decoded, ChoosePlantation) and decoded.take_quarry
        apply_action(state, decoded)
    require(state.game_over and state_hash(state) == data["state_hash"], "terminal replay")
    scores = state.final_scores
    require({str(k): v for k, v in scores.items()} == data["scores"], "VP mismatch")
    groups = state.ranking_groups
    require([list(g) for g in groups] == data["ranking_groups"], "ranks mismatch")
    rank = 1
    for group in groups:
        if s in group:
            break
        rank += len(group)
    first = int(s in groups[0]) / len(groups[0])
    require(rank == data["rank"] and first == data["win"], "rank/share mismatch")
    return dict(
        index=index,
        seat=s,
        rank=rank,
        first_share=first,
        vp=scores[s],
        vp_margin=scores[s] - (sum(scores.values()) - scores[s]) / 3,
        opponent_rows=expected,
        quarry_offered_after_hacienda=offered,
        quarry_taken_after_hacienda=taken,
        settler_changes=data["changes"],
        terminal=data["state_hash"],
    )


def summarize(rows: list[dict]) -> dict:
    from statistics import mean

    return {m: mean(x[m] for x in rows) for m in METRICS}


def interval(rows: list[dict]) -> dict:
    """Resample independent whole games within each fixed focal seat."""
    import numpy as np

    blocks = np.array(
        [[[r[m] for m in METRICS] for r in rows if r["seat"] == seat] for seat in range(4)]
    )
    require(blocks.shape == (4, 16, 4), "unbalanced schedule")
    rng = random.Random(20261215)
    draws = np.array([rng.randrange(16) for _ in range(10000 * COUNT)]).reshape(10000, 4, 16)
    means = blocks[np.arange(4)[None, :, None], draws].mean(axis=(1, 2))
    bounds = np.quantile(means, [0.025, 0.975], axis=0, method="linear")
    return {m: bounds[:, j].tolist() for j, m in enumerate(METRICS)}


def main() -> None:
    job_handle = limit_cpu()
    require(bool(job_handle), "CPU limit")
    sys.path.insert(0, str(ROOT / "src"))
    manifest = receipt(ROOTS, "manifest")
    if not manifest or manifest["domain"] != DOMAIN or manifest["ui"] != UX_COMMIT:
        raise ValueError("unexpected manifest")
    require(manifest["schedule"] == [spec(i) for i in range(COUNT)], "changed schedule")
    rows = [audit(i) for i in range(COUNT)]
    by_seat = [summarize([r for r in rows if r["seat"] == s]) for s in range(4)]
    draws = [(s, v) for r in rows for s, v in r["opponent_rows"].items()]
    summary = dict(
        domain=DOMAIN,
        code=manifest["code"],
        assets=manifest["assets"],
        ui=UX_COMMIT,
        model=manifest["policy"],
        n=len(rows),
        means=summarize(rows),
        ci95=interval(rows),
        by_seat=by_seat,
        ranks=dict(collections.Counter(r["rank"] for r in rows)),
        solo=sum(r["first_share"] == 1 for r in rows),
        shared=sum(0 < r["first_share"] < 1 for r in rows),
        distinct_seat_rows=len(set(draws)),
        distinct_rows=len({v for s, v in draws}),
        games_with_v2_option=sum(r["quarry_offered_after_hacienda"] > 0 for r in rows),
        games_taking_v2_option=sum(r["quarry_taken_after_hacienda"] > 0 for r in rows),
        fixed_row_draws={v: sum(row == v for _, row in draws) for v in [6, 1973, 1996, 1910]},
    )
    print(json.dumps(summary, indent=2))
    out = ROOT / "reports/evidence/report299_random_evolver.json"
    out.write_text(
        json.dumps(dict(summary=summary, games=rows), allow_nan=False, indent=2) + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
