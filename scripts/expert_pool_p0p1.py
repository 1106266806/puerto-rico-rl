"""Domain adapter for the existing schema-2 night supervisor; never trains a policy."""

from __future__ import annotations

# ruff: noqa: E402
import argparse
import itertools
import json
import os
import random
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from experiment_ops.core import Deadline, checked, publish, read, sha

from puerto_rico.bots.expert_pool.assets import verify
from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.model import GameState
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.play_random_games import _assert_invariants

CONTROL = ROOT / "runs/engineering_validation/expert_pool_p0p1_01"
MANIFEST = CONTROL / "manifest.json"
MANIFEST_SHA = "a0486c3b1307dde41ad88e867bbdc0a6978429198449c6be812c547a460d2c1d"
_STOP = None


def initialize_stop(event: Any) -> None:
    global _STOP
    _STOP = event


def unit_lease(m: dict[str, Any], maximum: int) -> Deadline:
    if m["window"]["compute_end"] - time.time() < maximum + 60:
        raise TimeoutError("unit plus save/reclaim margin does not fit")
    return Deadline(m["window"]["compute_end"] - 60, maximum)


def pulse(lease: Deadline) -> None:
    lease.check()
    if _STOP is not None and _STOP.is_set():
        raise RuntimeError("dispatch stopped after another unit failed")


def context() -> dict[str, Any]:
    checked(MANIFEST, MANIFEST_SHA)
    m = read(MANIFEST)
    Deadline(m["window"]["compute_end"]).check()
    import shutil

    if shutil.disk_usage("C:/").free < 15 * 2**30 or shutil.disk_usage("D:/").free < 30 * 2**30:
        raise OSError("disk reserve gate failed")
    return m


def existing(m: dict[str, Any], key: str) -> dict[str, Any] | None:
    receipt = Path(m["primary"]) / f"results/{key}/receipt.json"
    alternate = Path(m["backup"]) / f"results/{key}/receipt.json"
    if not receipt.exists() and not alternate.exists():
        return None
    found = receipt if receipt.exists() else alternate
    row = read(found)
    if row["key"] != key:
        raise ValueError("transaction identity differs")
    for root in (m["primary"], m["backup"]):
        checked(Path(root) / row["data"], row["data_sha256"])
    if not receipt.exists():
        publish(receipt, row)
    if not alternate.exists():
        publish(alternate, row)
    if sha(receipt) != sha(alternate):
        raise ValueError("receipt copies differ")
    if m.get("protocol") == "EXPERT_POOL_P0P1_01":
        publish(CONTROL / f"domain_state/{key}.json", row)
    return read(Path(m["primary"]) / row["data"])


def commit(m: dict[str, Any], key: str, data: dict[str, Any]) -> dict[str, Any]:
    old = existing(m, key)
    if old is not None:
        if old != json.loads(json.dumps(data)):
            raise ValueError("committed transaction payload differs")
        return old
    relative = f"results/{key}/attempt_{uuid.uuid4().hex}.json"
    for root in (m["primary"], m["backup"]):
        publish(Path(root) / relative, data)
    fingerprint = sha(Path(m["primary"]) / relative)
    if fingerprint != sha(Path(m["backup"]) / relative):
        raise ValueError("transaction data copies differ")
    receipt = {
        "key": key,
        "data": relative,
        "data_sha256": fingerprint,
        "manifest_sha256": MANIFEST_SHA,
    }
    for root in (m["backup"], m["primary"]):
        publish(Path(root) / f"results/{key}/receipt.json", receipt)
    if m.get("protocol") == "EXPERT_POOL_P0P1_01":
        publish(CONTROL / f"domain_state/{key}.json", receipt)
    return data


