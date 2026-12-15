"""Observational opening diagnostics from four-Evolver demonstrations only.

The hypotheses were explored before this script was archived. The second half
is a separate set of teacher tables, not an independent evaluation of a new bot.
Each contrast measures association within observable strata. Unmeasured strategy
style and subsequent decisions may explain some or all of an apparent advantage.
"""

from __future__ import annotations

import hashlib
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

import sprint_core as core
from n09_random_evolver import ROOT, require
from sprint_core import store

if TYPE_CHECKING:
    from puerto_rico.core.model import GameState

FILES = [
    "scripts/sprint_probe.py",
    "scripts/sprint_followup.py",
    "prompts/prompt236_TEACHER_PROBE.md",
]
HALF = 384
SEED = 20261215
DRAWS = 10_000
TAIL = 0.05 / 6
PROBES = ("mill", "tobacco", "craftsman")
METRICS = ("rank", "first", "vp")
ORIENT = np.array([-1.0, 1.0, 1.0])
PROTOCOL = {
    "source": "experts/0000..0767",
    "splits": {"discovery": [0, 383], "replication": [384, 767]},
    "interpretation": (
        "Exploratory associations only. Expert style, resources, other players and "
        "future actions can confound the results. Sensitivities are descriptive."
    ),
    "eligible": {
        "mill": "First build in rounds 1-2, matching small indigo or sugar mill available",
        "tobacco": "Built in round 1, second opportunity by round 4, tobacco field and mill option",
        "craftsman": "Built in round 1, can choose Craftsman and produce in round 2",
    },
    "sensitivity": {
        "resources": {
            "mill": "Relative seat, round, builder order, cash, plantation types and counts",
            "tobacco": "Primary strata plus cash and buildings",
            "craftsman": "Primary strata with cash and buildings replacing the legal set",
        },
        "exclude_pass": "Primary strata for the two building decisions without passes",
        "exact_legal": "Tobacco primary strata plus the full legal set",
    },
    "strata": {
        "mill": [
            "initial_relative_seat",
            "round",
            "builder_order",
            "legal_set",
            "matching_mill_set",
        ],
        "tobacco": ["initial_relative_seat", "round", "builder_order"],
        "craftsman": [
            "initial_relative_seat",
            "round",
            "legal_set",
            "units_now",
            "best_physical_load",
        ],
    },
    "comparison": "Chosen action vs all other choices, including pass when permitted",
    "weight": "Only overlapping strata. n_other * n_action / (n_other + n_action)",
    "bootstrap": {
        "seed": SEED,
        "draws": DRAWS,
        "unit": "table",
        "tables_per_split": HALF,
        "rng": "numpy.default_rng multinomial, reset for each contrast",
        "method": "Recompute overlap and weights per draw. Linear percentiles.",
        "tails": [TAIL, 1 - TAIL],
    },
    "gain": "Other minus action rank. Action minus other for shared first and final VP.",
}


@dataclass(frozen=True, slots=True)
class Choice:
    """One opportunity per eligible seat and hypothesis. Table IDs are split-local."""

    table: int
    seat: int
    action: bool
    label: str
    outcome: tuple[int, float, int]
    primary: tuple
    resources: tuple
    legal: tuple


def production_and_load(state: GameState, seat: int) -> tuple[int, int]:
    """Immediate public production and best single physical shipment before choosing."""
    from puerto_rico.core.catalog import BUILDING_CATALOG
    from puerto_rico.core.enums import Good

    player = state.players[seat]
    fields: Counter[str] = Counter()
    mills: Counter[str] = Counter()
    for tile in player.plantations:
        fields[tile.kind.value] += tile.colonists
    for building in player.buildings:
        good = BUILDING_CATALOG[building.kind].production_good
        if good is not None:
            mills[good.value] += building.colonists
    mills[Good.CORN.value] = fields[Good.CORN.value]
    units = sum(min(state.goods_supply[g], fields[g.value], mills[g.value]) for g in Good)
    ships = {s.good: s.remaining_capacity for s in state.cargo_ships if s.good is not None}
    empty = max((s.capacity for s in state.cargo_ships if s.good is None), default=0)
    load = max(min(player.goods[g], ships.get(g, empty)) for g in Good)
    return units, load


