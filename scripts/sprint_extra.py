"""Matched transfer tables using N09's frozen Lane opponents, separate from selection."""

from __future__ import annotations

import argparse
import gc
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import final_noon_settler as old
import sprint_core as core
import sprint_play as play
import sprint_stats as stats
from n09_random_evolver import ROOT, require
from sprint_core import store

FILES = play.FILES + [
    "scripts/sprint_extra.py",
    "scripts/sprint_stats.py",
    "prompts/prompt233_CROSS_TABLE_TRANSFER.md",
]
TABLES = {
    "T_E": ("E1973", "E1996", "E1910"),
    "T_E6": ("E6", "E6", "E6"),
    "T_S": ("Strategic", "Strategic", "Strategic"),
    "T_X": ("E1973", "s0M", "Strategic"),
}
COUNT = 64
MANIFEST = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
_context: Any = None
_models: dict[str, Any] = {}


def plans() -> dict[str, list[dict]]:
    """Use a distinct game and relative-seat policy stream for each table and index."""
    result: dict[str, list[dict]] = {}
    for table, opponents in TABLES.items():
        group = []
        for i in range(COUNT):
            plan = core.prev.spec(core.RUN, "extra/" + table, i)
            plan.update(table=table, opponents=list(opponents), episode=i, stream=plan["namespace"])
            group.append(plan)
        result[table] = group
    prior = core.prev.Expanded()
    combined = [p for _, _, p in prior.sources] + sum(prior.plans().values(), [])
    combined += sum(core.schedule().values(), []) + sum(result.values(), [])
    for key in ("seed", "namespace"):
        require(len({p[key] for p in combined}) == len(combined), "overlap " + key)
    return result


def rows(plan: dict) -> dict[str, int]:
    """One-based positions within the published lineup, not workbook row numbers."""
    return {str((plan["seat"] + offset) % 4): offset for offset in (1, 2, 3)}


def identity(arm: str) -> dict:
    if arm in ("N", "B"):
        return play.reference(arm)
    selected = store.record("selection")
    require(arm == "S" and selected is not None, "unsealed candidate")
    winner = selected["winner"]
    require(winner["sha"] not in ("N09_P", core.B_SHA), "duplicated candidate")
    return dict(winner, arm="S")


def init(seeds: set[int]) -> None:
    """Validate the archived source, paired model assets and one complete N09 fixture."""
    global _context
    core.setup()
    core.guard(seconds=60)
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    from puerto_rico.rl import expert_pool_storage_v2 as storage

    class TableEnv(storage.PuertoRicoEnv):
        def _metadata(self) -> dict:
            # As in sprint_play, skip debug hashes between semantic actions.
            return {}

    storage.PuertoRicoEnv = TableEnv
    old.prepare()
    g = old.archive()
    g.n03.WORK_CUTOFF = core.STOP
    require(g.TABLES == TABLES and g.dev.EXPERT_MANIFEST == MANIFEST, "frozen expert pool")
    for module in (g.dev, g.n03.n02, g.n03, g.n05, g.n06, g.n08, g):
        require(seeds.isdisjoint(module.SEEDS), "historical game seed")
    worker = g.Worker(900, production=True)
    require(
        worker.context.selected_incumbent == "Y"
        and worker.context.execution_manifest_sha256 == old.FILES["execution-manifest.json"]
        and g.policy_identity(worker.context)
        == core.pilot.receipt(store.ROOTS, "manifest")["policy"],
        "N09 identity",
    )
    fixed = g.read_block("T_E", 0, context=worker.context, replay=False)
    reference = next(scene["P"] for scene in fixed["scenes"] if scene["seat"] == 0)
    worker.core.lease = g.n03.Deadline(core.STOP, 240)
    current = worker.play_arm(g.schedule("T_E", 0, 0), "P")
    for key in ("state_hash", "actions", "scores", "rank", "policy", "opponents_by_absolute_seat"):
        require(current[key] == reference[key], "frozen fixture " + key)
    _context = g, worker


def action(model: Any, state: Any, micro: Any, mask: tuple) -> int:
    """Match full_evolver_games' CPU legal argmax, including forced micro decisions."""
    import torch

    import full_evolver_policy as f

    ids = f.legal_ids(mask)
    if len(ids) == 1:
        return ids[0]
    data = f.encode(state, micro, mask, ids)
    logits, value = model(*[torch.from_numpy(t[None]) for t in data])
    require(bool(torch.isfinite(logits).all() and torch.isfinite(value).all()), "nonfinite scores")
    return ids[logits.argmax(1).item()]


def model_game(plan: dict, worker: Any, model: Any) -> dict:
    from puerto_rico.rl.expert_pool_storage_v2 import Lane

    class BoundedLane(Lane):
        def step(self, choice: int) -> None:
            if self.micro_actions % 32 == 0:
                worker.core.guard()
            super().step(choice)

    lane = BoundedLane(worker.core.assets, plan)
    env = lane.env
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "environment identity",
    )
    trace = []
    while not env.done:
        require(env.agent_selection == plan["seat"], "focal seat")
        mask = env.action_mask(plan["seat"])
        choice = action(model, env.state, env._micro, mask)
        trace.append(choice)
        lane.transition(choice)
    game = lane.result()
    game["focal_ids"] = trace
    game["scores"] = {str(k): v for k, v in game["scores"].items()}
    return game


