"""Recheck sealed sprint tables without exposing outcomes during model selection."""

from __future__ import annotations

import argparse
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import sprint_core as core
import sprint_eval as evaluation
import sprint_experts as experts
import sprint_play as play
from full_evolver_audit import audit
from n09_random_evolver import ROOT, UX_COMMIT, require
from sprint_core import store

Record = dict[str, Any]
FILES = evaluation.FILES + ["scripts/full_evolver_audit.py", "scripts/sprint_audit.py"]
_models: dict[tuple[str, str, str], Any] = {}


def init() -> None:
    """Load only the CPU inference and semantic replay stack in each reader."""
    core.setup()
    core.guard(seconds=45)
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)


def verify_table(task: tuple[str, Record, Record, str]) -> Record:
    """Check an original receipt, replay its actions and return a compact summary."""
    root, plan, policy, expected = task
    core.guard(seconds=15)
    game = store.record(f"{root}/{plan['index']:04d}")
    require(game is not None and game["state_hash"] == expected, "missing or changed receipt")
    evaluation.check(game, plan, policy)
    tag = policy["sha"]
    if policy["arm"] == "N":
        # The historical N09 worker saved semantic actions, not the focal micro trace.
        require(tag == "N09_P" and "focal_ids" not in game, "N09 receipt format")
        details = audit(dict(game, arm="A"), plan, tag, "A", {})
    else:
        require(tag != "N09_P" and "focal_ids" in game, "missing focal actions")
        key = (policy["run"], policy["path"], tag)
        if key not in _models:
            _models[key] = play.model_for(policy)
        # Keep the imported auditor's old A, C and rollout special cases disabled.
        with play.features(policy["features"]):
            details = audit(dict(game, arm="model"), plan, tag, "model", {"model": _models[key]})
    require(details["hash"] == expected, "unexpected terminal hash")
    return dict(
        **details,
        spec=plan,
        arm=policy["arm"],
        weights=tag,
        rows=game["rows"],
        win=game["win"],
        scores=game["scores"],
        ranking_groups=game["ranking_groups"],
        state_hash=expected,
        replay_verified=True,
    )


def verify_arm(
    split: str, arm: str, plans: list[Record], pool: ProcessPoolExecutor, workers: int, assets: str
) -> None:
    """Publish an arm only when its full original schedule has been verified."""
    core.guard()
    root = f"{split}/{arm}"
    target = f"audit/{root}"
    source = store.record("identity/" + root)
    done = store.record(root + "/done")
    require(source is not None and done is not None, "incomplete eval arm " + root)
    policy = evaluation.identity(arm, split)
    files = list(dict.fromkeys(core.FILES + evaluation.FILES))
    require(
        source["run"] == core.RUN
        and source["cutoff"] == core.END
        and source["files"] == files
        and source["info"] == dict(policy=policy, plans=plans)
        and done["policy"] == policy
        and policy["arm"] == arm,
        "evaluation source identity",
    )
    hashes = done["hashes"]
    require(len(hashes) == len(plans) == core.COUNTS[split], "incomplete terminal hashes")
    mode = "semantic_only" if arm == "N" else "semantic_and_argmax"
    manifest = dict(source=source["code"], ui=UX_COMMIT, assets=assets, mode=mode, **done)
    code = core.freeze(target, FILES, manifest)
    subprocess.run(
        ["git", "diff", "--quiet", source["code"], code, "--", *files],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
    tasks = [(root, p, policy, digest) for p, digest in zip(plans, hashes, strict=True)]
    games: list[Record] = []
    for i in range(0, len(tasks), 4 * workers):
        core.guard()
        games.extend(pool.map(verify_table, tasks[i : i + 4 * workers], timeout=320))
        print("verified", root, len(games), "/", len(tasks), flush=True)
    require(
        [g["spec"] for g in games] == plans
        and [g["state_hash"] for g in games] == hashes
        and store.record("identity/" + root) == source
        and store.record(root + "/done") == done,
        "evaluation changed during audit",
    )
    store.record(target, dict(**manifest, code=code, n=len(games), games=games))
    print("complete", root, mode, flush=True)


def main() -> None:
    """Run via sprint_core.py audit for the controller lock and native deadline."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True, choices=("dev", "blind"))
    parser.add_argument("--arms", required=True, nargs="+")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "worker count")
    require(
        len(set(args.arms)) == len(args.arms) and all(a.isalnum() for a in args.arms),
        "invalid arm list",
    )
    core.setup()
    core.guard(seconds=60)
    plans = core.schedule()[args.split]
    assets = experts.init()
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init) as pool:
        for arm in args.arms:
            verify_arm(args.split, arm, plans, pool, args.workers, assets)


if __name__ == "__main__":
    main()
