"""Actual P2 two-worker update/save/cold-recovery qualification entry."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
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
from scripts.expert_pool_p2 import CONTROL, context, load, save  # noqa: E402


def equal(left: Any, right: Any, path: str = "state") -> None:
    if isinstance(left, torch.Tensor):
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
    else:
        assert left == right, path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=("probe", "base", "cold"))
    p.add_argument("kind", choices=("A", "B"))
    p.add_argument("session")
    args = p.parse_args()
    if (CONTROL / "scientific_review_required.json").exists():
        raise RuntimeError(
            "P2 numerical review pending; optimization qualification is not authorized"
        )
    m = context()
    os.environ["P2_SCOPE_PID"] = str(os.getpid())
    run_seed = seed("engineering", args.session, args.kind)
    mq = {
        **m,
        "primary": str(Path(m["primary"]) / "qualification" / args.session),
        "backup": str(Path(m["backup"]) / "qualification" / args.session),
    }
    directory = CONTROL / "qualification" / args.session
    directory.mkdir(parents=True, exist_ok=True)
    run = args.kind
    if args.phase == "cold":
        original = read(Path(mq["backup"]) / f"runs/{run}/receipts/0001.json")
        saved = load(mq, original, backup=True)
        trainer = Trainer(args.kind, run_seed, Path(m["expert_backup"]), saved=saved)
        try:
            metrics = trainer.unit(Deadline(m["window"]["compute_end"] - 120, 600))
            current = trainer.snapshot()
            expected = load(mq, read(Path(mq["primary"]) / f"runs/{run}/receipts/0002.json"))
            equal(current, expected)
            publish(
                directory / f"{args.kind}_cold.json",
                {
                    "status": "PASS",
                    "metrics": metrics,
                    "all_state_and_next_update_equivalent": True,
                    "backup_source_sha256": original["checkpoint_sha256"],
                },
            )
        finally:
            trainer.close()
    else:
        trainer = Trainer(args.kind, run_seed, Path(m["experts"]))
        try:
            if args.phase == "probe":
                metrics = trainer.unit(Deadline(m["window"]["compute_end"] - 120, 120), steps=8)
                print(json.dumps(metrics), flush=True)
            else:
                save(mq, run, trainer.snapshot(), {"initialization": True})
                for index in range(2):
                    start = time.perf_counter()
                    metrics = trainer.unit(Deadline(m["window"]["compute_end"] - 120, 600))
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
        finally:
            trainer.close()


if __name__ == "__main__":
    main()
