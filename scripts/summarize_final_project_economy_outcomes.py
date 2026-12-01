"""Explain finished A/M leagues using paired score components and reproducible game examples."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from audit_final_project_replication import mirror_bytes, require
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus, rank_by_player

STUDIES = {
    "N07": ("PUBLIC_POLICY_SEARCH", "n07-policy-summary.json", 32),
    "N10": ("ECONOMIC_CONFIRM", "n10-economic-summary.json", 96),
}
COMPONENTS = ("chips", "building_points", "large_building_bonus", "total_score")
TABLES = ("T_S", "T_X")


def first_decision(scene: dict[str, Any]) -> dict[str, Any] | None:
    """Find the first action difference on the shared public game history."""
    original, candidate = scene["A"], scene["M"]
    shared_actions = zip(original["actions"], candidate["actions"], strict=False)
    for index, (left, right) in enumerate(shared_actions):
        if left == right:
            continue
        proofs = [
            next(row for row in game["adjustments"] if row["semantic_index"] == index)
            for game in (original, candidate)
        ]
        for key in ("phase", "public_hash", "prefix_sha256", "original_legal_logits"):
            require(proofs[0][key] == proofs[1][key], f"different first decision inputs {index}")
        require(not proofs[0]["changed"] and proofs[1]["changed"], "adjustment at divergence")
        return {
            "semantic_index": index,
            "phase": proofs[1]["phase"],
            "public_hash": proofs[1]["public_hash"],
            "original_action": left,
            "candidate_action": right,
        }
    require(original["actions"] == candidate["actions"], "different episode lengths")
    require(
        original["state_hash"] == candidate["state_hash"], "identical actions, different terminal"
    )
    return None


def replay_end(game: dict[str, Any], divergence: int | None) -> dict[str, Any]:
    """Return the focal player's official VP components and rank after semantic replay."""
    seat = game["spec"]["seat"]
    state = new_game(seed=game["spec"]["seed"])
    round_at_choice = None
    cash_at_choice = None
    for index, action in enumerate(game["actions"]):
        if index == divergence:
            require(state.pending_decision.actor == seat, "first difference on another seat")
            round_at_choice = state.round_index
            cash_at_choice = state.players[seat].doubloons
        apply_action(state, action_from_dict(action))
    require(state.game_over and state_hash(state) == game["state_hash"], "semantic replay terminal")
    player = state.players[seat]
    chip = player.secret_vp
    building = sum(BUILDING_CATALOG[tile.kind].vp for tile in player.buildings)
    bonus = large_building_bonus(player)
    points = chip + building + bonus
    require(points == state.final_scores[seat] == game["scores"][str(seat)], "score components")
    rank = rank_by_player(state.players, state.final_scores)[seat]
    require(rank == game["terminal"]["rank"], "rules rank")
    return {
        "components": [chip, building, bonus, points],
        "rank": rank,
        "first_share": game["terminal"]["win_credit"],
        "state_hash": game["state_hash"],
        "round_at_choice": round_at_choice,
        "cash_at_choice": cash_at_choice,
        "rounds": state.round_index,
    }


