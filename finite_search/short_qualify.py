"""Run the registered fixed-context search qualification under a native Job."""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within
from experiment_ops.native import controller_lock
from f21_lr_retention.storage import verify
from f21_mixed_repair_continuation.native_bound import run

from finite_search.runtime import arm_resource_watch, resources

PROTOCOL = "F21_SHORT_SEARCH_QUAL_01"
OLD = "F21_FINITE_SEARCH_01/revision01"
ARTIFACTS = Path("D:/PuertoRicoArtifacts")
BACKUP = Path("F:/PuertoRicoArtifactBackup")
DEADLINE = datetime.fromisoformat("2026-11-26T19:20:00+08:00").timestamp()
ATTEMPT_SECONDS = 300
INPUTS = {
    "main/contexts/data.json": "28be931718eebaf13ed73091cb58af7363f100ba3a2dbf4fd1f7336ea42e2ed9",
    "inputs/ppo_config.json": "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437",
    "inputs/s0M.pt": "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
    "inputs/s1M.pt": "7f386ef58341033cbbcd2a08719cb7d22334092ba8d84ddb253a986f5b4ad3d5",
    "inputs/s2M.pt": "69ea691e43e0da612f0c3cd603b4343fc0649ac97b96c978b93becc7dc5f9e4c",
}
CONTEXT_FILE = "main/contexts/data.json"
OLD_BINDING = "8e464a95b39e875f192ec4c2801f9291810ab25361b9a07c8e93b8b143c2d337"
MODELS = ("s0M", "s1M", "s2M")
TIERS = (0, 1, 3)


def _inputs(restore_root: Path) -> None:
    primary, backup = ARTIFACTS / OLD, BACKUP / OLD
    receipt = verify(
        {"primary": str(primary), "backup": str(backup), "binding": OLD_BINDING},
        primary / "main/contexts",
    )
    if (
        receipt["identity"]["key"] != "contexts"
        or receipt["files"].get("data.json") != INPUTS[CONTEXT_FILE]
    ):
        raise ValueError("historical context receipt differs")
    for rel, digest in INPUTS.items():
        a = checked(primary / rel, digest)
        b = checked(backup / rel, digest)
        if os.path.samefile(a, b):
            raise ValueError(f"both input copies alias each other: {rel}")
        copy_verified(b, restore_root / rel)


def _manifest(root: Path, commit: str) -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root, text=True)

    if git("rev-parse", "HEAD").strip() != commit or git("status", "--porcelain", "-uno"):
        raise ValueError("qualification requires its exact, clean local commit")
    branch = git("branch", "--show-current").strip()
    if branch != "codex/midterm-finite-search":
        raise ValueError("qualification requires its dedicated development branch")
    tracked = git("ls-files", "-z").strip("\0").split("\0")
    prefixes = (
        "finite_search/",
        "src/puerto_rico/",
        "experiment_ops/",
        "f21_",
        "ops_reliability/",
        "scripts/",
    )
    files = [p for p in tracked if p.endswith(".py") and p.startswith(prefixes)]
    files.extend(("docs/f21-short-search-qualification.md", "pyproject.toml"))
    return {
        "protocol": PROTOCOL,
        "commit": commit,
        "branch": branch,
        "repository": str(root),
        "primary": str(ARTIFACTS / PROTOCOL),
        "backup": str(BACKUP / PROTOCOL),
        "deadline": DEADLINE,
        "input_sha256": INPUTS,
        "source_sha256": {file: sha(root / file) for file in files},
        "max_workers": 1,
        "torch_threads": 1,
        "training_updates": 0,
        "optimizer_steps": 0,
    }


