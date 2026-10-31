"""P2 domain adapter for the existing schema-2 supervisor; one authoritative entry."""

from __future__ import annotations

# ruff: noqa: E402
import argparse
import gc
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
from puerto_rico.rl.expert_pool_p2 import (
    CONTRACT,
    INPUT_CONTRACT,
    ActorCritic,
    Lane,
    evaluation_episode,
    seed,
)
from puerto_rico.rl.expert_pool_p2_train import Resources, Trainer, configure
from scripts.night_resume import consume_resume
from scripts.p2_native import WindowBudget
from scripts.p2_transactions import fingerprint as payload_fingerprint

CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_01"
MANIFEST_SHA = "385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5"


def context(operation: str = "compute") -> dict[str, Any]:
    checked(CONTROL / "manifest.json", MANIFEST_SHA)
    m = read(CONTROL / "manifest.json")
    deadline = {
        "compute": "compute_end",
        "qualification": "compute_end",
        "write": "writer_end",
        "read": "hard_end",
    }[operation]
    if time.time() >= m["window"][deadline]:
        raise TimeoutError("P2 computation cutoff reached")
    ticket = CONTROL / "revision02/scientific_review_required02.json"
    if operation in {"compute", "qualification"} and ticket.exists():
        registration = read(CONTROL / "revision03/engineering_authorization.json")
        checked(ticket, registration["parent_ticket_sha256"])
        for name in ("authorization", "review", "history"):
            checked(ROOT / registration[name], registration[name + "_sha256"])
        if registration.get("status") != "ENGINEERING_REQUALIFICATION_AUTHORIZED":
            raise RuntimeError("P2 engineering requalification is not authorized")
        if operation == "compute" and not (CONTROL / "production_admission.json").exists():
            raise RuntimeError("P2 production is not qualified")
    for disk, reserve in (("C:/", 15), ("D:/", 30)):
        if shutil.disk_usage(disk).free < reserve * 2**30:
            raise OSError("disk reserve not available")
    revision_file = ROOT / "configs/expert_pool_p2_revision03.json"
    revision = read(revision_file)
    checked(ROOT / revision["authorization"], revision["authorization_sha256"])
    checked(ROOT / revision["review"], revision["review_sha256"])
    if revision["manifest_sha256"] != MANIFEST_SHA or revision["input_contract"] != INPUT_CONTRACT:
        raise ValueError("P2 reviewed revision mismatch")
    if revision["training_contract"] != CONTRACT:
        raise ValueError("P2 training contract mismatch")
    m["revision_sha256"] = sha(revision_file)
    return m


def roots(m: dict[str, Any]) -> list[Path]:
    return [Path(m["primary"]), Path(m["backup"])]


def fault(m: dict[str, Any], point: str) -> None:
    """Injected writer failure only in an explicit independent qualification fixture."""
    callback = m.get("_fault")
    if callback is not None:
        callback(point)


def put(m: dict[str, Any], relative: str, value: Any) -> None:
    for index, root in enumerate(roots(m)):
        publish(root / relative, value)
        fault(m, f"receipt_{index}")
    if sha(roots(m)[0] / relative) != sha(roots(m)[1] / relative):
        raise ValueError("dual receipt publication differs")
    publish(
        CONTROL / "revision03/domain_state" / m.get("domain_namespace", "production") / relative,
        {"sha256": sha(roots(m)[0] / relative)},
    )


def get(m: dict[str, Any], relative: str) -> dict[str, Any] | None:
    a, b = (root / relative for root in roots(m))
    if not a.exists() and not b.exists():
        return None
    found = a if a.exists() else b
    value = read(found)
    # Complete only a missing duplicate of the exact same immutable receipt.
    if not a.exists() or not b.exists():
        raise ValueError("missing duplicate receipt: explicit repair required")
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
        if (
            value["previous_receipt_sha256"] != previous
            or value["updates"] != index
            or value["samples"] != index * 2048
            or value["run"] != run
            or value.get("input_contract") != INPUT_CONTRACT
        ):
            raise ValueError("checkpoint chain/counter mismatch")
        if not all(path.exists() for path in paths):
            raise ValueError("missing checkpoint receipt duplicate")
        if sha(paths[0]) != sha(paths[1]):
            raise ValueError("checkpoint receipt split")
        previous, last = sha(paths[0]), value
    if last is not None:
        for root in roots(m):
            checked(root / last["checkpoint"], last["checkpoint_sha256"])
    return last


