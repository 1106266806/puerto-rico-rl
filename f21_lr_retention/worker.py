"""Bounded scientific commands used identically by qualification and production."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import torch
from experiment_ops.core import Deadline, Refused, copy_verified, publish, read, sha

from f21_lr_retention import science, statistics, storage
from f21_lr_retention.guard import ready
from f21_lr_retention.protocol import SCIENCE, models


def assetcheck(m: dict[str, Any]) -> dict[str, Any]:
    directory = Path(m["evidence"]) / "restores" / uuid.uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    for name, fingerprint in m["inputs"].items():
        copy_verified(Path(m["backup"]) / "inputs" / name, directory / name)
        if sha(directory / name) != fingerprint:
            raise Refused("restored asset differs")
    restored = dict(m, primary=str(directory.parent / (directory.name + "_runtime")))
    restored_inputs = Path(restored["primary"]) / "inputs"
    for name in m["inputs"]:
        copy_verified(directory / name, restored_inputs / name)
    states = []
    for arm in ("A", "B"):
        model, updater, collector, config = science.runtime(restored, arm, 0)
        states.append(science.snapshot(restored, arm, 0, model, updater, collector, config, 0))
    science.equal(states[0]["model"], states[1]["model"])
    left, right = states[0]["optimizer"], states[1]["optimizer"]
    science.equal(left["state"], right["state"])
    for a, b in zip(left["param_groups"], right["param_groups"], strict=True):
        science.equal(
            {k: v for k, v in a.items() if k != "lr"}, {k: v for k, v in b.items() if k != "lr"}
        )
    for key in ("rng", "collector", "training_mode"):
        science.equal(states[0][key], states[1][key])
    torch.save(states[0], directory / "state.pt")
    return {
        "status": "PASS",
        "actual_model_and_Adam_loaded": True,
        "initial_arms_differ_only_lr": True,
        "restored_from_backup": str(directory),
        "checkpoint_bytes": (directory / "state.pt").stat().st_size,
    }


def replay(m: dict[str, Any], *, split: str = "HOLDOUT") -> dict[str, Any]:
    from puerto_rico.core.replay import state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    ready()
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    count = 0
    for model in models():
        for table in SCIENCE["tables"]:
            for index in range(8):
                directory = (
                    storage.run_root(m) / "evaluation" / split / f"{model}_{table}_{index:03}"
                )
                receipt = storage.verify(m, directory)
                rows = read(directory / receipt["identity"]["data_file"])["rows"]
                for row in rows:
                    env = PuertoRicoEnv()
                    env.reset(seed=row["seed"])
                    for actor, action in row["actions"]:
                        lease.check()
                        if env.done or actor != env.agent_selection:
                            raise Refused("replay actor/terminal mismatch")
                        env.observe(actor)
                        if not env.action_mask(actor)[action]:
                            raise Refused("replay illegal action")
                        env.step(action)
                    if (
                        not env.done
                        or env.state is None
                        or state_hash(env.state) != row["state_hash"]
                    ):
                        raise Refused("replay terminal state mismatch")
                    if {str(k): v for k, v in env.final_scores.items()} != row["scores"]:
                        raise Refused("replay exact score mismatch")
                    count += 1
    if count != 448:
        raise Refused("448 replay games required")
    result = {"status": "PASS", "games": count}
    publish(storage.run_root(m) / "results/replay.json", result)
    return result


def statistics_command(m: dict[str, Any]) -> dict[str, Any]:
    ready()
    for split in ("DEV", "HOLDOUT"):
        result = statistics.summarize(statistics.rows(m, split), split=split)
        publish(storage.run_root(m) / "results" / (split.lower() + "_statistics.json"), result)
    return {"status": "PASS", "dev_games": 448, "holdout_games": 7168}


def verify(m: dict[str, Any]) -> dict[str, Any]:
    ready()
    storage.require_exact_transaction_keys(
        [
            str(p.relative_to(storage.run_root(m))).replace("\\", "/")
            for p in storage.run_root(m).rglob("receipt.json")
        ]
    )
    transactions = []
    for model in models()[1:]:
        count, state = storage.progress(m, model, full=True)
        if count != 512 or state is None:
            raise Refused("all six complete endpoints required")
        science.runtime(
            m, model[2], int(model[1]), torch.load(state, map_location="cpu", weights_only=False)
        )
    for split, games in (("DEV", 448), ("HOLDOUT", 7168)):
        data = statistics.rows(m, split)
        if len(data) != games:
            raise Refused("full evaluation cardinality required")
        actual = statistics.summarize(data, split=split)
        science.equal(
            actual, read(storage.run_root(m) / "results" / (split.lower() + "_statistics.json"))
        )
    if read(storage.run_root(m) / "results/replay.json") != {"status": "PASS", "games": 448}:
        raise Refused("full replay receipt required")
    for receipt in sorted(storage.run_root(m).rglob("receipt.json")):
        storage.verify(m, receipt.parent)
        transactions.append(
            {"path": str(receipt.relative_to(Path(m["primary"]))), "sha256": sha(receipt)}
        )
    result = {
        "status": "PASS",
        "updates": 3072,
        "samples": 6291456,
        "dev_games": 448,
        "holdout_games": 7168,
        "replay_games": 448,
        "transactions": transactions,
        "independent_numeric_audit": True,
        "promotion_status": "NOT_AUTHORIZED",
    }
    publish(storage.run_root(m) / "results/verification.json", result)
    return result


def execute(m: dict[str, Any], args: Any) -> dict[str, Any]:
    if args.kind == "train":
        return science.train(m, args.label, args.arm, args.rep, args.target, fail_at=args.fail_at)
    if args.kind == "assetcheck":
        return assetcheck(m)
    if args.kind == "evaluate":
        return science.evaluate(m, args.split, args.model, args.table, args.index)
    if args.kind == "compare":
        ready()
        return science.compare(m, args.label.split(","))
    if args.kind == "replay":
        return replay(m)
    if args.kind == "statistics":
        return statistics_command(m)
    if args.kind == "verify":
        return verify(m)
    raise Refused("unregistered scientific command")
