"""Audit saved terminal bonus decompositions without replaying policy or game actions.

This post-science sidecar does not replace the frozen diagnostic implementation.
It preserves every colonist when isolating one large building's scoring ability.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import BuildingKind, Good, PlantationType
from puerto_rico.core.model import BuildingInstance, IslandTile, PlayerState
from puerto_rico.core.scoring import large_building_bonus, score_player

LARGE = tuple(k for k, row in BUILDING_CATALOG.items() if row.city_spaces == 2)


def from_saved(saved: dict[str, Any]) -> PlayerState:
    """Reconstruct only the already recorded scoring fields, refusing contradictions."""
    metrics = saved["metrics"]
    if metrics["public_vp"] != metrics["vp"]:
        raise ValueError("saved VP event total differs from earned VP")
    player = PlayerState(
        seat=saved["seat"],
        name="saved-terminal-audit",
        doubloons=metrics["money"],
        secret_vp=metrics["vp"],
        vp_chips_acquired=metrics["public_vp"],
        san_juan_colonists=metrics["san_juan"],
        goods={Good(k): v for k, v in saved["goods"].items()},
        plantations=[
            IslandTile(PlantationType(row["kind"]), row["colonists"])
            for row in saved["plantations"]
        ],
        quarries=[IslandTile(PlantationType.QUARRY, n) for n in saved["quarries"]],
        buildings=[
            BuildingInstance(BuildingKind(row["kind"]), row["colonists"])
            for row in saved["buildings"]
        ],
    )
    if (
        player.total_colonists != metrics["colonists"]
        or player.island_spaces_used != metrics["island_spaces"]
        or player.city_spaces_used != metrics["city_spaces"]
        or player.total_goods != metrics["goods"]
        or large_building_bonus(player) != metrics["large_bonus"]
        or score_player(player) != metrics["score"]
    ):
        raise ValueError("saved terminal fields do not reproduce original totals")
    return player


def isolated_bonus(player: PlayerState, target: BuildingKind, *, preserve: bool = True) -> int:
    """Deactivate other large abilities, retaining population and ownership counts."""
    if target not in LARGE:
        raise ValueError("target is not a basic large building")
    removed = sum(b.colonists for b in player.buildings if b.kind in LARGE and b.kind != target)
    isolated = replace(
        player,
        buildings=[
            replace(b, colonists=0) if b.kind in LARGE and b.kind != target else b
            for b in player.buildings
        ],
        san_juan_colonists=player.san_juan_colonists + (removed if preserve else 0),
    )
    if preserve and isolated.total_colonists != player.total_colonists:
        raise ValueError("population changed during isolated bonus calculation")
    return large_building_bonus(isolated)


def audit_game(game: dict[str, Any]) -> list[dict[str, Any]]:
    """Check original totals and emit corrections only for per-building diagnostics."""
    seat = game["spec"]["seat"]
    saved = game["trajectory"]["boundaries"]["terminal"]["players"][seat]
    player = from_saved(saved)
    if saved["seat"] != seat or saved["metrics"]["score"] != game["scores"][str(seat)]:
        raise ValueError("focal saved score or seat differs from recorded result")
    corrected = {kind: isolated_bonus(player, kind) for kind in LARGE}
    if sum(corrected.values()) != saved["metrics"]["large_bonus"]:
        raise ValueError("isolated bonuses do not reconcile to original aggregate")
    changes = []
    for kind in LARGE:
        recorded = game["strategy_diagnostic"]["large"][kind.value]["terminal_bonus"]
        if recorded != isolated_bonus(player, kind, preserve=False):
            raise ValueError("recorded diagnostic differs from frozen arithmetic")
        if recorded != corrected[kind]:
            changes.append(dict(kind=kind.value, old=recorded, corrected=corrected[kind]))
    return changes


def main() -> None:
    # Operational imports occur only in the explicit post-science command.
    from experiment_ops.core import sha
    from experiment_ops.native import register

    from scripts import critic_ops as ops

    register(ops.CONTROL / "saved_bonus_audit_writer")
    ops.guard()
    ops.freeze_check()
    if ops.get("control/status.json")["status"] != "DELIVERY_READY_FOR_EXTERNAL_WITNESS":
        raise ValueError("post-science delivery is not ready")
    result_path = "delivery/saved_bonus_audit.json"
    if (ops.PRIMARY / result_path).exists() or (ops.BACKUP / result_path).exists():
        raise ValueError("preserve existing audit")
    result: dict[str, Any] = dict(
        games=0,
        changes=[],
        sources=[],
        new_games=0,
        new_updates=0,
        changes_to_original_records=0,
        original_aggregate_score_rank_reward_unchanged=True,
    )
    summary_sha = sha(ops.PRIMARY / "analysis/summary.json")
    for folder in ("evaluation", "midpoint"):
        for path in sorted((ops.PRIMARY / folder).glob("*/*/*/*.json")):
            ops.guard()
            relative = path.relative_to(ops.PRIMARY).as_posix()
            receipt = ops.get(relative)
            result["sources"].append(
                dict(
                    path=relative,
                    sha256=sha(path),
                    payload=receipt["payload"],
                    payload_sha256=receipt["sha256"],
                )
            )
            games = ops.load(receipt["payload"], receipt["sha256"])
            if len(games) != receipt["games"]:
                raise ValueError("receipt game count differs")
            for index, game in enumerate(games):
                changes = audit_game(game)
                result["games"] += 1
                if changes:
                    result["changes"].append(
                        dict(
                            source=relative,
                            game_index=index,
                            seat=game["spec"]["seat"],
                            seed=game["spec"]["seed"],
                            values=changes,
                        )
                    )
    if result["games"] != 5408 or sha(ops.PRIMARY / "analysis/summary.json") != summary_sha:
        raise ValueError("science count or original summary changed")
    result.update(
        status="PASS",
        affected_games=len(result["changes"]),
        summary_sha256=summary_sha,
        source_sha256={
            str(Path(__file__).relative_to(ops.ROOT)): sha(Path(__file__)),
            "core/scoring.py": sha(ops.ROOT / "src/puerto_rico/core/scoring.py"),
            "frozen_strategy": sha(ops.ROOT / "scripts/critic_strategy.py"),
        },
    )
    ops.put(result_path, result)
    print(json.dumps({k: v for k, v in result.items() if k not in ("sources", "changes")}))


if __name__ == "__main__":
    main()
