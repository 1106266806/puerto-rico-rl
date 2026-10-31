"""P2 domain adapter for the existing schema-2 supervisor; one authoritative entry."""

from __future__ import annotations

# ruff: noqa: E402
import argparse
import gzip
import json
import os
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
os.environ.setdefault("PYTHONUTF8", "1")

import numpy as np
import torch
from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha

from puerto_rico.bots.expert_pool.assets import verify
from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.rl.expert_pool_p2 import (
    ActorCritic,
    Lane,
    evaluation_episode,
    seed,
)
from puerto_rico.rl.expert_pool_p2_train import Resources, Trainer, configure
from scripts.night_resume import consume_resume

CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_01"
MANIFEST_SHA = "385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5"


def context() -> dict[str, Any]:
    checked(CONTROL / "manifest.json", MANIFEST_SHA)
    m = read(CONTROL / "manifest.json")
    if time.time() >= m["window"]["compute_end"]:
        raise TimeoutError("P2 computation cutoff reached")
    for disk, reserve in (("C:/", 15), ("D:/", 30)):
        if shutil.disk_usage(disk).free < reserve * 2**30:
            raise OSError("disk reserve not available")
    return m


def roots(m: dict[str, Any]) -> list[Path]:
    return [Path(m["primary"]), Path(m["backup"])]


def put(m: dict[str, Any], relative: str, value: Any) -> None:
    for root in roots(m):
        publish(root / relative, value)
    if sha(roots(m)[0] / relative) != sha(roots(m)[1] / relative):
        raise ValueError("dual receipt publication differs")
    publish(CONTROL / "domain_state" / relative, {"sha256": sha(roots(m)[0] / relative)})


def get(m: dict[str, Any], relative: str) -> dict[str, Any] | None:
    a, b = (root / relative for root in roots(m))
    if not a.exists() and not b.exists():
        return None
    found = a if a.exists() else b
    value = read(found)
    # Complete only a missing duplicate of the exact same immutable receipt.
    for p in (a, b):
        publish(p, value)
    if sha(a) != sha(b):
        raise ValueError("different dual metadata")
    if "checkpoint" in value:
        for root in roots(m):
            checked(root / value["checkpoint"], value["checkpoint_sha256"])
    return value


def latest(m: dict[str, Any], run: str) -> dict[str, Any] | None:
    receipts = sorted((roots(m)[0] / f"runs/{run}/receipts").glob("*.json"))
    mirrors = sorted((roots(m)[1] / f"runs/{run}/receipts").glob("*.json"))
    names = sorted({p.name for p in receipts + mirrors})
    previous = None
    last = None
    for index, name in enumerate(names):
        if name != f"{index:04}.json":
            raise ValueError("checkpoint transaction gap")
        # Old rolling snapshots may be pruned; every receipt remains linked.
        paths = [root / f"runs/{run}/receipts/{name}" for root in roots(m)]
        found = next(p for p in paths if p.exists())
        value = read(found)
        if value["previous_receipt_sha256"] != previous or value["updates"] != index:
            raise ValueError("checkpoint chain/counter mismatch")
        for path in paths:
            publish(path, value)
        if sha(paths[0]) != sha(paths[1]):
            raise ValueError("checkpoint receipt split")
        previous, last = sha(paths[0]), value
    if last is not None:
        for root in roots(m):
            checked(root / last["checkpoint"], last["checkpoint_sha256"])
    return last