def verify_model(game: dict, model: Any) -> None:
    """Check recorded argmax IDs at replayed, pre-action observations and all VP scores."""
    import full_evolver_policy as f
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    plan = game["spec"]
    state = new_game(seed=plan["seed"])
    trace = []
    for entry in game["actions"]:
        d = state.pending_decision
        move = action_from_dict(entry)
        if d.actor == plan["seat"]:
            composite = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
            micro = f.Codec.begin_micro(state, d) if composite else None
            for a in f.micro_ids(micro, move):
                mask = (
                    f.Codec.micro_action_mask(micro)
                    if composite
                    else f.Codec.legal_action_mask(state)
                )
                require(action(model, state, micro, mask) == a, "checkpoint choice")
                trace.append(a)
                if composite:
                    decoded = f.Codec.apply_micro_action(micro, a)
            if composite:
                require(decoded == move, "micro decision")
        apply_action(state, move)
    require(
        trace == game["focal_ids"]
        and state.game_over
        and state_hash(state) == game["state_hash"]
        and state.ranking_groups == game["ranking_groups"]
        and {str(k): v for k, v in state.final_scores.items()} == game["scores"],
        "model replay",
    )


def evaluate(task: tuple[dict, dict, str]) -> dict:
    """A worker owns one game. Only the parent publishes receipts."""
    import torch

    plan, policy, name = task
    core.guard(seconds=45)
    g, worker = _context
    worker.core.lease = g.n03.Deadline(core.STOP, 240)
    existing = store.record(name)
    if existing is not None:
        check(existing, plan, policy)
    arm, tag = policy["arm"], policy["sha"]
    bindings = g.n03.opponent_bindings(plan)
    enabled = gc.isenabled()
    gc.disable()
    try:
        if arm == "N":
            game = worker.play_arm(plan, "P") if existing is None else dict(existing, arm="P")
            g.verify_game(game, plan, "P", worker.context, replay=True)
        else:
            from puerto_rico.rl.expert_pool_storage_v2 import seed

            for item in bindings:
                rng = seed("opponent", plan["stream"], plan["table"], plan["episode"], item["seat"])
                if item["id"].startswith("E"):
                    require(rng % 2**24 == item["rng_seed"], "expert draw")
            if tag not in _models:
                _models[tag] = play.model_for(policy)
            with play.features(policy["features"]), torch.inference_mode():
                model = _models[tag]
                game = model_game(plan, worker, model) if existing is None else existing
                verify_model(game, model)
        worker.core.guard()
        game.update(
            arm=arm,
            weights=tag,
            rows=rows(plan),
            opponents_by_absolute_seat=bindings,
            expert_manifest_sha256=MANIFEST,
        )
        if existing is not None:
            require(game == existing, "resumed receipt changed")
        return game
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def check(game: dict, plan: dict, policy: dict) -> None:
    require(
        game["arm"] == policy["arm"]
        and game["weights"] == policy["sha"]
        and game["replay_verified"] is True
        and game["spec"] == plan
        and game["expert_manifest_sha256"] == MANIFEST
        and [item["id"] for item in game["opponents_by_absolute_seat"]] == plan["opponents"]
        and [item["seat"] for item in game["opponents_by_absolute_seat"]]
        == [(plan["seat"] + i) % 4 for i in (1, 2, 3)],
        "transfer identity",
    )
    stats._check_game(game, policy["arm"], plan, rows(plan))


def run(pool: ProcessPoolExecutor, workers: int, schedule: dict, policy: dict) -> None:
    arm = policy["arm"]
    root = "extra/" + arm
    start = time.monotonic()
    hashes = {}
    for table, group in schedule.items():
        prefix = f"extra/{table}/{arm}"
        tasks = [(p, policy, f"{prefix}/{p['index']:04d}") for p in group]
        states = []
        for i in range(0, COUNT, workers * 2):
            core.guard(seconds=60)
            batch = tasks[i : i + workers * 2]
            for task, game in zip(batch, pool.map(evaluate, batch, timeout=520), strict=True):
                p, _, name = task
                check(game, p, policy)
                result = store.record(name, game)
                check(result, p, policy)
                states.append(result["state_hash"])
            print(
                prefix,
                len(states),
                "/",
                COUNT,
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
        require(len(states) == COUNT and identity(arm) == policy, "incomplete or changed arm")
        store.record(prefix + "/done", dict(policy=policy, hashes=states))
        hashes[table] = states
    store.record(root + "/done", dict(policy=policy, hashes=hashes))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", nargs="+", required=True, choices=["B", "N", "S"])
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    require(1 <= args.workers <= 12 and len(set(args.arms)) == len(args.arms), "extra arguments")
    core.setup()
    core.guard(seconds=60)
    schedule = plans()
    policies = [identity(arm) for arm in args.arms]
    for policy in policies:
        core.freeze(
            "extra/" + policy["arm"],
            FILES,
            dict(policy=policy, plans=schedule, archive=old.BASE, manifest=MANIFEST),
        )
    seeds = {p["seed"] for group in schedule.values() for p in group}
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init, initargs=(seeds,)) as pool:
        for policy in policies:
            run(pool, args.workers, schedule, policy)
    print("extra complete", args.arms, flush=True)


if __name__ == "__main__":
    main()
