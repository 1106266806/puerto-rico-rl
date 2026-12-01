"""Rebuild the four-policy training rows and six held-out seed folds for the final project."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Any

import numpy as np

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import (
    BuildingKind,
    DecisionKind,
    EventType,
    Good,
    InformationMode,
    Role,
)
from puerto_rico.core.replay import action_from_dict
from puerto_rico.core.visibility import rules_visible_observation

STUDY = "FINAL_PROJECT_20261214_N05_ROLE_ECONOMY"
PROTOCOL = "pr-final-20261202-role-economy-n5"
TABLES = ("T_S", "T_X", "T_E", "T_E6")
ALTERNATIVES = ("B", "C", "D")
FEATURES = (
    "round",
    "own_cash",
    "cash_minus_opponent_mean",
    "used_city_spaces",
    "occupied_quarries",
    "own_goods",
    "max_opponent_goods",
    "production_lead",
    "own_first_shipment",
    "max_rival_shipment",
    "captain_card_coins",
    "craftsman_card_coins",
    "alternative_cash_minus_captain",
    "vp_supply",
    "colonist_supply",
    "colonist_ship",
    "captain_eligible",
    "craftsman_eligible",
    *(f"base_{role.value}" for role in Role),
)


def check(condition: bool, context: str) -> None:
    if not condition:
        raise ValueError(context)


def first_shipment(player: dict[str, Any], ships: list[dict[str, Any]]) -> int:
    """Maximum barrels available on this player's first loading, including a staffed Wharf."""
    goods = player["goods"]
    wharf = any(
        b["kind"] == BuildingKind.WHARF.value and b["colonists"] for b in player["buildings"]
    )
    result = max(goods.values()) if wharf else 0
    for good, held in goods.items():
        occupied = [s for s in ships if s["good"] == good]
        options = occupied or [s for s in ships if s["good"] is None]
        for ship in options:
            result = max(result, min(held, ship["capacity"] - ship["load"]))
    return result


def production(players: list[dict[str, Any]], pool: dict[str, int]) -> list[int]:
    """Project public production in chooser order, applying the extra barrel after all four."""
    supply = pool.copy()
    amounts = []
    chooser_goods = set()
    for seat, player in enumerate(players):
        tiles = Counter(t["kind"] for t in player["plantations"] if t["colonists"])
        capacity: Counter[str] = Counter()
        for building in player["buildings"]:
            good = BUILDING_CATALOG[BuildingKind(building["kind"])].production_good
            if good:
                capacity[good.value] += building["colonists"]
        granted = 0
        for good in Good:
            name = good.value
            available = min(tiles[name], supply[name])
            if good is not Good.CORN:
                available = min(available, capacity[name])
            if seat == 0 and available:
                chooser_goods.add(name)
            supply[name] -= available
            granted += available
        amounts.append(granted)
    amounts[0] += int(any(supply[good] for good in chooser_goods))
    return amounts