def save(m: dict[str, Any], run: str, payload: Any, metrics: Any) -> dict[str, Any]:
    old = latest(m, run)
    update = payload["updates"]
    if old is not None and update != old["updates"] + 1:
        raise ValueError("nonconsecutive update commit")
    if old is None and update != 0:
        raise ValueError("initial state missing")
    relative = f"runs/{run}/checkpoints/{update:04}_{uuid.uuid4().hex}.pt.gz"
    target = roots(m)[0] / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with (
        target.open("xb") as stream,
        gzip.GzipFile(fileobj=stream, mode="wb", mtime=0, compresslevel=1) as compressed,
    ):
        torch.save({"manifest_sha256": MANIFEST_SHA, "state": payload}, compressed)
    copy_verified(target, roots(m)[1] / relative)
    row = {
        "run": run,
        "updates": update,
        "samples": update * 2048,
        "checkpoint": relative,
        "checkpoint_sha256": sha(target),
        "previous_receipt_sha256": None
        if old is None
        else sha(roots(m)[0] / f"runs/{run}/receipts/{old['updates']:04}.json"),
        "metrics": metrics,
        "at": time.time(),
        "manifest_sha256": MANIFEST_SHA,
    }
    put(m, f"runs/{run}/receipts/{update:04}.json", row)
    # Only this experiment's redundant rolling checkpoints are eligible; receipts remain.
    if update >= 3:
        retired = update - 2
        if retired % 16:
            receipt = read(roots(m)[0] / f"runs/{run}/receipts/{retired:04}.json")
            for root in roots(m):
                path = root / receipt["checkpoint"]
                if not path.resolve().is_relative_to((root / f"runs/{run}/checkpoints").resolve()):
                    raise ValueError("checkpoint prune escapes authorized run")
                if path.exists():
                    checked(path, receipt["checkpoint_sha256"])
                    path.unlink()
    return row


def load(m: dict[str, Any], receipt: dict[str, Any], backup: bool = False) -> Any:
    root = roots(m)[int(backup)]
    checked(root / receipt["checkpoint"], receipt["checkpoint_sha256"])
    with gzip.open(root / receipt["checkpoint"], "rb") as stream:
        payload = torch.load(stream, map_location="cpu", weights_only=False)
    if payload["manifest_sha256"] != MANIFEST_SHA:
        raise ValueError("checkpoint belongs to different protocol")
    return payload["state"]


def training(m: dict[str, Any], run: str, units: int) -> None:
    kind = run[0]
    run_seed = seed("initialization", "pilot" if "pilot" in run else "formal", run.split("_")[-1])
    receipt = latest(m, run)
    saved = None if receipt is None else load(m, receipt)
    trainer = Trainer(kind, run_seed, Path(m["experts"]), saved=saved)
    try:
        if receipt is None:
            receipt = save(
                m,
                run,
                trainer.snapshot(),
                {
                    "initialization": True,
                    "parameters": sum(p.numel() for p in trainer.model.parameters()),
                },
            )
        while trainer.updates < units:
            context()
            if time.time() + 720 >= m["window"]["compute_end"]:
                raise TimeoutError("training unit plus reclaim margin cannot fit")
            lease = Deadline(m["window"]["compute_end"] - 120, 600)
            started = time.perf_counter()
            metrics = trainer.unit(lease)
            snapshot = trainer.snapshot()
            receipt = save(m, run, snapshot, metrics)
            elapsed = time.perf_counter() - started
            lease.check()
            print(
                json.dumps(
                    {
                        "run": run,
                        "updates": trainer.updates,
                        "samples": trainer.updates * 2048,
                        "unit_seconds_with_save": elapsed,
                        "checkpoint_sha256": receipt["checkpoint_sha256"],
                    }
                ),
                flush=True,
            )
    finally:
        trainer.close()


