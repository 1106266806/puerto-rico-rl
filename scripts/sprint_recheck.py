"""Recompute the archived comparisons with Python 3.12 and NumPy.

This offline audit checks the experiment design and published arithmetic. It
does not authenticate model weights or reconstruct game states from hash strings.
Run with --quick to skip the 20,000-draw bootstrap for each family.
By default, use reports/evidence in the repository or the script's directory
in the extracted portable archive.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np

RUN = "FULL_POLICY_20261215_2310"
DRAWS = 20000
TOL = 1e-9
ORDER = "SBNE"
BASES = list(permutations(ORDER))
TABLES = ("T_E", "T_E6", "T_S", "T_X")
METHODS = ("Plain", "Public", "Repeat", "Elite", "P64", "P256", "Pair", "Distill")
DESIGN = {
    "dev": (64, (*METHODS, "B")),
    "blind": (256, ("S", "B", "N", "D")),
    "ablate": (256, tuple(a for a in METHODS if a != "Elite")),
    "switch": (256, ("R", "O")),
    **{table: (64, ("S", "B", "N")) for table in TABLES},
    "teacher_replacement": (1024, ("S", "E")),
    "arena": (192, tuple(ORDER)),
}
MAIN = [("S", "B"), ("S", "N"), ("B", "D")]
DEV = [
    ("Public", "Plain"),
    ("Elite", "Public"),
    ("Repeat", "Public"),
    ("Plain", "B"),
    ("Public", "B"),
] + [(a, "Elite") for a in METHODS[4:]]
ABLATE = [("Plain", "B"), ("Public", "Plain"), ("Repeat", "Public"), ("Elite", "Public")] + [
    (a, "Elite") for a in METHODS[4:]
]
SWAP = [("R", "B"), ("O", "B"), ("S", "R"), ("S", "O")]


def require(ok: bool, why: str) -> None:
    if not ok:
        raise ValueError(why)


def equal(a: float, b: float) -> bool:
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= TOL


def verify_number_tree(actual: Any, expected: Any, path: str) -> None:
    """Match every published statistic, treating booleans separately from numbers."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict), f"{path} should be a mapping")
        for key, value in expected.items():
            require(key in actual, f"missing {path}.{key}")
            verify_number_tree(actual[key], value, path + "." + key)
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), f"{path} length")
        for i, (left, right) in enumerate(zip(actual, expected, strict=True)):
            verify_number_tree(left, right, f"{path}[{i}]")
    elif type(expected) is bool:
        require(actual is expected, f"{path} expected {expected}, got {actual}")
    else:
        require(
            type(actual) in (int, float) and equal(actual, expected),
            f"{path} expected {expected}, got {actual}",
        )


def game_seed(split: str, index: int) -> str:
    """Recreate the assigned 60-bit seed exactly, without floating point conversion."""
    domain = "blind" if split in ("switch", "ablate") else split
    if split in TABLES:
        domain = "extra/" + split
    if split == "arena":
        index //= 4
    encoded = f"{RUN}/{domain}/game/{index}".encode()
    return str(int(hashlib.sha256(encoded).hexdigest()[:15], 16))


@dataclass(frozen=True)
class Row:
    seat: int
    rank: int
    first: float
    vp: int
    margin: float
    terminal: str


