"""Evaluate frozen s0M on the existing N01 E6 pressure table."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "f21-m-cross-table"))

import run_cross as cross
from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within

screen, dev = cross.screen, cross.dev
ID = "FINAL_PROJECT_20261214_S0M_E6_PRESSURE"
CROSS_SHA = "d16406019d00614528991b9ffc1336a36628852b034eef15e4a29f209e4bdc1e"
ROOTS = (dev.PRIMARY / ID, dev.BACKUP / ID)
TABLE = "T_E6"
BASELINE, CANDIDATE = screen.BASELINE, "s0M"
POLICIES = (BASELINE, CANDIDATE)
E6_FAMILY = "49c1d90599afa6ae6c953d5d2f253333b66693ad12e072ba7906b68e55066e2b"
BOOTSTRAP_SEED = 716202613


def identity(policy: str) -> dict[str, Any]:
    value = screen.identity(policy)
    if policy == CANDIDATE:
        value.update(screen=ID, runner_sha256=sha(Path(__file__)))
    return value


def asset_inventory() -> dict[str, str]:
    manifest_key = Path(dev.EXPERT_NAME) / "control/expert_manifest.json"
    admission_key = Path(dev.EXPERT_NAME) / "control/pool_admission.json"
    manifest = read(
        dev.paired_file(dev.PRIMARY / manifest_key, dev.BACKUP / manifest_key, dev.EXPERT_MANIFEST)
    )
    admission = read(
        dev.paired_file(
            dev.PRIMARY / admission_key, dev.BACKUP / admission_key, dev.EXPERT_ADMISSION
        )
    )
    entry = next(profile for profile in manifest["profiles"] if profile["policy_id"] == "E6")
    if (entry["family_id"], entry["row"], entry["split"]) != (E6_FAMILY, 6, "train"):
        raise ValueError("E6 profile differs from the historical pressure-table opponent")
    if admission["status"] != "TECHNICAL_PASS" or "E6" not in admission["training_candidates"]:
        raise ValueError("E6 lacks frozen technical admission")
    return {
        dev.WEB_WEIGHT.as_posix(): dev.WEB_SHA,
        dev.CONFIG.as_posix(): dev.CONFIG_SHA,
        manifest_key.as_posix(): dev.EXPERT_MANIFEST,
        admission_key.as_posix(): dev.EXPERT_ADMISSION,
        **{
            (Path(dev.EXPERT_NAME) / relative).as_posix(): digest
            for relative, digest in manifest["files"].items()
        },
    }


def plan() -> dict[str, Any]:
    return {
        "protocol": ID,
        "table": TABLE,
        "clockwise_opponents": list(dev.CHALLENGE_TABLES[TABLE]),
        "opponent_rng": "low 24 bits of P2 seed(opponent, N01 protocol, T_E6, episode, seat)",
        "e6_family_id": E6_FAMILY,
        "e6_profile_row": 6,
        "seeds": list(dev.SEEDS),
        "seats": [0, 1, 2, 3],
        "new_s0m_games": len(dev.SEEDS) * 4,
        "reused_n01_r0a_games_at_summary": len(dev.SEEDS) * 4,
        "engineering_games": 0,
        "roots": [str(root) for root in ROOTS],
        "assets_sha256": asset_inventory(),
        "policies": {policy: identity(policy) for policy in POLICIES},
        "n01_source_commit": screen.SOURCE_COMMIT,
        "n01_runner_sha256": screen.DEV_SHA,
        "product_runner_sha256": cross.PRODUCT_SHA,
        "cross_metrics_runner_sha256": CROSS_SHA,
        "runner_sha256": sha(Path(__file__)),
        "protocol_document_sha256": sha(HERE / "protocol.md"),
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": cross.N_BOOTSTRAP,
            "unit": "DEV seed block",
        },
    }


def preflight(expected_runner_sha: str) -> None:
    checked(Path(__file__), expected_runner_sha)
    cross.preflight(CROSS_SHA)
    for relative, expected in asset_inventory().items():
        dev.paired_file(within(dev.PRIMARY, relative), within(dev.BACKUP, relative), expected)
    if dev.CHALLENGE_TABLES[TABLE] != ("E6", "E6", "E6"):
        raise ValueError("pressure table differs from the approved E6 challenge")


def paths(policy: str, table: str, index: int, seat: int) -> tuple[Path, Path]:
    if policy not in POLICIES or table != TABLE:
        raise ValueError("unregistered pressure table or policy")
    dev.schedule(table, index, seat)
    if policy == BASELINE:
        return screen.BASELINE_PATHS(policy, table, index, seat)
    relative = Path("dev") / policy / table / f"seed{index:02d}_seat{seat}.json"
    return ROOTS[0] / relative, ROOTS[1] / relative


def row(policy: str, index: int, seat: int, *, replay: bool) -> dict[str, Any]:
    primary, backup = paths(policy, TABLE, index, seat)
    result = read(dev.paired_file(primary, backup, sha(primary)))
    opponents = result["opponents_by_absolute_seat"]
    expected_order = [((seat + offset) % 4, "E6") for offset in range(1, 4)]
    if (
        result["policy"] != identity(policy)
        or result["spec"] != dev.schedule(TABLE, index, seat)
        or result["protocol"] != dev.PROTOCOL
        or result["teacher"] is not False
        or result["ruleset"] != "basic-4p-v2"
        or result["engine_version"] != "0.1.0"
        or result["action_schema"] != 3
        or result["observation_schema"] != 2
        or result["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or result["replay_verified"] is not True
        or [(item["seat"], item["id"]) for item in opponents] != expected_order
        or not all(
            type(item["rng_seed"]) is int and 0 <= item["rng_seed"] < 2**24 for item in opponents
        )
    ):
        raise ValueError(f"pressure-row identity mismatch: {primary}")
    if replay:
        dev.verify_result(result)
    return result


def load_candidate(policy: str) -> tuple[Any, dict[str, Any]]:
    if policy != CANDIDATE:
        raise ValueError("this runner only evaluates s0M")
    model, _ = screen.load_focal(policy)
    return model, identity(policy)


def play_block(index: int, seconds: float) -> None:
    from puerto_rico.rl.expert_pool_p2 import seed

    lease = Deadline(dev.WORK_CUTOFF, seconds)
    for earlier in range(index):
        for seat in range(4):
            row(CANDIDATE, earlier, seat, replay=False)
    args = argparse.Namespace(
        policy=CANDIDATE,
        table=TABLE,
        first=index,
        last=index,
        unit_seconds=lease.monotonic_end - time.monotonic(),
    )
    with patch.object(dev, "paths", paths), patch.object(dev, "load_focal", load_candidate):
        dev.play(args)
    for seat in range(4):
        lease.check()
        result = row(CANDIDATE, index, seat, replay=True)
        for item in result["opponents_by_absolute_seat"]:
            if (
                item["rng_seed"]
                != seed("opponent", dev.PROTOCOL, TABLE, index * 4 + seat, item["seat"]) % 2**24
            ):
                raise ValueError("pressure row does not use the frozen per-seat RNG")


def status() -> dict[str, dict[str, int]]:
    totals = {}
    for policy in POLICIES:
        counts = dict(paired=0, missing=0, one_sided=0, invalid=0)
        for index in range(len(dev.SEEDS)):
            for seat in range(4):
                copies = sum(file.is_file() for file in paths(policy, TABLE, index, seat))
                if copies < 2:
                    counts["missing" if copies == 0 else "one_sided"] += 1
                    continue
                try:
                    row(policy, index, seat, replay=False)
                except (KeyError, OSError, RuntimeError, ValueError):
                    counts["invalid"] += 1
                else:
                    counts["paired"] += 1
        totals[policy] = counts
    return totals


def summarize() -> None:
    records, inventory = {policy: [] for policy in POLICIES}, []
    for index in range(len(dev.SEEDS)):
        blocks: dict[str, list[dict[str, Any]]] = {policy: [] for policy in POLICIES}
        for seat in range(4):
            for policy in POLICIES:
                result = row(policy, index, seat, replay=True)
                blocks[policy].append(result)
                inventory.append(
                    {
                        "policy": policy,
                        "index": index,
                        "seat": seat,
                        "sha256": sha(paths(policy, TABLE, index, seat)[0]),
                    }
                )
            if (
                blocks[BASELINE][-1]["opponents_by_absolute_seat"]
                != blocks[CANDIDATE][-1]["opponents_by_absolute_seat"]
            ):
                raise ValueError("paired r0A and s0M opponent order or RNG differs")
        for policy in POLICIES:
            records[policy].append(blocks[policy])
    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(len(dev.SEEDS)) for _ in dev.SEEDS] for _ in range(cross.N_BOOTSTRAP)]
    gains = cross.seed_rank_gain(records[BASELINE], records[CANDIDATE])
    primary, backup = (root / "summary.json" for root in ROOTS)
    publish(
        primary,
        {
            "plan": plan(),
            "metrics": {policy: cross.table_metrics(records[policy]) for policy in POLICIES},
            "paired_rank": cross.interval(gains, draws),
            "inventory": inventory,
        },
    )
    print(f"{backup} SHA256={copy_verified(primary, backup)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "play-block", "summarize"))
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
            parser.error("--source-sha256 must come from the separately committed pressure source")
        preflight(args.source_sha256)
        if args.command == "play-block":
            play_block(args.seed, args.unit_seconds)
        else:
            summarize()


if __name__ == "__main__":
    main()
