"""Replicate the frozen r0A/s0M comparison using new registered DEV seeds."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline, copy_verified, publish, read, sha, within

import final_night01_dev as dev
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash

PROTOCOL = "pr-final-20261202-s0m-replication-n2"
RUN_NAME = "FINAL_PROJECT_20261214_N02_S0M_REPLICATION"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = dev.WORK_CUTOFF
POLICIES = ("F21_r0A", "s0M")
TABLES = {table: dev.TABLES[table] for table in ("T_S", "T_X", "T_E")}
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(24)
)
M_SHA = "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639"
FROZEN_ENGINE_SOURCE = "850d24da8b5d78ef415f641b89afdd06d40b6411"


def identity(policy: str) -> dict[str, str]:
    return {
        "id": policy,
        "checkpoint_sha256": {POLICIES[0]: dev.WEB_SHA, POLICIES[1]: M_SHA}[policy],
        "config_sha256": dev.CONFIG_SHA,
        "selection": "cpu-fp32-deterministic-argmax",
    }


def runner_sha() -> str:
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(source).hexdigest()


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "run_name": RUN_NAME,
        "seeds": list(SEEDS),
        "tables": {key: list(value) for key, value in TABLES.items()},
        "policies": [identity(policy) for policy in POLICIES],
        "seats": [0, 1, 2, 3],
        "games_per_block": len(POLICIES) * 4,
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_games": len(TABLES) * len(SEEDS) * len(POLICIES) * 4,
        "roots": [str(root) for root in ROOTS],
        "engine_source_commit": FROZEN_ENGINE_SOURCE,
        "runner_sha256_lf": runner_sha(),
        "expert_manifest_sha256": dev.EXPERT_MANIFEST,
        "expert_admission_sha256": dev.EXPERT_ADMISSION,
        "input_sha256": input_inventory(),
        "compute_cutoff": "2026-12-02T06:30:00+08:00",
    }


def schedule(table: str, index: int, seat: int) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N02 table, seed or seat")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": SEEDS[index],
        "stream": PROTOCOL,
    }


def opponent_bindings(spec: dict[str, Any]) -> list[dict[str, Any]]:
    # Derive the low 24 bits of the frozen P2 stream without importing Torch during readback.
    result = []
    for offset, policy in enumerate(spec["opponents"], 1):
        seat = (spec["seat"] + offset) % 4
        parts = ["P2_01", 9200000, "opponent", PROTOCOL, spec["table"], spec["episode"], seat]
        raw = json.dumps(parts, separators=(",", ":")).encode()
        rng = int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % 2**24
        result.append(
            {"seat": seat, "id": policy, "rng_seed": rng if policy.startswith("E") else None}
        )
    return result


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    relative = Path("dev") / table / f"seed{index:02d}.json"
    return PRIMARY / relative, BACKUP / relative


def verify_game(
    game: dict[str, Any], policy: str, table: str, index: int, seat: int, *, replay: bool
) -> None:
    spec = schedule(table, index, seat)
    if (
        game["spec"] != spec
        or game["policy"] != identity(policy)
        or game["protocol"] != PROTOCOL
        or game["teacher"] is not False
        or game["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or game["engine_version"] != "0.1.0"
        or game["ruleset"] != "basic-4p-v2"
        or game["action_schema"] != 3
        or game["observation_schema"] != 2
        or game["opponents_by_absolute_seat"] != opponent_bindings(spec)
        or game["replay_verified"] is not True
    ):
        raise ValueError("game identity, action contract or opponent RNG differs from the N02 plan")
    if not replay:
        return
    state = new_game(seed=spec["seed"])
    for action in game["actions"]:
        apply_action(state, action_from_dict(action))
    if (
        not state.game_over
        or state.config.engine_version != game["engine_version"]
        or state.config.ruleset_version != game["ruleset"]
        or state_hash(state) != game["state_hash"]
        or {str(k): v for k, v in state.final_scores.items()} != game["scores"]
        or state.ranking_groups != game["ranking_groups"]
        or dev.terminal_data(state, seat) != game["terminal"]
    ):
        raise ValueError("semantically replayed N02 terminal state differs")


def verify_block(block: dict[str, Any], table: str, index: int, *, replay: bool) -> None:
    if (
        (block["protocol"], block["table"], block["seed_index"], block["seed"])
        != (PROTOCOL, table, index, SEEDS[index])
        or block["runner_sha256_lf"] != runner_sha()
        or block["input_sha256"] != input_inventory()
        or len(block["games"]) != len(POLICIES) * 4
    ):
        raise ValueError("N02 paired block is incomplete or has a different identity")
    slots = [(policy, seat) for policy in POLICIES for seat in range(4)]
    for (policy, seat), game in zip(slots, block["games"], strict=True):
        if game["source_commit"] != block["source_commit"]:
            raise ValueError("N02 game source differs from its paired block")
        verify_game(game, policy, table, index, seat, replay=replay)


def read_block(table: str, index: int, *, replay: bool = True) -> dict[str, Any]:
    primary, backup = block_paths(table, index)
    block = read(dev.paired_file(primary, backup, sha(primary)))
    verify_block(block, table, index, replay=replay)
    return block


def status() -> dict[str, Any]:
    result = {}
    for table in TABLES:
        slots: dict[str, list[int]] = {
            key: [] for key in ("paired", "one_sided", "missing", "invalid")
        }
        for index in range(len(SEEDS)):
            copies = sum(path.is_file() for path in block_paths(table, index))
            if copies < 2:
                slots["missing" if copies == 0 else "one_sided"].append(index)
                continue
            try:
                read_block(table, index, replay=False)
            except (KeyError, OSError, RuntimeError, ValueError):
                slots["invalid"].append(index)
            else:
                slots["paired"].append(index)
        result[table] = {
            "counts": {key: len(value) for key, value in slots.items()},
            "indices": slots,
        }
    return result


def input_inventory() -> dict[str, str]:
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
    opponents = {name for names in TABLES.values() for name in names} - {"Strategic"}
    if admission["status"] != "TECHNICAL_PASS" or not opponents <= set(
        admission["training_candidates"]
    ):
        raise ValueError("unadmitted N02 opponent")
    inputs = {
        dev.WEB_WEIGHT.as_posix(): dev.WEB_SHA,
        dev.CONFIG.as_posix(): dev.CONFIG_SHA,
        manifest_key.as_posix(): dev.EXPERT_MANIFEST,
        admission_key.as_posix(): dev.EXPERT_ADMISSION,
        **{
            (Path(dev.EXPERT_NAME) / relative).as_posix(): digest
            for relative, digest in manifest["files"].items()
        },
    }
    if inputs[(Path(dev.EXPERT_NAME) / "inputs/s0M.pt").as_posix()] != M_SHA:
        raise ValueError("N02 s0M hash differs from the admitted pool")
    return inputs


def committed_source() -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, timeout=30).strip()

    current = git("rev-parse", "HEAD")
    relative = Path(__file__).relative_to(ROOT).as_posix()
    git("cat-file", "-e", f"{current}:{relative}")
    dependencies = ("scripts/final_night01_dev.py", "src/puerto_rico", "experiment_ops")
    if git("diff", "--name-only", FROZEN_ENGINE_SOURCE, current, "--", *dependencies):
        raise ValueError("N02 engine dependencies differ from the frozen N01 commit")
    if git("status", "--porcelain", "--", relative, *dependencies):
        raise ValueError("N02 runner or engine dependencies have uncommitted modifications")
    return current


def preflight() -> tuple[str, dict[str, str]]:
    dev.verify_disk_space()
    commit = committed_source()
    inputs = input_inventory()
    for relative, expected in inputs.items():
        dev.paired_file(within(dev.PRIMARY, relative), within(dev.BACKUP, relative), expected)
    return commit, inputs


def load_policies() -> dict[str, Any]:
    from puerto_rico.bots.expert_pool.policies import FrozenExpert

    baseline, metadata = dev.load_focal(POLICIES[0])
    if metadata != identity(POLICIES[0]):
        raise ValueError("frozen r0A identity differs")
    candidate = FrozenExpert(dev.BACKUP / dev.EXPERT_NAME, POLICIES[1]).policy
    return {POLICIES[0]: baseline, POLICIES[1]: candidate}


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    from puerto_rico.rl.expert_pool_credit_train import Resources
    from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed

    lease = Deadline(WORK_CUTOFF, seconds)
    resources = Resources("cpu")

    def guard() -> None:
        lease.check()
        resources.check()
        dev.verify_disk_space()

    class BoundedLane(Lane):
        def step(self, action: int) -> None:
            if self.micro_actions % 32 == 0:
                guard()
            if (
                action not in range(self.env.codec.action_space_size)
                or not self.env.action_mask()[action]
            ):
                raise ValueError("illegal N02 action")
            super().step(action)

    guard()
    commit, inputs = preflight()
    policies = load_policies()
    assets = dev.BACKUP / dev.EXPERT_NAME
    for index in range(first, last + 1):
        guard()
        primary, backup = block_paths(table, index)
        if primary.is_file() or backup.is_file():
            source, mirror = (backup, primary) if backup.is_file() else (primary, backup)
            verify_block(read(source), table, index, replay=True)
            print(f"resumed {primary} SHA256={copy_verified(source, mirror)}", flush=True)
            continue

        games = []
        for policy, model in policies.items():
            for seat in range(4):
                guard()
                spec = schedule(table, index, seat)
                opponents = opponent_bindings(spec)
                for item in opponents:
                    if (
                        item["id"].startswith("E")
                        and item["rng_seed"]
                        != seed("opponent", PROTOCOL, table, spec["episode"], item["seat"]) % 2**24
                    ):
                        raise ValueError("N02 auditor and frozen Lane RNG disagree")
                lane = BoundedLane(assets, spec)
                env = lane.env
                while not env.done:
                    assert env.state is not None and env.state.pending_decision is not None
                    action = model.act(
                        env.observe(seat), env.state.pending_decision, env.action_mask(seat)
                    )
                    lane.transition(action)
                assert env.state is not None
                record = lane.result()
                record["scores"] = {str(key): value for key, value in record["scores"].items()}
                record.update(
                    protocol=PROTOCOL,
                    teacher=False,
                    policy=identity(policy),
                    source_commit=commit,
                    expert_manifest_sha256=dev.EXPERT_MANIFEST,
                    engine_version=env.state.config.engine_version,
                    ruleset=env.ruleset_version,
                    action_schema=env.action_schema_version,
                    observation_schema=env.observation_schema_version,
                    opponents_by_absolute_seat=opponents,
                    terminal=dev.terminal_data(env.state, seat),
                )
                games.append(record)
        block = {
            "protocol": PROTOCOL,
            "table": table,
            "seed_index": index,
            "seed": SEEDS[index],
            "games": games,
            "source_commit": commit,
            "runner_sha256_lf": runner_sha(),
            "input_sha256": inputs,
            "resources": resources.check(),
        }
        verify_block(block, table, index, replay=True)
        guard()
        publish(backup, block)
        digest = copy_verified(backup, primary)
        print(f"{primary} SHA256={digest} games={len(games)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "preflight", "play-block"))
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--unit-seconds", type=float, default=180)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs = preflight()
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "source_commit": commit,
                    "source_sha256": runner_sha(),
                    "input_sha256": inputs,
                },
                indent=2,
            )
        )
    else:
        if args.table is None:
            parser.error("--table is required to play a block")
        last = args.seed_index if args.last_index is None else args.last_index
        if last < args.seed_index:
            parser.error("--last-index must not precede --seed-index")
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N02 unit and exit allowance exceed the compute cutoff")
        play_range(args.table, args.seed_index, last, args.unit_seconds)


if __name__ == "__main__":
    main()