def evaluated(m: dict[str, Any], key: str) -> dict[str, Any] | None:
    """A four-seat block counts only after its bound, on-time dual save marker exists."""
    row = get(m, key)
    if row is not None and key.startswith("eval/"):
        timing = get(m, key.replace("eval/", "eval_timing/", 1))
        if (
            timing is None
            or timing.get("evaluation_sha256") != sha(roots(m)[0] / key)
            or not 0 <= timing["seconds_with_startup_amortization"] <= 300
        ):
            raise ValueError("evaluation block has missing/invalid complete timing receipt")
    return row


def save(
    m: dict[str, Any], run: str, payload: Any, metrics: Any, progress: bool = False
) -> dict[str, Any]:
    old = latest(m, run)
    update = payload["updates"]
    payload_sha256 = payload_fingerprint(payload)
    if old is not None and update != old["updates"] + (0 if progress else 1):
        raise ValueError("nonconsecutive update commit")
    if old is None and update != 0:
        raise ValueError("initial state missing")
    relative = f"runs/{run}/checkpoints/{update:04}_{uuid.uuid4().hex}.pt.gz"
    target = roots(m)[0] / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".pending")
    with temporary.open("xb") as stream:
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0, compresslevel=1) as compressed:
            torch.save(
                {
                    "manifest_sha256": MANIFEST_SHA,
                    "revision_sha256": m["revision_sha256"],
                    "state": payload,
                },
                compressed,
            )
        fault(m, "checkpoint_written")
        stream.flush()
        os.fsync(stream.fileno())
    os.link(temporary, target)
    temporary.unlink()
    fault(m, "primary_published")
    copy_verified(target, roots(m)[1] / relative)
    fault(m, "backup_published")
    row = {
        "run": run,
        "updates": update,
        "samples": update * 2048,
        "checkpoint": relative,
        "checkpoint_sha256": sha(target),
        "payload_sha256": payload_sha256,
        "previous_receipt_sha256": None
        if old is None
        else sha(roots(m)[0] / f"runs/{run}/receipts/{old['updates']:04}.json"),
        "metrics": metrics,
        "at": time.time(),
        "manifest_sha256": MANIFEST_SHA,
        "input_contract": INPUT_CONTRACT,
        "revision_sha256": m["revision_sha256"],
    }
    destination = (
        f"progress/{update:04}_{uuid.uuid4().hex}.json"
        if progress
        else f"receipts/{update:04}.json"
    )
    put(m, f"runs/{run}/{destination}", row)
    # Only this experiment's redundant rolling checkpoints are eligible; receipts remain.
    keep_qualification = m.get("retain_all_qualification", False)
    if keep_qualification and not m.get("domain_namespace", "").startswith("qualification/"):
        raise ValueError("qualification retention cannot change production retention")
    if update >= 3 and not progress and not keep_qualification:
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
        # Retain failed attempts and milestone rollout evidence. Successful old
        # pre-update payloads are redundant only after a newer dual commit.
        for file in (roots(m)[0] / f"runs/{run}/progress").glob("*.json"):
            row = read(file)
            if (
                row["updates"] >= update - 1
                or row["updates"] % 16 == 0
                or row["metrics"]["progress_reason"] == "INTERRUPTED"
            ):
                continue
            mirrors = [root / f"runs/{run}/progress/{file.name}" for root in roots(m)]
            if not all(p.exists() for p in mirrors) or sha(mirrors[0]) != sha(mirrors[1]):
                raise ValueError("cannot retire split progress evidence")
            for root in roots(m):
                path = root / row["checkpoint"]
                if not path.resolve().is_relative_to((root / f"runs/{run}/checkpoints").resolve()):
                    raise ValueError("progress retirement escapes run")
                if path.exists():
                    checked(path, row["checkpoint_sha256"])
                    path.unlink()
    return row


def commit_once(m: dict[str, Any], run: str, payload: Any, metrics: Any) -> dict[str, Any]:
    """Idempotent dispatch boundary; the strict save() API still rejects repeated counts."""
    old = latest(m, run)
    if old is not None and payload["updates"] == old["updates"]:
        if old.get("payload_sha256") != payload_fingerprint(payload):
            raise ValueError("conflicting payload for already committed update")
        return old
    return save(m, run, payload, metrics)