def parse_row(data: dict, split: str, index: int, arm: str) -> Row:
    n, arms = DESIGN[split]
    require(0 <= index < n and arm in arms, "unexpected index or arm")
    require(data["seed"] == game_seed(split, index), "incorrect seed or loss of seed precision")
    seat = int(data["seat"])
    if split == "arena":
        group, case = divmod(index, 4)
        require((group, case) == (int(data["group"]), int(data["case"])), "arena group or rotation")
        expected = (BASES[group % 24].index(arm) + case) % 4
    else:
        expected = index % 4
    require(seat == expected, "unexpected seat")
    rank, first, vp, margin = (
        int(data["rank"]),
        float(data["win"]),
        int(data["vp"]),
        float(data["margin"]),
    )
    require(1 <= rank <= 4 and vp >= 0, "invalid rank or VP")
    require(
        (rank == 1 and any(equal(first, k) for k in (1, 0.5, 1 / 3, 0.25)))
        or (rank != 1 and first == 0),
        "invalid first-place share",
    )
    require(
        math.isfinite(margin) and equal(3 * margin, round(3 * margin)) and margin <= vp + TOL,
        "invalid VP margin",
    )
    require(
        (rank != 1 or margin >= -TOL) and (rank != 4 or margin <= TOL), "rank and margin disagree"
    )
    terminal = data["terminal"]
    require(re.fullmatch("[0-9a-f]{64}", terminal) is not None, "invalid SHA-256")
    # Undo harmless differences between VP minus mean and (4 * VP - total) / 3.
    return Row(seat, rank, first, vp, round(3 * margin) / 3, terminal)


def read_csv(path: Path, arena: bool = False) -> dict:
    columns = {"index", "seat", "arm", "seed", "rank", "win", "vp", "margin", "terminal"}
    columns.update(("group", "case") if arena else ("split",))
    names = {"arena"} if arena else set(DESIGN) - {"arena"}
    data = {name: {arm: {} for arm in DESIGN[name][1]} for name in names}
    digests = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        headers = reader.fieldnames or []
        require(
            columns <= set(headers) and len(headers) == len(set(headers)), f"{path.name} columns"
        )
        for row in reader:
            try:
                require(None not in row and None not in row.values(), "irregular fields")
                split = "arena" if arena else row["split"]
                require(split in names, "unregistered split")
                arm, index = row["arm"], int(row["index"])
                item = parse_row(row, split, index, arm)
                target = data[split][arm]
                require(index not in target, "duplicate matched entry")
                require(
                    digests.setdefault(item.terminal, row["seed"]) == row["seed"],
                    "same terminal hash for distinct seeds",
                )
                target[index] = item
            except (KeyError, ValueError, TypeError) as err:
                raise ValueError(f"{path.name} line {reader.line_num}: {err}") from err
    result = {}
    for split, arms in data.items():
        n = DESIGN[split][0]
        result[split] = {}
        for arm, items in arms.items():
            require(len(items) == n, f"{split}/{arm} needs {n} complete rows, got {len(items)}")
            result[split][arm] = [items[i] for i in range(n)]
    return result


def arena_consistency(arms: dict) -> None:
    """Verify one common settlement per rotation, including lower-rank ties."""
    for i, table in enumerate(zip(*arms.values(), strict=True)):
        where = f"arena game {i}"
        require(len({r.terminal for r in table}) == 1, where + " terminal discrepancy")
        total = sum(r.vp for r in table)
        groups = defaultdict(list)
        for row in table:
            require(equal(row.margin, (4 * row.vp - total) / 3), where + " margin")
            groups[row.rank].append(row)
        next_rank = 1
        last_vp = math.inf
        for rank, group in sorted(groups.items()):
            require(
                rank == next_rank and all(r.vp == group[0].vp <= last_vp for r in group),
                where + " ranking or tie group",
            )
            if rank == 1:
                require(all(equal(r.first, 1 / len(group)) for r in group), where + " split win")
            last_vp = group[0].vp
            next_rank += len(group)


def summary(rows: list[Row]) -> dict:
    ranks = [r.rank for r in rows]
    return dict(
        n=len(rows),
        rank=mean(ranks),
        first=mean(r.first for r in rows),
        vp=mean(r.vp for r in rows),
        margin=mean(r.margin for r in rows),
        ranks=[ranks.count(rank) for rank in range(1, 5)],
    )


def summarize(arms: dict) -> dict:
    return {
        arm: dict(
            **summary(rows), by_seat=[summary([r for r in rows if r.seat == s]) for s in range(4)]
        )
        for arm, rows in arms.items()
    }


