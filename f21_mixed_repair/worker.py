"""Bounded inference, restoration, replay and independent verification commands."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, copy_verified, publish, read, sha
from f21_lr_retention.guard import ready

from f21_mixed_repair import science, statistics, storage
from f21_mixed_repair.protocol import MODELS, PARENTS, QUAL_MODELS, TABLES, keys


def assetcheck(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"]) / "restores" / uuid.uuid4().hex
    for name, fingerprint in m["inputs"].items():
        copy_verified(Path(m["backup"]) / "inputs" / name, root / name)
        if sha(root / name) != fingerprint:
            raise Refused("actual backup restore differs")
    weights = {}
    for name in PARENTS:
        a = science.policy(m, name)
        b = science.policy(m, name, input_root=root)
        first, second = science.weight_hash(a.model), science.weight_hash(b.model)
        if first != second:
            raise Refused("restored loaded model differs")
        weights[name] = first
        from ops_reliability.training import config_from, equal

        from f21_mixed_repair.training import parent
        from puerto_rico.rl.ppo import PPOUpdater, build_policy

        restored = parent(m, name, root)
        config = config_from(read(root / "ppo_config.json"))
        loaded_model = build_policy(config)
        loaded_model.load_state_dict(
            restored["model_state"] if name == "F21" else restored["model"], strict=True
        )
        updater = PPOUpdater(loaded_model, config)
        adam = restored["optimizer_state"] if name == "F21" else restored["optimizer"]
        updater.optimizer.load_state_dict(adam)
        equal(updater.optimizer.state_dict(), adam)
    return {
        "status": "PASS",
        "restored_loaded_models": 4,
        "weights": weights,
        "optimizer_steps": 0,
        "restore_root": str(root),
    }


def replay(m: dict[str, Any], table: str, *, qualified: bool = False) -> dict[str, Any]:
    from puerto_rico.core.replay import state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    ready()
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    split = "qualification" if qualified else "HOLDOUT"
    names = QUAL_MODELS if qualified else MODELS
    count = 0
    for name in names:
        for index in range(6):
            d = storage.directory(m, split, name, table, index)
            receipt = storage.verify(m, d)
            for row in read(d / receipt["identity"]["data_file"])["rows"]:
                env = PuertoRicoEnv()
                env.reset(seed=row["seed"])
                for actor, action in row["actions"]:
                    lease.check()
                    if env.done or env.agent_selection != actor:
                        raise Refused("replay actor/terminal differs")
                    env.observe(actor)
                    if not env.action_mask(actor)[action]:
                        raise Refused("replay illegal action")
                    env.step(action)
                if (
                    not env.done
                    or env.state is None
                    or state_hash(env.state) != row["state_hash"]
                    or {str(k): v for k, v in env.final_scores.items()} != row["scores"]
                ):
                    raise Refused("replay exact terminal/score differs")
                count += 1
    result = {"status": "PASS", "table": table, "games": count}
    publish(storage.run_root(m) / "results" / f"replay_{table}.json", result)
    return result


def stats(m: dict[str, Any], table: str = "all") -> dict[str, Any]:
    ready()
    tables = tuple(TABLES) if table == "all" else (table,)
    for split in ("DEV", "HOLDOUT"):
        result = statistics.summarize(statistics.rows(m, split, tables), split, tables)
        publish(
            storage.run_root(m) / "results" / f"{table}_{split.lower()}_statistics.json", result
        )
    return {"status": "PASS", "tables": list(tables)}


def verify(m: dict[str, Any], table: str = "all") -> dict[str, Any]:
    ready()
    tables = tuple(TABLES) if table == "all" else (table,)
    receipts = storage.exact(m, tables)
    for split in ("DEV", "HOLDOUT"):
        result = statistics.summarize(statistics.rows(m, split, tables), split, tables)
        stored = read(storage.run_root(m) / "results" / f"{table}_{split.lower()}_statistics.json")
        if result != stored:
            raise Refused("independent re-read statistics differs")
    for t in tables:
        if read(storage.run_root(m) / "results" / f"replay_{t}.json") != {
            "status": "PASS",
            "table": t,
            "games": 240,
        }:
            raise Refused("complete replay proof absent")
    for name, fingerprint in m["inputs"].items():
        if any(sha(Path(m[k]) / "inputs" / name) != fingerprint for k in ("primary", "backup")):
            raise Refused("input bytes changed during evaluation")
    result = {
        "status": "PASS",
        "tables": list(tables),
        "dev_games": len(tables) * 240,
        "holdout_games": len(tables) * 960,
        "replay_games": len(tables) * 240,
        "updates": 384,
        "samples": 786432,
        "independent_numeric_audit": True,
        "transactions": [
            {"path": str(p.relative_to(Path(m["primary"]))), "sha256": sha(p)} for p in receipts
        ],
        "promotion_status": "NOT_AUTHORIZED",
    }
    publish(storage.run_root(m) / "results" / f"verification_{table}.json", result)
    return result


def execute(m: dict[str, Any], args: Any) -> dict[str, Any]:
    if args.kind == "repair_resume":
        from f21_mixed_repair.training import train

        if m["domain"] != "qualification":
            raise Refused("qualification-only support continuation")
        values = [train(m, f"s{args.rep}{arm}_fault", arm, args.rep, 9) for arm in ("C", "M")]
        return {"status": "PASS", "actual_training_continuation": values}
    if args.kind in ("train", "compare"):
        from f21_mixed_repair import training

        return (
            training.train(m, args.label, args.arm, args.rep, args.target, fail_at=args.fail_at)
            if args.kind == "train"
            else training.compare(m, args.label.split(","))
        )
    if args.kind == "assetcheck":
        return assetcheck(m)
    if args.kind == "evaluate":
        if (args.model, args.table, args.index) not in keys(
            args.split, qualified=m["domain"] == "qualification"
        ):
            raise Refused("task not in registered universe")
        return science.evaluate(
            m, args.split, args.model, args.table, args.index, fail_at=args.fail_at
        )
    if args.kind == "replay":
        return replay(m, args.table, qualified=m["domain"] == "qualification")
    if args.kind == "statistics":
        return stats(m, args.table)
    if args.kind == "verify":
        return verify(m, args.table)
    raise Refused("unregistered evaluation-only command")