def repair_duplicate(m: dict[str, Any], relative: str, expected: str) -> None:
    """Restore one known SHA from its independent duplicate; retain the bad file."""
    from experiment_ops.core import io, within

    paths = [within(root, relative) for root in roots(m)]
    valid = [p for p in paths if p.is_file() and sha(p) == expected]
    if not valid:
        raise ValueError("no verified duplicate available")
    for path in paths:
        if path in valid:
            continue
        if path.exists():
            quarantine = path.with_name(path.name + ".damaged_" + sha(path))
            if io(quarantine).exists():
                raise ValueError("unresolved duplicate quarantine conflict")
            os.rename(io(path), io(quarantine))
        copy_verified(valid[0], path)
    put(
        m,
        "control/duplicate_repairs/" + expected + ".json",
        {
            "relative": relative,
            "sha256": expected,
            "source": str(valid[0]),
            "status": "PASS",
            "manifest_sha256": MANIFEST_SHA,
        },
    )


def save_progress(m: dict[str, Any], run: str, payload: Any, reason: str) -> None:
    save(
        m,
        run,
        payload,
        {"progress_reason": reason, "partial_steps": len(payload["partial"])},
        progress=True,
    )


def progress_latest(m: dict[str, Any], run: str) -> dict[str, Any] | None:
    files = list((roots(m)[0] / f"runs/{run}/progress").glob("*.json"))
    committed = latest(m, run)
    candidates = []
    for file in files:
        row = read(file)
        if committed is not None and row["updates"] == committed["updates"]:
            candidates.append(get(m, f"runs/{run}/progress/{file.name}"))
    return max(candidates, key=lambda v: v["at"]) if candidates else None


def domain_checks(m: dict[str, Any], resume: dict[str, Any], evidence: Any) -> dict[str, bool]:
    """Validate bound evidence and deserialize every active resume state; never fill constants."""

    for name, fingerprint in evidence["qualification_files"].items():
        checked(ROOT / name, fingerprint)
        if read(ROOT / name).get("status") != "PASS":
            raise ValueError("qualification result not PASS")
    complete = True
    for run, cursor in resume["cursor"].items():
        receipt = latest(m, run)
        if receipt is not None:
            state = load(m, receipt)
            complete &= (
                state["updates"] == cursor["updates"] == receipt["updates"]
                and len(state["workers"]) == 2
                and state["next_episode"] >= 4
                and all(k in state for k in ("random", "numpy", "torch", "cuda"))
            )
            for worker_state in state["workers"]:
                if len(worker_state["lanes"]) != 2:
                    raise ValueError("missing active environments")
                for lane in worker_state["lanes"]:
                    recovered = Lane.restore(Path(m["expert_backup"]), lane)
                    if recovered.frame()["input_contract"] != INPUT_CONTRACT:
                        raise ValueError("recovered observation identity mismatch")
            del state
    # Native scope for previous task commands is supplied by the controller, not guessed.
    closed = [read(ROOT / p) for p in evidence["closed_receipts"]]
    stopped = bool(closed) and all(v.get("all_job_processes_exited") is True for v in closed)
    checks = {
        "inputs_verified": verify(Path(m["experts"])) is not None,
        "complete_state_verified": bool(complete),
        "source_compatible": evidence["revision_sha256"] == m["revision_sha256"],
        "counters_verified": all(v["updates"] >= 0 for v in resume["cursor"].values()),
        "no_duplicate_work": bool(complete),
        "processes_stopped": stopped,
        "regression": bool(evidence["qualification_files"]),
        "full_required_checks": evidence.get("status") == "PASS" and bool(complete),
        "scientific_semantics_unchanged": evidence["input_contract"] == INPUT_CONTRACT,
    }
    if not all(checks.values()):
        raise ValueError(f"domain restoration checks failed: {checks}")
    return checks


def load(m: dict[str, Any], receipt: dict[str, Any], backup: bool = False) -> Any:
    root = roots(m)[int(backup)]
    checked(root / receipt["checkpoint"], receipt["checkpoint_sha256"])
    with gzip.open(root / receipt["checkpoint"], "rb") as stream:
        payload = torch.load(stream, map_location="cpu", weights_only=False)
    if (
        payload["manifest_sha256"] != MANIFEST_SHA
        or payload.get("revision_sha256") != m["revision_sha256"]
        or payload["state"].get("input_contract") != INPUT_CONTRACT
        or payload["state"].get("contract") != CONTRACT
    ):
        raise ValueError("checkpoint belongs to different protocol")
    return payload["state"]