def intervals(deltas: np.ndarray, seed: int, family: int, arena: bool) -> list:
    """Recreate the registered random stream, resampling each whole block intact."""
    rng = random.Random(seed)
    n = len(deltas[0])
    size = n if arena else n // 4
    offsets = np.zeros(n, dtype=int) if arena else np.repeat(np.arange(4) * size, size)
    samples = np.empty((len(deltas), DRAWS), dtype=np.float64)
    for start in range(0, DRAWS, 256):
        count = min(DRAWS - start, 256)
        draw = np.fromiter(
            (rng.randrange(size) for _ in range(count * n)), dtype=int, count=count * n
        )
        ids = draw.reshape(count, n) + offsets
        for j, values in enumerate(deltas):
            samples[j, start : start + count] = values[ids].mean(axis=1)
    tail = 0.05 / (family * 2)
    return np.quantile(samples, [tail, 1 - tail], axis=1, method="linear").T.tolist()


def check_family(
    label: str,
    published: dict,
    arms: dict,
    pairs: list[tuple[str, str]],
    seed: int,
    quick: bool,
    family: int | None = None,
) -> None:
    """Verify all arm summaries and prospective-minus-reference contrasts."""
    arena = label == "arena"
    replace = label == "replacement"
    require(set(published["arms"]) == set(arms), label + " arm inventory")
    actual = published["comparisons"]
    require(set(actual) == {a + "_vs_" + b for a, b in pairs}, label + " contrast inventory")
    stats = summarize(arms)
    verify_number_tree(published["arms"], stats, label + ".arms")
    if arena:
        require(published["groups"] == 48, "arena sampling units")
        arena_consistency(arms)
    values = {a: (r if arena else sorted(r, key=lambda x: x.seat)) for a, r in arms.items()}
    delta = np.array(
        [
            [base.rank - new.rank for new, base in zip(values[a], values[b], strict=True)]
            for a, b in pairs
        ]
    )
    if arena:
        delta = delta.reshape(len(pairs), 48, 4).mean(axis=2)
    all_effects = delta
    if replace:
        first = [new.first - base.first for new, base in zip(values["S"], values["E"], strict=True)]
        all_effects = np.vstack([delta, first])
    ci = None if quick else intervals(all_effects, seed, family or len(pairs), arena)
    for j, (a, b) in enumerate(pairs):
        key = a + "_vs_" + b
        expected = actual[key]
        gain = float(delta[j].mean())
        for metric in ["ci", "first_ci_descriptive"] if replace else ["ci"]:
            bounds = expected[metric]
            limit = 3 if metric == "ci" else 1
            require(
                isinstance(bounds, list)
                and len(bounds) == 2
                and all(type(x) in (int, float) and math.isfinite(x) for x in bounds)
                and -limit <= bounds[0] <= bounds[1] <= limit,
                label + " invalid bounds " + key,
            )
        lower = expected["ci"][0] if ci is None else ci[j][0]
        out = dict(
            gain=gain,
            outcomes=[int((np.sign(delta[j]) == v).sum()) for v in (1, 0, -1)],
            expand=gain >= 0.10 and lower > 0,
        )
        for metric in ("first", "vp", "margin"):
            out[metric + "_gain"] = stats[a][metric] - stats[b][metric]
        if not arena:
            out["gain_by_seat"] = delta[j].reshape(4, -1).mean(axis=1).tolist()
        if ci is not None:
            out["ci"] = ci[j]
            if replace:
                out["first_ci_descriptive"] = ci[-1]
        verify_number_tree(expected, out, label + ".comparisons." + key)
    print(f"PASS {label}   {len(arms)} arms, {len(delta[0])} paired units, contrasts: {len(pairs)}")


