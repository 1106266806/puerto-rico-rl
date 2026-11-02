"""Independent semantic replay and block statistics, without policy execution."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import final_scores, ranking_groups
from scripts.role_diag_ops import (
    CONDITIONS,
    ID,
    TABLES,
    check_freeze,
    get,
    manifest,
    old_block,
    put,
)


def verified(game: Any) -> tuple[float, float, float]:
    state = new_game(seed=game["spec"]["seed"])
    for a in game["actions"]:
        apply_action(state, action_from_dict(a))
    if not state.game_over or state_hash(state) != game["state_hash"]:
        raise ValueError("independent full semantic replay mismatch")
    scores = final_scores(state.players)
    groups = ranking_groups(state.players, scores)
    seat = game["spec"]["seat"]
    pos = next(i for i, g in enumerate(groups) if seat in g)
    rank = 1 + sum(len(g) for g in groups[:pos])
    win = 1 / len(groups[0]) if pos == 0 else 0
    if groups != game["ranking_groups"] or {str(k): v for k, v in scores.items()} != game["scores"]:
        raise ValueError("independent scores/ranking mismatch")
    if (rank, win) != (game["rank"], game["win"]):
        raise ValueError("independent tie accounting mismatch")
    return rank, win, scores[seat]


def require_blocks(rows: list[Any]) -> None:
    keys = [(r["mode"], r["table"], r["index"]) for r in rows]
    expected = {(m, t, i) for m in ("H_role", "H_other") for t in TABLES for i in range(4)}
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError("duplicate/missing/unknown production block")


def paired(values: np.ndarray, label: str) -> dict[str, Any]:
    if values.shape != (6, 4, 4):
        raise ValueError("paired cube must be six tables/four scenes/four seats")
    blocks = values.mean(axis=(0, 2))
    seed = int.from_bytes(
        hashlib.sha256(json.dumps([ID, label], separators=(",", ":")).encode()).digest()[:8], "big"
    )
    draws = np.random.default_rng(seed).integers(0, 4, (10000, 4))
    return dict(
        mean=float(blocks.mean()),
        blocks=blocks.tolist(),
        positive_blocks=int((blocks > 0).sum()),
        ci95=np.quantile(blocks[draws].mean(axis=1), [0.025, 0.975]).tolist(),
        seed=seed,
        localization_screen=bool(blocks.mean() >= 0.10 and (blocks > 0).sum() >= 3),
    )


def profile(states: list[Any]) -> dict[str, Any]:
    result = {}
    for c in CONDITIONS:
        rows = [s["outputs"][c] for s in states]
        roles = {}
        for role in ("1", "2", "5"):
            eligible = [r for r in rows if role in r["probabilities"]]
            roles[role] = dict(
                legal=len(eligible),
                greedy=sum(r["greedy"] == int(role) for r in eligible),
                mean_probability=statistics.mean(r["probabilities"][role] for r in eligible)
                if eligible
                else None,
            )
        result[c] = dict(
            n=len(rows),
            roles=roles,
            greedy=dict(Counter(str(r["greedy"]) for r in rows)),
            entropy=statistics.mean(r["normalized_entropy"] for r in rows),
        )
    changes = {}
    for group in ("C0M", "C1M"):
        matrix = Counter(
            f"{s['outputs'][group + '_64']['greedy']}->{s['outputs'][group + '_128']['greedy']}"
            for s in states
        )
        delta = {}
        for role in ("1", "2", "5"):
            eligible = [s for s in states if role in s["outputs"][group + "_64"]["probabilities"]]
            delta[role] = (
                statistics.mean(
                    s["outputs"][group + "_128"]["probabilities"][role]
                    - s["outputs"][group + "_64"]["probabilities"][role]
                    for s in eligible
                )
                if eligible
                else None
            )
        changes[group] = dict(greedy_switches=dict(matrix), probability_delta=delta)
    return dict(models=result, changes=changes)


def analyze() -> None:
    check_freeze()
    bank = get("analysis/state_bank.json")
    states = bank["states"]
    ids = [(s["condition"], s["table"], s["index"], s["seat"], s["record"]) for s in states]
    if (
        len(ids) != len(set(ids))
        or len(ids) != 192
        or any(set(s["outputs"]) != set(CONDITIONS) for s in states)
    ):
        raise ValueError("state bank domain mismatch")
    state_summary = dict(
        all=profile(states),
        tables={t: profile([s for s in states if s["table"] == t]) for t in TABLES},
        sources={c: profile([s for s in states if s["condition"] == c]) for c in CONDITIONS},
        contexts={
            label: profile(subset)
            for label in ("no_goods", "has_goods")
            if (
                subset := [
                    s
                    for s in states
                    if (sum(s["context"]["goods"].values()) == 0) == (label == "no_goods")
                ]
            )
        },
    )
    put("analysis/A_summary.json", state_summary)
    if not get("control/budget_gate.json")["admitted"]:
        return
    data = []
    for mode in ("H_role", "H_other"):
        for table in TABLES:
            for i in range(4):
                receipt = get(f"receipts/production/{mode}/{table}/{i:02}.json")
                checked(Path(manifest()["primary"]) / receipt["payload"], receipt["sha256"])
                data.append(get(receipt["payload"]))
    require_blocks(data)
    conditions = {}
    cubes = {}
    for mode in ("argmax", "sample", "H_role", "H_other"):
        cube = np.zeros((6, 4, 4, 3))
        for t, table in enumerate(TABLES):
            for i in range(4):
                block = (
                    old_block("C1M_128", mode, table, i)["data"]
                    if mode in ("argmax", "sample")
                    else next(
                        b for b in data if (b["mode"], b["table"], b["index"]) == (mode, table, i)
                    )
                )
                baseline = old_block("C1M_128", "sample", table, i)["data"]
                if len(block["games"]) != 4:
                    raise ValueError("incomplete four-seat block")
                for seat, g in enumerate(block["games"]):
                    if g["spec"] != baseline["games"][seat]["spec"]:
                        raise ValueError("scene/opponent identity differs")
                    if any(r["action"] not in r["legal"] for r in g["diagnostics"]["records"]):
                        raise ValueError("illegal focal action")
                    cube[t, i, seat] = verified(g)
        cubes[mode] = cube
        conditions[mode] = dict(
            zip(("rank", "win", "score"), cube.mean(axis=(0, 1, 2)).tolist(), strict=True)
        )
        conditions[mode]["tables"] = {
            table: dict(
                zip(("rank", "win", "score"), cube[t].mean(axis=(0, 1)).tolist(), strict=True),
                blocks=cube[t].mean(axis=1).tolist(),
            )
            for t, table in enumerate(TABLES)
        }
    pairs = (
        ("argmax", "H_role"),
        ("argmax", "H_other"),
        ("H_other", "sample"),
        ("H_role", "sample"),
    )
    effects = {
        f"{a}-{b}": paired(cubes[a][..., 0] - cubes[b][..., 0], f"{a}-{b}") for a, b in pairs
    }
    put(
        "analysis/B_summary.json",
        dict(
            conditions=conditions,
            effects=effects,
            new_games=192,
            inherited_games=192,
            qualification_games=32,
            new_training_steps=0,
            optimizer_updates=0,
            production_blocks=48,
            independent_replays=384,
            status="PASS",
        ),
    )
    print(json.dumps(dict(conditions=conditions, effects=effects), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    analyze()