def replay(index: int, game: dict, rows: dict[str, list[Choice]]) -> None:
    """Recreate one existing trajectory. No model inference or new action selection."""
    from puerto_rico.core.actions import BuildBuilding, ChooseRole, PassOptionalAction
    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.enums import BuildingKind as B
    from puerto_rico.core.enums import DecisionKind as D
    from puerto_rico.core.enums import PlantationType as T
    from puerto_rico.core.enums import Role
    from puerto_rico.core.replay import action_from_dict, state_hash

    plan = core.prev.spec(core.RUN, "experts", index)
    require(game["replay_verified"] and game["spec"] == plan, "expert source")
    state = new_game(seed=plan["seed"])
    start = state.governor
    groups = game["ranking_groups"]
    outcomes = {
        seat: (
            1 + sum(map(len, groups[:i])),
            int(i == 0) / len(groups[0]),
            game["scores"][str(seat)],
        )
        for i, group in enumerate(groups)
        for seat in group
    }
    visits: Counter[int] = Counter()
    first_round_built: set[int] = set()
    table = index % HALF
    for raw in game["actions"]:
        d = state.pending_decision
        require(d is not None, "early terminal")
        action = action_from_dict(raw)
        seat = d.actor
        rel = (seat - start) % 4
        p = state.players[seat]
        r = state.round_index
        if r <= 4 and d.kind == D.CHOOSE_BUILDING_OR_PASS:
            visits[seat] += 1
            options = legal_actions(state, seat)
            require(
                isinstance(action, (BuildBuilding, PassOptionalAction)) and action in options,
                "build witness",
            )
            label = action.building.value if isinstance(action, BuildBuilding) else "pass"
            legal = tuple(
                sorted(
                    a.building.value if isinstance(a, BuildBuilding) else "pass" for a in options
                )
            )
            (builder,) = (q.seat for q in state.players if q.selected_role == Role.BUILDER)
            order = (seat - builder) % 4
            base = (rel, r, order)
            tiles = tuple(sorted(t.kind.value for t in p.plantations))
            matching = tuple(
                k.value
                for tile, k in ((T.INDIGO, B.SMALL_INDIGO_PLANT), (T.SUGAR, B.SMALL_SUGAR_MILL))
                if tile.value in tiles and k.value in legal
            )
            if visits[seat] == 1 and r <= 2 and matching:
                rows["mill"].append(
                    Choice(
                        table,
                        rel,
                        label in matching,
                        label,
                        outcomes[seat],
                        (*base, legal, matching),
                        (*base, p.doubloons, tiles),
                        legal,
                    )
                )
            if (
                visits[seat] == 2
                and seat in first_round_built
                and T.TOBACCO.value in tiles
                and B.TOBACCO_STORAGE.value in legal
            ):
                rows["tobacco"].append(
                    Choice(
                        table,
                        rel,
                        label == B.TOBACCO_STORAGE.value,
                        label,
                        outcomes[seat],
                        base,
                        (*base, p.doubloons, p.building_kinds),
                        legal,
                    )
                )
            if r == 1 and isinstance(action, BuildBuilding):
                first_round_built.add(seat)
        elif (
            r == 2
            and d.kind == D.CHOOSE_ROLE
            and seat in first_round_built
            and Role.CRAFTSMAN in state.available_roles
        ):
            require(
                isinstance(action, ChooseRole) and action.role in state.available_roles,
                "role witness",
            )
            units, load = production_and_load(state, seat)
            if units:
                legal = tuple(sorted(role.value for role in state.available_roles))
                rows["craftsman"].append(
                    Choice(
                        table,
                        rel,
                        action.role == Role.CRAFTSMAN,
                        action.role.value,
                        outcomes[seat],
                        (rel, r, legal, units, load),
                        (rel, r, p.doubloons, units, load, p.building_kinds),
                        legal,
                    )
                )
        apply_action(state, action)
    require(state.game_over and state_hash(state) == game["state_hash"], "terminal witness")
    require([list(g) for g in state.ranking_groups] == groups, "rank witness")
    require({str(k): v for k, v in state.final_scores.items()} == game["scores"], "VP witness")