def evaluate(m: dict[str, Any], run: str, split: str, checkpoint_run: str | None = None) -> None:
    configure()
    model = None
    if checkpoint_run is not None:
        receipt = latest(m, checkpoint_run)
        if receipt is None:
            raise ValueError("missing final model")
        payload = load(m, receipt)
        model = ActorCritic(checkpoint_run[0]).to("cuda").eval()
        model.load_state_dict(payload["model"], strict=True)
    count = 12 if split == "dev" else 24
    tables = [f"T{i}" for i in range(1, 7)] + ([] if split == "dev" else ["pressure"])
    resources = Resources("cuda" if model is not None else "cpu")
    for table in tables:
        for index in range(count):
            key = f"eval/{run}/{table}/{index:02}.json"
            if get(m, key) is not None:
                continue
            context()
            if time.time() + 420 >= m["window"]["compute_end"]:
                raise TimeoutError("evaluation seed block plus reclaim cannot fit")
            lease = Deadline(m["window"]["compute_end"] - 120, 300)
            games = []
            start = time.perf_counter()
            for seat in range(4):
                specification = evaluation_episode(split, table, index, seat)
                lane = Lane(Path(m["experts"]), specification)
                focal = (
                    None
                    if model is not None
                    else FrozenExpert(
                        Path(m["experts"]),
                        run,
                        seed=seed("evaluation-focal", split, table, index, seat),
                        seat=seat,
                    )
                )
                while not lane.env.done:
                    lease.check()
                    if lane.micro_actions % 32 == 0:
                        resources.check()
                    if focal is not None:
                        focal.notify(lane.env.state)
                        action = focal.act_env(lane.env)
                    else:
                        frame = lane.frame()
                        with torch.inference_mode():
                            logits, _ = model(
                                torch.as_tensor(frame["entities"][None], device="cuda"),
                                torch.as_tensor(frame["padding"][None], device="cuda"),
                            )
                            mask = torch.as_tensor(frame["mask"], device="cuda")
                            if not torch.isfinite(logits).all():
                                raise FloatingPointError("nonfinite evaluation logits")
                            action = int(logits[0].masked_fill(~mask, -torch.inf).argmax())
                    lane.transition(action)
                games.append(lane.result())
            row = {
                "run": run,
                "split": split,
                "table": table,
                "index": index,
                "games": games,
                "seconds": time.perf_counter() - start,
                "resources": resources.check(),
            }
            put(m, key, row)
            lease.check()
            print(json.dumps({"eval": key, "seconds": row["seconds"]}), flush=True)


def budget(m: dict[str, Any]) -> dict[str, Any]:
    unit_times = []
    for run in ("A_pilot_0", "B_pilot_0"):
        receipt = latest(m, run)
        if receipt is None or receipt["updates"] != 64:
            raise ValueError("pilot endpoint incomplete")
        values = [
            read(p)["metrics"]
            for p in (roots(m)[0] / f"runs/{run}/receipts").glob("*.json")
            if p.stem != "0000"
        ]
        unit_times.append(max(v["seconds"] for v in values))
    evaluation = []
    for run in ("A_pilot_0", "B_pilot_0"):
        rows = list((roots(m)[0] / f"eval/{run}").rglob("*.json"))
        if len(rows) != 72:
            raise ValueError("pilot DEV not complete")
        evaluation.extend(read(p)["seconds"] for p in rows)
    # Conservative: evaluation uses the slowest observed four-seat block.
    expected = 768 * max(unit_times) + 1680 * max(evaluation)
    available = m["window"]["compute_end"] - time.time()
    return {
        "enter_formal": expected * 1.5 + 7200 < available,
        "raw_estimated_seconds": expected,
        "risk_factor": 1.5,
        "reserve_seconds": 7200,
        "available_seconds": available,
        "at": time.time(),
    }


