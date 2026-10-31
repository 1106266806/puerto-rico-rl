"""Actual P2 two-worker update/save/cold-recovery qualification entry."""

from __future__ import annotations

import argparse
import dataclasses
import enum
import gc
import json
import os
import pickle
import random
import sys
import time
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

import numpy as np  # noqa: E402
import torch  # noqa: E402
from experiment_ops.core import Deadline, publish, read  # noqa: E402

from puerto_rico.rl.expert_pool_p2 import seed  # noqa: E402
from puerto_rico.rl.expert_pool_p2_train import Trainer  # noqa: E402
from scripts.expert_pool_p2 import (  # noqa: E402
    CONTROL,
    context,
    latest,
    load,
    progress_latest,
    save,
    save_progress,
)


def equal(left: Any, right: Any, path: str = "state") -> None:
    assert type(left) is type(right), path
    if isinstance(left, bytes) and path.endswith("/env"):
        equal(pickle.loads(left), pickle.loads(right), path + "/decoded")
    elif isinstance(left, bytes) and ("/bots/" in path or path.endswith("/focal")):
        equal(
            pickle.loads(zlib.decompress(left)),
            pickle.loads(zlib.decompress(right)),
            path + "/decoded",
        )
    elif isinstance(left, random.Random):
        equal(left.getstate(), right.getstate(), path + "/rng")
    elif isinstance(left, enum.Enum):
        assert left == right, path
    elif dataclasses.is_dataclass(left):
        for field in dataclasses.fields(left):
            equal(getattr(left, field.name), getattr(right, field.name), path + "/" + field.name)
    elif isinstance(left, torch.Tensor):
        torch.testing.assert_close(left, right, atol=1e-5, rtol=1e-5, msg=path)
    elif isinstance(left, np.ndarray):
        if left.dtype.kind in "f":
            np.testing.assert_allclose(left, right, atol=1e-5, rtol=1e-5, err_msg=path)
        else:
            np.testing.assert_array_equal(left, right, err_msg=path)
    elif isinstance(left, dict):
        assert left.keys() == right.keys(), path
        for key in left:
            equal(left[key], right[key], path + f"/{key}")
    elif isinstance(left, (tuple, list)):
        assert len(left) == len(right), path
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            equal(a, b, path + f"/{i}")
    elif hasattr(left, "__dict__"):
        equal(vars(left), vars(right), path + "/fields")
    else:
        assert left == right, path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=("probe", "base", "cold"))
    p.add_argument("kind", choices=("A", "B"))
    p.add_argument("session")
    p.add_argument("--seed-session", default="rev02_full03")
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    m = context("qualification")
    os.environ["P2_SCOPE_PID"] = str(os.getpid())
    run_seed = seed("engineering", args.seed_session, args.kind)
    mq = {
        **m,
        "domain_namespace": "qualification/" + args.session,
        "retain_all_qualification": True,
        "primary": str(Path(m["primary"]) / "qualification" / args.session),
        "backup": str(Path(m["backup"]) / "qualification" / args.session),
    }
    directory = CONTROL / "qualification" / args.session
    directory.mkdir(parents=True, exist_ok=True)
    run = args.kind
    if args.phase == "cold":
        endpoint = latest(mq, run)["updates"]
        if endpoint < 2:
            raise ValueError("two consecutive complete qualification units not available")
        previous = endpoint - 1
        original = read(Path(mq["backup"]) / f"runs/{run}/receipts/{previous:04}.json")
        saved = load(mq, original, backup=True)
        trainer = Trainer(args.kind, run_seed, Path(m["expert_backup"]), saved=saved)
        del saved
        gc.collect()

        def compare_rollout(payload: Any, reason: str) -> None:
            if reason != "ROLLOUT_READY":
                return
            candidates = [
                read(p) for p in (Path(mq["backup"]) / f"runs/{run}/progress").glob("*.json")
            ]
            reference = next(
                p
                for p in candidates
                if p["updates"] == previous and p["metrics"]["progress_reason"] == "ROLLOUT_READY"
            )
            expected_rollout = load(mq, reference, backup=True)
            equal(payload["partial"], expected_rollout["partial"], "next_batch")

        try:
            metrics = trainer.unit(
                Deadline(m["window"]["compute_end"] - 120, 600), progress=compare_rollout
            )
            current = trainer.snapshot()
            expected = load(
                mq, read(Path(mq["primary"]) / f"runs/{run}/receipts/{endpoint:04}.json")
            )
            equal(current, expected)
            baseline = read(directory / f"{args.kind}_base_{endpoint - 1}.json")["metrics"]
            assert metrics["trace_sha256"] == baseline["trace_sha256"]
            publish(
                directory / f"{args.kind}_cold.json",
                {
                    "status": "PASS",
                    "metrics": metrics,
                    "all_state_and_next_update_equivalent": True,
                    "trace_sha256": metrics["trace_sha256"],
                    "backup_source_sha256": original["checkpoint_sha256"],
                    "from_update": previous,
                    "to_update": endpoint,
                },
            )
        finally:
            trainer.close()
    else:
        existing = latest(mq, run) if args.phase == "base" else None
        if existing is not None and existing["updates"] != 0 and not args.resume:
            raise ValueError("base qualification already contains updates; do not redispatch")
        source = existing
        if args.resume:
            pending = progress_latest(mq, run)
            if pending is not None:
                source = pending
        initial = None if source is None else load(mq, source, backup=args.resume)
        trainer = Trainer(args.kind, run_seed, Path(m["experts"]), saved=initial)
        del initial
        gc.collect()
        try:
            if args.phase == "probe":
                metrics = trainer.unit(Deadline(m["window"]["compute_end"] - 120, 120), steps=8)
                print(json.dumps(metrics), flush=True)
            else:
                start_update = trainer.updates
                has_partial = bool(trainer.partial)
                # Finish an inherited partial unit, then prove two fresh, full
                # collection/update/save units consecutively in this process.
                target = start_update + (3 if has_partial else 2)
                if existing is None:
                    save(mq, run, trainer.snapshot(), {"initialization": True})
                for index in range(start_update, target):
                    start = time.perf_counter()
                    metrics = trainer.unit(
                        Deadline(m["window"]["compute_end"] - 120, 600),
                        progress=lambda payload, reason: save_progress(mq, run, payload, reason),
                    )
                    save(mq, run, trainer.snapshot(), metrics)
                    seconds = time.perf_counter() - start
                    assert seconds < 600
                    publish(
                        directory / f"{args.kind}_base_{index}.json",
                        {"metrics": metrics, "unit_with_save_seconds": seconds},
                    )
                    print(
                        json.dumps({"kind": args.kind, "unit": index, "seconds": seconds}),
                        flush=True,
                    )
                publish(
                    directory / f"{args.kind}_series_{start_update}_{target}.json",
                    {
                        "status": "PASS",
                        "start_update": start_update,
                        "end_update": target,
                        "inherited_partial_finished": has_partial,
                        "consecutive_full_updates": [target - 1, target],
                        "run_seed": run_seed,
                        "seed_session": args.seed_session,
                        "source_checkpoint_sha256": source["checkpoint_sha256"] if source else None,
                    },
                )
        finally:
            trainer.close()


if __name__ == "__main__":
    main()
