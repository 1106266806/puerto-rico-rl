"""Actual isolated train/evaluation entry, dual-copy commits and cold qualifications."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gc
import gzip
import os
import sys
import time
import uuid
from pathlib import Path

BOOT = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
import torch
from experiment_ops.core import Deadline, checked, copy_verified, io, read, sha

from puerto_rico.rl.expert_pool_credit import (
    TABLES,
    ActorCritic,
    Lane,
    evaluation_episode,
    seed,
)
from puerto_rico.rl.expert_pool_credit_train import Resources, Trainer, configure
from scripts.credit_ops import CONTROL, get, manifest, put
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal


def source_identity():
    import hashlib
    import json

    names = [
        p.relative_to(ROOT).as_posix()
        for p in sorted((ROOT / "src/puerto_rico/rl").glob("expert_pool_credit*.py"))
    ]
    names += ["scripts/credit_work.py", "src/puerto_rico/rl/expert_pool_storage_v2.py"]
    return hashlib.sha256(
        json.dumps({n: sha(ROOT / n) for n in names}, sort_keys=True).encode()
    ).hexdigest()


def load(row, backup=False):
    m = manifest()
    path = Path(m["backup" if backup else "primary"]) / row["checkpoint"]
    checked(path, row["checkpoint_sha256"])
    with gzip.open(io(path), "rb") as stream:
        payload = torch.load(stream, map_location="cpu", weights_only=False)
    if (
        payload["manifest_sha256"] != sha(CONTROL / "manifest.json")
        or payload["source_identity"] != source_identity()
    ):
        raise ValueError("credit checkpoint source identity mismatch")
    return payload["state"]


def latest(run):
    m = manifest()
    paths = sorted(io(Path(m["primary"]) / f"runs/{run}/receipts").glob("*.json"))
    previous = None
    last = None
    for index, path in enumerate(paths):
        row = get(f"runs/{run}/receipts/{path.name}")
        if (
            path.name != f"{index:04}.json"
            or row["updates"] != index
            or row["previous_sha256"] != previous
        ):
            raise ValueError("credit transaction chain gap")
        if row["samples"] != index * 2048 or row["run"] != run:
            raise ValueError("credit sample accounting mismatch")
        previous, last = sha(path), row
    if last:
        for key in ("primary", "backup"):
            checked(Path(m[key]) / last["checkpoint"], last["checkpoint_sha256"])
    return last


def save(run, state, metrics, progress=False):
    m = manifest()
    old = latest(run)
    update = state["updates"]
    if progress:
        if old is None or update != old["updates"]:
            raise ValueError("partial state not based on current commit")
    elif update != (0 if old is None else old["updates"] + 1):
        # Idempotent identical dispatch is accepted; state conflicts never overwrite.
        if old and update == old["updates"] and old["state_fingerprint"] == fingerprint(state):
            return old
        raise ValueError("credit nonconsecutive/conflicting commit")
    relative = f"runs/{run}/checkpoints/{update:04}_{uuid.uuid4().hex}.pt.gz"
    target = io(Path(m["primary"]) / relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    pending = target.with_suffix(".pending")
    with pending.open("xb") as stream:
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0, compresslevel=1) as compressed:
            torch.save(
                dict(
                    manifest_sha256=sha(CONTROL / "manifest.json"),
                    source_identity=source_identity(),
                    state=state,
                ),
                compressed,
            )
        stream.flush()
        os.fsync(stream.fileno())
    os.link(pending, target)
    pending.unlink()
    copy_verified(target, Path(m["backup"]) / relative)
    row = dict(
        run=run,
        updates=update,
        samples=update * 2048,
        group=state["group"],
        checkpoint=relative,
        checkpoint_sha256=sha(target),
        state_fingerprint=fingerprint(state),
        previous_sha256=None
        if old is None
        else sha(Path(m["primary"]) / f"runs/{run}/receipts/{old['updates']:04}.json"),
        metrics=metrics,
        source_identity=source_identity(),
        at=time.time(),
    )
    destination = f"progress/{uuid.uuid4().hex}.json" if progress else f"receipts/{update:04}.json"
    put(f"runs/{run}/{destination}", row)
    return row


def receipt(run, update):
    value = get(f"runs/{run}/receipts/{update:04}.json")
    if value is None:
        raise ValueError("explicit checkpoint missing")
    return value


def train(group, mode, session, location=None, steps=512):
    m = manifest()
    qualification = mode != "train"
    run = f"qualification/{session}/{group}" if qualification else group
    run_seed = seed("qualification" if qualification else "training", "paired")
    start = BOOT
    base_run = run
    expected = None
    if mode in ("cold", "stop", "resume", "logger"):
        expected_update = 1 if mode == "logger" else 3
        expected = (
            load(receipt(base_run, expected_update), backup=True)
            if mode in ("cold", "resume", "logger")
            else None
        )
        if mode == "resume":
            run = base_run + "/" + location
            progress = sorted(io(Path(m["backup"]) / f"runs/{run}/progress").glob("*.json"))
            if len(progress) != 1:
                raise ValueError("ambiguous interrupted checkpoint")
            state = load(read(progress[0]), backup=True)
        else:
            state = load(receipt(base_run, 0 if mode == "logger" else 2), backup=True)
        if mode == "stop":
            run = base_run + "/" + location
            # Independent recovery fixture, with a bound source update2 checkpoint.
            for update in range(3):
                old = receipt(base_run, update)
                fixture = dict(old, run=run)
                fixture["previous_sha256"] = (
                    None
                    if update == 0
                    else sha(Path(m["primary"]) / f"runs/{run}/receipts/{update - 1:04}.json")
                )
                put(f"runs/{run}/receipts/{update:04}.json", fixture)
    else:
        old = latest(run)
        state = load(old, backup=qualification) if old else None
    trainer = Trainer(
        "A",
        run_seed,
        Path(m["expert_backup"] if qualification else m["experts"]),
        saved=state,
        group=group,
        diagnostics=mode != "logger",
    )
    del state
    gc.collect()
    timings = []
    try:
        if latest(run) is None:
            initial = trainer.snapshot()
            save(run, initial, dict(initial=True))
            del initial
        target = 3 if qualification else 64

        def progress(payload, reason):
            if reason == "INTERRUPTED":
                save(run, payload, dict(reason=reason), progress=True)

        def interrupt(phase, index):
            if (
                mode == "stop"
                and phase == location
                and index == (137 if phase == "collection" else 7)
            ):
                raise InterruptedError("intentional credit qualification interruption")

        while trainer.updates < target:
            if time.time() + 720 >= m["window"]["compute_end"]:
                raise TimeoutError("full update plus recovery cannot fit before compute cutoff")
            unit_start = start if not timings else time.perf_counter()
            lease = Deadline(m["window"]["compute_end"] - 120, 600)
            lease.check()
            metrics = trainer.unit(lease, steps=steps, progress=progress, interrupt=interrupt)
            snapshot = trainer.snapshot()
            if mode in ("cold", "resume", "logger"):
                equal(expected, snapshot)
                if (
                    metrics["trace_sha256"]
                    != receipt(base_run, expected_update)["metrics"]["trace_sha256"]
                ):
                    raise ValueError("cold transition trace differs")
                put(
                    f"qualification/{session}/{group}_{mode}_{location or 'full'}.json",
                    dict(
                        status="PASS",
                        source_checkpoint=receipt(base_run, 0 if mode == "logger" else 2)[
                            "checkpoint_sha256"
                        ],
                        next_trace=metrics["trace_sha256"],
                        resources=trainer.resources.check(),
                    ),
                )
                return
            row = save(run, snapshot, metrics)
            del snapshot
            seconds = time.perf_counter() - unit_start
            if seconds > 600:
                raise TimeoutError("complete update exceeds600sec")
            put(
                f"timing/{run}/{trainer.updates:04}.json",
                dict(
                    seconds_with_save=seconds,
                    receipt_sha256=sha(
                        Path(m["primary"]) / f"runs/{run}/receipts/{trainer.updates:04}.json"
                    ),
                    startup_included=not timings,
                    checkpoint_sha256=row["checkpoint_sha256"],
                ),
            )
            timings.append(seconds)
            print(f"COMMITTED {run} {trainer.updates} {seconds:.3f}", flush=True)
    except InterruptedError:
        if mode != "stop":
            raise
        put(
            f"qualification/{session}/{group}_{location}_injected.json",
            dict(
                status="INJECTED",
                updates=trainer.updates,
                partial=len(trainer.partial),
                phase=trainer.phase,
            ),
        )
    finally:
        trainer.close()


def choose(logits, mask, mode, generator):
    masked = logits.masked_fill(~mask, -torch.inf)
    if mode == "argmax":
        return int(masked.argmax())
    return int(torch.multinomial(torch.softmax(masked, -1), 1, generator=generator))


def validate_game(game, spec):
    from experiment_ops.core import encoded

    if encoded(game["spec"]) != encoded(spec) or not game["replay_verified"]:
        raise ValueError("credit eval identity or replay mismatch")
    if sorted(s for group in game["ranking_groups"] for s in group) != list(range(4)):
        raise ValueError("invalid ranking")


def evaluate_game(spec, model, condition, lease, resources):
    import numpy as np

    lane = Lane(Path(manifest()["experts"]), spec, "E6" if condition == "E6" else None)
    generator = torch.Generator(device="cuda").manual_seed(
        seed("eval-focal", spec["table"], spec["episode"], spec["seat"])
    )
    rng = np.random.default_rng(seed("eval-random", spec["table"], spec["episode"], spec["seat"]))
    records = []
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resources.check()
        frame = lane.frame()
        legal = np.flatnonzero(frame["mask"])
        value = entropy = None
        if model is not None:
            with torch.inference_mode():
                logits, v = model(
                    torch.as_tensor(frame["entities"][None], device="cuda"),
                    torch.as_tensor(frame["padding"][None], device="cuda"),
                )
                if not torch.isfinite(logits).all() or not torch.isfinite(v).all():
                    raise FloatingPointError("nonfinite evaluation model")
                mask = torch.as_tensor(frame["mask"], device="cuda")
                dist = torch.distributions.Categorical(
                    logits=logits[0].masked_fill(~mask, -torch.inf)
                )
                value, entropy = float(v[0]), float(dist.entropy())
                action = choose(logits[0], mask, condition.split("_")[-1], generator)
        elif condition == "Random":
            action = int(rng.choice(legal))
        else:
            lane.focal.notify(lane.env.state)
            action = lane.focal.act_env(lane.env)
        reward, done = lane.transition(action)
        records.append(
            dict(
                decision=frame["decision"],
                decision_uid=frame["decision_uid"],
                micro=frame["micro_index"],
                legal=legal.tolist(),
                action=action,
                value=value,
                entropy=entropy,
                reward=reward,
                semantic_commit=lane.last_semantic_commit,
            )
        )
    future = running = following_value = 0.0
    for distance, record in enumerate(reversed(records)):
        b = int(record["semantic_commit"]) if condition.startswith("C1") else 1
        g, l = 0.99**b, 0.95**b
        future = record["reward"] + g * future
        record.update(return_target=future, terminal_distance=distance, gamma_t=g, lambda_t=l)
        if record["value"] is not None:
            delta = record["reward"] + g * following_value - record["value"]
            running = delta + g * l * running
            record["gae"] = running
            following_value = record["value"]
    result = lane.result()
    validate_game(result, spec)
    result["diagnostics"] = dict(records=records, transitions=len(records))
    return result


def evaluate(condition, qualification=False):
    m = manifest()
    configure()
    group = condition.split("_")[0]
    model = None
    source = None
    if condition not in ("Random", "E6"):
        source = receipt(
            f"qualification/full03/{'C0S' if group == 'init' else group}"
            if qualification
            else ("C0S" if group == "init" else group),
            0 if group == "init" else (3 if qualification else 64),
        )
        state = load(source, backup=qualification)
        model = ActorCritic("A").to("cuda").eval()
        model.load_state_dict(state["model"], strict=True)
        del state
        gc.collect()
    resources = Resources("cuda" if model is not None else "cpu")
    first = True
    for table in TABLES:
        for index in range(4):
            unit = f"{condition}/{table}/{index:02}.json"
            prefix = "qualification/evaluation" if qualification else "eval"
            if get(f"{prefix}/{unit}"):
                continue
            start = BOOT if first else time.perf_counter()
            first = False
            if time.time() + 420 >= m["window"]["compute_end"]:
                raise TimeoutError("evaluation cannot fit before cutoff")
            lease = Deadline(m["window"]["compute_end"] - 120, 300)
            games = [
                evaluate_game(
                    evaluation_episode(table, index, seat), model, condition, lease, resources
                )
                for seat in range(4)
            ]
            relative = f"attempts/{prefix}/{condition}/{table}/{index:02}_{uuid.uuid4().hex}.json"
            digest = put(
                relative,
                dict(
                    condition=condition,
                    table=table,
                    index=index,
                    games=games,
                    resources=resources.check(),
                    source=source,
                ),
            )
            seconds = time.perf_counter() - start
            if seconds > 300:
                raise TimeoutError("complete eval block exceeds300sec")
            put(
                f"{prefix}/{unit}",
                dict(
                    payload=relative, sha256=digest, seconds_with_save=time.perf_counter() - start
                ),
            )
            lease.check()
            print(f"EVAL_COMMIT {prefix}/{unit}", flush=True)
            if qualification:
                break


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        choices=["base", "cold", "logger", "stop", "resume", "train", "eval", "eval_qualification"],
    )
    p.add_argument("group")
    p.add_argument("--session", default="full03")
    p.add_argument("--location", choices=["collection", "optimization"])
    a = p.parse_args()
    if a.mode.startswith("eval"):
        evaluate(a.group, a.mode == "eval_qualification")
    else:
        train(a.group, a.mode, a.session, a.location)