def features(view: dict[str, Any], original: Role) -> list[float] | None:
    """Use only the acting player's ordinary public view at the first eligible role selection."""
    actor = view["current_actor"]
    check(
        view["information_mode"] == InformationMode.RULES_VISIBLE.value and view["debug"] is False,
        "public view",
    )
    check(all(p["secret_vp_hidden"] for p in view["players"] if p["seat"] != actor), "hidden VP")
    if any(e["event_type"] == EventType.GAME_END_TRIGGERED.value for e in view["events"]):
        return None
    seats = {p["seat"]: p for p in view["players"]}
    players = [seats[(actor + offset) % 4] for offset in range(4)]
    own, *rivals = players
    amounts = production(players, view["goods_supply"])
    lead = amounts[0] - max(amounts[1:])
    shipments = [first_shipment(p, view["cargo_ships"]) for p in players]
    goods = [sum(p["goods"].values()) for p in players]
    coins = view["role_doubloon_bonuses"]
    legal = {name for name, available in view["role_availability"].items() if available}
    check(original.value in legal and len(legal) >= 4, "four-player legal roles")
    alternative_cash = max(
        coins[name] + int(name == Role.PROSPECTOR.value)
        for name in legal
        if name != Role.CAPTAIN.value
    )
    extra_cash = alternative_cash - coins[Role.CAPTAIN.value]
    captain = (
        original is Role.CAPTAIN
        and shipments[0] == 0
        and max(shipments[1:]) > 0
        and extra_cash >= 0
    )
    craftsman = Role.CRAFTSMAN.value in legal and original is not Role.CRAFTSMAN and lead >= 2
    if not captain and not craftsman:
        return None
    values = [
        view["round"],
        own["doubloons"],
        own["doubloons"] - fmean(p["doubloons"] for p in rivals),
        sum(BUILDING_CATALOG[BuildingKind(b["kind"])].city_spaces for b in own["buildings"]),
        sum(q["colonists"] > 0 for q in own["quarries"]),
        goods[0],
        max(goods[1:]),
        lead,
        shipments[0],
        max(shipments[1:]),
        coins[Role.CAPTAIN.value],
        coins[Role.CRAFTSMAN.value],
        extra_cash,
        view["vp_supply"],
        view["colonist_supply"],
        view["colonist_ship"],
        captain,
        craftsman,
        *(original is role for role in Role),
    ]
    check(len(values) == len(FEATURES) == 25, "registered feature count")
    return [float(value) for value in values]


def first_root(game: dict[str, Any]) -> tuple[int | None, list[float] | None]:
    spec = game["spec"]
    state = new_game(seed=spec["seed"])
    for offset, encoded in enumerate(game["actions"]):
        decision = state.pending_decision
        action = action_from_dict(encoded)
        if decision.actor == spec["seat"] and decision.kind is DecisionKind.CHOOSE_ROLE:
            check(isinstance(action, ChooseRole), "semantic role")
            values = features(rules_visible_observation(state, spec["seat"]), action.role)
            if values is not None:
                return offset, values
        apply_action(state, action)
    return None, None


def read_training(primary: Path, backup: Path) -> tuple[list[dict[str, Any]], str]:
    roots = [path / STUDY for path in (primary, backup)]
    receipts = [path / "evidence/native-exit.json" for path in roots]
    check(receipts[0].read_bytes() == receipts[1].read_bytes(), "completed N05 exit receipts")
    check(json.loads(receipts[0].read_bytes())["status"] == "PASS", "N05 closeout")
    rows = []
    index_digest = hashlib.sha256()
    for table in TABLES:
        for index in range(48):
            relative = Path("dev") / table / f"seed{index:02d}.json"
            primary_block, backup_block = [root / relative for root in roots]
            raw = primary_block.read_bytes()
            check(
                not primary_block.samefile(backup_block) and raw == backup_block.read_bytes(),
                str(relative),
            )
            index_digest.update(
                f"{relative.as_posix()} {hashlib.sha256(raw).hexdigest()}\n".encode()
            )
            block = json.loads(raw)
            seed = int(hashlib.sha256(f"{PROTOCOL}/{index}".encode()).hexdigest()[:15], 16)
            check(
                (block["table"], block["seed_index"], block["seed"]) == (table, index, seed),
                str(relative),
            )
            check({s["seat"] for s in block["scenes"]} == set(range(4)), "four distinct seats")
            for scene in block["scenes"]:
                seat = scene["seat"]
                roots_at = [
                    r["semantic_index"]
                    for k, r in scene["first_differences"].items()
                    if k.startswith("A_") and r is not None
                ]
                offset, values = first_root(scene["A"])
                check(
                    offset == min(roots_at, default=None), "first actual divergence / public root"
                )
                ranks = {}
                for arm in ("A", *ALTERNATIVES):
                    game = scene[arm]
                    common = len(scene["A"]["actions"]) if offset is None else offset
                    check(
                        game["actions"][:common] == scene["A"]["actions"][:common], "shared prefix"
                    )
                    rank = 1
                    for group in game["ranking_groups"]:
                        if seat in group:
                            break
                        rank += len(group)
                    check(rank == game["terminal"]["rank"], "competition rank")
                    ranks[arm] = rank
                rows.append(
                    {
                        "table": table,
                        "index": index,
                        "seat": seat,
                        "offset": offset,
                        "features": values,
                        "ranks": ranks,
                    }
                )
    check(len(rows) == 768, "N05 total")
    return rows, index_digest.hexdigest()


