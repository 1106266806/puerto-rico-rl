"""Run one S/B/N/E table per seat rotation and seal complete seed blocks."""

from __future__ import annotations

import argparse
import gc
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from typing import Any

import sprint_core as core
import sprint_extra as extra
import sprint_play as play
from n09_random_evolver import require
from n09_random_evolver_audit import strategy
from sprint_core import store

FILES = extra.FILES + ["scripts/sprint_arena.py", "prompts/prompt234_DIRECT_ARENA.md"]
ORDER = "SBNE"
GROUPS = 48
COUNT = GROUPS * 4
_policies: dict[str, dict] = {}
_models: dict[str, Any] = {}


def plans() -> list[dict]:
    """Rotate each initial ordering clockwise while holding the game seed fixed."""
    bases = list(permutations(ORDER))
    result = []
    for group in range(GROUPS):
        seed = core.prev.spec(core.RUN, "arena", group)["seed"]
        base = bases[group % len(bases)]
        for case in range(4):
            index = group * 4 + case
            namespace = core.prev.spec(core.RUN, "arena", index)["namespace"]
            result.append(
                dict(
                    index=index,
                    group=group,
                    case=case,
                    seed=seed,
                    namespace=namespace,
                    lineup=list(base[-case:] + base[:-case]),
                )
            )
    require(
        Counter(tuple(p["lineup"]) for p in result) == Counter({b: 8 for b in bases}),
        "rotation balance",
    )
    prior = core.prev.Expanded()
    other = [p for _, _, p in prior.sources] + sum(prior.plans().values(), [])
    other += sum(core.schedule().values(), []) + sum(extra.plans().values(), [])
    for key, n in [("seed", GROUPS), ("namespace", COUNT)]:
        current = {p[key] for p in result}
        require(
            len(current) == n and current.isdisjoint(p[key] for p in other), "arena overlap " + key
        )
    return result


def policies() -> dict:
    """Read the selected winner only after its lock and pin all four identities."""
    reference = core.pilot.receipt(store.ROOTS, "manifest")
    require(reference["ui"] == core.pilot.UX_COMMIT, "UI identity")
    return {
        "S": extra.identity("S"),
        "B": play.reference("B"),
        "N": dict(play.reference("N"), policy=reference["policy"]),
        "E": dict(arm="E", sha=reference["assets"], ui=reference["ui"]),
    }


def init(frozen: dict, seeds: set[int]) -> None:
    """The historical N09 fixture and battle assets are checked within each worker."""
    global _policies
    play.init(True)
    g, worker, _, _ = play._context
    require(seeds.isdisjoint(g.SEEDS), "N09 seed overlap")
    require(g.policy_identity(worker.context) == frozen["N"]["policy"], "N09 policy")
    require(policies() == frozen, "arena policy change")
    _policies = frozen
    for arm in ("S", "B"):
        _models[arm] = play.model_for(frozen[arm])


def grades(lineup: list[str], scores: dict, groups: list) -> dict:
    """Return competition ranks and split first-place shares under official ties."""
    require(sorted(lineup) == sorted(ORDER) and len(lineup) == 4, "lineup")
    require(
        set(scores) == {"0", "1", "2", "3"} and all(type(v) is int for v in scores.values()),
        "scores",
    )
    require(
        all(groups) and sorted(i for group in groups for i in group) == [0, 1, 2, 3], "rank groups"
    )
    result = {}
    rank = 1
    for group in groups:
        for seat in group:
            vp = scores[str(seat)]
            result[lineup[seat]] = dict(
                seat=seat,
                rank=rank,
                win=1 / len(group) if rank == 1 else 0,
                vp=vp,
                margin=vp - (sum(scores.values()) - vp) / 3,
            )
        rank += len(group)
    return result


def opponent(plan: dict) -> dict:
    """Check the independently computed opponent row against the loaded VBA RNG."""
    from puerto_rico.server import battle_evolver_assets as loader

    _, _, ui, _ = play._context
    seat = plan["lineup"].index("E")
    runtime, _ = loader._load_modules(play.experts.ASSETS.resolve())
    rng = runtime.VBRng(ui._policy_seed(plan["namespace"], seat))
    draws = [6 + int(runtime.binary("*", rng.random(), 2000)) for _ in range(4)]
    require(draws[seat] == strategy(plan["namespace"], seat), "Evolver row")
    return {str(seat): draws[seat]}


def model_choice(arm: str, state: Any, micro: Any, mask: tuple) -> int:
    import torch

    with play.features(_policies[arm]["features"]), torch.inference_mode():
        return extra.action(_models[arm], state, micro, mask)