def training(m: dict[str, Any], run: str, units: int, run_seed_override: int | None = None) -> None:
    startup = time.perf_counter()
    kind = run[0]
    run_seed = seed("initialization", "pilot" if "pilot" in run else "formal", run.split("_")[-1])
    if run_seed_override is not None:
        if not m.get("domain_namespace", "").startswith("qualification/"):
            raise ValueError("engineering seed override is forbidden in production")
        run_seed = run_seed_override
    receipt = latest(m, run)
    if receipt is not None and receipt["updates"] == units:
        return
    saved = (
        None if receipt is None else load(m, receipt, backup=m.get("prefer_backup_resume", False))
    )
    pending = progress_latest(m, run)
    if pending is not None and (receipt is None or pending["updates"] >= receipt["updates"]):
        saved = load(m, pending, backup=m.get("prefer_backup_resume", False))
    assets = m["expert_backup"] if m.get("prefer_backup_resume", False) else m["experts"]
    trainer = Trainer(kind, run_seed, Path(assets), saved=saved)
    del saved
    gc.collect()

    def progress(payload: Any, reason: str) -> None:
        save_progress(m, run, payload, reason)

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
        startup_seconds = time.perf_counter() - startup
        put(
            m,
            f"runs/{run}/lifecycle/startup_{uuid.uuid4().hex}.json",
            {
                "seconds": startup_seconds,
                "resumed_updates": trainer.updates,
                "initialization_amortization_units": units,
            },
        )
        while trainer.updates < units:
            context(
                "qualification"
                if m.get("domain_namespace", "").startswith("qualification/")
                else "compute"
            )
            cutoff = min(
                m["window"]["compute_end"],
                float(os.environ.get("NIGHT_DEADLINE", m["window"]["compute_end"])),
            )
            if time.time() + 720 >= cutoff:
                raise TimeoutError("training unit plus reclaim margin cannot fit")
            lease = Deadline(cutoff - 120, 600)
            started = time.perf_counter()
            metrics = trainer.unit(lease, progress=progress)
            snapshot = trainer.snapshot()
            receipt = commit_once(m, run, snapshot, metrics)
            elapsed = time.perf_counter() - started
            put(
                m,
                f"runs/{run}/timing/{trainer.updates:04}.json",
                {
                    "seconds": elapsed,
                    "seconds_with_startup_amortization": elapsed + startup_seconds / units,
                    "receipt_sha256": sha(
                        roots(m)[0] / f"runs/{run}/receipts/{trainer.updates:04}.json"
                    ),
                },
            )
            del snapshot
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
        gc.collect()


def evaluate(m: dict[str, Any], run: str, split: str, checkpoint_run: str | None = None) -> None:
    evaluation_start = time.perf_counter()
    qualification_tables = m.get("qualification_evaluation_tables")
    if qualification_tables is not None and (
        not m.get("domain_namespace", "").startswith("qualification/") or split != "qualification"
    ):
        raise ValueError("qualification evaluation subset is forbidden in production")
    configure()
    model = None
    if checkpoint_run is not None:
        receipt = latest(m, checkpoint_run)
        if receipt is None:
            raise ValueError("missing final model")
        payload = load(m, receipt)
        model = ActorCritic(checkpoint_run[0]).to("cuda").eval()
        model.load_state_dict(payload["model"], strict=True)
        del payload
        gc.collect()
    count = 12 if split == "dev" else 24
    tables = [f"T{i}" for i in range(1, 7)] + ([] if split == "dev" else ["pressure"])
    if qualification_tables is not None:
        tables, count = qualification_tables, 1
    startup_seconds = time.perf_counter() - evaluation_start
    resources = Resources("cuda" if model is not None else "cpu")
    for table in tables:
        for index in range(count):
            key = f"eval/{run}/{table}/{index:02}.json"
            if evaluated(m, key) is not None:
                continue
            context("qualification" if qualification_tables is not None else "compute")
            cutoff = min(
                m["window"]["compute_end"],
                float(os.environ.get("NIGHT_DEADLINE", m["window"]["compute_end"])),
            )
            if time.time() + 420 >= cutoff:
                raise TimeoutError("evaluation seed block plus reclaim cannot fit")
            lease = Deadline(cutoff - 120, 300)
            games = []
            start = time.perf_counter()
            for seat in range(4):
                specification = evaluation_episode(split, table, index, seat)
                lane = Lane(Path(m["experts"]), specification, run if model is None else None)
                focal = lane.focal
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
                "seconds_with_startup_amortization": time.perf_counter()
                - start
                + startup_seconds / (len(tables) * count),
                "resources": resources.check(),
            }
            put(m, key, row)
            elapsed = time.perf_counter() - start
            if elapsed + startup_seconds / (len(tables) * count) > 300:
                raise TimeoutError("evaluation block with startup and save exceeds 300 seconds")
            put(
                m,
                key.replace("eval/", "eval_timing/"),
                {
                    "seconds": elapsed,
                    "seconds_with_startup_amortization": elapsed
                    + startup_seconds / (len(tables) * count),
                    "evaluation_sha256": sha(roots(m)[0] / key),
                },
            )
            lease.check()
            print(json.dumps({"eval": key, "seconds": row["seconds"]}), flush=True)


