"""Independent score and paired bootstrap checks, and post-hoc DEV examples."""
# ruff: noqa: E402

import gzip
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.events import BuildingBuilt, GoodsProduced, GoodsShipped
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus

PRIMARY = Path("D:/PuertoRicoArtifacts")
BACKUP = ROOT / "PuertoRicoArtifactBackup"
DEV = "FINAL_PROJECT_20261214_N08_POLICY_ENSEMBLE"
FINAL = "FINAL_PROJECT_20261214_CONFIRM_01"


def read(path):
    p, q = PRIMARY / path, BACKUP / path
    raw = q.read_bytes()
    if raw != p.read_bytes() or p.samefile(q):
        raise ValueError("dual copy audit")
    if path.parts[0] == FINAL:
        for f in p, q:
            if hashlib.sha256(raw).hexdigest() != Path(str(f) + ".sha256").read_text().strip():
                raise ValueError("digest")
    return json.loads(gzip.decompress(raw))


def replay(game, seat, index):
    state = new_game(seed=game["spec"]["seed"])
    allocation = {}
    for i, row in enumerate(game["actions"]):
        if i == index:
            before = len(state.events)
            player = state.players[seat]
            for loc, n in row["placements"]:
                kind, pos = loc.split(":")
                tile = getattr(player, "quarries" if kind == "quarry" else kind + "s")[int(pos)]
                allocation[loc] = [tile.kind.value, n]
            turn = state.round_index
        apply_action(state, action_from_dict(row))
    if state_hash(state) != game["state_hash"] or not state.game_over:
        raise ValueError("replay")
    player = state.players[seat]
    bonus = large_building_bonus(player)
    score = state.final_scores[seat]
    totals = [player.secret_vp, score - player.secret_vp - bonus, bonus]
    trace = []
    for e in state.events[before:]:
        if getattr(e, "player", None) != seat:
            continue
        if isinstance(e, GoodsProduced):
            trace.append([e.round_index, "produce", {k.value: v for k, v in e.goods}])
        elif isinstance(e, BuildingBuilt):
            trace.append([e.round_index, "build", e.building.value, e.cost_paid])
        elif isinstance(e, GoodsShipped):
            trace.append([e.round_index, "ship", e.good.value, e.quantity, e.victory_points])
    return dict(
        allocation=allocation, round=turn, after=trace, parts=totals, rank=game["rank"], vp=score
    )


def dev():
    examples = {}
    results = {}
    parts = {"A": [], "Y": []}
    for t in ("T_S", "T_X", "T_E", "T_E6"):
        counts = Counter()
        for i in range(48):
            data = read(Path(DEV, "dev", t, f"seed{i:02d}.json.gz"))
            for seat, x in enumerate(data["scenes"]):
                diff = x["first_differences"]["Y"]
                if x["seat"] != seat or (diff and diff["category"] != "mayor"):
                    raise ValueError("unexpected divergence")
                delta = x["A"]["rank"] - x["Y"]["rank"]
                key = "better" if delta > 0 else "worse" if delta < 0 else "tie"
                counts[key if diff else "unchanged"] += 1
                sample = diff and key != "tie" and key not in examples
                if sample or t == "T_E6":
                    start = (
                        diff["semantic_index"]
                        if diff
                        else next(
                            j
                            for j, r in enumerate(x["A"]["actions"])
                            if r["action_type"] == "submit_colonist_allocation"
                        )
                    )
                    pair = {a: replay(x[a], seat, start) for a in parts}
                    if sample:
                        examples[key] = dict(table=t, index=i, seat=seat, prefix=start, **pair)
                    if t == "T_E6":
                        for a in parts:
                            parts[a].append(pair[a]["parts"])
        results[t] = dict(counts)
    return dict(
        examples=examples,
        counts=results,
        E6={a: np.mean(v, axis=0).tolist() for a, v in parts.items()},
    )


def independent():
    base = Path(FINAL)
    summary = read(base / "noon/summary.json.gz")
    panel = {}
    for t in ("T_S", "T_X", "U1", "U2"):
        rows = []
        for i in range(48):
            pairs = []
            for seat in range(4):
                x = read(base / "paired" / t / f"{i:03d}-{seat}.json.gz")
                if (x["spec"]["index"], x["spec"]["seat"], x["spec"]["table"]) != (i, seat, t):
                    raise ValueError("bad panel")
                data = []
                for game in x["games"]:
                    groups = game["ranking_groups"]
                    order = [k for group in groups for k in group]
                    if sorted(order) != list(range(4)) or not game["replay_verified"]:
                        raise ValueError("ranking")
                    ties = next(g for g in groups if seat in g)
                    rank = order.index(ties[0]) + 1
                    points = game["scores"]
                    margin = points[str(seat)] - mean(
                        v for k, v in points.items() if int(k) != seat
                    )
                    data.append([rank, float(seat in groups[0]) / len(groups[0]), margin])
                pairs.append(data)
            rows.append(np.mean(pairs, axis=0))
        panel[t] = np.asarray(rows)
    rng = random.Random(20261214)
    weights = (
        np.asarray(
            [
                np.bincount([rng.randrange(48) for _ in range(48)], minlength=48)
                for _ in range(10000)
            ]
        )
        / 48
    )
    for name, ts in {
        **{t: [t] for t in panel},
        "main": ["T_S", "T_X"],
        "reserved": ["U1", "U2"],
        "overall": list(panel),
    }.items():
        m = np.mean([panel[t] for t in ts], axis=0)
        np.testing.assert_allclose(m.mean(axis=0), summary[name]["averages"], atol=1e-12)
        for j, k in enumerate(("rank", "first", "margin")):
            diff = (m[:, 1, j] - m[:, 0, j]) * (-1 if j == 0 else 1)
            effect = summary[name]["effects"][k]
            np.testing.assert_allclose(diff.mean(), effect["mean"], atol=1e-12)
            np.testing.assert_allclose(
                np.percentile(weights @ diff, [2.5, 97.5]), effect["ci"], atol=1e-12
            )
    return summary


if __name__ == "__main__":
    mode = sys.argv[1]
    value = {"dev": dev, "confirm": independent}[mode]()
    out = ROOT / f"reports/evidence/report296_{mode}.json"
    out.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(out)
