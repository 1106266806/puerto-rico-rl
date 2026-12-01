"""Frozen, paired, teacher-off full games for final project night 01."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import rank_by_player

PROTOCOL = "pr-final-20261201-night01-dev-game-v1"
TABLES = {
    "T_S": ("Strategic", "Strategic", "Strategic"),
    "T_X": ("E1973", "s0M", "Strategic"),
    "T_E": ("E1973", "E1996", "E1910"),
}
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode()).hexdigest()[:15], 16) for i in range(12)
)
PRIMARY = Path("D:/PuertoRicoArtifacts")
BACKUP = Path("F:/puertorico/PuertoRicoArtifactBackup")
RUN_NAME = "FINAL_PROJECT_20261214_NIGHT01"
EXPERT_NAME = "EXPERT_POOL_P0P1_01"
EXPERT_MANIFEST = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
EXPERT_ADMISSION = "803f3fba586db561b0fe645516288644917b0fd98e47e4c883c4eb199e122f4a"
WEB_WEIGHT = Path("F21_LR_RETENTION_01/inputs/f21.pt")
WEB_SHA = "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349"
CONFIG = WEB_WEIGHT.with_name("ppo_config.json")
CONFIG_SHA = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
WORK_CUTOFF = datetime.fromisoformat("2026-12-02T06:30:00+08:00").timestamp()


def schedule(table: str, index: int, seat: int) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered DEV game identity")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": SEEDS[index],
        "stream": PROTOCOL,
    }


def paired_file(primary: Path, backup: Path, expected: str) -> Path:
    checked(primary, expected)
    checked(backup, expected)
    if os.path.samestat(primary.stat(), backup.stat()):
        raise ValueError(f"backup aliases primary: {backup}")
    return backup


def verify_result(row: dict[str, Any]) -> None:
    """Rebuild from actions and verify rule ties, score and state commitment."""
    spec = row["spec"]
    if spec != schedule(spec["table"], spec["index"], spec["seat"]):
        raise ValueError("unexpected DEV schedule")
    replay = new_game(seed=spec["seed"])
    for action in row["actions"]:
        apply_action(replay, action_from_dict(action))
    if (
        not replay.game_over
        or state_hash(replay) != row["state_hash"]
        or {str(k): v for k, v in replay.final_scores.items()} != row["scores"]
        or replay.ranking_groups != row["ranking_groups"]
        or terminal_data(replay, spec["seat"]) != row["terminal"]
    ):
        raise ValueError("DEV terminal record does not match semantic replay")


def terminal_data(state: Any, focal: int) -> dict[str, Any]:
    scores = state.final_scores
    ranks = rank_by_player(state.players, scores)
    return {
        "players": [
            {
                "seat": p.seat,
                "vp": scores[p.seat],
                "rank": ranks[p.seat],
                "doubloons": p.doubloons,
                "goods": p.total_goods,
            }
            for p in state.players
        ],
        "rank": ranks[focal],
        "win_credit": 1 / len(state.ranking_groups[0]) if ranks[focal] == 1 else 0,
        "joint_first": ranks[focal] == 1,
        "margin_to_highest_vp": scores[focal] - max(scores.values()),
        "margin_to_best_opponent_vp": scores[focal] - max(scores[s] for s in scores if s != focal),
        "rounds": state.round_index,
        "end_conditions": sorted(state.triggered_end_conditions),
    }


def load_focal(condition: str) -> tuple[Any, dict[str, Any]]:
    from puerto_rico.rl.crossplay import PPOModelPolicy, load_model_policies, load_ppo_config
    from puerto_rico.rl.ppo import build_policy, configure_torch_threads, require_torch

    config_path = paired_file(PRIMARY / CONFIG, BACKUP / CONFIG, CONFIG_SHA)
    identity = {"id": condition, "selection": "cpu-fp32-deterministic-argmax"}
    if condition == "F21_r0A":
        checkpoint = paired_file(PRIMARY / WEB_WEIGHT, BACKUP / WEB_WEIGHT, WEB_SHA)
        policy = load_model_policies(
            [{"id": condition, "checkpoint": str(checkpoint), "config": str(config_path)}]
        )[condition]
        identity.update(checkpoint_sha256=WEB_SHA, config_sha256=CONFIG_SHA)
    else:
        match = re.fullmatch(r"(s[012][AB])-u(0001|0016)", condition)
        if match is None:
            raise ValueError(
                "condition must identify the frozen baseline or a registered PPO endpoint"
            )
        run_id, update = match.groups()
        relative = Path(RUN_NAME) / "training" / "training" / run_id / "updates" / f"u{update}"
        primary_dir, backup_dir = PRIMARY / relative, BACKUP / relative
        digest = sha(primary_dir / "receipt.json")
        receipt = read(
            paired_file(primary_dir / "receipt.json", backup_dir / "receipt.json", digest)
        )
        state_file = receipt["identity"]["state_file"]
        checkpoint_sha = receipt["files"][state_file]
        checkpoint = paired_file(
            within(primary_dir, state_file), within(backup_dir, state_file), checkpoint_sha
        )
        torch = require_torch()
        config = load_ppo_config(config_path)
        configure_torch_threads(1)
        payload = torch.load(checkpoint, map_location="cpu", weights_only=False)
        model = build_policy(config).to("cpu")
        model.load_state_dict(payload["model"], strict=True)
        policy = PPOModelPolicy(model, "cpu")
        identity.update(
            checkpoint_sha256=checkpoint_sha,
            endpoint_receipt_sha256=digest,
            source_update=int(update),
        )
    policy.model.requires_grad_(False)
    if not all(weight.isfinite().all() for weight in policy.model.state_dict().values()):
        raise ValueError("nonfinite focal checkpoint weights")
    return policy, identity


def play(args: argparse.Namespace) -> None:
    from puerto_rico.rl.expert_pool_credit_train import Resources
    from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed

    lease = Deadline(WORK_CUTOFF, args.unit_seconds)
    resources = Resources("cpu")

    def guard() -> None:
        lease.check()
        resources.check()
        for drive, reserve in (("C:/", 15), ("D:/", 30), ("F:/", 15)):
            if shutil.disk_usage(drive).free < reserve * 2**30:
                raise OSError(f"free-space reserve reached: {drive}")

    class BoundedLane(Lane):
        def step(self, action: int) -> None:
            if self.micro_actions % 32 == 0:
                guard()
            if (
                self.env.state is None
                or action not in range(self.env.codec.action_space_size)
                or not self.env.action_mask()[action]
            ):
                raise ValueError("invalid DEV action")
            super().step(action)

    guard()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    entry = Path(__file__).resolve()
    local_diff = subprocess.check_output(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            str(entry.relative_to(ROOT)),
            "src/puerto_rico/bots",
            "src/puerto_rico/core",
            "src/puerto_rico/rl/action_codec.py",
            "src/puerto_rico/rl/crossplay.py",
            "src/puerto_rico/rl/env.py",
            "src/puerto_rico/rl/expert_pool_storage_v2.py",
            "src/puerto_rico/rl/observation.py",
            "src/puerto_rico/rl/ppo.py",
            "experiment_ops/core.py",
        ],
        cwd=ROOT,
        text=True,
    )
    if local_diff.strip():
        raise ValueError("evaluation entry does not match the local commit")

    assets = BACKUP / EXPERT_NAME
    paired_file(
        PRIMARY / EXPERT_NAME / "control/expert_manifest.json",
        assets / "control/expert_manifest.json",
        EXPERT_MANIFEST,
    )
    admission = read(
        paired_file(
            PRIMARY / EXPERT_NAME / "control/pool_admission.json",
            assets / "control/pool_admission.json",
            EXPERT_ADMISSION,
        )
    )
    experts = {name for name in TABLES[args.table] if name != "Strategic"}
    if admission["status"] != "TECHNICAL_PASS" or not experts <= set(
        admission["training_candidates"]
    ):
        raise ValueError("table expert is not registered for independent use")

    policy, policy_identity = load_focal(args.policy)
    for index in range(args.first, args.last + 1):
        for seat in range(4):
            guard()
            spec = schedule(args.table, index, seat)
            left, right = paths(args.policy, args.table, index, seat)
            if left.exists() or right.exists():
                source, target = (left, right) if left.exists() else (right, left)
                record = read(source)
                if record["policy"] != policy_identity or record["spec"] != spec:
                    raise ValueError(f"existing game identity conflict: {source}")
                verify_result(record)
                copy_verified(source, target)
                continue

            lane = BoundedLane(assets, spec)
            while not lane.env.done:
                env = lane.env
                assert env.state is not None and env.state.pending_decision is not None
                action = policy.act(
                    env.observe(seat), env.state.pending_decision, env.action_mask(seat)
                )
                lane.transition(action)
            assert lane.env.state is not None
            record = lane.result()
            record["scores"] = {str(k): v for k, v in record["scores"].items()}
            record.update(
                {
                    "protocol": PROTOCOL,
                    "teacher": False,
                    "policy": policy_identity,
                    "source_commit": commit,
                    "action_schema": lane.env.action_schema_version,
                    "observation_schema": lane.env.observation_schema_version,
                    "ruleset": lane.env.ruleset_version,
                    "expert_manifest_sha256": EXPERT_MANIFEST,
                    "opponents_by_absolute_seat": [
                        {
                            "seat": opponent_seat,
                            "id": name,
                            "rng_seed": seed(
                                "opponent", PROTOCOL, args.table, spec["episode"], opponent_seat
                            )
                            % 2**24
                            if name.startswith("E")
                            else None,
                        }
                        for offset, name in enumerate(spec["opponents"], 1)
                        for opponent_seat in [(seat + offset) % 4]
                    ],
                    "terminal": terminal_data(lane.env.state, seat),
                    "resources": resources.check(),
                }
            )
            verify_result(record)
            guard()
            publish(left, record)
            digest = copy_verified(left, right)
            print(f"{left} SHA256={digest}", flush=True)


def paths(policy: str, table: str, index: int, seat: int) -> tuple[Path, Path]:
    if re.fullmatch(r"[a-zA-Z0-9_-]+", policy) is None:
        raise ValueError("invalid condition ID")
    key = Path(RUN_NAME) / "dev" / policy / table / f"seed{index:02d}_seat{seat}.json"
    return PRIMARY / key, BACKUP / key


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "play", "verify"))
    parser.add_argument("--table", choices=tuple(TABLES), default="T_S")
    parser.add_argument("--first", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--unit-seconds", type=float, default=600)
    parser.add_argument("--policy", default="F21_r0A")
    args = parser.parse_args()
    if args.first > args.last:
        parser.error("--first must precede or equal --last")
    if args.command == "plan":
        for table in TABLES:
            print(table, TABLES[table])
        print("seeds", SEEDS, "planned games per condition", len(TABLES) * len(SEEDS) * 4)
    elif args.command == "play":
        play(args)
    else:
        for index in range(args.first, args.last + 1):
            for seat in range(4):
                left, right = paths(args.policy, args.table, index, seat)
                digest = sha(left)
                row = read(paired_file(left, right, digest))
                verify_result(row)
                if row["policy"]["id"] != args.policy or row["spec"] != schedule(
                    args.table, index, seat
                ):
                    raise ValueError("DEV artifact filename and record disagree")
                print(f"{right} replay PASS SHA256={digest}")


if __name__ == "__main__":
    main()
