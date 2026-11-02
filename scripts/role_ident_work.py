"""Five-stage offline analysis of sealed role continuations."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import pickle
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import Deadline, checked, encoded, io, read, sha

from scripts import role_ident_ops as ops
from scripts.role_ident_replay import replay
from scripts.role_ident_stats import (
    MAIN,
    TABLES,
    block_summary,
    exact_records,
    ratio_weight,
    state_statistics,
)


def extract(table: str, index: int, seat: int) -> None:
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    start = time.perf_counter()
    collection = ops.payload(f"collection/A/{table}/{index:02}.json")
    if len(collection["games"]) != 4 or len(collection["roots"]) != 4:
        raise ValueError("incomplete source block")
    row = collection["roots"][seat]
    for base in (ops.SOURCE, ops.SOURCE_BACKUP):
        checked(base / row["blob"]["path"], row["blob"]["sha256"])
    root = pickle.loads(gzip.decompress(io(ops.SOURCE / row["blob"]["path"]).read_bytes()))
    if (root["domain"], root["table"], root["index"], root["seat"]) != ("A", table, index, seat):
        raise ValueError("root identity mismatch")
    for key in row:
        if key != "blob" and root[key] != row[key]:
            raise ValueError("collection/root metadata mismatch")
    branch = ops.payload(f"branches/A/{table}/{index:02}_{seat}.json")
    if branch["root"] != row["blob"]:
        raise ValueError("branch/root SHA mismatch")
    exact_records(root, branch["records"])
    source = replay(collection["games"][seat], root, None, lease.check)
    traces = []
    for r in branch["records"]:
        if r["game"]["spec"] != collection["games"][seat]["spec"]:
            raise ValueError("branch scene mismatch")
        traces.append(
            dict(
                role=r["role"],
                repeat=r["repeat"],
                trace=replay(r["game"], root, r["role"], lease.check),
            )
        )
    stat = state_statistics(root, branch["records"])
    ops.commit_unit(
        f"units/{table}/{index:02}_{seat}.json.gz",
        dict(
            statistics=stat,
            traces=traces,
            source=source,
            seconds=time.perf_counter() - start,
            records=len(traces),
            root_blob=row["blob"],
            input_branch_sha256=sha(ops.SOURCE / f"branches/A/{table}/{index:02}_{seat}.json"),
        ),
    )
    print("EXTRACTED", table, index, seat, len(traces), time.perf_counter() - start, flush=True)


def all_units() -> list[Any]:
    return [
        ops.unit(f"units/{t}/{i:02}_{s}.json.gz")
        for t in TABLES
        for i in range(8)
        for s in range(4)
    ]


def compare_trajectories(unit: Any) -> Any:
    s = unit["statistics"]
    candidate, greedy, seat = s["primary"]["candidate"], s["greedy"], s["seat"]
    traces = {(r["repeat"], r["role"]): r["trace"] for r in unit["traces"]}
    pairs = []
    for rep in (2, 3):
        c, g = traces[rep, candidate], traces[rep, greedy]
        ct, gt = c["terminal"], g["terminal"]
        checkpoints = {}
        for key in ("phase_end", "round_end", "next_round_end", "terminal"):
            a, b = c["boundaries"][key], g["boundaries"][key]
            checkpoints[key] = (
                None
                if a is None or b is None
                else [
                    {
                        k: a["players"][p]["metrics"][k] - b["players"][p]["metrics"][k]
                        for k in a["players"][p]["metrics"]
                    }
                    for p in range(4)
                ]
            )
        pairs.append(
            dict(
                repeat=rep,
                same_rank=ct["rank"] == gt["rank"],
                score_changed=ct["score"] != gt["score"],
                margin_best_changed=ct["margin_best"] != gt["margin_best"],
                margin_lowest_changed=ct["margin_lowest"] != gt["margin_lowest"],
                rank_gain=gt["rank"] - ct["rank"],
                score_gain=ct["score"] - gt["score"],
                margin_best_gain=ct["margin_best"] - gt["margin_best"],
                margin_lowest_gain=ct["margin_lowest"] - gt["margin_lowest"],
                candidate_rounds=c["boundaries"]["terminal"]["completed_round"],
                greedy_rounds=g["boundaries"]["terminal"]["completed_round"],
                checkpoint_deltas=checkpoints,
            )
        )
    return dict(
        table=s["table"],
        index=s["index"],
        seat=seat,
        candidate=candidate,
        greedy=greedy,
        pairs=pairs,
    )


def flatten(stat: Any, pair: Any) -> Any:
    row = {
        k: stat[k]
        for k in (
            "table",
            "index",
            "seat",
            "all_mean_tied",
            "greedy_in_best",
            "best_size",
            "top_gap",
            "captain_legal",
            "greedy_captain",
            "parity",
        )
    }
    row["tied_repeat_rate"] = stat["tied_repeats"] / 4
    row.update(stat["primary"])
    row["informative_retained"] = (
        float(row["candidate_retained"]) if not row["uninformative"] else None
    )
    p = pair["pairs"]
    for name in ("score_gain", "margin_best_gain", "margin_lowest_gain", "same_rank"):
        row[name] = statistics.mean(float(x[name]) for x in p)
    row["same_rank_score_changed"] = sum(x["same_rank"] and x["score_changed"] for x in p) / 2
    row["same_rank_margin_changed"] = (
        sum(x["same_rank"] and (x["margin_best_changed"] or x["margin_lowest_changed"]) for x in p)
        / 2
    )
    return row


FIELDS = (
    "all_mean_tied",
    "tied_repeat_rate",
    "greedy_in_best",
    "best_size",
    "top_gap",
    "selection_tied",
    "selection_reward_gain",
    "confirmation_reward_gain",
    "optimism",
    "confirmation_rank_gain",
    "jaccard",
    "candidate_retained",
    "uninformative",
    "positive",
    "zero",
    "negative",
    "equal_tie_reward_gain",
    "equal_tie_rank_gain",
    "score_gain",
    "margin_best_gain",
    "margin_lowest_gain",
    "same_rank",
    "same_rank_score_changed",
    "same_rank_margin_changed",
)
RATIOS = {
    "all_mean_tied",
    "greedy_in_best",
    "selection_tied",
    "candidate_retained",
    "uninformative",
    "positive",
    "zero",
    "negative",
    "same_rank",
    "same_rank_score_changed",
    "same_rank_margin_changed",
    "tied_repeat_rate",
}


def simple(rows: list[Any]) -> Any:
    result: dict[str, Any] = {
        k: dict(
            mean=statistics.mean(float(r[k]) for r in rows) if rows else None,
            numerator=sum(float(r[k]) for r in rows) * ratio_weight(k) if k in RATIOS else None,
            denominator=len(rows) * ratio_weight(k) if k in RATIOS else None,
        )
        for k in FIELDS
    }
    informative = [r for r in rows if not r["uninformative"]]
    result["informative_retained"] = dict(
        numerator=sum(r["candidate_retained"] for r in informative),
        denominator=len(informative),
        mean=statistics.mean(float(r["candidate_retained"]) for r in informative)
        if informative
        else None,
    )
    result["n"] = len(rows)
    return result


def summarize() -> None:
    ops.freeze_check()
    units = all_units()
    comparisons = [compare_trajectories(u) for u in units]
    stats = [u["statistics"] for u in units]
    flat = [flatten(s, c) for s, c in zip(stats, comparisons, strict=True)]
    main = [r for r in flat if r["table"] in MAIN]
    summary: dict[str, Any] = dict(
        states=len(units),
        continuations=sum(u["records"] for u in units),
        main={k: block_summary(main, k, k, ratio=k in RATIOS) for k in FIELDS},
        tables={t: simple([r for r in flat if r["table"] == t]) for t in TABLES},
        main_counts=simple(main),
        source_games=len(units),
        limitations=[
            "post-hoc",
            "eight dependent scene blocks",
            "four repeats per role",
            "fixed realized hidden world and H_role continuation",
            "no training admission",
        ],
    )
    summary["strata"] = {
        key: {
            str(v): dict(
                descriptive=simple([r for r in main if r[key] == v]),
                intervals={
                    f: block_summary([r for r in main if r[key] == v], f, f"{key}-{v}-{f}")
                    for f in ("confirmation_rank_gain", "confirmation_reward_gain", "optimism")
                },
            )
            for v in (False, True)
        }
        for key in ("captain_legal", "greedy_captain", "parity")
    }
    summary["splits"] = []
    for n in range(6):
        rows = [
            {"table": s["table"], "index": s["index"], **s["splits"][n]}
            for s in stats
            if s["table"] in MAIN
        ]
        summary["splits"].append(
            dict(
                choose=rows[0]["choose"],
                rank=block_summary(rows, "confirmation_rank_gain", f"split-{n}-rank"),
                reward=block_summary(rows, "confirmation_reward_gain", f"split-{n}-reward"),
                retained=statistics.mean(float(r["candidate_retained"]) for r in rows),
                uninformative=sum(r["uninformative"] for r in rows),
            )
        )
    original = block_summary(main, "confirmation_rank_gain", "A-confirmation", original=True)
    old = read(ops.SOURCE / "analysis/A_summary.json")
    for k in ("mean", "blocks", "ci95"):
        import numpy as np

        if not np.allclose(original[k], old["effect"][k], rtol=0, atol=1e-12):
            raise ValueError("original effect failed to reproduce")
    oldrows = {(r["table"], r["index"], r["seat"]): r for r in old["rows"]}
    for r in flat:
        oldrow = oldrows[r["table"], r["index"], r["seat"]]
        if (
            r["candidate"] != oldrow["alternative"]
            or abs(r["confirmation_rank_gain"] - oldrow["confirmation_rank_improvement"]) > 1e-12
        ):
            raise ValueError("original candidate mismatch")
    summary["original_reproduction"] = original
    summary["original_training_screen"] = False
    # Each terminal pair is a descriptive unit; inference remains at scene-block level.
    summary["trajectory"] = {}
    for t in (*MAIN, "T5", "MAIN"):
        chosen = (
            [(s, c) for s, c in zip(stats, comparisons, strict=True) if s["table"] in MAIN]
            if t == "MAIN"
            else [(s, c) for s, c in zip(stats, comparisons, strict=True) if s["table"] == t]
        )
        checkpoints = {}
        for key in ("phase_end", "round_end", "next_round_end", "terminal"):
            eligible = [
                (s, p)
                for s, c in chosen
                for p in c["pairs"]
                if p["checkpoint_deltas"][key] is not None
            ]
            checkpoints[key] = dict(
                paired_coverage=len(eligible),
                expected=2 * len(chosen),
                players_relative_to_focal={
                    str(relative): {
                        metric: statistics.mean(
                            p["checkpoint_deltas"][key][(s["seat"] + relative) % 4][metric]
                            for s, p in eligible
                        )
                        if eligible
                        else None
                        for metric in (
                            "money",
                            "goods",
                            "buildings",
                            "occupied_buildings",
                            "colonists",
                            "vp",
                            "building_points",
                            "large_bonus",
                            "produced",
                            "sold",
                            "sale_income",
                            "build_spend",
                            "shipped",
                            "public_vp",
                        )
                    }
                    for relative in range(4)
                },
            )
        summary["trajectory"][t] = checkpoints
    ops.put("analysis/summary.json", summary)
    for name, rows in (
        ("state_metrics", stats),
        ("trajectory_comparisons", comparisons),
        ("case_index", flat),
    ):
        raw = b"".join(encoded(r) + b"\n" for r in rows)
        ops.put(f"analysis/{name}.jsonl.gz", gzip.compress(raw, mtime=0), raw=True)
    print("SUMMARIZED", summary["states"], summary["continuations"], flush=True)


def audit() -> None:
    """Second implementation uses integer sixths and raw records, not main helpers."""
    ops.freeze_check()
    import numpy as np

    metrics = []
    maximum = 0.0
    for table, index, seat in itertools.product(TABLES, range(8), range(4)):
        saved = ops.unit(f"units/{table}/{index:02}_{seat}.json.gz")["statistics"]
        branch = ops.payload(f"branches/A/{table}/{index:02}_{seat}.json")
        legal, greedy = saved["legal"], saved["greedy"]
        q: dict[tuple[int, int], int] = {}
        ranks = {}
        for r in branch["records"]:
            groups = r["game"]["ranking_groups"]
            pos = [i for i, g in enumerate(groups) if seat in g][0]
            val = 6 if len(groups) == 1 else 6 - (12 * pos) // (len(groups) - 1)
            if len(groups) > 1 and (12 * pos) % (len(groups) - 1):
                raise ValueError("nonintegral sixth reward")
            q[r["repeat"], r["role"]] = val
            ranks[r["repeat"], r["role"]] = 1 + sum(map(len, groups[:pos]))
        sums = {a: sum(q[r, a] for r in range(4)) for a in legal}
        best = [a for a in legal if sums[a] == max(sums.values())]
        if (
            sorted(best) != sorted(saved["best"])
            or (len(best) == len(legal)) != saved["all_mean_tied"]
        ):
            raise ValueError("independent tie/best mismatch")
        sorted_q = sorted(sums.values(), reverse=True)
        checks = dict(
            best_size=len(best),
            greedy_in_best=greedy in best,
            tied_repeats=sum(len({q[r, a] for a in legal}) == 1 for r in range(4)),
            top_gap=(sorted_q[0] - sorted_q[1]) / 24,
        )
        for k, v in checks.items():
            if abs(float(v) - float(saved[k])) > 1e-12:
                raise ValueError("independent identifiability mismatch " + k)
        for a in legal:
            row = next(r for r in saved["roles"] if r["role"] == a)
            for field, vals in (
                ("reward_summary", [q[r, a] / 6 for r in range(4)]),
                ("rank_summary", [ranks[r, a] for r in range(4)]),
            ):
                for k, v in dict(
                    mean=float(np.mean(vals)), std=float(np.std(vals)), range=float(np.ptp(vals))
                ).items():
                    maximum = max(maximum, abs(v - row[field][k]))
                    if abs(v - row[field][k]) > 1e-12:
                        raise ValueError("independent role description mismatch")
            d = [q[r, a] - q[r, greedy] for r in range(4)]
            if (row["positive"], row["zero"], row["negative"]) != (
                sum(x > 0 for x in d),
                sum(x == 0 for x in d),
                sum(x < 0 for x in d),
            ):
                raise ValueError("independent paired signs mismatch")
            for r in range(4):
                delta = q[r, a] / 6 - row["reward"][r]
                maximum = max(maximum, abs(delta))
                if abs(delta) > 1e-12 or ranks[r, a] != row["rank"][r]:
                    raise ValueError("independent reward/rank mismatch")
        for n, choose in enumerate(itertools.combinations(range(4), 2)):
            confirm = [r for r in range(4) if r not in choose]
            alternatives = [a for a in legal if a != greedy]
            first = {a: sum(q[r, a] for r in choose) for a in alternatives}
            last = {a: sum(q[r, a] for r in confirm) for a in alternatives}
            b1 = sorted(a for a in alternatives if first[a] == max(first.values()))
            b2 = sorted(a for a in alternatives if last[a] == max(last.values()))
            candidate = b1[0]
            expected = dict(
                candidate=candidate,
                selection_best=b1,
                confirmation_best=b2,
                selection_tied=len(b1) > 1,
                tie_size=len(b1),
                selection_reward_gain=sum(q[r, candidate] - q[r, greedy] for r in choose) / 12,
                confirmation_reward_gain=sum(q[r, candidate] - q[r, greedy] for r in confirm) / 12,
                confirmation_rank_gain=sum(ranks[r, greedy] - ranks[r, candidate] for r in confirm)
                / 2,
                jaccard=len(set(b1) & set(b2)) / len(set(b1) | set(b2)),
                candidate_retained=candidate in b2,
                uninformative=len(b1) == len(alternatives) or len(b2) == len(alternatives),
                equal_tie_reward_gain=sum(q[r, a] - q[r, greedy] for a in b1 for r in confirm)
                / (12 * len(b1)),
                equal_tie_rank_gain=sum(ranks[r, greedy] - ranks[r, a] for a in b1 for r in confirm)
                / (2 * len(b1)),
            )
            expected["optimism"] = (
                expected["selection_reward_gain"] - expected["confirmation_reward_gain"]
            )
            expected["positive"] = expected["confirmation_reward_gain"] > 0
            expected["zero"] = expected["confirmation_reward_gain"] == 0
            expected["negative"] = expected["confirmation_reward_gain"] < 0
            for k, v in expected.items():
                actual = saved["splits"][n][k]
                if isinstance(v, float):
                    maximum = max(maximum, abs(v - actual))
                    if abs(v - actual) > 1e-12:
                        raise ValueError("independent split float mismatch " + k)
                elif v != actual:
                    raise ValueError("independent split discrete mismatch " + k)
        metrics.append(
            dict(
                table=table, index=index, seat=seat, gain=saved["primary"]["confirmation_rank_gain"]
            )
        )
    blocks = [
        sum(r["gain"] for r in metrics if r["index"] == i and r["table"] in MAIN) / 20
        for i in range(8)
    ]
    summary = ops.get("analysis/summary.json")
    # Original bootstrap is recomputed from its documented seed bytes independently.
    import hashlib

    raw = json.dumps(
        ["EXPERT_POOL_ROLE_VALUE_01", 9600000, "bootstrap", "A-confirmation"], separators=(",", ":")
    ).encode()
    rng = np.random.default_rng(
        int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF
    )
    ci = np.quantile(
        np.array(blocks)[rng.integers(0, 8, (10000, 8))].mean(1), [0.025, 0.975]
    ).tolist()
    if (
        max(abs(a - b) for a, b in zip(ci, summary["original_reproduction"]["ci95"], strict=True))
        > 1e-12
    ):
        raise ValueError("independent bootstrap mismatch")
    after = ops.source_inventory()
    if after != ops.get("control/input_inventory.json"):
        raise ValueError("source inventory changed")
    ops.put(
        "analysis/validation.json",
        dict(
            status="PASS",
            states=len(metrics),
            maximum_statistic_difference=maximum,
            independently_recomputed_blocks=blocks,
            independently_recomputed_ci95=ci,
            source_unchanged=True,
            new_games=0,
            new_continuations=0,
            policy_inferences=0,
            supervised_updates=0,
            ppo_updates=0,
            imported_torch="torch" in sys.modules,
        ),
    )
    if "torch" in sys.modules:
        raise ValueError("unexpected torch import in CPU analysis")
    print("AUDIT_PASS", maximum, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("extract", "statistics", "audit"))
    p.add_argument("args", nargs="*")
    a = p.parse_args()
    if a.stage == "extract":
        extract(a.args[0], int(a.args[1]), int(a.args[2]))
    else:
        {"statistics": summarize, "audit": audit}[a.stage]()