def _root(
    index: int, data: dict[str, Any], focal: Any, weight: str, lease: Deadline
) -> dict[str, Any]:
    from f21_recheck.science import weight_hash

    from finite_search.public import world
    from finite_search.search import stream
    from finite_search.short import MIN_BATCHES, choose
    from finite_search.work import context_from
    from puerto_rico.core.actions import BuildBuilding, ChooseRole

    context = context_from(data["context"])
    seed = stream(PROTOCOL, "candidate-and-world", index)

    def call(seconds: int, batches: int | None = None) -> Any:
        lease.check()
        started = time.perf_counter()
        env = world(context, stream(PROTOCOL, "root-observation", index))
        observation = env.observe(env.agent_selection)
        return choose(
            context, observation, focal, seed, seconds, started=started, replay_batches=batches
        )

    fixed = call(1, MIN_BATCHES)
    if fixed.replay_key() != call(1, MIN_BATCHES).replay_key():
        raise ValueError("fixed-batch replay differs")

    audited = world(context, stream(PROTOCOL, "audit", index))
    actor = audited.agent_selection
    if audited.state is None or audited.state.pending_decision is None:
        raise ValueError("audited world is missing a root decision")
    decision = audited.state.pending_decision
    original = focal.act(audited.observe(actor), decision, audited.action_mask(actor))
    if original != data["original"]:
        raise ValueError("historical and current greedy policy disagree")

    profiles = {}
    for seconds in TIERS:
        measured = call(seconds)
        replay = call(seconds, measured.complete_batches)
        if measured.replay_key() != replay.replay_key():
            raise ValueError(f"saved timed-search replay differs at {seconds}s")
        if measured.original != original or not context.legal[measured.action]:
            raise ValueError("illegal or baseline-inconsistent selection")
        if seconds and measured.candidates != fixed.candidates:
            raise ValueError("candidate set changed across profiles")
        profiles[str(seconds)] = asdict(measured)

    candidate_names = {}
    for action_id in fixed.candidates:
        action = audited.codec.decode(action_id, audited.state)
        if isinstance(action, ChooseRole):
            label = action.role.value
        elif isinstance(action, BuildBuilding):
            label = action.building.value
        else:
            label = action.action_type.value
        candidate_names[str(action_id)] = label
    if weight_hash(focal.model) != weight:
        raise ValueError("frozen model changed during qualification")
    return {
        "index": index,
        "model": data["model"],
        "table": data["table"],
        "stratum": data["cell"],
        "round": context.visible["round"],
        "search_seed": str(seed),
        "legal_actions": sum(context.legal),
        "candidate_names": candidate_names,
        "fixed": asdict(fixed),
        "profiles": profiles,
        "weight_hash": weight,
        "integrity": "PASS",
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    strata = sorted({row["stratum"] for row in rows})
    profiles = {}
    for seconds in TIERS:
        results = [row["profiles"][str(seconds)] for row in rows]
        latencies = sorted(result["elapsed"] for result in results)
        p95 = latencies[math.ceil(0.95 * len(latencies)) - 1]
        effective = sum(result["complete_batches"] >= 2 for result in results)
        original = sum(result["action"] == result["original"] for result in results)
        integrity = len(results) == 24 and all(row["integrity"] == "PASS" for row in rows)
        profiles[str(seconds)] = {
            "roots": len(results),
            "effective": effective,
            "fallback": sum(result["fallback"] is not None for result in results),
            "changed_actions": len(results) - original,
            "complete_batches": sum(result["complete_batches"] for result in results),
            "discarded_rollouts": sum(result["discarded_rollouts"] for result in results),
            "interrupted_roots": sum(result["interrupted_rollout"] for result in results),
            "p95_seconds": p95,
            "max_seconds": latencies[-1],
            "coverage_by_stratum": {
                stratum: {
                    "roots": sum(row["stratum"] == stratum for row in rows),
                    "effective": sum(
                        row["stratum"] == stratum and result["complete_batches"] >= 2
                        for row, result in zip(rows, results, strict=True)
                    ),
                }
                for stratum in strata
            }
            if seconds
            else {},
            "qualified": integrity
            and (original == 24 if seconds == 0 else effective >= 23 and p95 <= seconds),
        }
    eligible = [seconds for seconds in TIERS[1:] if profiles[str(seconds)]["qualified"]]
    return {
        "profiles": profiles,
        "fastest_qualified_search_seconds": min(eligible) if eligible else None,
        "training_updates": 0,
        "optimizer_steps": 0,
        "new_full_games": 0,
    }


def _worker(manifest: Path, fingerprint: str, cutoff: float) -> None:
    from f21_recheck.science import policy, weight_hash

    import puerto_rico
    from finite_search.short import GAMMA
    from finite_search.work import existing, transaction

    m = read(checked(manifest, fingerprint))
    root = Path(m["repository"])
    if m["protocol"] != PROTOCOL or m["input_sha256"] != INPUTS or m["deadline"] != DEADLINE:
        raise ValueError("qualification manifest differs from the registered identity")
    if not Path(puerto_rico.__file__).resolve().is_relative_to(root / "src"):
        raise ValueError("the interpreter resolved the project outside the bound worktree")
    for name, digest in m["source_sha256"].items():
        checked(within(root, name), digest)
    restore = Path(m["primary"]) / "restored"
    for name, digest in INPUTS.items():
        checked(restore / name, digest)
    config = read(restore / "inputs/ppo_config.json")
    if (config["reward_type"], config["gamma"]) != ("terminal_rank", GAMMA):
        raise ValueError("critic target or discount differs")
    data = read(restore / CONTEXT_FILE)
    indices = data["performance_indices"]
    if len(data["contexts"]) != 108 or len(indices) != 24 or len(set(indices)) != 24:
        raise ValueError("invalid registered context set")

    lease = Deadline(cutoff - 20, ATTEMPT_SECONDS)
    watchdog = arm_resource_watch(cutoff)
    m["binding"] = fingerprint
    try:
        policies = {name: policy(m, name, input_root=restore / "inputs") for name in MODELS}
        weights = {name: weight_hash(focal.model) for name, focal in policies.items()}
        rows = []
        for index in indices:
            lease.check()
            if resources()["available"] < 6 * 2**30:
                raise RuntimeError("insufficient host reserve for next root")
            key = f"qualification/{index:03d}"
            row = existing(m, key)
            if row is None:
                case = data["contexts"][index]
                name = case["model"]
                row = _root(index, case, policies[name], weights[name], lease)
                transaction(m, key, row, lease)
            rows.append(row)
            print(f"Verified root {index:03d} ({len(rows)}/24)", flush=True)
        summary = summarize(rows)
        old_summary = existing(m, "summary")
        if old_summary is None:
            transaction(m, "summary", summary, lease)
        elif old_summary != summary:
            raise ValueError("summary differs from the committed rows")
        print(summary)
    finally:
        watchdog.set()


def _launch(commit: str) -> None:
    root = Path(__file__).resolve().parents[1]
    plan = _manifest(root, commit)
    cutoff = min(time.time() + ATTEMPT_SECONDS, DEADLINE)
    if cutoff - time.time() < 60 or resources()["available"] < 9 * 2**30:
        raise RuntimeError("insufficient deadline or host RAM reserve for qualification")
    for drive in ("C:/", "D:/", "F:/"):
        if shutil.disk_usage(drive).free < 10 * 2**30:
            raise RuntimeError(f"insufficient disk reserve: {drive}")
    primary, backup = Path(plan["primary"]), Path(plan["backup"])
    with controller_lock(primary / "control"):
        manifest = primary / "control/manifest.json"
        publish(manifest, plan)
        fingerprint = copy_verified(manifest, backup / "control/manifest.json")
        _inputs(primary / "restored")
        os.environ["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
        result = run(
            [
                sys.executable,
                "-B",
                "-m",
                "finite_search.short_qualify",
                "--worker",
                str(manifest),
                fingerprint,
                str(cutoff),
            ],
            root,
            primary / "native",
            cutoff,
            ATTEMPT_SECONDS,
        )
        record = primary / "control" / (Path(result["directory"]).name + ".json")
        publish(record, result)
        copy_verified(record, backup / "control" / record.name)
        print(result)
        if result["exit_code"] != 0:
            raise RuntimeError(f"qualification worker failed: {result['directory']}")
        print(read(primary / "main/summary/data.json"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--commit")
    mode.add_argument("--worker", nargs=3, metavar=("MANIFEST", "SHA256", "CUTOFF"))
    args = parser.parse_args()
    if args.worker:
        _worker(Path(args.worker[0]), args.worker[1], float(args.worker[2]))
    else:
        _launch(args.commit)


if __name__ == "__main__":
    main()