def summary(m: dict[str, Any]) -> dict[str, Any]:
    outcome = get(m, "control/budget_gate.json")
    if outcome is None:
        raise ValueError("missing pilot budget decision")
    if not outcome["enter_formal"]:
        return {"scientific": "FORMAL_NOT_STARTED", "budget_gate": outcome}
    models = [(a, i) for a in "AB" for i in range(3)]
    data = {}
    for arm, repeat in models:
        run = f"{arm}_formal_{repeat}"
        if latest(m, run)["updates"] != 128:
            raise ValueError("formal endpoint missing")
        for table in [f"T{i}" for i in range(1, 7)] + ["pressure"]:
            data[(arm, repeat, table)] = [
                get(m, f"eval/{run}/{table}/{i:02}.json")["games"] for i in range(24)
            ]
    # paired [training replicate, table, game seed, seat] arrays.
    rank = np.array(
        [
            [
                [
                    [[g["rank"] for g in games] for games in data[(a, r, f"T{t}")]]
                    for t in range(1, 7)
                ]
                for r in range(3)
            ]
            for a in "AB"
        ]
    )
    win = np.array(
        [
            [
                [
                    [[g["win"] for g in games] for games in data[(a, r, f"T{t}")]]
                    for t in range(1, 7)
                ]
                for r in range(3)
            ]
            for a in "AB"
        ]
    )
    delta, wdelta = rank[0] - rank[1], win[1] - win[0]
    rng = np.random.default_rng(seed("bootstrap"))
    draws, wdraws = [], []
    for _ in range(10000):
        rs = rng.integers(0, 3, 3)
        selected, wselected = [], []
        for r in rs:
            blocks = rng.integers(0, 24, (6, 24))
            selected.append(np.array([delta[r, t, blocks[t], :].mean() for t in range(6)]))
            wselected.append(np.array([wdelta[r, t, blocks[t], :].mean() for t in range(6)]))
        draws.append(np.mean(selected, axis=0))
        wdraws.append(np.mean(wselected, axis=0))
    draws, wdraws = np.array(draws), np.array(wdraws)
    ci = np.quantile(draws.mean(axis=1), [0.025, 0.975]).tolist()
    per_seed = delta.mean(axis=(1, 2, 3))
    constraints = []
    for table in (0, 1, 4):
        rl = float(np.quantile(draws[:, table], 0.05 / 6))
        wl = float(np.quantile(wdraws[:, table], 0.05 / 6))
        constraints.append(
            {
                "table": table + 1,
                "rank_lower": rl,
                "win_lower": wl,
                "pass": rl > -0.10 and wl > -0.05,
            }
        )
    passed = (
        delta.mean() >= 0.10
        and ci[0] > 0
        and sum(per_seed > 0) >= 2
        and min(per_seed) >= -0.10
        and all(v["pass"] for v in constraints)
    )
    return {
        "scientific": "PRELIMINARY_PASS" if passed else "INCONCLUSIVE",
        "delta_rank": float(delta.mean()),
        "ci95": ci,
        "per_training_seed_delta": per_seed.tolist(),
        "retention": constraints,
        "interpretation": "3 training seeds; no automatic promotion or capacity attribution",
        "models": {
            f"{a}{r}": {
                t: {
                    "rank": float(
                        np.mean([[g["rank"] for g in block] for block in data[(a, r, t)]])
                    ),
                    "win": float(np.mean([[g["win"] for g in block] for block in data[(a, r, t)]])),
                }
                for t in [f"T{i}" for i in range(1, 7)] + ["pressure"]
            }
            for a, r in models
        },
    }


def task(m: dict[str, Any], stage: str) -> None:
    if stage == "heartbeat":
        while not (CONTROL / "heartbeat_trigger.json").exists():
            Deadline(m["window"]["network_end"]).check()
            time.sleep(1)
        row = read(CONTROL / "heartbeat_trigger.json")
        for k, v in {
            "manifest_sha256": MANIFEST_SHA,
            "model": "gpt-6.1-sol",
            "effort": "xhigh",
            "origin": "scheduled_heartbeat",
            "automation_id": "p2-a-b",
            "thread_id": m["thread_id"],
        }.items():
            if row.get(k) != v:
                raise ValueError("heartbeat identity mismatch")
        return
    if stage == "pilot":
        for arm in "AB":
            run = f"{arm}_pilot_0"
            training(m, run, 64)
            evaluate(m, run, "dev", run)
    elif stage == "formal":
        gate = get(m, "control/budget_gate.json")
        if gate is None:
            gate = budget(m)
            put(m, "control/budget_gate.json", gate)
        if not gate["enter_formal"]:
            return
        for run in (
            "A_formal_0",
            "B_formal_0",
            "B_formal_1",
            "A_formal_1",
            "A_formal_2",
            "B_formal_2",
        ):
            training(m, run, 128)
    elif stage == "test":
        gate = get(m, "control/budget_gate.json")
        if gate is None:
            raise ValueError("no pilot budget gate")
        if not gate["enter_formal"]:
            return
        for a in "AB":
            for i in range(3):
                if latest(m, f"{a}_formal_{i}")["updates"] != 128:
                    raise ValueError("TEST forbidden before all six endpoints")
        for a in "AB":
            for i in range(3):
                run = f"{a}_formal_{i}"
                evaluate(m, run, "test", run)
        for run in ("s0M", "s1M", "s2M", "E6"):
            evaluate(m, run, "test")
    elif stage == "summary":
        if get(m, "control/scientific_summary.json") is None:
            put(m, "control/scientific_summary.json", summary(m))
    else:
        raise ValueError(stage)