def budget(m: dict[str, Any]) -> dict[str, Any]:
    unit_times = []
    for run in ("A_pilot_0", "B_pilot_0"):
        receipt = latest(m, run)
        if receipt is None or receipt["updates"] != 64:
            raise ValueError("pilot endpoint incomplete")
        values = [read(p) for p in (roots(m)[0] / f"runs/{run}/timing").glob("*.json")]
        unit_times.append(max(v["seconds_with_startup_amortization"] for v in values))
    evaluation = []
    for run in ("A_pilot_0", "B_pilot_0"):
        rows = list((roots(m)[0] / f"eval_timing/{run}").rglob("*.json"))
        if len(rows) != 72:
            raise ValueError("pilot DEV not complete")
        evaluation.extend(read(p)["seconds_with_startup_amortization"] for p in rows)
    qualification_times = Path(m["primary"]) / "qualification/rev03_full02/eval_timing"
    evaluation.extend(
        read(p)["seconds_with_startup_amortization"] for p in qualification_times.rglob("*.json")
    )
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
    from scripts.p2_domain_audit import audit_stage

    audit_stage("pilot", lambda key: evaluated(m, key), lambda run: latest(m, run))
    outcome = get(m, "control/budget_gate.json")
    if outcome is None:
        raise ValueError("missing pilot budget decision")
    if not outcome["enter_formal"]:
        return {"scientific": "FORMAL_NOT_STARTED", "budget_gate": outcome}
    complete_evaluation = audit_stage(
        "summary", lambda key: evaluated(m, key), lambda run: latest(m, run)
    )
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
        "complete_evaluation": complete_evaluation,
    }


