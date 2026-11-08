"""Outcome-blind quota matching and root-clustered G1 inference."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

KINDS = ("choose_role", "choose_building_or_pass", "choose_good_or_pass", "colonist_allocation")


def match_roots(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Match fixed parent/kind/seat slots; SHA orders all augmenting choices.

    At most one candidate per game and kind is needed: a lower-priority root
    in that same scene and slot has exactly the same matching constraints.
    No outcome field is accessed anywhere in this procedure.
    """
    ordered = sorted(candidates, key=lambda r: (r["uid"], r["semantic_sequence"]))
    if len({r["uid"] for r in ordered}) != len(ordered):
        raise ValueError("duplicate guidance root identity")
    slots = [(p, k, s, n) for p in range(3) for k in KINDS for s in range(4) for n in range(2)]
    edges = {
        slot: [r for r in ordered if (r["parent"], r["kind"], r["seat"]) == slot[:3]]
        for slot in slots
    }
    assigned: dict[tuple[int, int], tuple[tuple[Any, ...], dict[str, Any]]] = {}

    def augment(slot: tuple[Any, ...], visited: set[tuple[int, int]]) -> bool:
        for row in edges[slot]:
            group = (row["parent"], row["scene_group"])
            if group in visited:
                continue
            visited.add(group)
            previous = assigned.get(group)
            if previous is None or augment(previous[0], visited):
                assigned[group] = (slot, row)
                return True
        return False

    for slot in slots:
        if not augment(slot, set()):
            raise ValueError("G1_COVERAGE_INSUFFICIENT: " + str(slot))
    result = sorted((row for _, row in assigned.values()), key=lambda r: r["uid"])
    if len(result) != 96 or Counter((r["parent"], r["kind"], r["seat"]) for r in result) != {
        (p, k, s): 2 for p in range(3) for k in KINDS for s in range(4)
    }:
        raise ValueError("guidance matching quota mismatch")
    return result


def infer(rows: list[dict[str, Any]], rng_seed: int) -> dict[str, Any]:
    """Four repeats stay inside each root; parents and classes have equal mass."""
    expected = {(r, rep) for r in range(96) for rep in range(4)}
    if len(rows) != 384 or {(r["root"], r["repeat"]) for r in rows} != expected:
        raise ValueError("incomplete or duplicate paired G1 continuations")
    by_root = []
    for root in range(96):
        items = [r for r in rows if r["root"] == root]
        if len({(r["parent"], r["kind"], r["uid"]) for r in items}) != 1:
            raise ValueError("paired G1 root metadata mismatch")
        by_root.append(
            dict(
                root=root,
                parent=items[0]["parent"],
                kind=items[0]["kind"],
                margin=sum(r["E"]["margin"] - r["P"]["margin"] for r in items) / 4,
                rank=sum(r["P"]["rank"] - r["E"]["rank"] for r in items) / 4,
                win=sum(r["E"]["win"] - r["P"]["win"] for r in items) / 4,
            )
        )
    groups = [
        [r for r in by_root if r["parent"] == p and r["kind"] == k] for p in range(3) for k in KINDS
    ]
    if any(len(group) != 8 for group in groups):
        raise ValueError("G1 stratum root count mismatch")
    point = {
        name: sum(sum(r[name] for r in g) / 8 for g in groups) / 12
        for name in ("margin", "rank", "win")
    }
    # Cross-check with integer-friendly per-root summation independently.
    for name, value in point.items():
        if abs(value - sum(r[name] for r in by_root) / 96) > 1e-12:
            raise ValueError("independent G1 point calculation disagrees")
    rng = np.random.default_rng(rng_seed)
    draws = np.zeros(10000, dtype=np.float64)
    for group in groups:
        values = np.array([r["margin"] for r in group], dtype=np.float64)
        draws += values[rng.integers(0, 8, size=(10000, 8))].mean(axis=1) / 12
    ci = [float(x) for x in np.quantile(draws, (0.025, 0.975))]
    parents = [
        {
            name: sum(r[name] for r in by_root if r["parent"] == p) / 32
            for name in ("margin", "rank", "win")
        }
        for p in range(3)
    ]
    classes = {k: sum(r["margin"] for r in by_root if r["kind"] == k) / 24 for k in KINDS}
    gates = dict(
        margin=point["margin"] >= 0.50,
        ci_lower=ci[0] > 0,
        positive_parents=sum(r["margin"] > 0 for r in parents) >= 2,
        worst_parent=min(r["margin"] for r in parents) >= -0.50,
        worst_class=min(classes.values()) >= -1.00,
        rank=point["rank"] >= -0.05,
        parent_rank=min(r["rank"] for r in parents) >= -0.10,
    )
    status = (
        "G1_ADMITTED"
        if all(gates.values())
        else ("G1_INCONCLUSIVE" if ci[0] <= 0 <= ci[1] else "G1_NOT_ADMITTED")
    )
    return dict(
        status=status,
        point=point,
        margin_ci95=ci,
        parents=parents,
        classes=classes,
        gates=gates,
        roots=by_root,
        bootstrap=10000,
        resampling_unit="root-with-4-repeats",
    )
