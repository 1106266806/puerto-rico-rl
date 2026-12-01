"""Evaluate the three frozen F21 M policies on N01's existing mixed and pressure tables."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from statistics import mean, quantiles
from typing import Any
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PRODUCT = HERE.parent / "f21-m-product-screen"
sys.path.insert(0, str(PRODUCT))

import run_screen as screen
from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha

dev = screen.dev
ID = "FINAL_PROJECT_20261214_F21_M_CROSS_TABLE"
PRODUCT_SHA = "a6d44cf59009cbfae44a5482cca59f6db500ed6cb0dafecc9df46b6e596a85d7"
ROOTS = (dev.PRIMARY / ID, dev.BACKUP / ID)
TABLES = ("T_X", "T_E")
PRIMARY_MACRO = ("T_S", "T_X")
REPORT_TABLES = (*PRIMARY_MACRO, "T_E")
CONDITIONS = (screen.BASELINE, *screen.MODELS)
N_BOOTSTRAP = 10_000
BOOTSTRAP_SEED = 716202612


def identity(policy: str) -> dict[str, Any]:
    result = screen.identity(policy)
    if policy != screen.BASELINE:
        result.update(screen=ID, runner_sha256=sha(Path(__file__)))
    return result


def plan() -> dict[str, Any]:
    return {
        "protocol": ID,
        "roots": [str(root) for root in ROOTS],
        "tables": {table: list(dev.TABLES[table]) for table in REPORT_TABLES},
        "primary_macro": list(PRIMARY_MACRO),
        "pressure_reported_separately": "T_E",
        "seeds": list(dev.SEEDS),
        "seats": [0, 1, 2, 3],
        "schedule": "ascending seed index within each table; s0M, s1M, s2M within each index",
        "planned_new_candidate_games": len(TABLES) * len(screen.MODELS) * len(dev.SEEDS) * 4,
        "reused_r0a_new_table_games": len(TABLES) * len(dev.SEEDS) * 4,
        "reused_t_s_games": len(CONDITIONS) * len(dev.SEEDS) * 4,
        "engineering_games": len(TABLES) * 4,
        "policies": {policy: identity(policy) for policy in CONDITIONS},
        "bootstrap": {"resamples": N_BOOTSTRAP, "seed": BOOTSTRAP_SEED, "unit": "DEV seed block"},
        "n01_source_commit": screen.SOURCE_COMMIT,
        "n01_runner_sha256": screen.DEV_SHA,
        "product_runner_sha256": PRODUCT_SHA,
        "runner_sha256": sha(Path(__file__)),
        "protocol_document_sha256": sha(HERE / "protocol.md"),
    }


def preflight(expected_runner_sha: str) -> None:
    checked(Path(__file__), expected_runner_sha)
    checked(Path(screen.__file__), PRODUCT_SHA)
    screen.preflight(PRODUCT_SHA)


def roots_for(relative: Path) -> tuple[Path, Path]:
    return ROOTS[0] / relative, ROOTS[1] / relative


def paths(policy: str, table: str, index: int, seat: int) -> tuple[Path, Path]:
    if table not in TABLES or policy not in CONDITIONS:
        raise ValueError("unregistered cross-table policy or table")
    dev.schedule(table, index, seat)
    domain = "qualification" if policy == screen.BASELINE else "dev"
    return roots_for(Path(domain) / policy / table / f"seed{index:02d}_seat{seat}.json")


def baseline_paths(table: str, index: int, seat: int) -> tuple[Path, Path]:
    return screen.BASELINE_PATHS(screen.BASELINE, table, index, seat)


def read_row(
    pair: tuple[Path, Path], policy: str, table: str, index: int, seat: int, *, replay: bool
) -> dict[str, Any]:
    primary, backup = pair
    result = read(dev.paired_file(primary, backup, sha(primary)))
    if (
        result["policy"] != identity(policy)
        or result["spec"] != dev.schedule(table, index, seat)
        or result["protocol"] != dev.PROTOCOL
        or result["teacher"] is not False
        or result["ruleset"] != "basic-4p-v2"
        or result["engine_version"] != "0.1.0"
        or result["observation_schema"] != 2
        or result["action_schema"] != 3
        or result["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or result["replay_verified"] is not True
    ):
        raise ValueError(f"game does not match the frozen comparison: {primary}")
    if replay:
        dev.verify_result(result)
    return result


def load_focal(policy: str) -> tuple[Any, dict[str, Any]]:
    model, _ = screen.load_focal(policy)
    return model, identity(policy)


def play(policy: str, table: str, index: int, lease: Deadline) -> None:
    lease.check()
    args = argparse.Namespace(
        policy=policy,
        table=table,
        first=index,
        last=index,
        unit_seconds=lease.monotonic_end - time.monotonic(),
    )
    with patch.object(dev, "paths", paths), patch.object(dev, "load_focal", load_focal):
        dev.play(args)


def qualify(table: str, lease: Deadline) -> None:
    policy = screen.BASELINE
    play(policy, table, 0, lease)
    fields = (
        "actions",
        "state_hash",
        "terminal",
        "scores",
        "ranking_groups",
        "opponents_by_absolute_seat",
    )
    inventory = []
    for seat in range(4):
        frozen_path, repeated_path = baseline_paths(table, 0, seat), paths(policy, table, 0, seat)
        original = read_row(frozen_path, policy, table, 0, seat, replay=True)
        repeated = read_row(repeated_path, policy, table, 0, seat, replay=True)
        if any(original[field] != repeated[field] for field in fields):
            raise ValueError(f"four-seat r0A re-run differs on {table} seat {seat}")
        inventory.append(
            {
                "seat": seat,
                "original_sha256": sha(frozen_path[0]),
                "reproduced_sha256": sha(repeated_path[0]),
                "state_hash": original["state_hash"],
            }
        )
    lease.check()
    primary, backup = roots_for(Path("qualification") / table / "receipt.json")
    publish(
        primary,
        {
            "status": "PASS",
            "table": table,
            "qualification_games": 4,
            "production_games": 0,
            "verified_equal_fields": list(fields),
            "plan": plan(),
            "rows": inventory,
        },
    )
    print(f"{backup} SHA256={copy_verified(primary, backup)}", flush=True)


def require_qualification(table: str) -> None:
    primary, backup = roots_for(Path("qualification") / table / "receipt.json")
    result = read(dev.paired_file(primary, backup, sha(primary)))
    if (result["status"], result["table"], result["qualification_games"], result["plan"]) != (
        "PASS",
        table,
        4,
        plan(),
    ):
        raise ValueError(f"{table} lacks a matching four-game qualification")


def paired_row(policy: str, table: str, index: int, seat: int, *, replay: bool) -> dict[str, Any]:
    result = read_row(paths(policy, table, index, seat), policy, table, index, seat, replay=replay)
    ref = read_row(
        baseline_paths(table, index, seat), screen.BASELINE, table, index, seat, replay=False
    )
    if result["opponents_by_absolute_seat"] != ref["opponents_by_absolute_seat"]:
        raise ValueError(
            "candidate opponent identities, seating or RNG diverge from the paired baseline"
        )
    return result


def play_block(table: str, index: int, lease: Deadline) -> None:
    require_qualification(table)
    for earlier in range(index):
        for policy in screen.MODELS:
            for seat in range(4):
                paired_row(policy, table, earlier, seat, replay=False)
    for policy in screen.MODELS:
        play(policy, table, index, lease)
        for seat in range(4):
            paired_row(policy, table, index, seat, replay=True)


def status() -> dict[str, Any]:
    result = {}
    for table in TABLES:
        result[table] = {}
        for policy in CONDITIONS:
            slots: dict[str, list[list[int]]] = {
                name: [] for name in ("paired", "one_sided", "missing", "invalid")
            }
            for i in range(len(dev.SEEDS)):
                for seat in range(4):
                    pair = (
                        baseline_paths(table, i, seat)
                        if policy == screen.BASELINE
                        else paths(policy, table, i, seat)
                    )
                    copies = sum(file.is_file() for file in pair)
                    if copies < 2:
                        slots["missing" if copies == 0 else "one_sided"].append([i, seat])
                        continue
                    try:
                        if policy == screen.BASELINE:
                            read_row(pair, policy, table, i, seat, replay=False)
                        else:
                            paired_row(policy, table, i, seat, replay=False)
                    except (ValueError, RuntimeError, OSError, KeyError):
                        slots["invalid"].append([i, seat])
                    else:
                        slots["paired"].append([i, seat])
            result[table][policy] = {
                "counts": {k: len(v) for k, v in slots.items()},
                "slots": slots,
            }
    return result


def load_report_rows(
    policy: str, table: str
) -> tuple[list[list[dict[str, Any]]], list[dict[str, Any]]]:
    blocks, inventory = [], []
    for i in range(len(dev.SEEDS)):
        block = []
        for seat in range(4):
            if policy == screen.BASELINE:
                pair = baseline_paths(table, i, seat)
            elif table == "T_S":
                pair = screen.product_paths(policy, table, i, seat)
            else:
                pair = paths(policy, table, i, seat)
            if table == "T_S":
                result = screen.row(pair, policy, i, seat, replay=True)
            elif policy == screen.BASELINE:
                result = read_row(pair, policy, table, i, seat, replay=True)
            else:
                result = paired_row(policy, table, i, seat, replay=True)
            block.append(result)
            inventory.append(
                {
                    "table": table,
                    "policy": policy,
                    "seed_index": i,
                    "seat": seat,
                    "sha256": sha(pair[0]),
                }
            )
        blocks.append(block)
    return blocks, inventory


def table_metrics(blocks: list[list[dict[str, Any]]]) -> dict[str, float | int]:
    groups = [row for block in blocks for row in block]
    credit, margins = [], []
    for result in groups:
        focal = result["spec"]["seat"]
        own = result["scores"][str(focal)]
        opponents = [score for seat, score in result["scores"].items() if int(seat) != focal]
        first_group = result["ranking_groups"][0]
        credit.append(int(focal in first_group) / len(first_group))
        margins.append(own - mean(opponents))
    return {
        "games": len(groups),
        "mean_rank": mean(row["terminal"]["rank"] for row in groups),
        "split_win_rate": mean(credit),
        "vp_vs_mean_opponent": mean(margins),
    }


def seed_rank_gain(
    baseline: list[list[dict[str, Any]]], candidate: list[list[dict[str, Any]]]
) -> list[float]:
    return [
        mean(
            old["terminal"]["rank"] - new["terminal"]["rank"] for old, new in zip(a, b, strict=True)
        )
        for a, b in zip(baseline, candidate, strict=True)
    ]


def interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    replicates = [mean(values[index] for index in row) for row in draws]
    cuts = quantiles(replicates, n=40, method="inclusive")
    return {"r0a_minus_M": mean(values), "interval_95": [cuts[0], cuts[-1]], "seed_blocks": values}


def summarize() -> None:
    for table in TABLES:
        require_qualification(table)
    rows, inventory = {}, []
    for policy in CONDITIONS:
        for table in REPORT_TABLES:
            rows[policy, table], records = load_report_rows(policy, table)
            inventory.extend(records)
    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(len(dev.SEEDS)) for _ in dev.SEEDS] for _ in range(N_BOOTSTRAP)]
    by_table = {
        policy: {table: table_metrics(rows[policy, table]) for table in REPORT_TABLES}
        for policy in CONDITIONS
    }
    comparison = {}
    for policy in screen.MODELS:
        effects = {
            table: seed_rank_gain(rows[screen.BASELINE, table], rows[policy, table])
            for table in REPORT_TABLES
        }
        macro = [mean(values) for values in zip(*(effects[t] for t in PRIMARY_MACRO), strict=True)]
        comparison[policy] = {
            "by_table": {table: interval(values, draws) for table, values in effects.items()},
            "primary_equal_table_macro": interval(macro, draws),
        }
    primary, backup = roots_for(Path("summary.json"))
    publish(
        primary,
        {
            "plan": plan(),
            "by_table": by_table,
            "comparison": comparison,
            "primary_macro_rank": {
                policy: mean(by_table[policy][table]["mean_rank"] for table in PRIMARY_MACRO)
                for policy in CONDITIONS
            },
            "inventory": inventory,
        },
    )
    print(f"{backup} SHA256={copy_verified(primary, backup)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "qualify", "play-block", "summarize"))
    parser.add_argument("--source-sha256")
    parser.add_argument("--table", choices=TABLES)
    parser.add_argument("--seed", type=int, choices=range(len(dev.SEEDS)), default=0)
    parser.add_argument("--unit-seconds", type=float, default=180)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    else:
        if args.source_sha256 is None:
            parser.error(
                "--source-sha256 must come from the separately committed cross-table source"
            )
        preflight(args.source_sha256)
        if args.command == "summarize":
            summarize()
            return
        if args.table is None:
            parser.error("--table is required for qualification or a game block")
        lease = Deadline(dev.WORK_CUTOFF, args.unit_seconds)
        if args.command == "qualify":
            qualify(args.table, lease)
        else:
            play_block(args.table, args.seed, lease)


if __name__ == "__main__":
    main()