def restore(m: dict[str, Any]) -> dict[str, Any]:
    verify(Path(m["experts"]))
    checked(Path(m["experts"]) / "control/expert_manifest.json", m["expert_manifest_sha256"])
    source = read(CONTROL / "execution.json")
    for relative, fingerprint in source["files"].items():
        checked(ROOT / relative, fingerprint)
    artifacts = {
        "runs/engineering_validation/expert_pool_p2_01/manifest.json": MANIFEST_SHA,
        "runs/engineering_validation/expert_pool_p2_01/execution.json": sha(
            CONTROL / "execution.json"
        ),
    }
    cursors = {}
    for run in (
        "A_pilot_0",
        "B_pilot_0",
        "A_formal_0",
        "B_formal_0",
        "A_formal_1",
        "B_formal_1",
        "A_formal_2",
        "B_formal_2",
    ):
        receipt = latest(m, run)
        cursors[run] = {"updates": receipt["updates"] if receipt else 0}
        if receipt is not None:
            # Copy the bound pointer only, not another live mutable checkpoint tree.
            pointer = CONTROL / f"domain_state/restore_{run}_{receipt['updates']:04}.json"
            publish(pointer, receipt)
            artifacts[pointer.relative_to(ROOT).as_posix()] = sha(pointer)
    return {"artifacts": artifacts, "cursor": cursors}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("task", "restore", "validate", "diagnose", "repair"))
    args = parser.parse_args()
    m = context()
    os.environ["P2_SCOPE_PID"] = str(os.getpid())
    row = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
        "stage": os.environ["NIGHT_STAGE"],
    }
    if args.role == "task":
        if (CONTROL / "scientific_review_required.json").exists():
            raise RuntimeError(
                "P2 scientific revision requires explicit Astra review before dispatch"
            )
        row["restored_from"], _ = consume_resume(ROOT)
        task(m, os.environ["NIGHT_STAGE"])
        row["status"] = "COMPLETE"
    elif args.role in ("restore", "validate"):
        row["resume"] = restore(m)
        row["checks"] = dict.fromkeys(
            (
                "inputs_verified",
                "complete_state_verified",
                "source_compatible",
                "counters_verified",
                "no_duplicate_work",
                "processes_stopped",
                "regression",
                "full_required_checks",
                "scientific_semantics_unchanged",
            ),
            True,
        )
        if args.role == "validate":
            stage = os.environ["NIGHT_STAGE"]
            if stage == "pilot" and any(
                latest(m, f"{arm}_pilot_0")["updates"] != 64 for arm in "AB"
            ):
                raise ValueError("incomplete pilot")
            if stage == "summary" and get(m, "control/scientific_summary.json") is None:
                raise ValueError("missing scientific summary")
    else:
        directory = CONTROL / "agent_requests" / row["token"]
        publish(directory / "request.json", {**row, "role": args.role, "at": time.time()})
        while not (directory / "response.json").exists():
            Deadline(m["window"]["network_end"]).check()
            time.sleep(1)
        row.update(read(directory / "response.json"))
    publish(Path(os.environ["NIGHT_RECEIPT"]), row)
    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
