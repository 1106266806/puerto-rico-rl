"""Native-bounded, resumable paired development games for the qualified search."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from dataclasses import asdict, dataclass
from itertools import permutations, product
from pathlib import Path
from statistics import mean
from typing import Any

from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within
from experiment_ops.native import controller_lock
from f21_lr_retention.protocol import digest
from f21_lr_retention.storage import commit, verify
from f21_mixed_repair_continuation.native_bound import run

from finite_search.runtime import arm_resource_watch, resources
from finite_search.short_qualify import (
    ARTIFACTS,
    BACKUP,
    DEADLINE,
    INPUTS,
    MODELS,
    _inputs,
    _manifest,
)

PROTOCOL = "F21_SHORT_SEARCH_DEV_01"
QUALIFICATION = "F21_SHORT_SEARCH_QUAL_01"
QUAL_HASHES = {
    "control/manifest.json": "5479a7fb06ae432809b2c728e259eedcd9b5a6ca3bdd4b7ff65d899bc642bbcd",
    "main/summary/data.json": "7a8dda20f19ba8627681cc72f02e41776dfa1be0d11ea39d83a488d959ffdd41",
    "control/exit_witness.json": "9c06e4865bddd70da19287bf3775f559d641bbcec0acb6fb25fd4ac35e4a6c4e",
}
SEEDS = (43_000_000_000_000, 43_000_000_000_001)
TABLE_NAMES = ("S", "E", "M2")
PROFILE = 3
PAIR_SECONDS = 600
RECLAIM_SECONDS = 30
GIB = 2**30
START_RESERVE = 12 * GIB
RUNTIME_RESERVE = 6 * GIB


@dataclass(frozen=True)
class Case:
    seed_index: int
    model: str
    table: str
    seat: int

    @property
    def key(self) -> str:
        return f"{self.seed_index}_{self.model}_{self.table}_{self.seat}"


CASES = tuple(Case(*args) for args in product(range(len(SEEDS)), MODELS, TABLE_NAMES, range(4)))


def _existing(m: dict[str, Any], key: str) -> dict[str, Any] | None:
    directory = Path(m["primary"]) / "main" / key
    if not (directory / "receipt.json").exists():
        if (directory / "data.json").exists():
            raise RuntimeError(f"uncommitted result needs inspection: {key}")
        return None
    receipt = verify(m, directory)
    if receipt["identity"]["key"] != key:
        raise ValueError(f"invalid receipt key: {key}")
    return read(directory / "data.json")


def _save(m: dict[str, Any], key: str, data: dict[str, Any], lease: Deadline) -> None:
    directory = Path(m["primary"]) / "main" / key
    path = directory / "data.json"
    lease.check()
    publish(path, data)
    commit(m, directory, {path.name: path}, {"key": key}, lease)


def _qualified(root: Path) -> None:
    for name, fingerprint in QUAL_HASHES.items():
        checked(ARTIFACTS / QUALIFICATION / name, fingerprint)
        checked(BACKUP / QUALIFICATION / name, fingerprint)
    prior = read(ARTIFACTS / QUALIFICATION / "control/manifest.json")
    summary = read(ARTIFACTS / QUALIFICATION / "main/summary/data.json")
    witness = read(ARTIFACTS / QUALIFICATION / "control/exit_witness.json")
    if summary["fastest_qualified_search_seconds"] != PROFILE or witness["status"] != "PASS":
        raise ValueError("the prerequisite timing and native-exit checks must pass")
    for name, fingerprint in prior["source_sha256"].items():
        checked(within(root, name), fingerprint)


def _public_summary(result: Any) -> dict[str, Any]:
    data = asdict(result)
    data["candidates"] = list(data["candidates"])
    data["value_sums"] = list(data["value_sums"])
    return data


def _simulate(
    case: Case,
    enabled: bool,
    focal: Any,
    lease: Deadline,
    saved: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from finite_search.public import PublicMemory, SearchContext
    from finite_search.search import stream
    from finite_search.short import choose
    from finite_search.work import ROOT_KINDS, TABLES
    from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
    from puerto_rico.rl.env import PuertoRicoEnv
    from puerto_rico.rl.expert_v4 import expert_bot_for_label

    start = time.perf_counter()
    env = PuertoRicoEnv()
    observation, _ = env.reset(seed=SEEDS[case.seed_index])
    memory = PublicMemory(env.observe_structured(0)) if enabled else None
    labels: tuple[str, ...] = TABLES[case.table]
    if case.table == "M2":
        labels = tuple(permutations(labels))[3 * case.seed_index]
    policies = {case.seat: focal}
    for offset, label in enumerate(labels, 1):
        policies[(case.seat + offset) % 4] = (
            StrategicHeuristicBot() if label == "Strategic" else expert_bot_for_label(label)
        )

    actions: list[list[int]] = []
    searches: list[dict[str, Any]] = []
    next_memory_check = 0.0
    while not env.done:
        lease.check()
        now = time.monotonic()
        if now >= next_memory_check:
            if resources()["available"] < RUNTIME_RESERVE:
                raise RuntimeError("runtime RAM reserve reached; committed games stay available")
            next_memory_check = now + 0.25
        actor = env.agent_selection
        if env.state is None or env.state.pending_decision is None:
            raise ValueError("pair game has no pending engine decision")
        decision = env.state.pending_decision
        mask = tuple(observation["action_mask"].tolist())
        if memory is not None and actor == case.seat and decision.kind.value in ROOT_KINDS:
            started = time.perf_counter()
            context = SearchContext.capture(memory, mask, decision.kind.value)
            search_seed = stream(PROTOCOL, "synthetic-world", case.key, len(actions))
            context_hash = digest(asdict(context))
            saved_root = saved["searches"][len(searches)] if saved is not None else None
            selected = choose(
                context,
                observation,
                focal,
                search_seed,
                PROFILE,
                started=started,
                replay_batches=saved_root["result"]["complete_batches"]
                if saved_root is not None
                else None,
            )
            move = selected.action
            search: dict[str, Any] = {
                "decision_index": len(actions),
                "kind": decision.kind.value,
                "context_sha256": context_hash,
                "result": _public_summary(selected),
            }
            if saved_root is not None:
                for key in ("elapsed", "discarded_rollouts", "interrupted_rollout"):
                    search["result"][key] = saved_root["result"][key]
                if search != saved_root:
                    raise ValueError("saved search action or fixed rollout replay differs")
            searches.append(search)
        else:
            move = policies[actor].act(observation, decision, mask)
        actions.append([actor, move])
        if saved is not None and actions[-1] != saved["actions"][len(actions) - 1]:
            raise ValueError("replay actor or action differs")
        if len(actions) > 100_000:
            raise ValueError("paired game action cap exceeded")
        observation, *_ = env.step(move)
        if memory is not None:
            memory.update(env.observe_structured(0))

    if not env.terminated:
        raise ValueError("paired game did not terminate")
    rank = 1
    for group in env.ranking_groups:
        if case.seat in group:
            break
        rank += len(group)
    else:
        raise ValueError("paired game terminal ranking skipped its focal actor")
    scores = env.final_scores
    result = {
        "case": asdict(case),
        "seed": SEEDS[case.seed_index],
        "clockwise_opponents": list(labels),
        "search_enabled": enabled,
        "rank": rank,
        "first": int(rank == 1),
        "score_margin": scores[case.seat] - max(v for k, v in scores.items() if k != case.seat),
        "scores": {str(k): v for k, v in scores.items()},
        "actions": actions,
        "searches": searches,
        "state_hash": env.replay_id,
        "elapsed": time.perf_counter() - start,
    }
    if saved is not None:
        ignored = {"elapsed", "weight_hash", "replay_elapsed", "replay_exact"}
        if {k: v for k, v in result.items() if k not in ignored} != {
            k: v for k, v in saved.items() if k not in ignored
        }:
            raise ValueError("full game exact replay differs")
    return result


def _pair(m: dict[str, Any], case: Case, lease: Deadline) -> None:
    from f21_recheck.science import policy, weight_hash

    root = Path(m["primary"]) / "restored/inputs"
    focal = policy(m, case.model, input_root=root)
    before = weight_hash(focal.model)
    arms: list[dict[str, Any]] = []
    arm_hashes: list[str] = []
    for enabled in (False, True):
        lease.check()
        key = f"games/{case.key}/{int(enabled)}"
        result = _existing(m, key)
        if result is None:
            if resources()["available"] < RUNTIME_RESERVE:
                raise RuntimeError("host RAM reserve did not admit the next game")
            result = _simulate(case, enabled, focal, lease)
            replay = _simulate(case, enabled, focal, lease, saved=result)
            result.update(replay_exact=True, replay_elapsed=replay["elapsed"], weight_hash=before)
            if weight_hash(focal.model) != before:
                raise ValueError("paired evaluation mutated frozen weights")
            _save(m, key, result, lease)
        if (
            result["case"] != asdict(case)
            or result["search_enabled"] != enabled
            or result["weight_hash"] != before
            or not result["replay_exact"]
        ):
            raise ValueError("committed arm differs from case or verified model")
        arms.append(result)
        arm_hashes.append(sha(Path(m["primary"]) / "main" / key / "data.json"))
    baseline, enhanced = arms
    _save(
        m,
        f"pairs/{case.key}",
        {
            "case": asdict(case),
            "arm_hashes": arm_hashes,
            "rank_gain": baseline["rank"] - enhanced["rank"],
            "score_margin_gain": enhanced["score_margin"] - baseline["score_margin"],
            "first_gain": enhanced["first"] - baseline["first"],
            "elapsed": [row["elapsed"] for row in arms],
            "replay_elapsed": [row["replay_elapsed"] for row in arms],
            "search_decisions": len(enhanced["searches"]),
            "search_fallbacks": sum(
                entry["result"]["fallback"] is not None for entry in enhanced["searches"]
            ),
        },
        lease,
    )


def _summarize(m: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != len(CASES):
        raise ValueError("partial pairs cannot be aggregated as completed DEV")
    latencies: list[float] = []
    for row, case in zip(rows, CASES, strict=True):
        if row["case"] != asdict(case):
            raise ValueError("pair order or identity differs")
        for mode, fingerprint in enumerate(row["arm_hashes"]):
            key = f"games/{case.key}/{mode}"
            arm = _existing(m, key)
            checked(Path(m["primary"]) / "main" / key / "data.json", fingerprint)
            if arm is None:
                raise ValueError(f"verified pair is missing a committed arm: {key}")
            latencies.extend(entry["result"]["elapsed"] for entry in arm["searches"])
    latencies.sort()

    def metrics(subset: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "pairs": len(subset),
            "rank_gain": mean(row["rank_gain"] for row in subset),
            "score_margin_gain": mean(row["score_margin_gain"] for row in subset),
            "first_rate_gain": mean(row["first_gain"] for row in subset),
        }

    return {
        "status": "DESCRIPTIVE_DEV_COMPLETE",
        "games": 2 * len(rows),
        "overall": metrics(rows),
        "by_model": {
            name: metrics([r for r in rows if r["case"]["model"] == name]) for name in MODELS
        },
        "by_table": {
            name: metrics([r for r in rows if r["case"]["table"] == name]) for name in TABLE_NAMES
        },
        "by_seed": {
            str(seed): metrics([r for r in rows if r["case"]["seed_index"] == i])
            for i, seed in enumerate(SEEDS)
        },
        "search_decisions": len(latencies),
        "search_fallbacks": sum(row["search_fallbacks"] for row in rows),
        "search_effective": len(latencies) - sum(row["search_fallbacks"] for row in rows),
        "search_p95_seconds": latencies[(95 * len(latencies) + 99) // 100 - 1],
        "search_max_seconds": latencies[-1],
        "training_updates": 0,
        "optimizer_steps": 0,
    }


def _worker(manifest: Path, fingerprint: str, cutoff: float, ordinal: int) -> None:
    import puerto_rico

    m = read(checked(manifest, fingerprint))
    if (
        m["protocol"] != PROTOCOL
        or m["cases"] != [asdict(case) for case in CASES]
        or m["input_sha256"] != INPUTS
        or m["profile"] != PROFILE
        or m["seeds"] != list(SEEDS)
        or not 0 <= ordinal < len(CASES)
    ):
        raise ValueError("bad paired DEV manifest")
    root = Path(m["repository"])
    if not Path(puerto_rico.__file__).resolve().is_relative_to(root / "src"):
        raise ValueError("the interpreter loaded a different worktree")
    for name, source_hash in m["source_sha256"].items():
        checked(within(root, name), source_hash)
    for name, input_hash in INPUTS.items():
        checked(Path(m["primary"]) / "restored" / name, input_hash)
    m["binding"] = fingerprint
    watchdog = arm_resource_watch(cutoff)
    try:
        _pair(m, CASES[ordinal], Deadline(cutoff - RECLAIM_SECONDS, PAIR_SECONDS))
    finally:
        watchdog.set()


def _launch(git_commit: str, new_pairs: int) -> None:
    root = Path(__file__).resolve().parents[1]
    _qualified(root)
    plan = _manifest(root, git_commit)
    protocol_doc = "docs/f21-short-search-paired-dev.md"
    plan["source_sha256"][protocol_doc] = sha(root / protocol_doc)
    primary, backup = ARTIFACTS / PROTOCOL, BACKUP / PROTOCOL
    plan.update(
        protocol=PROTOCOL,
        primary=str(primary),
        backup=str(backup),
        qualification_hashes=QUAL_HASHES,
        cases=[asdict(case) for case in CASES],
        seeds=SEEDS,
        profile=PROFILE,
        pair_max_seconds=PAIR_SECONDS,
        start_reserve_bytes=START_RESERVE,
        runtime_reserve_bytes=RUNTIME_RESERVE,
    )
    with controller_lock(primary / "control"):
        manifest = primary / "control/manifest.json"
        publish(manifest, plan)
        plan["binding"] = copy_verified(manifest, backup / "control/manifest.json")
        _inputs(primary / "restored")
        if new_pairs == 0:
            print({"manifest": str(manifest), "sha256": plan["binding"], "games_dispatched": 0})
            return
        os.environ["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
        rows = []
        for ordinal, case in enumerate(CASES):
            key = f"pairs/{case.key}"
            pair = _existing(plan, key)
            if pair is None:
                if new_pairs == 0:
                    break
                if (
                    time.time() + PAIR_SECONDS + RECLAIM_SECONDS >= DEADLINE
                    or resources()["available"] < START_RESERVE
                    or any(shutil.disk_usage(d).free < 10 * GIB for d in ("C:/", "D:/", "F:/"))
                ):
                    print("Next pair was not admitted by the safe unit guard.", flush=True)
                    break
                cutoff = time.time() + PAIR_SECONDS
                result = run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "finite_search.short_dev",
                        "--worker",
                        str(manifest),
                        plan["binding"],
                        str(cutoff),
                        str(ordinal),
                    ],
                    root,
                    primary / "native",
                    cutoff,
                    PAIR_SECONDS,
                )
                record = primary / "control" / (Path(result["directory"]).name + ".json")
                publish(record, result)
                copy_verified(record, backup / "control" / record.name)
                if result["exit_code"] != 0:
                    raise RuntimeError(f"paired worker failed: {result['directory']}")
                pair = _existing(plan, key)
                if pair is None:
                    raise RuntimeError(f"worker exited without committed pair: {key}")
                new_pairs -= 1
            rows.append(pair)
            print(
                {"committed_pairs": len(rows), "total_pairs": len(CASES), "last_pair": pair},
                flush=True,
            )

        if len(rows) == len(CASES):
            summary = _summarize(plan, rows)
            old = _existing(plan, "summary")
            if old is None:
                _save(plan, "summary", summary, Deadline(DEADLINE, 60))
            elif old != summary:
                raise ValueError("existing summary conflicts with verified pairs")
            print(summary, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--commit")
    mode.add_argument("--worker", nargs=4, metavar=("MANIFEST", "SHA256", "CUTOFF", "ORDINAL"))
    parser.add_argument(
        "--max-new-pairs", type=int, default=1, help="zero prepares the manifest only"
    )
    args = parser.parse_args()
    if args.worker:
        _worker(Path(args.worker[0]), args.worker[1], float(args.worker[2]), int(args.worker[3]))
    else:
        if not 0 <= args.max_new_pairs <= len(CASES):
            parser.error("invalid max-new-pairs")
        _launch(args.commit, args.max_new_pairs)


if __name__ == "__main__":
    main()