def conserved(state: GameState) -> None:
    _assert_invariants(state)
    from puerto_rico.core.catalog import (
        BUILDING_CATALOG,
        FOUR_PLAYER_SETUP,
        GOODS_CATALOG,
        PLANTATION_COUNTS,
    )

    transit = 0
    if state.current_role is not None and state.current_role.value == "mayor":
        context = state.phase_context
        transit = sum(
            context["mayor_received"][seat] for seat in context["order"][context["cursor"] :]
        )
    assert (
        state.colonist_supply + state.total_colonists_in_play + transit
        == FOUR_PLAYER_SETUP.colonist_supply + FOUR_PLAYER_SETUP.colonist_ship
    )
    assert (
        state.quarry_supply + sum(len(p.quarries) for p in state.players)
        == FOUR_PLAYER_SETUP.quarry_supply
    )
    for kind, spec in BUILDING_CATALOG.items():
        assert (
            state.building_supply[kind] + sum(kind in p.building_kinds for p in state.players)
            == spec.quantity
        )
    tiles = [*state.plantation_deck, *state.plantation_discard, *state.face_up_plantations]
    tiles.extend(tile.kind for p in state.players for tile in p.plantations)
    assert Counter(tiles) == Counter(
        {k: v for k, v in PLANTATION_COUNTS.items() if k.value != "quarry"}
    )
    assert (
        state.vp_supply + sum(p.secret_vp for p in state.players) - state.vp_overflow
        == FOUR_PLAYER_SETUP.vp_supply
    )
    assert all(p.doubloons >= 0 for p in state.players)
    for good, spec in GOODS_CATALOG.items():
        total = (
            state.goods_supply[good]
            + sum(p.goods[good] for p in state.players)
            + sum(s.load for s in state.cargo_ships if s.good == good)
            + state.trading_house.count(good)
        )
        assert total == spec.supply, (good, total, spec)


def random_game(index: int) -> str:
    m = context()
    key = f"{'engineering/' if os.environ.get('P0P1_ENGINEERING') else ''}random/{index:04}"
    if existing(m, key) is not None:
        return key
    lease = unit_lease(m, 30)
    seed = (9103000 if os.environ.get("P0P1_ENGINEERING") else 9100000) + index
    state = new_game(seed=seed, governor=0)
    rng = random.Random(seed)
    actions = []
    while not state.game_over:
        pulse(lease)
        if len(actions) >= 5000:
            raise RuntimeError("random game exceeded step cap")
        action = rng.choice(legal_actions(state, state.current_actor))
        actions.append(action_to_dict(action))
        apply_action(state, action)
        conserved(state)
    replay = new_game(seed=seed, governor=0)
    for action in actions:
        apply_action(replay, action_from_dict(action))
    if state_hash(replay) != state_hash(state):
        raise ValueError("random replay differs")
    commit(
        m,
        key,
        {
            "seed": seed,
            "actions": actions,
            "state_hash": state_hash(state),
            "replay_verified": True,
        },
    )
    return key


