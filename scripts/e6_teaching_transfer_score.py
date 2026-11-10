"""Analyze synchronized paired contrasts over frozen roots and all six cells."""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
from experiment_ops.core import checked

from scripts import e6_teaching_transfer as transfer
from scripts.e6_student_guidance_selection import KINDS
from scripts.e6_teaching_transfer_work import ARMS, NEW, original_pair

ops = transfer.ops
CONTRASTS = {
    "root_transfer": ("SP", "PP"),
    "student_after_e6": ("ES", "EP"),
    "e6_original": ("EP", "PP"),
    "student_vs_e6_at_root": ("SP", "EP"),
    "student_after_parent": ("PS", "PP"),
    "student_after_self": ("SS", "SP"),
    "whole_student": ("SS", "PP"),
    "e6_interaction": ("ES", "PS", "PP", "EP"),
    "student_interaction": ("SS", "PS", "PP", "SP"),
}
PRIMARY = ("root_transfer", "student_after_e6")


def triple(row):
    margin = row["margin_thirds"]
    if type(margin) is not int or row["margin"] != margin / 3:
        raise ValueError("Continuation relative margin is not the registered exact score")
    win = round(row["win"] * 12)
    if win / 12 != row["win"] or type(row["rank"]) is not int or row["rank"] not in range(1, 5):
        raise ValueError("Invalid continuation rank or win share")
    return margin, -row["rank"], win