def _means(cube: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Weighted group means for each draw, each arm and the three outcomes."""
    sums = (weights @ cube.reshape(HALF, -1)).reshape(len(weights), -1, 2, 4)
    counts = sums[:, :, :, 0]
    overlap = counts[:, :, 0] * counts[:, :, 1] / np.maximum(1, counts.sum(axis=2))
    den = overlap.sum(axis=1)
    means = sums[:, :, :, 1:] / np.maximum(1, counts)[..., None]
    means = (means * overlap[:, :, None, None]).sum(axis=1)
    # Mark an unsupported replicate explicitly rather than imputing a zero effect.
    return means / np.where(den > 0, den, np.nan)[:, None, None]


def _intervals(cube: np.ndarray) -> tuple[np.ndarray, int]:
    """Resample complete tables from this split only. Re-estimate all strata."""
    rng = np.random.default_rng(SEED)
    estimates = []
    for j in range(0, DRAWS, 100):
        if j % 2000 == 0:
            core.guard()
        sample = rng.multinomial(HALF, [1 / HALF] * HALF, size=100)
        means = _means(cube, sample)
        estimates.append((means[:, 1] - means[:, 0]) * ORIENT)
    pooled = np.concatenate(estimates)
    valid = pooled[np.isfinite(pooled).all(axis=1)]
    require(len(valid) > 0, "no overlap across bootstrap draws")
    return np.quantile(valid, [TAIL, 1 - TAIL], axis=0, method="linear"), len(valid)


def contrast(rows: list[Choice], mode: str = "primary", interval: bool = True) -> dict[str, Any]:
    """Drop non-overlapping strata before pooling. Retain descriptive counts."""
    require(mode in {"primary", "resources", "exact_legal"}, "probe strata")
    strata: dict[tuple, list[Choice]] = defaultdict(list)
    for row in rows:
        key = row.resources if mode == "resources" else row.primary
        if mode == "exact_legal":
            key = (*key, row.legal)
        strata[key].append(row)
    overlap = [group for group in strata.values() if len({r.action for r in group}) == 2]
    result: dict[str, Any] = dict(
        eligible=len(rows),
        eligible_action=sum(r.action for r in rows),
        available_strata=len(strata),
        strata=len(overlap),
    )
    if not overlap:
        return dict(**result, n_other=0, n_action=0, tables=0)
    cube = np.zeros((HALF, len(overlap), 2, 4), dtype=np.float64)
    for j, group in enumerate(overlap):
        for row in group:
            cube[row.table, j, int(row.action)] += np.array([1, *row.outcome])
    n0, n1 = cube[:, :, :, 0].sum(axis=(0, 1))
    result.update(
        n_other=int(n0), n_action=int(n1), tables=len({r.table for group in overlap for r in group})
    )
    means = _means(cube, np.ones((1, HALF)))[0]
    gain = (means[1] - means[0]) * ORIENT
    if interval:
        limits, draws = _intervals(cube)
        result.update(bootstrap_valid=draws, bootstrap_no_overlap=DRAWS - draws)
    for i, name in enumerate(METRICS):
        result[name] = dict(
            other=float(means[0, i]),
            action=float(means[1, i]),
            gain=float(gain[i]),
            ci=limits[:, i].tolist() if interval else None,
        )
    return result


def analyze(name: str, rows: list[Choice]) -> dict:
    """Keep all three comparisons, even when the interval contains zero."""
    require(len({(r.table, r.seat) for r in rows}) == len(rows), "duplicate opportunity")
    primary = contrast(rows)
    require(primary["strata"] > 0 and primary["bootstrap_valid"] == DRAWS, "primary overlap")
    sensitivity = {"resources": contrast(rows, "resources")}
    if name in {"mill", "tobacco"}:
        sensitivity["exclude_pass"] = contrast([r for r in rows if r.label != "pass"])
    if name == "tobacco":
        sensitivity["exact_legal"] = contrast(rows, "exact_legal")
    return dict(
        primary=primary,
        sensitivity=sensitivity,
        by_seat={
            str(i): contrast([r for r in rows if r.seat == i], interval=False) for i in range(4)
        },
        choices=dict(Counter(r.label for r in rows)),
    )


def split(start: int) -> dict:
    require(start in (0, HALF), "split boundary")
    rows = {name: [] for name in PROBES}
    digest = hashlib.sha256()
    for i in range(start, start + HALF):
        if i % 16 == 0:
            core.guard()
        game = store.record(f"experts/{i:04d}")
        require(game is not None, "missing teacher record")
        replay(i, game, rows)
        digest.update(bytes.fromhex(game["state_hash"]))
    result = {name: analyze(name, rows[name]) for name in PROBES}
    result.update(terminal_hashes_sha256=digest.hexdigest(), tables=HALF)
    return result


def main() -> None:
    core.setup()
    sys.path.insert(0, str(ROOT / "src"))
    core.guard()
    require(core.COUNTS["experts"] == 2 * HALF, "unexpected teacher schedule")
    code = core.freeze("probe", FILES, PROTOCOL)
    splits = {}
    for name, start in (("discovery", 0), ("replication", HALF)):
        splits[name] = split(start)
        print(
            name,
            {k: round(splits[name][k]["primary"]["rank"]["gain"], 3) for k in PROBES},
            flush=True,
        )
    core.guard()
    store.record("probe/results", dict(code=code, protocol=PROTOCOL, splits=splits))


if __name__ == "__main__":
    main()