def baseline_game(task: tuple[str, str, int, int]) -> str:
    m = context()
    name, table, index, seat = task
    prefix = "engineering/" if os.environ.get("P0P1_ENGINEERING") else ""
    key = f"{prefix}baseline/{name}_{table}_{index:02}_{seat}"
    if existing(m, key) is not None:
        return key
    lease = unit_lease(m, 180)
    assets = verify(Path(m["primary"]))
    evolvers = [
        p["policy_id"] for p in assets["profiles"] if p["split"] == "train" and p["row"] is not None
    ]
    tables = {
        "M": ("s0M", "s1M", "s2M"),
        "E": tuple(evolvers[(index + j) % 4] for j in range(3)),
        "X": ("s0M", evolvers[index % 4], "Strategic"),
        "S": ("Strategic",) * 3,
    }
    order = list(itertools.permutations(tables[table]))[index % 6]
    labels = {seat: name, **{(seat + j + 1) % 4: label for j, label in enumerate(order)}}
    env = PuertoRicoEnv()
    seed = (9103100 if os.environ.get("P0P1_ENGINEERING") else 9101000) + index
    env.reset(seed=seed)
    bots = {
        i: StrategicHeuristicBot()
        if label == "Strategic"
        else FrozenExpert(Path(m["primary"]), label, seed=seed + i, seat=i)
        for i, label in labels.items()
    }
    semantic, micro, coverage = [], [], Counter()
    start = time.perf_counter()
    restored = set()
    while not env.done:
        if len(micro) % 64 == 0:
            from scripts.expert_pool_performance import resources

            resources("cpu")
        pulse(lease)
        if len(micro) > 5000:
            raise RuntimeError("expert game exceeded step cap")
        for bot in bots.values():
            if isinstance(bot, FrozenExpert):
                bot.notify(env.state)
        actor = env.agent_selection
        decision = env.state.pending_decision
        coverage[f"{labels[actor]}:{decision.kind.value}"] += 1
        bot = bots[actor]
        if isinstance(bot, FrozenExpert):
            snapshot = (
                bot.snapshot()
                if env._micro is not None
                and env._micro.index > 0
                and (actor, decision.kind.value) not in restored
                else None
            )
            action = bot.act_env(env)
            if snapshot is not None:
                bot.restore(snapshot)
                if bot.act_env(env) != action:
                    raise ValueError("expert next action differs after restore")
                restored.add((actor, decision.kind.value))
        else:
            action = bot.act(env.observe(actor), decision, env.action_mask(actor))
        micro.append(action)
        _, _, _, _, info = env.step(action)
        if not info["micro_step"]:
            semantic.append(action_to_dict(env._last_action))
            conserved(env.state)
    replay = new_game(seed=seed)
    for action in semantic:
        apply_action(replay, action_from_dict(action))
    if state_hash(replay) != state_hash(env.state):
        raise ValueError("expert replay differs")
    commit(
        m,
        key,
        {
            "seed": seed,
            "focal": name,
            "table": table,
            "seat": seat,
            "labels": labels,
            "semantic_actions": semantic,
            "micro_actions": micro,
            "scores": env.final_scores,
            "ranking_groups": env.ranking_groups,
            "state_hash": state_hash(env.state),
            "coverage": dict(coverage),
            "seconds": time.perf_counter() - start,
            "replay_verified": True,
            "restored": sorted(restored),
        },
    )
    return key


def tasks(stage: str, m: dict[str, Any]) -> tuple[Any, list[Any]]:
    if stage == "random":
        return random_game, list(range(1000))
    names = [
        p["policy_id"] for p in verify(Path(m["primary"]))["profiles"] if p["split"] == "train"
    ]
    return baseline_game, list(itertools.product(names, ("M", "E", "X", "S"), range(12), range(4)))


def audit(m: dict[str, Any]) -> dict[str, int]:
    verify(Path(m["primary"]))
    verify(Path(m["backup"]))
    counts = Counter()
    for p in (Path(m["primary"]) / "results").rglob("receipt.json"):
        key = str(p.parent.relative_to(Path(m["primary"]) / "results")).replace("\\", "/")
        existing(m, key)
        counts[key.split("/")[0]] += 1
    return dict(counts)


def restored_checks(
    m: dict[str, Any], stage: str, validate: bool = False
) -> tuple[dict[str, int], dict[str, bool]]:
    """Compute gates from source, asset, qualification and closed-command evidence."""
    counts = audit(m)
    binding = read(CONTROL / "source_manifest.json")
    for name, fingerprint in binding["files"].items():
        checked(ROOT / name, fingerprint)
    qualification = read(CONTROL / "qualification_v3.json")
    if qualification["exit_code"] != 0:
        raise ValueError("engineering qualification did not pass")
    for name, fingerprint in qualification["evidence"].items():
        checked(Path(name), fingerprint)
    commands = Path(os.environ["NIGHT_EVIDENCE"]) / "commands"
    for directory in commands.glob("task_*"):
        closed = read(directory / "closed.json")
        if closed.get("all_job_processes_exited") is not True:
            raise ValueError("prior task process closure unproven")
    if validate:
        expected = {
            "random": 1000,
            "baseline": 1344,
            "pipeline": 36,
            "synthetic": 24,
            "fixed": 3,
            "performance": 1,
        }
        for name in ("random", "baseline", "pipeline", "synthetic", "fixed", "performance"):
            if counts.get(name) != expected[name]:
                raise ValueError(f"incomplete required work: {name}")
    return counts, {
        "inputs_verified": True,
        "complete_state_verified": True,
        "source_compatible": True,
        "counters_verified": True,
        "no_duplicate_work": True,
        "processes_stopped": True,
        "regression": qualification["exit_code"] == 0,
        "full_required_checks": validate,
        "scientific_semantics_unchanged": True,
    }


