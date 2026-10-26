"""Paired four-seat games, durable transaction recovery and real action replay."""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any

from ops_reliability.assets import commit, verify_transaction
from ops_reliability.common import BACKUP, PRIMARY, PROTOCOL, Lease, publish, read, seed
from ops_reliability.training import config_from
from ops_reliability.units import hard_unit, unit_lease
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import PPOUpdater, build_policy, configure_torch_threads, load_checkpoint


def focal_policy(kind: str, inputs: Path) -> Any:
    if kind == "strategic":
        return StrategicHeuristicBot()
    if kind != "f21":
        raise ValueError("unknown focal policy")
    configure_torch_threads(1)
    config = config_from(read(inputs / "ppo_config.json"))
    model = build_policy(config).to("cpu")
    updater = PPOUpdater(model, config)
    load_checkpoint(inputs / "f21.pt", model, updater.optimizer, config)
    return PPOModelPolicy(model, "cpu")


def play_game(
    kind: str, table: str, index: int, seat: int, policy: Any, lease: Lease
) -> dict[str, Any]:
    game_seed = seed("evaluation", index)
    env = PuertoRicoEnv()
    env.reset(seed=game_seed)
    opponents: list[Any]
    if table == "strategic":
        opponents = [StrategicHeuristicBot() for _ in range(3)]
    elif table == "experts":
        opponents = [expert_bot_for_label(label) for label in ("SLD_v3", "QB_v3", "HHE_v3")]
    else:
        raise ValueError("unknown table")
    policies = {seat: policy}
    for offset, opponent in enumerate(opponents, 1):
        policies[(seat + offset) % 4] = opponent
    actions: list[list[int]] = []
    while not env.done:
        lease.check()
        actor = env.agent_selection
        # observe() initializes adapter micro-decisions; select only rules-visible input.
        observation = env.observe(actor)
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("pending decision absent")
        mask = env.action_mask(actor)
        action = policies[actor].act(observation, env.state.pending_decision, mask)
        if not 0 <= action < len(mask) or not mask[action]:
            raise ValueError("policy returned illegal action")
        actions.append([actor, action])
        if len(actions) > 100_000:
            raise RuntimeError("game action limit exceeded")
        env.step(action)
    rank = 1
    for group in env.ranking_groups:
        if seat in group:
            break
        rank += len(group)
    if env.state is None:
        raise RuntimeError("terminal state absent")
    return {
        "protocol": PROTOCOL,
        "policy": kind,
        "table": table,
        "seed_index": index,
        "seed": game_seed,
        "seat": seat,
        "rank": rank,
        "joint_first": seat in env.ranking_groups[0],
        "score": env.final_scores[seat],
        "score_margin": env.final_scores[seat] - max(env.final_scores.values()),
        "scores": {str(k): v for k, v in env.final_scores.items()},
        "ranking_groups": env.ranking_groups,
        "state_hash": state_hash(env.state),
        "actions": actions,
    }


def replay_game(row: dict[str, Any], lease: Lease) -> None:
    env = PuertoRicoEnv()
    env.reset(seed=row["seed"])
    for actor, action in row["actions"]:
        lease.check()
        if env.done or env.agent_selection != actor:
            raise ValueError("replay actor/terminal differs")
        env.observe(actor)
        mask = env.action_mask(actor)
        if not 0 <= action < len(mask) or not mask[action]:
            raise ValueError("replay illegal action")
        env.step(action)
    if not env.done or env.state is None or state_hash(env.state) != row["state_hash"]:
        raise ValueError("replay terminal state differs")
    if {str(k): v for k, v in env.final_scores.items()} != row["scores"]:
        raise ValueError("replay scores differ")


def transaction(
    kind: str,
    table: str,
    index: int,
    *,
    primary: Path = PRIMARY,
    backup: Path = BACKUP,
    namespace: str = "evaluation",
    fail_at: str = "",
    cutoff: float | None = None,
) -> dict[str, Any]:
    directory = primary / "runs" / namespace / f"{kind}_{table}_{index:03d}"
    if (directory / "receipt.json").exists():
        receipt = verify_transaction(directory, primary_root=primary, backup_root=backup)
        return {"status": "INHERITED", "receipt": receipt}
    lease = unit_lease(210, cutoff)
    with hard_unit(210):
        policy = focal_policy(kind, primary / "inputs")
        rows = [play_game(kind, table, index, seat, policy, lease) for seat in range(4)]
        attempt = directory / "attempts" / uuid.uuid4().hex
        attempt.mkdir(parents=True, exist_ok=False)
        name = (attempt.relative_to(directory) / "games.json").as_posix()
        publish(directory / name, {"rows": rows})
        if fail_at == "before_commit":
            raise RuntimeError("INJECTED_BEFORE_COMMIT")
        result = commit(
            directory,
            {name: directory / name},
            {
                "protocol": PROTOCOL,
                "policy": kind,
                "table": table,
                "seed_index": index,
                "games": 4,
                "data_file": name,
            },
            lease,
            primary_root=primary,
            backup_root=backup,
        )
        if fail_at == "after_commit":
            raise RuntimeError("INJECTED_AFTER_COMMIT")
    return {"status": "COMMITTED", "receipt": result}


def rows_from(primary: Path = PRIMARY, backup: Path = BACKUP) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for kind in ("f21", "strategic"):
        for table in ("strategic", "experts"):
            for index in range(32):
                directory = primary / "runs/evaluation" / f"{kind}_{table}_{index:03d}"
                receipt = verify_transaction(directory, primary_root=primary, backup_root=backup)
                identity = receipt["identity"]
                if identity != {
                    "binding": identity["binding"],
                    "protocol": PROTOCOL,
                    "policy": kind,
                    "table": table,
                    "seed_index": index,
                    "games": 4,
                    "data_file": identity["data_file"],
                }:
                    raise ValueError("evaluation transaction identity differs")
                games = read(directory / identity["data_file"])["rows"]
                if len(games) != 4 or [r["seat"] for r in games] != list(range(4)):
                    raise ValueError("four-seat block incomplete")
                for row in games:
                    if (row["policy"], row["table"], row["seed_index"], row["seed"]) != (
                        kind,
                        table,
                        index,
                        seed("evaluation", index),
                    ):
                        raise ValueError("evaluation row identity differs")
                    if type(row["rank"]) is not int or not 1 <= row["rank"] <= 4:
                        raise ValueError("raw rank invalid")
                    if type(row["joint_first"]) is not bool:
                        raise ValueError("raw joint-first invalid")
                rows.extend(games)
    if len(rows) != 512:
        raise ValueError("complete baseline must contain 512 games")
    return rows


def verify_replays(primary: Path = PRIMARY, backup: Path = BACKUP) -> dict[str, Any]:
    started = time.time()
    rows = rows_from(primary, backup)
    checked = 0
    for row in rows:
        if row["seed_index"] < 8:
            replay_game(row, Lease(900))
            checked += 1
    if checked != 128:
        raise ValueError("fixed replay count differs")
    return {"status": "PASS", "games": checked, "wall_seconds": time.time() - started}
