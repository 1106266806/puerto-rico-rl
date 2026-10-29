"""Finite inference, extraction and independent numeric verification units."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, checked, copy_verified, publish, read
from f21_lr_retention import guard

from f21_recheck import behavior, science, statistics, storage
from f21_recheck.protocol import MODELS, keys


def assetcheck(m: dict[str, Any], names: list[str]) -> dict[str, Any]:
    root = Path(m["evidence"]) / "restores" / names[0]
    copy_verified(Path(m["backup"]) / "inputs/ppo_config.json", root / "ppo_config.json")
    results = {}
    for n in names:
        copy_verified(Path(m["backup"]) / "inputs" / (n + ".pt"), root / (n + ".pt"))
        a, b = science.policy(m, n), science.policy(m, n, input_root=root)
        before = science.weight_hash(a.model)
        if before != science.weight_hash(b.model):
            raise Refused("loaded restoration weights differ")
        from puerto_rico.rl.env import PuertoRicoEnv

        env = PuertoRicoEnv()
        env.reset(seed=30_900_000_000_000)
        actor = env.agent_selection
        obs = env.observe(actor)
        if env.state is None or env.state.pending_decision is None:
            raise Refused("restoration probe missing decision")
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        if a.act(obs, decision, mask) != b.act(
            obs, decision, mask
        ) or before != science.weight_hash(a.model):
            raise Refused("restored deterministic inference differs")
        results[n] = before
    return {"status": "PASS", "models": results, "optimizer_steps": 0}


def replay(m: dict[str, Any], table: str, qualified: bool = False) -> dict[str, Any]:
    split = "qualification" if qualified else "HOLDOUT"
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    guard.ready()
    count = 0
    for n, t, i in keys(split, (table,), qualified=qualified):
        if i >= 6:
            continue
        d = storage.directory(m, split, n, t, i)
        rec = storage.verify(m, d)
        for row in read(d / rec["identity"]["data_file"])["rows"]:
            behavior.replay_row(row, lease)
            count += 1
    result = {"status": "PASS", "table": table, "games": count, "behavior_exact": True}
    publish(storage.run_root(m) / "results" / f"replay_{table}.json", result)
    return result


def old_diagnostic(m: dict[str, Any], table: str, index: int) -> dict[str, Any]:
    from f21_mixed_repair import storage as old_storage

    old = read(checked(Path(m["old_manifest"]["path"]), m["old_manifest"]["sha256"]))
    out = storage.run_root(m) / "old_diagnostics" / f"{table}_{index:03}.json"
    if out.exists():
        return read(out)
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    guard.ready()
    rows = []
    for n in MODELS:
        d = old_storage.directory(old, "HOLDOUT", n, table, index)
        rec = old_storage.verify(old, d)
        for row in read(d / rec["identity"]["data_file"])["rows"]:
            rows.append({**row, "behavior": behavior.replay_row(row, lease)})
    value = {"status": "PASS", "historical_only": True, "rows": rows}
    publish(out, value)
    return {"status": "PASS", "games": len(rows)}


def stats(m: dict[str, Any], tables: tuple[str, ...], verify: bool = False) -> dict[str, Any]:
    guard.ready()
    receipts = storage.exact(m, tables)
    for split in ("DEV", "HOLDOUT"):
        data = statistics.rows(m, split, tables)
        value = statistics.summarize(data, split, tables)
        path = storage.run_root(m) / "results" / ("_".join(tables) + "_" + split.lower() + ".json")
        if verify:
            if value != read(path):
                raise Refused("independent re-read statistics differs")
        else:
            publish(path, value)
    if verify:
        for t in tables:
            if read(storage.run_root(m) / "results" / f"replay_{t}.json")["games"] != 240:
                raise Refused("fixed replay incomplete")
        for side in ("primary", "backup"):
            for n, h in m["inputs"].items():
                checked(Path(m[side]) / "inputs" / n, h)
        value = {
            "status": "PASS",
            "tables": list(tables),
            "transactions": len(receipts),
            "games": len(receipts) * 4,
            "optimizer_steps": 0,
            "independent_numeric_audit": True,
        }
        publish(
            storage.run_root(m) / "results" / ("verification_" + "_".join(tables) + ".json"), value
        )
    return {"status": "PASS", "tables": list(tables), "verified": verify}


def diagnostic_summary(m: dict[str, Any]) -> dict[str, Any]:
    guard.ready()
    historical = []
    for t in ("M2", "E"):
        for i in range(24):
            historical.extend(
                read(Path(m["primary"]) / "qualification/old_diagnostics" / f"{t}_{i:03}.json")[
                    "rows"
                ]
            )
    if len(historical) != 1920:
        raise Refused("historical diagnostic universe differs")
    current = statistics.rows(m, "HOLDOUT", ("E", "M2", "S"))
    result = {
        "status": "PASS",
        "historical": behavior.aggregate(historical),
        "new_holdout": behavior.aggregate(current),
        "diagnostic_spec": m["diagnostic_spec"],
        "not_causal": True,
    }
    publish(storage.run_root(m) / "results/diagnostics.json", result)
    return {"status": "PASS", "historical_games": 1920, "new_games": len(current)}
