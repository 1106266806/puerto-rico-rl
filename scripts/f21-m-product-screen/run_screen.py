"""Run the separate F21 M product screen on the frozen N01 ordinary table."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "worktree"
sys.path.insert(0, str(CORE / "scripts"))

import final_night01_dev as dev
from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha

ID = "FINAL_PROJECT_20261214_F21_M_PRODUCT_SCREEN"
SOURCE_COMMIT = "850d24da8b5d78ef415f641b89afdd06d40b6411"
DEV_SHA = "228fcf96d1a5fef2edfd4bb95302db656571a623601de8330fb23b534ecf97e7"
BASELINE = "F21_r0A"
MODELS = {
    "s0M": "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
    "s1M": "7f386ef58341033cbbcd2a08719cb7d22334092ba8d84ddb253a986f5b4ad3d5",
    "s2M": "69ea691e43e0da612f0c3cd603b4343fc0649ac97b96c978b93becc7dc5f9e4c",
}
TABLE = "T_S"
ROOTS = (dev.PRIMARY / ID, dev.BACKUP / ID)
BASELINE_PATHS, LOAD_BASELINE = dev.paths, dev.load_focal


def identity(condition: str) -> dict[str, Any]:
    value = {
        "id": condition,
        "checkpoint_sha256": dev.WEB_SHA if condition == BASELINE else MODELS[condition],
        "config_sha256": dev.CONFIG_SHA,
        "selection": "cpu-fp32-deterministic-argmax",
    }
    if condition != BASELINE:
        value.update(screen=ID, runner_sha256=sha(Path(__file__)))
    return value


def plan() -> dict[str, Any]:
    return {
        "protocol": ID,
        "table": TABLE,
        "opponents_clockwise": list(dev.TABLES[TABLE]),
        "seeds": list(dev.SEEDS),
        "seats": [0, 1, 2, 3],
        "order_within_each_seed": list(MODELS),
        "planned_candidate_games": len(MODELS) * len(dev.SEEDS) * 4,
        "reused_baseline_games": len(dev.SEEDS) * 4,
        "engineering_reproduction_games": 4,
        "source_commit": SOURCE_COMMIT,
        "frozen_dev_entry_sha256": DEV_SHA,
        "runner_sha256": sha(Path(__file__)),
        "protocol_document_sha256": sha(HERE / "protocol.md"),
        "roots": [str(root) for root in ROOTS],
        "policies": {p: identity(p) for p in (BASELINE, *MODELS)},
    }


def product_paths(policy: str, table: str, index: int, seat: int) -> tuple[Path, Path]:
    if table != TABLE or policy not in (BASELINE, *MODELS):
        raise ValueError("unregistered product-screen table or policy")
    dev.schedule(table, index, seat)
    domain = "qualification" if policy == BASELINE else "dev"
    key = Path(domain) / policy / table / f"seed{index:02d}_seat{seat}.json"
    return ROOTS[0] / key, ROOTS[1] / key


def row(paths: tuple[Path, Path], policy: str, i: int, s: int, *, replay: bool) -> dict[str, Any]:
    d_path, f_path = paths
    record = read(dev.paired_file(d_path, f_path, sha(d_path)))
    if (
        record["policy"] != identity(policy)
        or record["spec"] != dev.schedule(TABLE, i, s)
        or record["teacher"] is not False
        or record["ruleset"] != "basic-4p-v2"
        or record["engine_version"] != "0.1.0"
        or record["action_schema"] != 3
        or record["observation_schema"] != 2
        or record["replay_verified"] is not True
    ):
        raise ValueError(f"game identity mismatch: {d_path}")
    if replay:
        dev.verify_result(record)
    return record


def preflight(expected_runner_sha: str) -> None:
    checked(Path(__file__), expected_runner_sha)
    checked(Path(dev.__file__), DEV_SHA)
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", SOURCE_COMMIT, "HEAD"],
        cwd=CORE,
        check=True,
    )
    for policy, expected in MODELS.items():
        relative = Path(dev.EXPERT_NAME) / "inputs" / f"{policy}.pt"
        dev.paired_file(dev.PRIMARY / relative, dev.BACKUP / relative, expected)
    for name, expected in (
        ("expert_manifest.json", dev.EXPERT_MANIFEST),
        ("pool_admission.json", dev.EXPERT_ADMISSION),
    ):
        relative = Path(dev.EXPERT_NAME) / "control" / name
        result = read(dev.paired_file(dev.PRIMARY / relative, dev.BACKUP / relative, expected))
        if name == "pool_admission.json" and (
            result["status"] != "TECHNICAL_PASS"
            or not MODELS.keys() <= set(result["training_candidates"])
        ):
            raise ValueError("an F21 M product candidate lacks technical admission")
    relative = Path(dev.EXPERT_NAME) / "inputs/ppo_config.json"
    dev.paired_file(dev.PRIMARY / relative, dev.BACKUP / relative, dev.CONFIG_SHA)


def load_focal(policy: str) -> tuple[Any, dict[str, Any]]:
    if policy == BASELINE:
        return LOAD_BASELINE(policy)
    from puerto_rico.bots.expert_pool.policies import FrozenExpert

    opponent = FrozenExpert(dev.BACKUP / dev.EXPERT_NAME, policy)
    return opponent.policy, identity(policy)


def play(policy: str, seed_index: int, lease: Deadline) -> None:
    lease.check()
    seconds = lease.monotonic_end - time.monotonic()
    args = argparse.Namespace(
        policy=policy,
        table=TABLE,
        first=seed_index,
        last=seed_index,
        unit_seconds=seconds,
    )
    with (
        patch.object(dev, "paths", product_paths),
        patch.object(dev, "load_focal", load_focal),
    ):
        dev.play(args)


def receipt_paths(name: str) -> tuple[Path, Path]:
    return ROOTS[0] / name, ROOTS[1] / name


def replicate_baseline(lease: Deadline) -> None:
    play(BASELINE, 0, lease)
    inventory = []
    fields = ("actions", "state_hash", "terminal", "scores", "ranking_groups")
    for seat in range(4):
        frozen = BASELINE_PATHS(BASELINE, TABLE, 0, seat)
        repeated = product_paths(BASELINE, TABLE, 0, seat)
        original = row(frozen, BASELINE, 0, seat, replay=True)
        regenerated = row(repeated, BASELINE, 0, seat, replay=True)
        if any(original[field] != regenerated[field] for field in fields):
            raise ValueError("isolated r0A round-trip differs from the frozen baseline")
        inventory.append(
            {
                "seat": seat,
                "original_sha256": sha(frozen[0]),
                "reproduced_sha256": sha(repeated[0]),
                "state_hash": original["state_hash"],
            }
        )
    lease.check()
    d_path, f_path = receipt_paths("qualification/receipt.json")
    publish(
        d_path,
        {
            "status": "PASS",
            "qualification_games": 4,
            "production_games": 0,
            "verified_equal_fields": list(fields),
            "plan": plan(),
            "rows": inventory,
        },
    )
    print(f"{f_path} SHA256={copy_verified(d_path, f_path)}", flush=True)


def require_qualification() -> None:
    d_path, f_path = receipt_paths("qualification/receipt.json")
    receipt = read(dev.paired_file(d_path, f_path, sha(d_path)))
    if receipt["status"] != "PASS" or receipt["plan"] != plan():
        raise ValueError("missing matching product screen qualification")


def play_block(index: int, lease: Deadline) -> None:
    require_qualification()
    for earlier in range(index):
        for policy in MODELS:
            for seat in range(4):
                row(
                    product_paths(policy, TABLE, earlier, seat),
                    policy,
                    earlier,
                    seat,
                    replay=False,
                )
    for policy in MODELS:
        play(policy, index, lease)
        for seat in range(4):
            row(
                product_paths(policy, TABLE, index, seat),
                policy,
                index,
                seat,
                replay=True,
            )


def status() -> dict[str, Any]:
    results: dict[str, Any] = {}
    for policy in (BASELINE, *MODELS):
        slots = {name: [] for name in ("paired", "one_sided", "missing", "invalid")}
        for i in range(len(dev.SEEDS)):
            for s in range(4):
                paths = (BASELINE_PATHS if policy == BASELINE else product_paths)(
                    policy, TABLE, i, s
                )
                present = sum(path.is_file() for path in paths)
                if present < 2:
                    slots["missing" if present == 0 else "one_sided"].append([i, s])
                    continue
                try:
                    row(paths, policy, i, s, replay=False)
                except (ValueError, RuntimeError, OSError, KeyError):
                    slots["invalid"].append([i, s])
                else:
                    slots["paired"].append([i, s])
        results[policy] = {
            "counts": {k: len(v) for k, v in slots.items()},
            "slots": slots,
        }
    return results


def summarize() -> None:
    require_qualification()
    summaries, sort_keys, inventory = {}, {}, []
    for policy in (BASELINE, *MODELS):
        ranks, points, worst, average, credit = [], [], [], [], []
        for i in range(len(dev.SEEDS)):
            for s in range(4):
                paths = (BASELINE_PATHS if policy == BASELINE else product_paths)(
                    policy, TABLE, i, s
                )
                record = row(paths, policy, i, s, replay=True)
                scores = record["scores"]
                vp = scores[str(s)]
                opponents = [scores[str(other)] for other in range(4) if other != s]
                group = record["ranking_groups"][0]
                ranks.append(record["terminal"]["rank"])
                credit.append(Fraction(int(s in group), len(group)))
                points.append(vp)
                worst.append(vp - max(opponents))
                average.append(Fraction(3 * vp - sum(opponents), 3))
                inventory.append(
                    {
                        "condition": policy,
                        "index": i,
                        "seat": s,
                        "sha256": sha(paths[0]),
                    }
                )
        scores_by_metric = dict(
            rank=ranks,
            first_credit=credit,
            vp=points,
            margin_vs_best=worst,
            margin_vs_mean=average,
        )
        summaries[policy] = {
            name: float(sum(values) / len(values)) for name, values in scores_by_metric.items()
        }
        sort_keys[policy] = sum(ranks)
    # Stable sort preserves the preregistered policy ID order for equal rank sums.
    order = sorted((BASELINE, *MODELS), key=sort_keys.__getitem__)
    baseline = summaries[BASELINE]
    comparisons = {
        policy: {
            "rank_improvement": baseline["rank"] - summaries[policy]["rank"],
            **{
                f"{name}_change": summaries[policy][name] - baseline[name]
                for name in ("first_credit", "vp", "margin_vs_best", "margin_vs_mean")
            },
        }
        for policy in MODELS
    }
    d_path, f_path = receipt_paths("summary.json")
    publish(
        d_path,
        {
            "plan": plan(),
            "scope": "T_S DEV product screen",
            "conditions": summaries,
            "comparisons_to_r0A": comparisons,
            "ordered_conditions": order,
            "top_observed_condition": order[0],
            "inventory": inventory,
        },
    )
    print(f"{f_path} SHA256={copy_verified(d_path, f_path)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "qualify", "play-block", "status", "summarize"))
    parser.add_argument("--source-sha256")
    parser.add_argument("--seed", type=int, choices=range(len(dev.SEEDS)), default=0)
    parser.add_argument("--unit-seconds", type=float, default=180)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    else:
        if args.source_sha256 is None:
            parser.error("--source-sha256 must come from the separately committed product source")
        preflight(args.source_sha256)
        if args.command == "summarize":
            summarize()
            return
        lease = Deadline(dev.WORK_CUTOFF, args.unit_seconds)
        if args.command == "qualify":
            replicate_baseline(lease)
        else:
            play_block(args.seed, lease)


if __name__ == "__main__":
    main()