def task(m: dict[str, Any], stage: str) -> None:
    if stage == "heartbeat":
        wait = WindowBudget(m["window"]["network_end"])
        while not (CONTROL / "heartbeat_trigger.json").exists():
            wait.check()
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
    elif stage == "budget":
        from scripts.p2_domain_audit import audit_stage

        audit_stage("pilot", lambda key: evaluated(m, key), lambda run: latest(m, run))
        if get(m, "control/budget_gate.json") is None:
            put(m, "control/budget_gate.json", budget(m))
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
            pointer = (
                CONTROL
                / "revision03/domain_state"
                / m.get("domain_namespace", "production")
                / f"runs/{run}/receipts/{receipt['updates']:04}.json"
            )
            if read(pointer)["sha256"] != sha(
                roots(m)[0] / f"runs/{run}/receipts/{receipt['updates']:04}.json"
            ):
                raise ValueError("committed local index mismatch")
            artifacts[pointer.relative_to(ROOT).as_posix()] = sha(pointer)
    return {"artifacts": artifacts, "cursor": cursors}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "role",
        choices=("task", "restore", "validate", "diagnose", "repair", "qualify", "qualify_eval"),
    )
    args = parser.parse_args()
    m = context(
        "qualification"
        if args.role in {"qualify", "qualify_eval"}
        else "compute"
        if args.role == "task"
        else "write"
    )
    os.environ["P2_SCOPE_PID"] = str(os.getpid())
    row = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
        "stage": os.environ["NIGHT_STAGE"],
    }
    if args.role == "qualify_eval":
        name = os.environ["NIGHT_STAGE"]
        if name not in {"qualification_eval_a", "qualification_eval_b", "qualification_eval_e6"}:
            raise ValueError("unknown evaluation qualification fixture")
        run = name.split("_")[-1].upper()
        mq = {
            **m,
            "domain_namespace": "qualification/rev03_full02",
            "primary": str(Path(m["primary"]) / "qualification/rev03_full02"),
            "backup": str(Path(m["backup"]) / "qualification/rev03_full02"),
            "qualification_evaluation_tables": ["pressure", "T6"],
        }
        evaluate(mq, run, "qualification", run if run in {"A", "B"} else None)
        blocks = [evaluated(mq, f"eval/{run}/{t}/00.json") for t in ("pressure", "T6")]
        if not all(
            len(b["games"]) == 4 and all(g["replay_verified"] for g in b["games"]) for b in blocks
        ):
            raise ValueError("evaluation qualification incomplete")
        row.update(status="COMPLETE", qualification_only=True, run=run, games=8)
    elif args.role == "qualify":
        stage = os.environ["NIGHT_STAGE"]
        if stage not in {f"qualification_{a}_{s}" for a in "ab" for s in ("base", "cold")}:
            raise ValueError("unknown final-entry engineering fixture")
        kind = stage.split("_")[1].upper()
        cold = stage.endswith("_cold")
        mq = {
            **m,
            "domain_namespace": "qualification/final_entry03",
            "primary": str(Path(m["primary"]) / "qualification/final_entry03"),
            "backup": str(Path(m["backup"]) / "qualification/final_entry03"),
            "retain_all_qualification": True,
            "prefer_backup_resume": cold,
        }
        training(
            mq,
            f"{kind}_qualification_0",
            2 if cold else 1,
            run_seed_override=seed("engineering", "rev02_full03", kind),
        )
        receipt = latest(mq, f"{kind}_qualification_0")
        if receipt["updates"] != (2 if cold else 1):
            raise ValueError("final-entry engineering cursor mismatch")
        if cold:
            from scripts.qualify_expert_pool_p2 import equal

            reference = {
                **m,
                "primary": str(Path(m["primary"]) / "qualification/rev03_full02"),
                "backup": str(Path(m["backup"]) / "qualification/rev03_full02"),
            }
            expected = load(
                reference,
                read(Path(reference["backup"]) / f"runs/{kind}/receipts/0002.json"),
                backup=True,
            )
            equal(load(mq, receipt, backup=True), expected)
        row.update(
            status="COMPLETE",
            qualification_only=True,
            run=f"{kind}_qualification_0",
            updates=receipt["updates"],
            checkpoint_sha256=receipt["checkpoint_sha256"],
            full_state_matches_reference=cold,
        )
    elif args.role == "task":
        admission = read(CONTROL / "production_admission.json")
        checked(CONTROL / "execution.json", admission["execution_sha256"])
        if (
            admission.get("status") != "PASS"
            or admission["revision_sha256"] != m["revision_sha256"]
        ):
            raise RuntimeError("P2 production admission not verified")
        row["restored_from"], _ = consume_resume(ROOT)
        task(m, os.environ["NIGHT_STAGE"])
        row["status"] = "COMPLETE"
    elif args.role in ("restore", "validate"):
        row["resume"] = restore(m)
        evidence = read(CONTROL / "production_admission.json")
        checked(CONTROL / "execution.json", evidence["execution_sha256"])
        row["checks"] = domain_checks(m, row["resume"], evidence)
        if args.role == "validate":
            from scripts.p2_domain_audit import audit_stage

            stage = os.environ["NIGHT_STAGE"]
            if stage in {"pilot", "formal", "test", "summary"}:
                row["domain_audit"] = audit_stage(
                    stage, lambda key: evaluated(m, key), lambda run: latest(m, run)
                )
            if stage == "pilot" and any(
                latest(m, f"{arm}_pilot_0")["updates"] != 64 for arm in "AB"
            ):
                raise ValueError("incomplete pilot")
            if stage == "summary" and get(m, "control/scientific_summary.json") is None:
                raise ValueError("missing scientific summary")
            if stage == "budget" and get(m, "control/budget_gate.json") is None:
                raise ValueError("missing formal budget gate")
    else:
        if time.time() >= m["window"]["network_end"]:
            raise TimeoutError("P2 new repair/request cutoff reached")
        directory = CONTROL / "agent_requests" / row["token"]
        publish(directory / "request.json", {**row, "role": args.role, "at": time.time()})
        wait = WindowBudget(m["window"]["network_end"])
        while not (directory / "response.json").exists():
            wait.check()
            time.sleep(1)
        row.update(read(directory / "response.json"))
    publish(Path(os.environ["NIGHT_RECEIPT"]), row)
    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