def summarize(values, root_meta, bootstrap_seed):
    """Keep all four random repeats inside a root and pair all contrast draws."""
    if values.shape != (96, 4, 6, 3) or values.dtype.kind != "i" or len(root_meta) != 96:
        raise ValueError("Six cells, four repeated flows and 96 unique roots are required")
    groups = [
        np.array([i for i, r in enumerate(root_meta) if (r["parent"], r["kind"]) == (p, k)])
        for p in range(3)
        for k in KINDS
    ]
    if len({r["uid"] for r in root_meta}) != 96 or any(len(g) != 8 for g in groups):
        raise ValueError("Original root strata differ")
    if any(
        Counter(root_meta[i]["seat"] for i in g) != {seat: 2 for seat in range(4)} for g in groups
    ):
        raise ValueError("Original four-seat root allocation differs")
    scale = np.array([3, 1, 12])
    root_values = values.mean(axis=1) / scale
    cells = dict(zip(ARMS, root_values.mean(axis=0).tolist(), strict=True))
    cells = {arm: [x, -rank, win] for arm, (x, rank, win) in cells.items()}
    rng = np.random.default_rng(bootstrap_seed)
    bootstrap = np.zeros((10000, 6))
    for group in groups:
        draws = group[rng.integers(0, len(group), size=(10000, len(group)))]
        bootstrap += root_values[draws, :, 0].mean(axis=1) / len(groups)
    effects = {}
    for name, arms in CONTRASTS.items():
        ids = [ARMS.index(x) for x in arms]
        weights = np.array([1, -1] * (len(ids) // 2))
        by_root = (root_values[:, ids, :] * weights[None, :, None]).sum(axis=1)
        point = by_root.mean(axis=0)
        exact = (values[:, :, ids, :] * weights[None, None, :, None]).sum(axis=(0, 1, 2))
        np.testing.assert_allclose(point, exact / (96 * 4 * scale), atol=1e-12, rtol=0)
        lower = 0.0125 if name in PRIMARY else 0.025
        ci = np.quantile((bootstrap[:, ids] * weights[None, :]).sum(axis=1), (lower, 1 - lower))
        decision = (
            "POSITIVE"
            if point[0] >= 0.50 and ci[0] > 0
            else "NEGATIVE"
            if point[0] <= -0.50 and ci[1] < 0
            else "NOT_ESTABLISHED"
        )
        effects[name] = dict(
            margin=float(point[0]),
            rank=float(point[1]),
            win=float(point[2]),
            margin_ci=ci.tolist(),
            coverage=1 - 2 * lower,
            practical_signal=decision,
            parents=[
                by_root[np.concatenate(groups[p * 4 : p * 4 + 4])].mean(axis=0).tolist()
                for p in range(3)
            ],
            classes={
                k: by_root[np.concatenate(groups[i::4])].mean(axis=0).tolist()
                for i, k in enumerate(KINDS)
            },
        )
    return dict(
        status="TRANSFER_DIAGNOSTIC_COMPLETE",
        pairs=384,
        roots=96,
        cells=cells,
        effects=effects,
        primary={k: effects[k] for k in PRIMARY},
        bootstrap=10000,
        bootstrap_seed=bootstrap_seed,
        primary_columns=[
            "relative_margin_improvement",
            "rank_improvement",
            "win_share_improvement",
        ],
        cell_columns=["relative_margin", "rank", "win_share"],
    )


def score(check):
    catalog, plan = transfer.evidence(), ops.schedule()
    values = np.empty((96, 4, 6, 3), dtype=np.int64)
    physical = 0
    aliases: Counter[str] = Counter()
    matching: defaultdict[str, Counter[str]] = defaultdict(Counter)
    matches: Counter[str] = Counter()
    for i, root in enumerate(plan["roots"]):
        root_receipt = ops.get(transfer.root_name(i))
        match = root_receipt["match"]
        matching[f"P{root['parent']}/{root['kind']}"][match] += 1
        matches[match] += 1
        expect_alias = {"SP": match + "P", "SS": match + "S"} if match in {"P", "E"} else {}
        for rep in range(4):
            check()
            row = ops.get(transfer.pair_name(i, rep))
            seed = plan["seeds"][4 * i + rep]
            if (
                row["status"] != "PASS"
                or (row["root"], row["repeat"], row["uid"], row["seed"], row["parent"], row["kind"])
                != (i, rep, root["uid"], seed, root["parent"], root["kind"])
                or set(row["outcomes"]) != set(ARMS)
                or row["aliases"] != expect_alias
                or set(row["physical"]) != set(NEW) - set(expect_alias)
            ):
                raise ValueError("Missing or inconsistent matched transfer cells")
            inherited = original_pair(catalog, i, rep, seed, root)
            if any(row["outcomes"][k] != v for k, v in inherited.items()):
                raise ValueError("Inherited pair changed")
            for arm, other in expect_alias.items():
                if row["outcomes"][arm] != row["outcomes"][other]:
                    raise ValueError("An exact arm alias has a different result")
                aliases[arm] += 1
            for arm, digest in row["physical"].items():
                branch = ops.get(f"continuations/{i:02}_{rep}_{arm}.json")
                expected = (i, rep, arm, seed, root["uid"], root["sha256"])
                ident = branch["identity"]
                if (
                    tuple(ident[k] for k in ("root", "repeat", "arm", "seed", "uid", "root_sha"))
                    != expected
                    or branch["sha256"] != digest
                    or branch["result"] != row["outcomes"][arm]
                ):
                    raise ValueError("Physical continuation identity differs")
                for storage in (ops.PRIMARY, ops.BACKUP):
                    checked(storage / branch["payload"], digest)
                physical += 1
            values[i, rep] = np.asarray([triple(row["outcomes"][arm]) for arm in ARMS])
    attempts = ops.budget_used("continuation")
    if physical + sum(aliases.values()) != 1536 or physical > attempts:
        raise ValueError("Physical and logical continuation counts disagree")
    result = summarize(values, plan["roots"], plan["bootstrap"])
    ops.put(
        "result.json",
        result
        | dict(
            inherited_paths=768,
            new_logical_paths=1536,
            new_physical_paths=physical,
            continuation_attempts=attempts,
            aliases=dict(aliases),
            match_counts=dict(matches),
            match_by_parent_kind={k: dict(v) for k, v in matching.items()},
            optimizer_updates=0,
            new_collection_games=0,
            test_games=0,
        ),
    )