def analyze(study: str, primary: Path, backup: Path) -> dict[str, Any]:
    """Analyze T_S and T_X only after the original study's complete summary exists."""
    suffix, summary_name, seed_count = STUDIES[study]
    run = f"FINAL_PROJECT_20261214_{study}_{suffix}"
    primary, backup = primary / run, backup / run
    summary_rel = Path("evidence") / summary_name
    summary_bytes = mirror_bytes(primary / summary_rel, backup / summary_rel)
    summary = json.loads(summary_bytes)
    inventory = {(r["table"], r["seed_index"]): r for r in summary["inventory"]}
    rng = random.Random(2026120213)
    draws = np.array(
        [[rng.randrange(seed_count) for _ in range(seed_count)] for _ in range(10_000)]
    )
    example_games: dict[str, Any] = {}
    tables = {}
    h = hashlib.sha256()
    for table in TABLES:
        values = np.empty((seed_count, 4, 2, len(COMPONENTS)))
        first_phases: Counter[str] = Counter()
        outcomes: Counter[str] = Counter()
        for index in range(seed_count):
            rel = Path("dev") / table / f"seed{index:02d}.json.gz"
            receipt = Path("evidence/blocks/dev") / table / f"seed{index:02d}.json"
            packed = mirror_bytes(primary / rel, backup / rel)
            doc = mirror_bytes(primary / receipt, backup / receipt)
            raw = gzip.decompress(packed)
            hashes = [hashlib.sha256(data).hexdigest() for data in (packed, raw, doc)]
            require(
                hashes
                == [
                    inventory[table, index][k]
                    for k in ("compressed_sha256", "decompressed_sha256", "receipt_sha256")
                ],
                f"official block inventory {rel}",
            )
            h.update(f"{rel.as_posix()} {' '.join(hashes)}\n".encode())
            block = json.loads(raw)
            require(
                (block["table"], block["seed_index"]) == (table, index)
                and len(block["scenes"]) == 4,
                str(rel),
            )
            for seat, scene in enumerate(block["scenes"]):
                require(scene["seat"] == seat, "focal seat")
                diff = first_decision(scene)
                first_phases[diff["phase"] if diff else "unchanged"] += 1
                pos = diff["semantic_index"] if diff else None
                ends = {arm: replay_end(scene[arm], pos) for arm in ("A", "M")}
                require(
                    ends["A"]["cash_at_choice"] == ends["M"]["cash_at_choice"], "shared public cash"
                )
                for k, arm in enumerate(("A", "M")):
                    values[index, seat, k] = ends[arm]["components"]
                delta = ends["A"]["rank"] - ends["M"]["rank"]
                outcomes["improved" if delta > 0 else "worsened" if delta < 0 else "same"] += 1
                if table != "T_X" or diff is None:
                    continue
                for arm, other in (("M", "A"), ("A", "M")):
                    if (
                        arm not in example_games
                        and ends[arm]["first_share"] == 1
                        and ends[other]["first_share"] == 0
                    ):
                        example_games[arm] = {
                            "seed_index": index,
                            "seed": block["seed"],
                            "seat": seat,
                            "relative_block": rel.as_posix(),
                            "compressed_sha256": hashes[0],
                            "first_divergence": diff,
                            "outcomes": ends,
                        }
        by_seed = values.mean(axis=1)
        changes = by_seed[:, 1] - by_seed[:, 0]
        intervals = np.quantile(changes[draws].mean(axis=1), [0.025, 0.975], axis=0)
        tables[table] = {
            "pairs": seed_count * 4,
            "rank_comparisons": outcomes,
            "first_difference": first_phases,
            "score_components": {
                name: {
                    "A_mean": float(by_seed[:, 0, j].mean()),
                    "M_mean": float(by_seed[:, 1, j].mean()),
                    "M_minus_A": float(changes[:, j].mean()),
                    "paired_95": intervals[:, j].tolist(),
                }
                for j, name in enumerate(COMPONENTS)
            },
        }
    return {
        "study": run,
        "source_commit": summary["source_commit"],
        "official_summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
        "source_index_sha256": h.hexdigest(),
        "games_replayed": seed_count * 4 * 2 * len(TABLES),
        "interpretation": (
            "The three score components add to the focal player's total. "
            "Each difference reflects all decisions taken in the game."
        ),
        "example_rule": (
            "First mixed-table seed index and seat with a sole first for one arm "
            "and no share for the other."
        ),
        "component_interval": (
            "Whole paired seed, all four seats, 10000 draws with random.Random(2026120213)."
        ),
        "component_order": COMPONENTS,
        "by_table": tables,
        "mixed_examples": example_games,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("output", type=Path)
    parser.add_argument("--primary", type=Path, default=Path("D:/PuertoRicoArtifacts"))
    parser.add_argument("--backup", type=Path, default=Path("F:/PuertoRicoArtifactBackup"))
    args = parser.parse_args()
    report = analyze(args.study, args.primary, args.backup)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(args.study, report["games_replayed"], "terminal games", list(report["mixed_examples"]))


if __name__ == "__main__":
    main()
