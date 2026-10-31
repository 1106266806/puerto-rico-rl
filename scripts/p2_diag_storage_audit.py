"""Read-only domain audit of the complete inherited/new diagnostic selection."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import io

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import BuildingKind, Good
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.expert_pool_storage_v2 import integer_plan
from scripts.p2_diag_storage_eval import (
    CONDITIONS,
    manifest,
    put,
    read_block,
    schedule,
    validate_game,
)


def audit():
    m = manifest()
    games = blocks = inherited = corrected = storage = 0
    identities = set()
    fixes = []
    for condition in CONDITIONS:
        for table in range(1, 7):
            for index in range(4):
                row, receipt = read_block(m, condition, f"T{table}", index)
                assert len(row["games"]) == 4
                inherited += int(
                    io(
                        Path(m["primary"]) / f"inheritance/{condition}/T{table}/{index:02}.json"
                    ).exists()
                )
                specs = [
                    s for s in schedule() if s["table"] == f"T{table}" and s["episode"] == index
                ]
                for game, spec in zip(row["games"], specs, strict=True):
                    validate_game(game, spec)
                    key = (condition, table, index, spec["seat"])
                    assert key not in identities
                    identities.add(key)
                    state = new_game(seed=spec["seed"])
                    seats = {(spec["seat"] + k) % 4: p for k, p in enumerate(spec["opponents"], 1)}
                    if condition == "E6":
                        seats[spec["seat"]] = "E6"
                    for item in game["actions"]:
                        actor = state.pending_decision.actor
                        action = action_from_dict(item)
                        if item["action_type"] == "submit_storage_plan" and seats.get(
                            actor, ""
                        ).startswith("E"):
                            storage += 1
                            player = state.players[actor]
                            q = [player.goods[g] for g in Good]
                            if max(q) >= 10:
                                owned = {b.kind for b in player.buildings if b.colonists}
                                spaces = int(BuildingKind.SMALL_WAREHOUSE in owned) + 2 * int(
                                    BuildingKind.LARGE_WAREHOUSE in owned
                                )
                                want = integer_plan(q, spaces)
                                assert [dict(action.goods_by_type).get(g, 0) for g in Good] == want
                                fixes.append(
                                    dict(
                                        condition=condition,
                                        table=table,
                                        index=index,
                                        seat=actor,
                                        counts=q,
                                        kept=want,
                                    )
                                )
                                corrected += 1
                        apply_action(state, action)
                    assert state_hash(state) == game["state_hash"]
                    games += 1
                blocks += 1
    assert (blocks, games, inherited) == (240, 960, 148)
    result = dict(
        status="PASS",
        blocks=blocks,
        games=games,
        inherited_blocks=inherited,
        new_blocks=blocks - inherited,
        evolver_storage_decisions=storage,
        integer_branch_decisions=corrected,
        fixes=fixes,
        training_updates=0,
        formal_started=False,
    )
    put(m, "analysis/domain_audit.json", result)
    print({k: v for k, v in result.items() if k != "fixes"}, flush=True)


if __name__ == "__main__":
    audit()