@dataclass
class Ridge:
    mean: np.ndarray
    scale: np.ndarray
    intercept: np.ndarray
    coefficients: np.ndarray

    def predict(self, x: np.ndarray) -> np.ndarray:
        return (x - self.mean) / self.scale @ self.coefficients + self.intercept

    def as_dict(self) -> dict[str, list]:
        return {name: array.tolist() for name, array in vars(self).items()}


def fit(x: np.ndarray, y: np.ndarray, tables: np.ndarray) -> Ridge:
    counts = Counter(tables.tolist())
    check(set(counts) == set(TABLES), "training rows from four tables")
    weights = np.array([len(tables) / (len(TABLES) * counts[t]) for t in tables])
    mu = np.average(x, axis=0, weights=weights)
    scale = np.sqrt(np.average((x - mu) ** 2, axis=0, weights=weights))
    scale[np.ptp(x, axis=0) == 0] = 1
    intercept = np.average(y, axis=0, weights=weights)
    root_weight = np.sqrt(weights)[:, None]
    z = (x - mu) / scale
    design = np.vstack((root_weight * z, np.sqrt(32.0) * np.eye(x.shape[1])))
    target = np.vstack((root_weight * (y - intercept), np.zeros((x.shape[1], y.shape[1]))))
    coefficients = np.linalg.lstsq(design, target, rcond=None)[0]
    return Ridge(mu, scale, intercept, coefficients)


def choice(prediction: np.ndarray) -> str:
    i = int(np.argmax(prediction))
    return ALTERNATIVES[i] if prediction[i] > 0.10 else "A"


def training_report(rows: list[dict[str, Any]], digest: str) -> dict[str, Any]:
    eligible = [r for r in rows if r["features"] is not None]
    x = np.array([r["features"] for r in eligible])
    y = np.array([[r["ranks"]["A"] - r["ranks"][a] for a in ALTERNATIVES] for r in eligible])
    tables = np.array([r["table"] for r in eligible])
    groups = np.array([r["index"] for r in eligible])
    model = fit(x, y, tables)
    all_fit = model.predict(x)
    held_out = np.full_like(y, np.nan, dtype=np.float64)
    for fold in range(6):
        held = groups % 6 == fold
        check(set(groups[held]).isdisjoint(groups[~held]), "held-out seeds")
        held_out[held] = fit(x[~held], y[~held], tables[~held]).predict(x[held])
    check(np.isfinite(held_out).all(), "complete out-of-fold predictions")
    predictions = []
    for i, row in enumerate(eligible):
        predictions.append(
            {
                **row,
                "labels": y[i].tolist(),
                "fold": int(groups[i] % 6),
                "out_of_fold": held_out[i].tolist(),
                "chosen_out_of_fold": choice(held_out[i]),
                "full_fit": all_fit[i].tolist(),
                "chosen_full_fit": choice(all_fit[i]),
            }
        )
    return {
        "source_index_sha256_in_table_order": digest,
        "features": list(FEATURES),
        "all_scenes": len(rows),
        "with_root": len(eligible),
        "roots_by_table": dict(Counter(tables.tolist())),
        "model": model.as_dict(),
        "oof": predictions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path)
    parser.add_argument("backup", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = training_report(*read_training(args.primary, args.backup))
    args.output.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Fitted {result['with_root']} public roots from {result['all_scenes']} paired scenes.")


if __name__ == "__main__":
    main()
