"""Bounded inference, restoration, replay and independent verification commands."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, copy_verified, publish, read, sha
from f21_lr_retention.guard import ready

from f21_mixed_robustness import science, statistics, storage
from f21_mixed_robustness.protocol import MODELS, TABLES, keys


def assetcheck(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"]) / "restores" / uuid.uuid4().hex
    for name, fingerprint in m["inputs"].items():
        copy_verified(Path(m["backup"]) / "inputs" / name, root / name)
        if sha(root / name) != fingerprint:
            raise Refused("actual backup restore differs")
    weights = {}
    for name in MODELS:
        a = science.policy(m, name)
        b = science.policy(m, name, input_root=root)
        first, second = science.weight_hash(a.model), science.weight_hash(b.model)
        if first != second:
            raise Refused("restored loaded model differs")
        weights[name] = first
    return {
        "status": "PASS",
        "restored_loaded_models": 7,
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
    names = ("F21", "s0A", "s0B") if qualified else MODELS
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
            "games": 168,
        }:
            raise Refused("complete replay proof absent")
    for name, fingerprint in m["inputs"].items():
        if any(sha(Path(m[k]) / "inputs" / name) != fingerprint for k in ("primary", "backup")):
            raise Refused("input bytes changed during evaluation")
    result = {
        "status": "PASS",
        "tables": list(tables),
        "dev_games": len(tables) * 168,
        "holdout_games": len(tables) * 2520,
        "replay_games": len(tables) * 168,
        "updates": 0,
        "samples": 0,
        "independent_numeric_audit": True,
        "transactions": [
            {"path": str(p.relative_to(Path(m["primary"]))), "sha256": sha(p)} for p in receipts
        ],
        "promotion_status": "NOT_AUTHORIZED",
    }
    publish(storage.run_root(m) / "results" / f"verification_{table}.json", result)
    return result


def execute(m: dict[str, Any], args: Any) -> dict[str, Any]:
    if args.kind == "random_equivalence":
        if m["domain"] != "qualification":
            raise Refused("no extra formal evaluations allowed")
        focal = science.policy(m, "s0A")
        target = storage.directory(m, "qualification", "s0A", "M3", 0)
        receipt = storage.verify(m, target)
        expected = read(target / receipt["identity"]["data_file"])["rows"]
        actual = science.play(
            m,
            focal,
            "qualification",
            "s0A",
            "M3",
            0,
            Deadline(m["window"]["compute_end"] - 30, 870),
        )
        if actual != expected:
            raise Refused("actual random-opponent repeat differs")
        return {"status": "PASS", "games": 4, "committed": False, "exact": True}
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
