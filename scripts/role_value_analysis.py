"""Independent semantic result validation and preregistered scene-block statistics."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import final_scores, ranking_groups
from puerto_rico.rl.rewards import terminal_rank
from scripts.role_value_ops import ARMS, MODES, TABLES, payload, put, seed


def verify(game: Any) -> Any:
    state = new_game(seed=game["spec"]["seed"])
    for action in game["actions"]:
        apply_action(state, action_from_dict(action))
    if not state.game_over or state_hash(state) != game["state_hash"]:
        raise ValueError("independent semantic replay mismatch")
    scores = final_scores(state.players)
    groups = ranking_groups(state.players, scores)
    seat = game["spec"]["seat"]
    pos = next(i for i, g in enumerate(groups) if seat in g)
    rank = 1 + sum(len(g) for g in groups[:pos])
    win = 1 / len(groups[0]) if pos == 0 else 0
    if (
        groups != game["ranking_groups"]
        or {str(k): v for k, v in scores.items()} != {str(k): v for k, v in game["scores"].items()}
        or (rank, win) != (game["rank"], game["win"])
    ):
        raise ValueError("independent rank/score/tie mismatch")
    if "terminal_rank" in game and terminal_rank(groups, seat) != game["terminal_rank"]:
        raise ValueError("reward mismatch")
    return [rank, win, scores[seat]]


def paired(blocks: Any, label: str) -> Any:
    blocks = np.asarray(blocks, dtype=float)
    if blocks.shape != (8,) or not np.isfinite(blocks).all():
        raise ValueError("expected eight finite scene blocks")
    draws = np.random.default_rng(seed("bootstrap", label)).integers(0, 8, (10000, 8))
    return dict(
        mean=float(blocks.mean()),
        blocks=blocks.tolist(),
        positive_blocks=int((blocks > 0).sum()),
        ci95=np.quantile(blocks[draws].mean(1), [0.025, 0.975]).tolist(),
    )


def role_candidates(root: Any, records: Any) -> Any:
    expected = {(r, a) for r in range(4) for a in root["legal"]}
    keys = [(r["repeat"], r["role"]) for r in records]
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError("missing/duplicate/unknown continuation")
    bykey = {(r["repeat"], r["role"]): r["game"] for r in records}
    greedy = root["greedy"]
    alternative = min(
        (a for a in root["legal"] if a != greedy),
        key=lambda a: (-sum(bykey[r, a]["terminal_rank"] for r in (0, 1)) / 2, a),
    )
    improvement = sum(bykey[r, greedy]["rank"] - bykey[r, alternative]["rank"] for r in (2, 3)) / 2
    return alternative, improvement


def analyze_a(domain: str = "A") -> None:
    start = time.perf_counter()
    count = 1 if domain == "Q" else 8
    values = np.zeros((6, count, 4))
    rows, branches, source_games = [], 0, 0
    for t, table in enumerate(TABLES):
        for index in range(count):
            collection = payload(f"collection/{domain}/{table}/{index:02}.json")
            if len(collection["games"]) != 4 or len(collection["roots"]) != 4:
                raise ValueError("incomplete source block")
            for seat, root in enumerate(collection["roots"]):
                verify(collection["games"][seat])
                source_games += 1
                branch = payload(f"branches/{domain}/{table}/{index:02}_{seat}.json")
                for record in branch["records"]:
                    verify(record["game"])
                    branches += 1
                alternative, improvement = role_candidates(root, branch["records"])
                values[t, index, seat] = improvement
                rows.append(
                    dict(
                        table=table,
                        index=index,
                        seat=seat,
                        greedy=root["greedy"],
                        alternative=alternative,
                        confirmation_rank_improvement=improvement,
                        legal=root["legal"],
                    )
                )
    selected = values[[0, 1, 2, 3, 5]]
    blocks = selected.mean(axis=(0, 2))
    effect = paired(blocks, "A-confirmation") if domain == "A" else dict(mean=float(blocks.mean()))
    screen = bool(domain == "A" and effect["mean"] >= 0.10 and effect["positive_blocks"] >= 6)
    summary = dict(
        domain=domain,
        source_games=source_games,
        continuations=branches,
        effect=effect,
        training_screen=screen,
        t5_blocks=values[4].mean(1).tolist(),
        rows=rows,
        audit_seconds=time.perf_counter() - start,
        tables={
            t: dict(mean=float(values[j].mean()), blocks=values[j].mean(1).tolist())
            for j, t in enumerate(TABLES)
        },
    )
    put(f"analysis/{domain}_summary.json", summary)
    print("A_ANALYZED", domain, branches, effect, "TRAINING_SCREEN", screen, flush=True)


def analyze_c() -> None:
    cubes = {}
    for mode in MODES:
        cube = np.zeros((6, 8, 4, 3))
        for t, table in enumerate(TABLES):
            for i in range(8):
                block = payload(f"evaluation/C/{mode}/{table}/{i:02}.json")
                base = payload(f"evaluation/C/argmax/{table}/{i:02}.json")
                if len(block["games"]) != 4:
                    raise ValueError("incomplete eval block")
                for seat, game in enumerate(block["games"]):
                    if game["spec"] != base["games"][seat]["spec"]:
                        raise ValueError("evaluation scene mismatch")
                    cube[t, i, seat] = verify(game)
        cubes[mode] = cube
    conditions = {}
    for mode, cube in cubes.items():
        conditions[mode] = dict(
            zip(("rank", "win", "score"), cube.mean((0, 1, 2)).tolist(), strict=True)
        )
        conditions[mode]["tables"] = {
            t: dict(
                zip(("rank", "win", "score"), cube[j].mean((0, 1)).tolist(), strict=True),
                rank_blocks=cube[j, :, :, 0].mean(1).tolist(),
            )
            for j, t in enumerate(TABLES)
        }
    ctx = np.mean([cubes[f"Context_{s}"] for s in range(3)], axis=0)
    bias = np.mean([cubes[f"Bias_{s}"] for s in range(3)], axis=0)
    effects = {}
    for name, baseline in (
        ("Bias", bias),
        ("argmax", cubes["argmax"]),
        ("H_role", cubes["H_role"]),
        ("sample", cubes["sample"]),
    ):
        effects[name + "-Context"] = paired(
            (baseline[..., 0] - ctx[..., 0]).mean((0, 2)), name + "-Context"
        )
    per_seed = {
        str(s): {
            name: float(
                (cubes[f"{name}_{s}"] if name == "Bias" else cubes[name])[..., 0].mean()
                - cubes[f"Context_{s}"][..., 0].mean()
            )
            for name in ("Bias", "argmax")
        }
        for s in range(3)
    }
    t5 = float(ctx[4, ..., 0].mean() - cubes["argmax"][4, ..., 0].mean())
    passed = all(
        effects[n + "-Context"]["mean"] >= 0.10 and effects[n + "-Context"]["positive_blocks"] >= 6
        for n in ("Bias", "argmax")
    )
    passed = passed and all(v > 0 for row in per_seed.values() for v in row.values())
    passed = passed and all(effects[n + "-Context"]["mean"] >= -0.10 for n in ("H_role", "sample"))
    passed = passed and t5 <= 0.10
    put(
        "analysis/C_summary.json",
        dict(
            conditions=conditions,
            effects=effects,
            per_seed=per_seed,
            t5_rank_degradation=t5,
            further_confirmation_screen=bool(passed),
            games=1728,
            optimizer_arms=list(ARMS),
            base_policy_training_updates=0,
        ),
    )
    print("C_ANALYZED", passed, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "C":
        analyze_c()
    else:
        analyze_a(sys.argv[1])