def check_interventions(folder: Path, result: dict, quick: bool) -> None:
    """Verify pair splits, three-way overlap with the original base, and stratified rank CIs."""
    pairs: dict[int, dict] = {}
    trials: dict[int, dict] = {}
    expected = dict(pair=("base", "alternate"), mill=("M", "A", "P"))
    for file, group, dest in (("interventions", "pair", pairs), ("building", "mill", trials)):
        with (folder / f"report303_{file}.csv").open(encoding="utf-8-sig", newline="") as handle:
            for r in csv.DictReader(handle):
                i = int(r["index"])
                a = r["arm"]
                require(r["split"] == group and a in expected[group], "arm or split")
                require(0 <= i < 768 and r["seed"] == game_seed("preference", i), "preference seed")
                require(int(r["seat"]) == i % 4, "intervention seat")
                require(
                    re.fullmatch("[0-9a-f]{64}", r["terminal"]) is not None, "intervention hash"
                )
                if group == "pair":
                    require(r["subset"] == ("train" if i < 640 else "valid"), "pair split")
                    require(
                        r["base_id"] != r["alternative_id"] and float(r["gap"]) >= 0, "pair choices"
                    )
                else:
                    require(
                        int(r["round"]) in (1, 2) and r["original"] in expected[group], "opening"
                    )
                row = dest.setdefault(i, {})
                require(a not in row, "duplicate intervention")
                row[a] = r
        require(all(set(v) == set(expected[group]) for v in dest.values()), "missing intervention")
    require(set(pairs) == set(range(768)), "missing preference pair")
    for r in pairs.values():
        require(
            all(
                r["base"][k] == r["alternate"][k]
                for k in ("base_id", "alternative_id", "kind", "gap")
            ),
            "misaligned pair",
        )

    def check_pairs(ids: list, sub: dict) -> None:
        gains = [int(pairs[i]["base"]["rank"]) - int(pairs[i]["alternate"]["rank"]) for i in ids]
        verify_number_tree(
            sub,
            dict(
                n=len(ids),
                improved=sum(g > 0 for g in gains),
                same=gains.count(0),
                worse=sum(g < 0 for g in gains),
                gain=dict(rank=mean(gains)),
            ),
            "interventions",
        )
        if not quick:
            groups = defaultdict(list)
            for i, g in zip(ids, gains, strict=True):
                groups[i % 4, i // 4 % 4].append(g)
            rng = np.random.default_rng(20261226)
            sample = np.zeros(10000)
            for _k, v in sorted(groups.items()):
                sample += np.array(v)[rng.integers(len(v), size=(10000, len(v)))].sum(axis=1)
            ci = np.quantile(sample / len(ids), [0.025, 0.975], method="linear")
            verify_number_tree(sub["rank_ci"], ci.tolist(), "pair CI")

    h = result["intervention"]
    for ids, sub in [
        (list(range(768)), h),
        (list(range(640)), h["splits"]["train"]),
        (list(range(640, 768)), h["splits"]["valid"]),
    ]:
        check_pairs(ids, sub["overall"])
        for k, g in sub["by_kind"].items():
            check_pairs([i for i in ids if pairs[i]["base"]["kind"] == k], g)
    m = result["mill"]
    require(
        m["n"] == len(trials) == min(256, m["eligible"]) and m["new_games"] == 2 * len(trials),
        "building counts",
    )
    order = sorted(trials, key=lambda i: (i % 4, i))
    for i, r in trials.items():
        require(
            all(len({z[k] for z in r.values()}) == 1 for k in ("original", "round", "input_sha")),
            "mill witness",
        )
        original = r["M"]["original"]
        require(
            all(r[original][k] == pairs[i]["base"][k] for k in ("terminal", "rank", "vp", "win")),
            "base reuse",
        )
    arms = {}
    for arm in expected["mill"]:
        values = [trials[i][arm] for i in order]
        arms[arm] = [
            Row(
                int(v["seat"]),
                int(v["rank"]),
                float(v["win"]),
                int(v["vp"]),
                float(v["margin"]),
                v["terminal"],
            )
            for v in values
        ]
        require(m["original"][arm] == sum(v["original"] == arm for v in values), "reused build")
        verify_number_tree(m["results"]["arms"][arm], summary(arms[arm]), "mill summary")
    delta = np.array(
        [[x.rank - y.rank for x, y in zip(arms[a], arms["M"], strict=True)] for a in ("A", "P")]
    )
    counts = [sum(i % 4 == j for i in order) for j in range(4)]
    require(m["seats"] == counts, "unbalanced sample sizes differ")
    intervals_m = None
    if not quick:
        rng = random.Random(20261231)
        lows = np.repeat(np.cumsum([0] + counts[:-1]), counts)
        sizes = [v for v in counts for _ in range(v)]
        draws = np.empty((2, DRAWS))
        for a in range(0, DRAWS, 200):
            indices = np.fromiter(
                (rng.randrange(size) for _ in range(200) for size in sizes), dtype=int
            ).reshape(200, -1)
            draws[:, a : a + 200] = delta[:, indices + lows].mean(axis=2)
        intervals_m = np.quantile(draws, [0.0125, 0.9875], axis=1, method="linear")
    for j, other in enumerate(("A", "P")):
        published = m["results"]["comparisons"]["M_vs_" + other]
        gain = float(delta[j].mean())
        ci = published["ci"] if quick else intervals_m[:, j].tolist()
        verify_number_tree(
            published,
            dict(
                gain=gain,
                ci=ci,
                outcomes=[int((np.sign(delta[j]) == k).sum()) for k in (1, 0, -1)],
                expand=gain >= 0.1 and ci[0] > 0,
            ),
            "mill contrast",
        )
    print("PASS 768 intervention pairs and", len(order), "matched three-way building decisions")


def check(folder: Path, quick: bool = False) -> None:
    """Read exported numeric files. No project modules, models or simulator."""
    result = json.loads((folder / "report303_results.json").read_text(encoding="utf-8-sig"))
    arms = ("S", "E", "P256") if "confirmation" in result else ("S", "E")
    DESIGN["teacher_replacement"] = (1024, arms)
    games = read_csv(folder / "report303_games.csv")
    direct = read_csv(folder / "report303_arena.csv", arena=True)["arena"]
    dev = summarize(games["dev"])
    winner = min(METHODS, key=lambda a: (dev[a]["rank"], -dev[a]["first"], -dev[a]["margin"], a))
    require(winner == result["winner"] == "Elite", "development selection")
    check_family("dev", result["dev"], games["dev"], DEV, 20261218, quick)
    print(f"PASS selection   winner {winner}")
    blind = games["blind"]
    ablation = dict(games["ablate"], Elite=blind["S"], B=blind["B"])
    swap = dict(games["switch"], S=blind["S"], B=blind["B"])
    check_family("blind", result["blind"], blind, MAIN, 20261218, quick)
    require(set(result["transfer"]) == set(TABLES), "transfer tables")
    for j, name in enumerate(TABLES):
        check_family(
            name, result["transfer"][name], games[name], MAIN[:2], 20261221 + j, quick, family=8
        )
    check_family("ablation", result["ablation"], ablation, ABLATE, 20261228, quick)
    check_family("swap", result["swap"], swap, SWAP, 20261229, quick)
    check_family(
        "replacement",
        result["replacement"],
        {k: games["teacher_replacement"][k] for k in ("S", "E")},
        [("S", "E")],
        20261230,
        quick,
    )
    if "confirmation" in result:
        check_family(
            "confirmation",
            result["confirmation"],
            {k: games["teacher_replacement"][k] for k in ("S", "P256")},
            [("P256", "S")],
            20270101,
            quick,
        )
    check_family("arena", result["arena"], direct, MAIN[:2], 20261225, quick)
    check_interventions(folder, result, quick)
    print(
        "Point estimates passed. Bootstrap skipped."
        if quick
        else "Point estimates and 20,000-draw intervals passed."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    here = Path(__file__).resolve().parent
    folder = here.parent / "reports/evidence" if here.name == "scripts" else here
    parser.add_argument("folder", type=Path, nargs="?", default=folder)
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Check point estimates without rerunning the bootstrap.",
    )
    args = parser.parse_args()
    try:
        check(args.folder, args.quick)
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, csv.Error) as exc:
        parser.exit(1, f"FAIL {exc}\n")


if __name__ == "__main__":
    main()