def table(plan: dict) -> dict:
    """Only E receives UI frames. S, B and N each choose from the current actor view."""
    from puerto_rico.core.replay import action_to_dict, state_hash
    from puerto_rico.rl.expert_pool_storage_v2 import PuertoRicoEnv

    g, worker, ui, _ = play._context
    lineup = plan["lineup"]
    seats = (lineup.index("E"),)
    pool = ui.EvolverPolicyState(play.experts.ASSETS, seats, plan["namespace"])
    env = PuertoRicoEnv()
    env.reset(seed=plan["seed"])
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "environment",
    )
    actions = []
    trace = {arm: [] for arm in ORDER}
    settler_choices = []
    steps = 0
    while not env.done:
        require(steps < 10000, "micro-action safety bound")
        if steps % 32 == 0:
            worker.core.guard()
        seat = env.agent_selection
        arm = lineup[seat]
        mask = env.action_mask(seat)
        ai = pool.apply(ui.make_frame(env, seats))
        require((arm == "E") == (ai is not None), "unexpected Evolver actor")
        if arm == "E":
            choice = ai
        elif arm == "N":
            decision = env.state.pending_decision
            settler = g.ordinary_settler(decision)
            choice, raw, peers = worker.incumbent_choice(env, decision, mask, settler=settler)
            if settler:
                entry = g.matched_choice(
                    "P", env.state, decision, mask, actions, raw, choice, peers
                )
                settler_choices.append(entry)
                choice = entry["actual_action_id"]
        else:
            choice = model_choice(arm, env.state, env._micro, mask)
        require(choice in range(len(mask)) and mask[choice], "illegal action")
        trace[arm].append(choice)
        *_, info = env.step(choice)
        if not info["micro_step"]:
            actions.append(action_to_dict(env._last_action))
        steps += 1
    require(env.terminated and not env.truncated, "incomplete arena game")
    scores = {str(k): v for k, v in env.final_scores.items()}
    return dict(
        spec=plan,
        actions=actions,
        trace=trace,
        micro_actions=steps,
        settler_choices=settler_choices,
        state_hash=state_hash(env.state),
        weights={k: v["sha"] for k, v in _policies.items()},
        rows=opponent(plan),
        scores=scores,
        ranking_groups=env.ranking_groups,
        grades=grades(lineup, scores, env.ranking_groups),
    )


def replay(game: dict) -> dict:
    """Reconstruct semantic decisions, verify both models and audit N09 interventions."""
    import full_evolver_policy as f
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    g, worker, _, _ = play._context
    plan = game["spec"]
    state = new_game(seed=plan["seed"])
    trace = {arm: [] for arm in ORDER}
    counts = {arm: 0 for arm in ORDER}
    choices = iter(game["settler_choices"])
    for j, entry in enumerate(game["actions"]):
        if j % 32 == 0:
            worker.core.guard()
        d = state.pending_decision
        require(d is not None, "missing decision")
        arm = plan["lineup"][d.actor]
        move = action_from_dict(entry)
        if arm == "N" and g.ordinary_settler(d):
            event = next(choices, None)
            require(event and event["semantic_index"] == j, "missing N09 selection")
            g.verify_choice(event, "P", state, d, game["actions"][:j], worker.context)
            require(f.Codec.encode(move) == event["actual_action_id"], "N09 settler mismatch")
        composite = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
        micro = f.Codec.begin_micro(state, d) if composite else None
        for a in f.micro_ids(micro, move):
            mask = (
                f.Codec.micro_action_mask(micro) if composite else f.Codec.legal_action_mask(state)
            )
            require(a in range(len(mask)) and mask[a], "illegal replay step")
            trace[arm].append(a)
            if sum(mask) > 1:
                counts[arm] += 1
            if arm in ("S", "B"):
                require(model_choice(arm, state, micro, mask) == a, "policy mismatch")
            if composite:
                decoded = f.Codec.apply_micro_action(micro, a)
        if composite:
            require(decoded == move, "composite trace")
        apply_action(state, move)
    require(
        state.game_over
        and state_hash(state) == game["state_hash"]
        and trace == game["trace"]
        and sum(map(len, trace.values())) == game["micro_actions"]
        and next(choices, None) is None
        and state.ranking_groups == game["ranking_groups"]
        and {str(k): v for k, v in state.final_scores.items()} == game["scores"],
        "arena semantic replay",
    )
    return counts


def check(game: dict, plan: dict, frozen: dict) -> None:
    seat = plan["lineup"].index("E")
    require(
        game["spec"] == plan
        and game["replay_verified"] is True
        and game["weights"] == {k: v["sha"] for k, v in frozen.items()}
        and game["rows"] == {str(seat): strategy(plan["namespace"], seat)}
        and game["grades"] == grades(plan["lineup"], game["scores"], game["ranking_groups"]),
        "arena receipt",
    )


def evaluate(plan: dict) -> dict:
    core.guard(seconds=45)
    _, worker, _, deadline = play._context
    worker.core.lease = deadline(core.STOP, 240)
    game = store.record(f"arena/{plan['index']:03d}")
    enabled = gc.isenabled()
    gc.disable()
    try:
        if game is None:
            game = table(plan)
            game.update(counts=replay(game), replay_verified=True)
        else:
            check(game, plan, _policies)
            require(
                opponent(plan) == game["rows"] and replay(game) == game["counts"], "resumed game"
            )
        worker.core.guard()
        check(game, plan, _policies)
        return game
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "worker count")
    core.setup(False)
    core.guard(seconds=60)
    frozen = policies()
    schedule = plans()
    require(play.experts.init() == frozen["E"]["sha"], "Evolver assets")
    code = core.freeze("arena", FILES, dict(policies=frozen, plans=schedule))
    keys = (
        "spec",
        "grades",
        "rows",
        "weights",
        "scores",
        "ranking_groups",
        "state_hash",
        "counts",
        "replay_verified",
    )
    seeds = {p["seed"] for p in schedule}
    start = time.monotonic()
    results = []
    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=init, initargs=(frozen, seeds)
    ) as pool:
        batch_size = args.workers * 2
        for i in range(0, COUNT, batch_size):
            core.guard(seconds=60)
            batch = schedule[i : i + batch_size]
            for plan, game in zip(batch, pool.map(evaluate, batch, timeout=520), strict=True):
                check(game, plan, frozen)
                saved = store.record(f"arena/{plan['index']:03d}", game)
                check(saved, plan, frozen)
                results.append({k: saved[k] for k in keys})
            print(
                "arena",
                len(results),
                "/",
                COUNT,
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    require(len(results) == COUNT and frozen == policies(), "arena closure")
    store.record(
        "arena/done",
        dict(code=code, policies=frozen, hashes=[r["state_hash"] for r in results], games=results),
    )
    print("arena complete", flush=True)


if __name__ == "__main__":
    main()
