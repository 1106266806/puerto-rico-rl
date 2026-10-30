"""Immutable, bounded inference and search-analysis units."""

from __future__ import annotations

import dataclasses
import itertools
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, publish, read
from f21_lr_retention.storage import commit, verify
from f21_recheck.science import policy, weight_hash

from finite_search.public import PublicMemory, SearchContext, world
from finite_search.search import SearchBudget, choose, rollout, stream
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_v4 import expert_bot_for_label

TABLES = {
    "S": ("Strategic",) * 3,
    "E": ("SLD_v3", "QB_v3", "HHE_v3"),
    "M2": ("Strategic", "SLD_v3", "QB_v3"),
}
ROOT_KINDS = ("choose_role", "choose_building_or_pass")


def context_from(data: dict[str, Any]) -> SearchContext:
    return SearchContext(
        data["visible"],
        tuple(data["unseen"]),
        tuple(data["discard"]),
        data["initial_governor"],
        tuple(data["legal"]),
        data["kind"],
    )


def seed(split: str, index: int) -> int:
    if split not in ("DEV", "HOLDOUT") or not 0 <= index < 6:
        raise ValueError("unregistered seed")
    return (41_000_000_000_000 if split == "DEV" else 42_000_000_000_000) + index


def transaction(
    m: dict[str, Any], key: str, data: dict[str, Any], lease: Deadline
) -> dict[str, Any]:
    d = Path(m["primary"]) / "main" / key
    publish(d / "data.json", data)
    return commit(m, d, {"data.json": d / "data.json"}, {"key": key}, lease)


def existing(m: dict[str, Any], key: str) -> dict[str, Any] | None:
    d = Path(m["primary"]) / "main" / key
    if (d / "receipt.json").exists():
        receipt = verify(m, d)
        if receipt["identity"]["key"] != key:
            raise ValueError("receipt task identity mismatch")
        return read(d / "data.json")
    return None


def required(m: dict[str, Any], key: str) -> dict[str, Any]:
    data = existing(m, key)
    if data is None:
        raise ValueError(f"missing committed prerequisite: {key}")
    return data


def game(
    m: dict[str, Any],
    name: str,
    table: str,
    split: str,
    index: int,
    seat: int,
    enhanced: bool,
    lease: Deadline,
) -> dict[str, Any]:
    key = f"games/{split}/{name}_{table}_{index}_{seat}_{int(enhanced)}"
    old = existing(m, key)
    if old is not None:
        return old
    focal = policy(m, name)
    before = weight_hash(focal.model)
    env = PuertoRicoEnv()
    env.reset(seed=seed(split, index))
    memory = PublicMemory(env.observe_structured(0))
    labels: tuple[str, ...] = TABLES[table]
    if table == "M2":
        labels = tuple(itertools.permutations(labels))[index]
    policies: dict[int, Any] = {seat: focal}
    for i, label in enumerate(labels, 1):
        policies[(seat + i) % 4] = (
            StrategicHeuristicBot() if label == "Strategic" else expert_bot_for_label(label)
        )
    actions: list[list[int]] = []
    roots: dict[str, Any] = {}
    searches: list[dict[str, Any]] = []
    while not env.done:
        lease.check()
        actor = env.agent_selection
        if env.state is None or env.state.pending_decision is None:
            raise ValueError("real game missing decision")
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        move = policies[actor].act(env.observe(actor), decision, mask)
        if actor == seat and decision.kind.value in ROOT_KINDS:
            started = time.perf_counter()
            context = SearchContext.capture(memory, mask, decision.kind.value)
            band = 0 if env.state.round_index <= 5 else 1 if env.state.round_index <= 10 else 2
            cell = f"{decision.kind.value}/{band}"
            if split == "DEV" and cell not in roots:
                roots[cell] = {
                    "context": dataclasses.asdict(context),
                    "original": move,
                    "model": name,
                    "table": table,
                    "index": index,
                    "seat": seat,
                    "decision_index": len(actions),
                    "cell": cell,
                }
            if enhanced:
                search_seed = stream(m["protocol"], split, table, index, seat, len(actions))
                search_decision = choose(
                    context, env.observe(actor), focal, search_seed, started=started
                )
                move = search_decision.action
                searches.append(
                    {
                        "decision_index": len(actions),
                        "result": search_decision.to_dict(),
                        "context": dataclasses.asdict(context),
                    }
                )
        actions.append([actor, move])
        if len(actions) > 100000:
            raise ValueError("real game action cap")
        env.step(move)
        memory.update(env.observe_structured(0))
    rank = next(
        1 + sum(len(g) for g in env.ranking_groups[:i])
        for i, group in enumerate(env.ranking_groups)
        if seat in group
    )
    if before != weight_hash(focal.model):
        raise ValueError("weights changed during inference")
    if env.state is None:
        raise ValueError("missing terminal state")
    result: dict[str, Any] = {
        "model": name,
        "table": table,
        "split": split,
        "index": index,
        "seat": seat,
        "enhanced": enhanced,
        "seed": seed(split, index),
        "actions": actions,
        "rank": rank,
        "first": int(seat in env.ranking_groups[0]),
        "scores": env.final_scores,
        "state_hash": state_hash(env.state),
        "contexts": list(roots.values()),
        "searches": searches,
        "weight_hash": before,
        "training_updates": 0,
        "optimizer_steps": 0,
    }
    transaction(m, key, result, lease)
    return result


