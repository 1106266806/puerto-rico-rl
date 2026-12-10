"""Run only the N08_Y role opportunity screen registered in Report287."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
from experiment_ops.core import Deadline, checked, copy_verified, encoded, publish_bytes, sha  # noqa: E402
from experiment_ops.native import Job, controller_lock  # noqa: E402
from finite_search.public import PublicMemory, SearchContext, world  # noqa: E402
from finite_search.work import context_from  # noqa: E402

from n08y_builder_heads import FrozenN08Y  # noqa: E402
from puerto_rico.core.actions import ChooseRole  # noqa: E402
from puerto_rico.core.catalog import FOUR_PLAYER_ROLES  # noqa: E402
from puerto_rico.core.engine import apply_action, legal_actions, new_game  # noqa: E402
from puerto_rico.core.enums import DecisionKind  # noqa: E402
from puerto_rico.core.replay import action_from_dict, state_hash  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, Lane, expert_state  # noqa: E402
from resume_n08y_builder import live_identities  # noqa: E402
from run_n08y_builder import (  # noqa: E402
    ASSET_NAME,
    BACKUP,
    MAIN_TABLES,
    N08_ORIGINAL,
    PRIMARY,
    RECEIPTS,
    TABLES,
    resources,
)
from run_n08y_builder import (  # noqa: E402
    seed_audit as builder_seed_audit,
)
from scripts.training_process_safety import identity  # noqa: E402

RUN = "N08Y_ROLE_TRANSFORMER_01"
DOMAIN = "pr-n08y-role-tf-v1"
SEEDS = 24
MAX_CASE_SECONDS = 280
QUALIFICATION_CASES = (("T_S", 0, 0), ("T_X", 0, 1), ("T_S", 1, 2), ("T_X", 1, 3))
PROTOCOL_PATH = "reports/report287_N08_Y_ROLE_TRANSFORMER_DESIGN.md"
PARENT_COMMIT = "efe72e09174426d367971c7455272bd37d696ff8"
PARENT_EXIT_SHA = "fe8522cfa79d12f695bffba975765ae5937d3a373d13397841bf0e585608cec6"


def seed(key: str) -> int:
    return int(hashlib.sha256(f"{DOMAIN}/{key}".encode("ascii")).hexdigest()[:15], 16)


def specification(split: str, table: str, index: int, seat: int) -> dict[str, Any]:
    return dict(
        split=split,
        table=table,
        index=index,
        seat=seat,
        stream=f"{DOMAIN}/{split}",
        seed=seed(f"{split}/{index}"),
        episode=4 * index + seat,
        opponents=list(TABLES[table]),
    )


def case_path(spec: dict[str, Any]) -> Path:
    return Path(spec["split"], spec["table"], f"{spec['index']:03d}-{spec['seat']}.json.gz")


def frozen_source() -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    paths = (
        "scripts/run_n08y_role_screen.py",
        "scripts/n08y_builder_heads.py",
        "scripts/run_n08y_builder.py",
        "scripts/resume_n08y_builder.py",
        "scripts/training_process_safety.py",
        "src",
        "finite_search",
        "experiment_ops",
        PROTOCOL_PATH,
    )
    if git("status", "--porcelain", "--untracked-files=normal", "--", *paths):
        raise ValueError("execution source differs from local commit")
    commit = git("rev-parse", "HEAD")
    for path in paths:
        git("cat-file", "-t", f"{commit}:{path}")
    return commit


def mirror(relative: Path, fresh: bytes | None = None) -> bytes | None:
    main, backup = (root / RUN / relative for root in (PRIMARY, BACKUP))
    if fresh is not None:
        publish_bytes(backup, fresh)
    if backup.is_file():
        receipt = copy_verified(backup, main)
    elif main.is_file():
        receipt = copy_verified(main, backup)
    else:
        return None
    for path in (main, backup):
        publish_bytes(path.with_suffix(path.suffix + ".sha256"), receipt.encode("ascii") + b"\n")
    return backup.read_bytes()


def load(relative: Path) -> dict[str, Any] | None:
    raw = mirror(relative)
    return None if raw is None else json.loads(gzip.decompress(raw))


def save(relative: Path, value: dict[str, Any]) -> None:
    mirror(relative, gzip.compress(encoded(value), compresslevel=2, mtime=0))


def verify_assets() -> dict[str, str]:
    manifest = json.loads((BACKUP / ASSET_NAME / "control/expert_manifest.json").read_bytes())
    files = {**RECEIPTS, **{Path(ASSET_NAME, p): h for p, h in manifest["files"].items()}}
    admission = json.loads((BACKUP / ASSET_NAME / "control/pool_admission.json").read_bytes())
    experts = set().union(*(TABLES[table] for table in MAIN_TABLES)) - {"Strategic"}
    if admission["status"] != "TECHNICAL_PASS" or not experts <= set(
        admission["training_candidates"]
    ):
        raise ValueError("stage one includes an unadmitted opponent")
    for relative, digest in files.items():
        main, backup = (checked(root / relative, digest) for root in (PRIMARY, BACKUP))
        if os.path.samestat(main.stat(), backup.stat()):
            raise ValueError(f"artifact copies alias: {relative}")
    return {path.as_posix(): digest for path, digest in files.items()}


def verify_seeds() -> dict[str, Any]:
    previous = builder_seed_audit()
    domains = {
        split: [seed(f"{split}/{index}") for index in range(count)]
        for split, count in (("eng", 2), ("screen", SEEDS), ("train", 96), ("confirm", 128))
    }
    fresh = [s for values in domains.values() for s in values]
    if len(set(fresh)) != len(fresh):
        raise ValueError("duplicate in new seed domains")
    if set(fresh).intersection(s for values in previous["seeds"].values() for s in values):
        raise ValueError("overlap with Builder domains")
    import re

    for relative, digest in previous["audited_registries"].items():
        raw = checked(PRIMARY / relative, digest).read_bytes()
        if set(fresh).intersection(int(x) for x in re.findall(rb"(?<![\w.])\d+(?![\w.])", raw)):
            raise ValueError(f"overlap with {relative}")
    for prefix, count in (
        ("pr-final-20261202-policy-ensemble-n8", 48),
        ("pr-final-20261202-economic-confirm-n10", 96),
        ("pr-final-20261202-settler-capacity-n9", 48),
        ("pr-final-20261202-role-economy-n5", 48),
        ("pr-final-20261202-role-router-n6", 48),
    ):
        old = {
            int(hashlib.sha256(f"{prefix}/{i}".encode("ascii")).hexdigest()[:15], 16)
            for i in range(count)
        }
        if set(fresh) & old:
            raise ValueError(f"overlap with {prefix}")
    return {"domains": domains, "registry_sha256": previous["audited_registries"]}


class ReplayEnv(PuertoRicoEnv):
    def _metadata(self) -> dict[str, Any]:
        # Explicit source, sampled-root and terminal hashes are recorded separately.
        return {}


class RoleLane(Lane):
    def __init__(
        self,
        assets: Path,
        spec: dict[str, Any],
        deadline: Deadline,
        *,
        track_public: bool = False,
        sampled: ReplayEnv | None = None,
        bot_state: dict[str, str] | None = None,
        streams: dict[int, int] | None = None,
    ) -> None:
        self.assets, self.spec, self.seat = assets, spec, spec["seat"]
        self.deadline = deadline
        self.env = ReplayEnv() if sampled is None else sampled
        if sampled is None:
            self.env.reset(seed=spec["seed"])
        self.actions = []
        self.micro_actions = self.expert_actions = 0
        self.bots = {}
        self.focal = None
        self.memory = PublicMemory(self.env.observe_structured(self.seat)) if track_public else None
        self._make_bots()
        if sampled is not None:
            for seat, bot in self.bots.items():
                if isinstance(bot, FrozenExpert):
                    expert_state.restore(
                        bot, expert_state.loads(base64.b64decode(bot_state[str(seat)]))
                    )
                    if bot.entry["row"] is not None:
                        rng = bot.policy.engine.rng
                        rng.state = type(rng)(streams[seat] % 2**24).state
        self.advance()

    def step(self, action: int) -> None:
        self.deadline.check()
        prefix = len(self.actions)
        super().step(action)
        # A pass can finish a phase and change the decision without emitting an event.
        if self.memory is not None and len(self.actions) != prefix:
            self.memory.update(self.env.observe_structured(self.seat))

    def capture_bots(self) -> dict[str, str]:
        return {
            str(seat): base64.b64encode(expert_state.dumps(bot)).decode("ascii")
            for seat, bot in self.bots.items()
            if isinstance(bot, FrozenExpert)
        }


def focal_choice(policy: FrozenN08Y, lane: RoleLane) -> int:
    env = lane.env
    return policy.choose(env.observe(lane.seat), env.state.pending_decision, env.action_mask())


def observation(env: PuertoRicoEnv, seat: int) -> dict[str, Any]:
    return {k: v.tolist() for k, v in env.observe(seat).items()}


def candidates(env: PuertoRicoEnv) -> dict[int, str]:
    actions = legal_actions(env.state, env.agent_selection)
    if not all(isinstance(action, ChooseRole) for action in actions):
        raise ValueError("non-role action at role root")
    result = {env.codec.encode(action): action.role.value for action in actions}
    if set(result) != {i for i, yes in enumerate(env.action_mask()) if yes}:
        raise ValueError("engine/codec role mismatch")
    if len(result) != 7 - env.state.role_selection_position or not 4 <= len(result) <= 7:
        raise ValueError("role count disagrees with selection order")
    return dict(sorted(result.items()))


def terminal(env: PuertoRicoEnv, seat: int) -> dict[str, Any]:
    if not env.terminated or env.truncated or not env.state.game_over:
        raise ValueError("natural terminal required")
    groups = env.ranking_groups
    index = next(i for i, group in enumerate(groups) if seat in group)
    return dict(
        rank=1 + sum(map(len, groups[:index])),
        groups=groups,
        scores=env.final_scores,
        round=env.state.round_index,
        state_hash=state_hash(env.state),
    )


def cold_replay(
    state: Any, actions: list[dict[str, Any]], expected: str, deadline: Deadline
) -> None:
    for action in actions:
        deadline.check()
        apply_action(state, action_from_dict(action))
    if not state.game_over or state_hash(state) != expected:
        raise ValueError("semantic replay differs from live terminal")


def select_root(spec: dict[str, Any], opportunities: list[dict[str, Any]]) -> int:
    n = len(opportunities)
    if not n:
        raise ValueError("source game missed all focal role decisions")
    target = (spec["index"] + spec["seat"]) % 3
    phases = [3 * i // n for i in range(n)]
    phase = min(set(phases), key=lambda x: (abs(x - target), x))
    rng = random.Random(seed(f"root/{spec['table']}/{spec['seat']}/{spec['index']}"))
    return rng.choice([i for i, segment in enumerate(phases) if segment == phase])


def source_game(
    assets: Path,
    spec: dict[str, Any],
    policy: FrozenN08Y,
    deadline: Deadline,
    *,
    qualify: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    lane = RoleLane(assets, spec, deadline)
    opportunities = []
    while not lane.env.done:
        action = focal_choice(policy, lane)
        state = lane.env.state
        if state.pending_decision.kind == DecisionKind.CHOOSE_ROLE:
            legal = candidates(lane.env)
            opportunities.append(
                dict(
                    prefix=len(lane.actions),
                    round=state.round_index,
                    order=state.role_selection_position,
                    original=action,
                    legal=list(legal.items()),
                    observation=observation(lane.env, lane.seat),
                )
            )
        lane.transition(action)
    outcome = lane.result()
    outcome["opportunities"] = opportunities
    ordinal = select_root(spec, opportunities)
    root = opportunities[ordinal]
    target_prefix = root["prefix"]
    replay = RoleLane(assets, spec, deadline, track_public=True)
    while len(replay.actions) < target_prefix and not replay.env.done:
        replay.transition(focal_choice(policy, replay))
    if replay.actions != outcome["actions"][:target_prefix] or len(replay.actions) != target_prefix:
        raise ValueError("sampled source prefix did not reproduce")
    env = replay.env
    original = focal_choice(policy, replay)
    if original != root["original"] or observation(env, replay.seat) != root["observation"]:
        raise ValueError("reloaded original role observation differs")
    context = SearchContext.capture(replay.memory, env.action_mask(), "choose_role")
    if qualify:
        state = env.state
        opponent = state.players[(replay.seat + 1) % 4]
        deck = state.plantation_deck[:]
        vp = opponent.secret_vp
        state.plantation_deck.reverse()
        opponent.secret_vp += 1
        try:
            if (
                observation(env, replay.seat) != root["observation"]
                or focal_choice(policy, replay) != original
            ):
                raise ValueError("real hidden state affected N08_Y role choice")
            if PublicMemory._public_copy(env.observe_structured(replay.seat)) != context.visible:
                raise ValueError("real hidden state affected public reconstruction inputs")
        finally:
            state.plantation_deck[:] = deck
            opponent.secret_vp = vp
    return outcome, dict(
        **root,
        ordinal=ordinal,
        phase=3 * ordinal // len(opportunities),
        context=asdict(context),
        bots=replay.capture_bots(),
    )


def sampled_env(root: dict[str, Any], focus: int, world_seed: int) -> ReplayEnv:
    reconstructed = world(context_from(root["context"]), world_seed)
    state = reconstructed.state
    state.pending_decision = replace(
        state.pending_decision,
        context={
            "available_roles": tuple(r for r in FOUR_PLAYER_ROLES if r in state.available_roles)
        },
    )
    env = ReplayEnv(reconstructed.config)
    env.state = state
    if (
        env.agent_selection != focus
        or list(candidates(env).items()) != root["legal"]
        or observation(env, focus) != root["observation"]
        or PublicMemory._public_copy(env.observe_structured(focus)) != root["context"]["visible"]
    ):
        raise ValueError("sampled world differs from source observation or legal actions")
    return env


def fork_batch(
    assets: Path,
    spec: dict[str, Any],
    root: dict[str, Any],
    rep: int,
    policy: FrozenN08Y,
    deadline: Deadline,
) -> dict[str, Any]:
    key = f"{spec['split']}/{spec['table']}/{spec['index']}/{spec['seat']}/{rep}"
    world_seed = seed(f"world/{key}")
    streams = {seat: seed(f"policy/{key}/{seat}") for seat in range(4)}
    forks = []
    initial_hash = None
    for action, role in root["legal"]:
        env = sampled_env(root, spec["seat"], world_seed)
        digest = state_hash(env.state)
        if initial_hash is None:
            initial_hash = digest
            deck_hash = hashlib.sha256(
                encoded([p.value for p in env.state.plantation_deck])
            ).hexdigest()
        if digest != initial_hash:
            raise ValueError("candidate sampled a different initial world")
        lane = RoleLane(
            assets,
            spec,
            deadline,
            sampled=env,
            bot_state=root["bots"],
            streams=streams,
        )
        if focal_choice(policy, lane) != root["original"]:
            raise ValueError("sampled state changed original N08_Y choice")
        lane.transition(action)
        while not lane.env.done:
            lane.transition(focal_choice(policy, lane))
        result = terminal(lane.env, lane.seat)
        replay = world(context_from(root["context"]), world_seed)
        cold_replay(replay.state, lane.actions, result["state_hash"], deadline)
        forks.append(dict(action=action, role=role, actions=lane.actions, **result))
    return dict(
        rep=rep,
        world_seed=world_seed,
        world_hash=initial_hash,
        deck_hash=deck_hash,
        streams=streams,
        forks=forks,
    )


def rank_rows(record: dict[str, Any]) -> list[dict[int, int]]:
    allowed = [action for action, _ in record["root"]["legal"]]
    rows = []
    reps = record["worlds"]
    if [row["rep"] for row in reps] != list(range(1, 9)):
        raise ValueError("incomplete ordered screen worlds")
    if len({row["world_seed"] for row in reps}) != 8:
        raise ValueError("world seed reuse within one root")
    for row in reps:
        ranks = {fork["action"]: fork["rank"] for fork in row["forks"]}
        if [fork["action"] for fork in row["forks"]] != allowed or any(
            r not in range(1, 5) for r in ranks.values()
        ):
            raise ValueError("incomplete role coverage or invalid rank")
        rows.append(ranks)
    return rows


def pick(rows: list[dict[int, int]], original: int) -> int:
    return min(rows[0], key=lambda act: (sum(row[act] for row in rows), act != original, act))


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_table = {table: [[] for _ in range(SEEDS)] for table in MAIN_TABLES}
    roots = []
    for record in records:
        spec, root = record["spec"], record["root"]
        rows = rank_rows(record)
        original = root["original"]
        chosen = pick(rows[:4], original)
        gain = sum(row[original] - row[chosen] for row in rows[4:]) / 4
        by_table[spec["table"]][spec["index"]].append(gain)
        roles = dict(root["legal"])
        roots.append(
            dict(
                table=spec["table"],
                index=spec["index"],
                seat=spec["seat"],
                phase=root["phase"],
                round=root["round"],
                order=root["order"],
                original=roles[original],
                chosen=roles[chosen],
                changed=original != chosen,
                gain=gain,
                legal=len(roles),
                unique_decks=len({r["deck_hash"] for r in record["worlds"]}),
                selection_gain=sum(row[original] - row[chosen] for row in rows[:4]) / 4,
            )
        )
    for cells in by_table.values():
        if any(len(cell) != 4 for cell in cells):
            raise ValueError("incomplete seed/seat block")
    by_seed = np.asarray([[sum(cell) / 4 for cell in by_table[t]] for t in MAIN_TABLES])
    rng = random.Random(20261210)
    indices = np.asarray([[rng.randrange(SEEDS) for _ in range(SEEDS)] for _ in range(10_000)])
    points = by_seed.mean(axis=1)
    draws = by_seed[:, indices].mean(axis=2)

    def interval(values: np.ndarray) -> list[float]:
        return np.quantile(values, [0.025, 0.975], method="linear").tolist()

    combined = float(points.mean())
    ci = interval(draws.mean(axis=0))
    breakdown = {}
    for table, point, samples in zip(MAIN_TABLES, points, draws, strict=True):
        subset = [row for row in roots if row["table"] == table]
        breakdown[table] = dict(
            gain=float(point),
            ci=interval(samples),
            n=len(subset),
            changed=sum(row["changed"] for row in subset),
            improved=sum(row["gain"] > 0 for row in subset),
            tied=sum(row["gain"] == 0 for row in subset),
            worsened=sum(row["gain"] < 0 for row in subset),
            original_roles=Counter(row["original"] for row in subset),
            chosen_roles=Counter(row["chosen"] for row in subset),
            phases=Counter(str(row["phase"]) for row in subset),
            orders=Counter(str(row["order"] + 1) for row in subset),
        )
    return dict(
        n=len(roots),
        gain=combined,
        ci=ci,
        gate_met=combined >= 0.10 and ci[0] > 0 and all(points >= 0),
        forks=sum(row["legal"] * 8 for row in roots),
        tables=breakdown,
        roots=roots,
    )


def setup_worker(end: float, commit: str) -> None:
    global worker_end, worker_commit, worker_policy
    worker_end, worker_commit = end, commit
    worker_policy = FrozenN08Y(BACKUP / ASSET_NAME)


def work(spec: dict[str, Any]) -> tuple[int, float]:
    before = time.monotonic()
    resources()
    path = case_path(spec)
    if old := load(path):
        if old["spec"] != spec or old["commit"] != worker_commit:
            raise ValueError(f"case identity conflict: {path}")
        return sum(len(row["forks"]) for row in old["worlds"]), 0.0
    end = worker_end - 15
    deadline = Deadline(end, MAX_CASE_SECONDS)
    qualify = spec["split"] == "eng"
    assets = BACKUP / ASSET_NAME
    baseline, root = source_game(assets, spec, worker_policy, deadline, qualify=qualify)
    reps = 2 if qualify else 8
    worlds = [
        fork_batch(assets, spec, root, rep, worker_policy, deadline) for rep in range(1, reps + 1)
    ]
    record = dict(commit=worker_commit, spec=spec, source=baseline, root=root, worlds=worlds)
    deadline.check()
    save(path, record)
    return reps * len(root["legal"]), time.monotonic() - before


def qualify(end: float, commit: str) -> dict[str, Any]:
    setup_worker(end, commit)
    fixture = N08_ORIGINAL / "engineering/T_X/seed00_seat0.json.gz"
    digest = "903da0ef921beb1967e7ff7c524e2d4f646d7280ed3805faad5ee2a16d10e68d"
    checked(PRIMARY / fixture, digest)
    record = json.loads(gzip.decompress(checked(BACKUP / fixture, digest).read_bytes()))
    lane = RoleLane(BACKUP / ASSET_NAME, record["spec"], Deadline(end, MAX_CASE_SECONDS))
    trace = []
    while not lane.env.done:
        action = focal_choice(worker_policy, lane)
        trace.append(action)
        lane.transition(action)
    actual, expected = lane.result(), record["scene"]["Y"]
    if (
        actual["actions"] != expected["actions"]
        or actual["state_hash"] != expected["state_hash"]
        or trace != [row["actual_action_id"] for row in expected["focal_choices"]]
    ):
        raise ValueError("zero intervention changed historical N08_Y trajectory")
    specs = [specification("eng", t, i, s) for t, i, s in QUALIFICATION_CASES]
    counts = [work(spec)[0] for spec in specs]
    cases = [load(case_path(spec)) for spec in specs]
    covered = {len(row["legal"]) for case in cases for row in case["source"]["opportunities"]}
    if covered != {4, 5, 6, 7}:
        raise ValueError(f"role selection coverage incomplete: {covered}")
    if not any(len({r["deck_hash"] for r in c["worlds"]}) > 1 for c in cases):
        raise ValueError("public sampler did not vary any qualification deck")
    rows = [{1: 2, 2: 2, 3: 2}, {1: 3, 2: 2, 3: 2}]
    reversed_rows = [dict(reversed(list(row.items()))) for row in rows]
    if pick(rows, 3) != 3 or pick(rows, 1) != 2 or pick(reversed_rows, 1) != 2:
        raise ValueError("role tie precedence follows enumeration")
    return dict(
        qualified=True,
        commit=commit,
        historical_hash=actual["state_hash"],
        historical_actions=len(trace),
        legal_counts=sorted(covered),
        engineering_roots=len(cases),
        engineering_forks=sum(counts),
    )


def verify_parent_source(record: dict[str, Any], end: float) -> tuple[int, int]:
    """Verify an inherited root and exercise role selection after an eventless transition."""
    if record["commit"] != PARENT_COMMIT:
        raise ValueError("unexpected parent case commit")
    deadline = Deadline(end, MAX_CASE_SECONDS)
    focus = record["spec"]["seat"]
    env = ReplayEnv()
    env.state = new_game(seed=record["spec"]["seed"])
    memory = PublicMemory(env.observe_structured(focus))
    root = record["root"]
    eventless_role_boundaries = 0
    root_verified = 0
    for prefix, action in enumerate(record["source"]["actions"]):
        deadline.check()
        if prefix == root["prefix"]:
            context = asdict(SearchContext.capture(memory, env.action_mask(), "choose_role"))
            if encoded(context) != encoded(root["context"]):
                raise ValueError("updated public tracker changed an inherited source context")
            if observation(env, focus) != root["observation"]:
                raise ValueError("inherited observation did not reproduce")
            root_verified += 1
        old_sequence, old_role = env.state.event_sequence, env.state.current_role
        apply_action(env.state, action_from_dict(action))
        visible = env.observe_structured(focus)
        memory.update(visible)
        if (
            old_sequence == env.state.event_sequence
            and old_role is not None
            and env.state.pending_decision is not None
            and env.state.pending_decision.kind == DecisionKind.CHOOSE_ROLE
        ):
            context = SearchContext.capture(memory, env.action_mask(), "choose_role")
            rebuilt = world(context, seed(f"recheck/{record['spec']['seed']}/{prefix}"))
            if list(candidates(env)) != list(candidates(rebuilt)) or observation(
                env, env.agent_selection
            ) != observation(rebuilt, env.agent_selection):
                raise ValueError("eventless phase transition did not reconstruct")
            eventless_role_boundaries += 1
    if root_verified != 1 or state_hash(env.state) != record["source"]["state_hash"]:
        raise ValueError("inherited source terminal or selected prefix did not cold-replay")
    return root_verified, eventless_role_boundaries


def requalify(
    end: float,
    commit: str,
    parent: dict[str, Any],
    specs: list[dict[str, Any]],
) -> dict[str, Any]:
    prior = load(Path("qualification.json.gz"))
    if not prior or prior["commit"] != PARENT_COMMIT or not prior["qualified"]:
        raise ValueError("missing parent qualification")
    exit_receipts = sorted((BACKUP / RUN / "launches").glob("*/exit.json"))
    failures = [
        path
        for path in exit_receipts
        if json.loads(path.read_bytes())["output_sha256"] == PARENT_EXIT_SHA
    ]
    if len(failures) != 1:
        raise ValueError("missing unique parent exit receipt")
    relative = failures[0].relative_to(BACKUP / RUN)
    failure = json.loads(mirror(relative))
    if failure["exit_code"] != 1 or failure["survivors"] or failure["cutoff"] != end:
        raise ValueError("parent failed exit or cutoff differs")
    for target in (PRIMARY, BACKUP):
        checked(target / RUN / relative.with_name("output.log"), PARENT_EXIT_SHA)

    # Rebuild every saved root from its semantic source trace. Equality covers the
    # public observation, exact unseen/discard ledger, and mask used by every old fork.
    engineering = [specification("eng", t, i, s) for t, i, s in QUALIFICATION_CASES]
    saved_eng = 0
    inherited: dict[str, str] = {}
    transitions = 0
    for spec in [*engineering, *specs]:
        path = case_path(spec)
        record = load(path)
        if record is None or record["commit"] == commit:
            continue
        if record["spec"] != spec:
            raise ValueError("inherited source case specification differs")
        _, silent = verify_parent_source(record, end)
        transitions += silent
        if spec["split"] == "eng":
            saved_eng += 1
        else:
            rank_rows(record)
            inherited[path.as_posix()] = sha(BACKUP / RUN / path)
    if saved_eng != len(engineering) or not transitions:
        raise ValueError("repair did not requalify inherited and eventless roots")
    return dict(
        **{k: v for k, v in prior.items() if k != "commit"},
        commit=commit,
        parent=parent["commit"],
        parent_exit_sha=sha(failures[0]),
        inherited=inherited,
        eventless_boundaries=transitions,
    )


def calculate(until: float, workers: int) -> None:
    resources()
    parent = load(Path("freeze.json.gz"))
    if not parent or parent["commit"] != PARENT_COMMIT:
        raise ValueError("repair requires unchanged frozen parent run")
    existing = load(Path("freeze-r2.json.gz"))
    commit = frozen_source() if existing is None else existing["commit"]
    if frozen_source() != commit:
        raise ValueError("checkout differs from frozen execution commit")
    manifest = dict(
        commit=commit,
        protocol=RUN,
        until=until,
        asset_sha256=verify_assets(),
        seeds=verify_seeds(),
        table_labels={t: TABLES[t] for t in MAIN_TABLES},
        max_workers=workers,
    )
    if encoded({k: v for k, v in manifest.items() if k != "commit"}) != encoded(
        {k: v for k, v in parent.items() if k != "commit"}
    ):
        raise ValueError("engineering repair changed the frozen run schedule or identities")
    save(Path("freeze-r2.json.gz"), manifest)
    specs = [
        specification("screen", table, index, seat)
        for index in range(SEEDS)
        for table in MAIN_TABLES
        for seat in range(4)
    ]
    result = load(Path("qualification-r2.json.gz"))
    if result is None:
        result = requalify(until, commit, parent, specs)
        save(Path("qualification-r2.json.gz"), result)
    if not result["qualified"] or result["commit"] != commit:
        raise ValueError("qualification identity mismatch")
    print(json.dumps(result), flush=True)
    done = forks = 0
    pending = []
    for spec in specs:
        if record := load(case_path(spec)):
            path = case_path(spec)
            old_sha = result["inherited"].get(path.as_posix())
            inherited = record["commit"] == PARENT_COMMIT and old_sha == sha(BACKUP / RUN / path)
            if (record["commit"] != commit and not inherited) or record["spec"] != spec:
                raise ValueError("saved screen case has another identity")
            rank_rows(record)
            done += 1
            forks += sum(len(row["forks"]) for row in record["worlds"])
        else:
            pending.append(spec)
    print(f"screen resumed {done}/192 roots; {forks} continuations", flush=True)
    source = iter(pending)
    while batch := list(islice(source, 8 * workers)):
        with ProcessPoolExecutor(
            max_workers=workers, initializer=setup_worker, initargs=(until, commit)
        ) as pool:
            for offset in range(0, len(batch), workers):
                resources()
                Deadline(until - 15).check()
                if time.time() + MAX_CASE_SECONDS + 30 >= until:
                    raise TimeoutError("insufficient time for another bounded root")
                group = batch[offset : offset + workers]
                for spec, (count, elapsed) in zip(group, pool.map(work, group), strict=True):
                    done += 1
                    forks += count
                    print(
                        f"{done}/192 roots; {forks} continuations; {spec['table']} "
                        f"{spec['index']}:{spec['seat']} {elapsed:.1f}s",
                        flush=True,
                    )
    records = [load(case_path(spec)) for spec in specs]
    if not all(records):
        raise ValueError("missing root after screen")
    result = summarize(records)
    save(Path("summary.json.gz"), result)
    print(json.dumps({k: v for k, v in result.items() if k != "roots"}), flush=True)


def supervise(until: float) -> None:
    start = time.time()
    deadline = time.monotonic() + until - start
    relative = Path("launches", str(int(start * 1000)))
    directory = BACKUP / RUN / relative
    directory.mkdir(parents=True, exist_ok=False)
    child = None
    process_ids: set[tuple[int, int]] = set()
    job = Job()
    error = None
    try:
        with (directory / "output.log").open("xb") as output:
            child = subprocess.Popen(
                [sys.executable, "-u", __file__, *sys.argv[1:], "--inside-job"],
                cwd=ROOT,
                env={
                    **os.environ,
                    "PYTHONUTF8": "1",
                    "OMP_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                },
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=0x08000004,
            )
            job.resume(child)
            while child.poll() is None:
                for pid in job.pids():
                    if item := identity(pid):
                        process_ids.add((pid, item.created_ticks))
                if time.time() >= until or time.monotonic() >= deadline:
                    raise TimeoutError("native cutoff")
                time.sleep(0.5)
    except BaseException as exc:
        error = repr(exc)
        raise
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=5)
        settle = min(time.monotonic() + 5, deadline)
        survivors = live_identities(process_ids)
        while survivors and time.monotonic() < settle:
            time.sleep(0.1)
            survivors = live_identities(process_ids)
        receipt = dict(
            scope="qualification_and_stage_one",
            started=start,
            finished=time.time(),
            cutoff=until,
            exit_code=None if child is None else child.returncode,
            error=error,
            processes=sorted(process_ids),
            survivors=survivors,
            output_sha256=sha(directory / "output.log"),
        )
        mirror(relative / "exit.json", encoded(receipt))
        copy_verified(directory / "output.log", PRIMARY / RUN / relative / "output.log")
        print(json.dumps(receipt), flush=True)
        if survivors:
            raise RuntimeError(f"native Job survivors: {survivors}")
    if child.returncode:
        raise SystemExit(child.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 6), default=4)
    parser.add_argument("--inside-job", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    stop = datetime.fromisoformat(args.until)
    if stop.utcoffset() is None:
        parser.error("--until requires a time zone")
    if args.inside_job:
        calculate(stop.timestamp(), args.workers)
    else:
        with controller_lock(BACKUP / RUN):
            supervise(stop.timestamp())


if __name__ == "__main__":
    main()