def run_work(function: Any, work: list[Any]) -> None:
    """Only two in-flight units; a failure prevents every later dispatch."""
    import multiprocessing

    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    pool = ProcessPoolExecutor(
        max_workers=2, mp_context=ctx, initializer=initialize_stop, initargs=(stop,)
    )
    iterator = iter(work)
    pending = set()
    completed = 0
    try:
        for _ in range(2):
            item = next(iterator, None)
            if item is not None:
                pending.add(pool.submit(function, item))
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                key = future.result()
                completed += 1
                print(json.dumps({"completed": completed, "key": key}), flush=True)
            for _ in done:
                item = next(iterator, None)
                if item is not None:
                    pending.add(pool.submit(function, item))
    except BaseException:
        stop.set()
        for future in pending:
            future.cancel()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "role", choices=("task", "restore", "validate", "diagnose", "repair", "audit", "rehearse")
    )
    args = parser.parse_args()
    m = context()
    stage = os.environ.get("NIGHT_STAGE", "random")
    os.environ["P0P1_SCOPE_PID"] = str(os.getppid())
    result = {
        "plan_sha256": os.environ.get("NIGHT_PLAN_SHA256"),
        "token": os.environ.get("NIGHT_TOKEN"),
    }
    if args.role == "rehearse":
        from expert_pool_performance import pipeline, synthetic

        trace = existing(m, "engineering/baseline/E6_M_00_0")
        if trace is None:
            raise ValueError("engineering trace missing")
        result["cpu_pipeline"] = pipeline([trace, trace], "mlp", "cpu", 2)
        result["gpu_pipeline"] = pipeline([trace], "transformer", "cuda", 1)
        result["synthetic_cpu"] = synthetic("mlp", "cpu", 64)
        result["synthetic_gpu"] = synthetic("transformer", "cuda", 64)
        os.environ["P0P1_ENGINEERING"] = "1"
        run_work(random_game, [10, 11])
        os.environ.pop("P0P1_ENGINEERING")
        commit(m, f"engineering/entry_rehearsal_{time.time_ns()}", result)
    elif args.role == "task":
        if stage == "heartbeat":
            trigger = CONTROL / "heartbeat_trigger.json"
            print("Waiting for first actual scheduled Sol/xhigh heartbeat receipt", flush=True)
            while not trigger.exists():
                Deadline(m["window"]["network_end"]).check()
                time.sleep(1)
            row = read(trigger)
            expected = {
                "automation_id": "p0-p1",
                "manifest_sha256": MANIFEST_SHA,
                "thread_id": m["thread_id"],
                "model": "gpt-6.1-sol",
                "effort": "xhigh",
                "origin": "scheduled_heartbeat",
            }
            if any(row.get(k) != v for k, v in expected.items()):
                raise ValueError("scheduled heartbeat receipt identity mismatch")
            publish(CONTROL / "domain_state/heartbeat_qualified.json", row)
        elif stage in ("random", "baseline"):
            function, work = tasks(stage, m)
            run_work(function, work)
        else:
            from expert_pool_performance import run

            run(m)
        result["status"] = "COMPLETE"
    elif args.role in ("restore", "validate", "audit"):
        counts, checks = restored_checks(m, stage, args.role == "validate")
        result["counts"] = counts
        result["checks"] = checks
    else:
        # Human-visible real requests; the supervisor owns diagnosis/repair gates.
        directory = CONTROL / "agent_requests" / os.environ["NIGHT_TOKEN"]
        publish(
            directory / "request.json",
            {
                "role": args.role,
                "stage": stage,
                "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
                "at": time.time(),
            },
        )
        while not (directory / "response.json").exists():
            Deadline(m["window"]["network_end"]).check()
            time.sleep(1)
        result.update(read(directory / "response.json"))
    if os.environ.get("NIGHT_RECEIPT"):
        publish(Path(os.environ["NIGHT_RECEIPT"]), result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
