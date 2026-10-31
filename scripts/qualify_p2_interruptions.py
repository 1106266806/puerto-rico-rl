"""Real cold-process partial-rollout and whole-update-replay equivalence fixtures."""

from __future__ import annotations

import argparse
import gc
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline, publish, read  # noqa: E402

from puerto_rico.rl.expert_pool_p2 import seed  # noqa: E402
from puerto_rico.rl.expert_pool_p2_train import Trainer  # noqa: E402
from scripts.expert_pool_p2 import (  # noqa: E402
    CONTROL,
    context,
    load,
    progress_latest,
    save,
    save_progress,
)
from scripts.qualify_expert_pool_p2 import equal  # noqa: E402


class ControlledStop(RuntimeError):
    """Known fixture stop at an exact consistent barrier or optimizer step."""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("stop", "resume"))
    parser.add_argument("kind", choices=("A", "B"))
    parser.add_argument("session")
    parser.add_argument("location", choices=("collection", "optimization"))
    parser.add_argument("--seed-session", default="rev02_full03")
    args = parser.parse_args()
    m = context("qualification")
    base = {
        **m,
        "primary": str(Path(m["primary"]) / "qualification" / args.session),
        "backup": str(Path(m["backup"]) / "qualification" / args.session),
    }
    interrupted = {
        **base,
        "primary": base["primary"] + "/" + args.location,
        "backup": base["backup"] + "/" + args.location,
        "domain_namespace": f"qualification/{args.session}/{args.location}",
    }
    directory = CONTROL / "qualification" / args.session
    initial = read(Path(base["backup"]) / f"runs/{args.kind}/receipts/0000.json")
    source = initial if args.phase == "stop" else progress_latest(interrupted, args.kind)
    state = load(base if args.phase == "stop" else interrupted, source, backup=True)
    trainer = Trainer(
        args.kind,
        seed("engineering", args.seed_session, args.kind),
        Path(m["expert_backup"]),
        saved=state,
    )
    del state
    gc.collect()
    try:
        if args.phase == "stop":
            save(interrupted, args.kind, trainer.snapshot(), {"fixture_initialization": True})

            def interrupt(location: str, index: int) -> None:
                if location == args.location and index == (137 if location == "collection" else 7):
                    raise ControlledStop("intentional P2 recovery fixture")

            try:
                trainer.unit(
                    Deadline(m["window"]["compute_end"] - 120, 600),
                    progress=lambda payload, reason: save_progress(
                        interrupted, args.kind, payload, reason
                    ),
                    interrupt=interrupt,
                )
            except ControlledStop:
                receipt = progress_latest(interrupted, args.kind)
                publish(
                    directory / f"{args.kind}_{args.location}_stopped.json",
                    {
                        "status": "INJECTED",
                        "checkpoint_sha256": receipt["checkpoint_sha256"],
                        "updates": receipt["updates"],
                        "partial_steps": len(trainer.partial),
                    },
                )
            else:
                raise AssertionError("controlled interruption was not reached")
        else:
            metrics = trainer.unit(Deadline(m["window"]["compute_end"] - 120, 600))
            actual = trainer.snapshot()
            expected = load(
                base,
                read(Path(base["backup"]) / f"runs/{args.kind}/receipts/0001.json"),
                backup=True,
            )
            equal(actual, expected)
            baseline = read(directory / f"{args.kind}_base_0.json")["metrics"]
            assert metrics["trace_sha256"] == baseline["trace_sha256"]
            publish(
                directory / f"{args.kind}_{args.location}_resumed.json",
                {
                    "status": "PASS",
                    "next_trace_equal": True,
                    "full_state_equal": True,
                    "tolerance": {"atol": 1e-5, "rtol": 1e-5},
                    "metrics": metrics,
                },
            )
    finally:
        trainer.close()


if __name__ == "__main__":
    main()