def select_contexts(m: dict[str, Any], lease: Deadline) -> dict[str, Any]:
    chosen: list[dict[str, Any]] = []
    for name in m["models"]:
        for table in TABLES:
            collected: dict[str, list[dict[str, Any]]] = {}
            for index in range(6):
                for seat in range(4):
                    row = existing(m, f"games/DEV/{name}_{table}_{index}_{seat}_0")
                    if row is None:
                        raise ValueError("DEV universe incomplete")
                    for root in row["contexts"]:
                        values = collected.setdefault(root["cell"], [])
                        if len(values) < 2:
                            values.append(root)
            if len(collected) != 6 or any(len(x) != 2 for x in collected.values()):
                raise ValueError("108-context strata incomplete; no silent replacement")
            chosen.extend(root for cell in sorted(collected) for root in collected[cell])
    if len(chosen) != 108:
        raise ValueError("wrong context count")
    # Four contexts per kind/round stratum: 24 roots, all 3 models/tables represented.
    perf: list[int] = []
    for kind in ROOT_KINDS:
        for band in range(3):
            pool = [i for i, r in enumerate(chosen) if r["cell"] == f"{kind}/{band}"]
            # Across nine model/table groups, rotate selections to cover the whole grid.
            offset = (ROOT_KINDS.index(kind) * 3 + band) * 3
            perf.extend(pool[(offset + j * 4) % len(pool)] for j in range(4))
    if len(set(perf)) != 24:
        raise ValueError("duplicate performance context")
    data = {"contexts": chosen, "performance_indices": perf}
    transaction(m, "contexts", data, lease)
    return data


def analyze(m: dict[str, Any], index: int, seconds: int, lease: Deadline) -> dict[str, Any]:
    key = f"analysis/{index:03}_{seconds}"
    old = existing(m, key)
    if old is not None:
        return old
    roots = required(m, "contexts")
    root = roots["contexts"][index]
    context = context_from(root["context"])
    focal = policy(m, root["model"])
    started = time.perf_counter()
    env = world(context, stream(index, "observation"))
    obs = env.observe(env.agent_selection)
    before = weight_hash(focal.model)
    decision = choose(
        context,
        obs,
        focal,
        stream(m["protocol"], "search", index),
        SearchBudget(seconds, 8 if seconds == 10 else 32),
        started=started,
    )
    replay = choose(
        context,
        obs,
        focal,
        int(decision.search_seed),
        SearchBudget(seconds, 8 if seconds == 10 else 32),
        replay_batches=decision.batches,
    )
    if (decision.action, decision.rank_sums, decision.candidates) != (
        replay.action,
        replay.rank_sums,
        replay.candidates,
    ):
        raise ValueError("saved-batch search replay differs")
    if before != weight_hash(focal.model):
        raise ValueError("search changed model")
    data = {
        "index": index,
        "seconds": seconds,
        "decision": decision.to_dict(),
        "fixed_batch_replay_exact": True,
        "weight_hash": before,
    }
    transaction(m, key, data, lease)
    return data


def independent(m: dict[str, Any], index: int, lease: Deadline) -> dict[str, Any]:
    key = f"independent/{index:03}"
    old = existing(m, key)
    if old is not None:
        return old
    root = required(m, "contexts")["contexts"][index]
    a, b = required(m, f"analysis/{index:03}_10"), required(m, f"analysis/{index:03}_30")
    options = sorted({root["original"], a["decision"]["action"], b["decision"]["action"]})
    context = context_from(root["context"])
    focal = policy(m, root["model"])
    rows = {}
    for action in options:
        ranks = []
        for repeat in range(8):
            lease.check()
            ranks.append(
                rollout(
                    context,
                    action,
                    focal,
                    stream(m["protocol"], "independent", index, repeat),
                    time.perf_counter()
                    + min(60, lease.monotonic_end - time.monotonic(), lease.absolute - time.time()),
                )
            )
        rows[str(action)] = ranks
    data = {"index": index, "ranks": rows, "counterfactual_scope": "root-action-only"}
    transaction(m, key, data, lease)
    return data
