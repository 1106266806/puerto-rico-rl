"""Discarded-weight BC/PPO interruption and real backup recovery qualification."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from puerto_rico.rl.expert_pool_credit_train import Resources, Trainer, cpu_state
from scripts import role_learn_ops as ops
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal
from scripts.role_confirm_work import model as mother
from scripts.role_learn_work import (
    bc_step,
    dataset,
    framework_rng,
    new_bc,
    restore_framework,
    setup,
)


def qput(name: str, value: Any) -> Any:
    payload = "qualification/" + name + ".pkl.gz"
    digest = ops.save_bundle(payload, value)
    row = dict(payload=payload, sha256=digest, fingerprint=fingerprint(value))
    ops.put("qualification/" + name + ".json", row)
    return row


def qget(name: str) -> Any:
    row = ops.get("qualification/" + name + ".json")
    value = ops.load_bundle(row["payload"], row["sha256"], backup=True)
    if fingerprint(value) != row["fingerprint"]:
        raise ValueError("qualification snapshot fingerprint")
    return value


def bc_snapshot(m: Any, optimizer: Any, rng: Any, step: int) -> Any:
    return dict(
        model=cpu_state(m.state_dict()),
        optimizer=cpu_state(optimizer.state_dict()),
        rng=copy.deepcopy(rng.bit_generator.state),
        framework_rng=framework_rng(),
        update=step,
    )


def bc(arm: str, mode: str) -> None:
    lease, _ = setup(600)
    samples = dataset("train" if mode == "cost" else "Q")
    m, optimizer, rng, original_value = new_bc(arm, 0, qualification=True)
    resource = Resources("cuda")
    start, stop = 0, 100 if mode == "cost" else 10
    began = time.perf_counter()
    if mode == "stop":
        stop = 4
    elif mode == "resume":
        saved = qget(f"bc/{arm}/stop")
        m.load_state_dict(saved["model"], strict=True)
        optimizer.load_state_dict(saved["optimizer"])
        rng.bit_generator.state = saved["rng"]
        restore_framework(saved["framework_rng"])
        start = saved["update"]
        equal(saved, bc_snapshot(m, optimizer, rng, start))
    elif mode not in ("base", "cost"):
        raise ValueError("unknown BC qualification mode")
    for _step in range(start, stop):
        lease.check()
        bc_step(m, optimizer, rng, samples, arm)
        resource.check()
    equal(original_value, m.value.state_dict())
    state = bc_snapshot(m, optimizer, rng, stop)
    if mode == "resume":
        equal(qget(f"bc/{arm}/base"), state)
    qput(f"bc/{arm}/{mode}", state)
    ops.put(
        f"qualification/bc/{arm}/{mode}_receipt.json",
        dict(
            status="PASS",
            supervised_updates=stop - start,
            production_updates=0,
            resources=resource.check(),
            independent_backup=mode == "resume",
            seconds=time.perf_counter() - began,
        ),
    )
    print("BC QUALIFICATION", arm, mode, "PASS", flush=True)


class InjectedInterruption(RuntimeError):
    pass


def ppo(arm: str, mode: str) -> None:
    lease, _ = setup(600)
    saved = None
    if mode != "base":
        source = mode.removeprefix("resume_")
        saved = qget(
            f"ppo/{arm}/stop_{source}" if mode.startswith("resume_") else f"ppo/{arm}/initial"
        )
    initial_weights = (
        (cpu_state(mother().state_dict()) if arm == "P" else qget(f"bc/{arm}/base")["model"])
        if mode == "base"
        else None
    )
    trainer = Trainer(
        "A",
        ops.seed("Q", "ppo", arm),
        Path(ops.manifest()["expert_backup"]),
        saved=saved,
        group="C1M",
        diagnostics=False,
    )
    production_updates = 0
    costs = []
    try:
        if mode == "base":
            assert initial_weights is not None
            trainer.model.load_state_dict(initial_weights, strict=True)
            if trainer.optimizer.state or trainer.partial or trainer.updates:
                raise ValueError("new PPO optimizer/env not fresh")
            qput(f"ppo/{arm}/initial", trainer.snapshot())
        else:
            equal(saved, trainer.snapshot())
        if mode in ("stop_collection", "stop_optimization"):
            kind = mode.removeprefix("stop_")

            def interrupt(phase: str, count: int) -> None:
                if phase == kind and count == (137 if kind == "collection" else 7):
                    raise InjectedInterruption("registered " + kind)

            try:
                trainer.unit(lease, interrupt=interrupt)
            except InjectedInterruption:
                qput(f"ppo/{arm}/{mode}", trainer.snapshot())
            else:
                raise ValueError("registered interruption did not happen")
        elif mode in ("base", "resume_collection", "resume_optimization", "cold"):
            while trainer.updates < 2:
                begin = time.perf_counter()
                trainer.unit(lease)
                costs.append(time.perf_counter() - begin)
                production_updates += 1
            state = trainer.snapshot()
            if mode != "base":
                equal(qget(f"ppo/{arm}/base"), state)
            qput(f"ppo/{arm}/{mode}", state)
        else:
            raise ValueError("unknown PPO qualification mode")
        ops.put(
            f"qualification/ppo/{arm}/{mode}_receipt.json",
            dict(
                status="PASS",
                complete_engineering_updates=production_updates,
                production_updates=0,
                resources=trainer.resources.check(),
                independent_backup=mode != "base",
                update_seconds=costs,
            ),
        )
        print("PPO QUALIFICATION", arm, mode, "PASS", flush=True)
    finally:
        trainer.close()


if __name__ == "__main__":
    dict(bc=bc, ppo=ppo)[sys.argv[1]](sys.argv[2], sys.argv[3])
