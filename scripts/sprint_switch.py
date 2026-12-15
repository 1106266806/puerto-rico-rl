"""Frozen 2x2 role-policy swap on the existing 256 matched blind tables."""

from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any
from unittest.mock import patch

import sprint_core as core
import sprint_crosscheck as cross
import sprint_eval as ev
import sprint_play as play
import sprint_stats as stats
from full_evolver_audit import audit
from n09_random_evolver import ROOT, require
from sprint_core import store

PATH = "scripts/sprint_switch.py"
FILES = cross.FILES + [PATH, "prompts/prompt241_ROLE_SWAP.md"]
PAIRS = [("R", "B"), ("O", "B"), ("S", "R"), ("S", "O")]
SEED = 20261229
_routers: dict[str, Any] = {}


def hybrid(arm: str, role: dict, other: dict) -> dict:
    """Bind both ordered components, including their own encoders, to one composite ID."""
    expected = {"R": ("S", "B"), "O": ("B", "S")}
    require((role["arm"], other["arm"]) == expected[arm], "reversed swap")
    recipe = dict(arm=arm, role=role, other=other, decision="choose_role")
    digest = store.sha(json.dumps(recipe, sort_keys=True, allow_nan=False).encode())
    return dict(**recipe, sha=digest)


def identities() -> dict:
    lock = store.record("selection")
    require(lock is not None and lock["winner"]["arm"] == "Elite", "frozen selection required")
    b, s = play.reference("B"), ev.identity("S", "blind")
    require(
        b == lock["policies"]["B"]
        and lock["winner"] == lock["policies"]["Elite"]
        and s == dict(lock["winner"], arm="S")
        and b["sha"] != s["sha"],
        "component identity",
    )
    return dict(B=b, S=s, R=hybrid("R", s, b), O=hybrid("O", b, s))


class Router:
    """Use the actual decision for encoding, independently check its token at inference."""

    def __init__(self, spec: dict, models: dict, encoders: dict) -> None:
        import full_evolver_policy as f
        from puerto_rico.core.enums import DecisionKind

        self.spec = spec
        self.models = models
        self.encoders = encoders
        self.role = DecisionKind.CHOOSE_ROLE
        self.role_column = f.KINDS.index(self.role)
        self.pending: str | None = None
        self.counts: Counter[str] = Counter()

    def eval(self) -> Router:
        for model in self.models.values():
            model.eval()
        return self

    def encode(self, state: Any, micro: Any, mask: tuple, ids: list) -> tuple:
        require(self.pending is None, "unconsumed observation")
        kind = state.pending_decision.kind
        component = self.spec["role" if kind == self.role else "other"]
        self.pending = component["arm"]
        return self.encoders[self.pending](state, micro, mask, ids)

    def __call__(self, x: Any, keys: Any, candidates: Any) -> tuple:
        require(len(x) == 1, "one live focal actor expected")
        role = x[0, 0, self.role_column].item()
        require(role in (0.0, 1.0), "invalid role token")
        # Check the registered mapping using the independent one-hot decision field.
        arm = "S" if (self.spec["arm"] == "R") == bool(role) else "B"
        require(self.pending == arm, "wrong component features")
        self.pending = None
        self.counts[arm] += 1
        return self.models[arm](x, keys, candidates)


def init(configs: dict) -> None:
    """Validate the historic B fixture before loading the two local CPU checkpoints."""
    play.init(False)
    import full_evolver_policy as f

    models = {}
    encoders = {}
    for name in ("B", "S"):
        policy = configs[name]
        require(type(policy["features"]) is bool, "encoder version")
        models[name] = play.model_for(policy)
        # Capture the exact feature function while its original context is active.
        # Later patches wrap only the single actor, never another stage or process.
        with play.features(policy["features"]):
            encoders[name] = f.encode
    for arm in ("R", "O"):
        _routers[arm] = Router(configs[arm], models, encoders).eval()


def task(item: tuple) -> dict:
    """Play or recover one immutable case. Replay all non-forced focal decisions."""
    import full_evolver_policy as f

    plan, arm = item
    core.guard(seconds=45)
    agent = _routers[arm]
    spec = agent.spec
    game = store.record(f"switch/{arm}/{plan['index']:04d}")
    _, worker, ui, deadline = play._context
    worker.core.lease = deadline(core.STOP, 240)
    enabled = gc.isenabled()
    gc.disable()
    try:
        with patch.object(f, "encode", agent.encode):
            agent.counts.clear()
            if game is None:
                game, _ = play.jobs.full_game(worker, ui, play.experts.ASSETS, plan, agent, False)
                game.update(arm=arm, weights=spec["sha"], routed=dict(agent.counts))
                game = json.loads(json.dumps(game, allow_nan=False))
            ev.check(game, plan, spec)
            require(agent.pending is None, "unfinished live input")
            agent.counts.clear()
            result = audit(game, plan, spec["sha"], arm, {arm: agent})
            counts = result["counts"]
            n_role = counts.get(agent.role.value, 0)
            require(
                result["hash"] == game["state_hash"]
                and agent.pending is None
                and game["routed"] == dict(agent.counts)
                and agent.counts[spec["role"]["arm"]] == n_role
                and agent.counts[spec["other"]["arm"]] == sum(counts.values()) - n_role,
                "replayed hash or stage dispatch",
            )
            game["counts"] = counts
            worker.core.guard()
            return game
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def compute(pool: ProcessPoolExecutor, workers: int, schedule: list, spec: dict) -> list:
    arm = spec["arm"]
    root = "switch/" + arm
    earlier = store.record(root + "/done")
    games = []
    if earlier is not None:
        for p in schedule:
            game = store.record(f"{root}/{p['index']:04d}")
            ev.check(game, p, spec)
            games.append(cross.compact(game))
        require(earlier == dict(policy=spec, games=games, reused=False), "completed arm changed")
    else:
        start = time.monotonic()
        for i in range(0, len(schedule), workers * 2):
            core.guard(seconds=65)
            batch = schedule[i : i + workers * 2]
            results = pool.map(task, [(p, arm) for p in batch], timeout=520)
            for plan, game in zip(batch, results, strict=True):
                ev.check(game, plan, spec)
                saved = store.record(f"{root}/{plan['index']:04d}", game)
                games.append(cross.compact(saved))
            print(
                root,
                len(games),
                "/",
                len(schedule),
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    cross.validate(games, spec, schedule)
    store.record(root + "/done", dict(policy=spec, games=games, reused=False))
    return games


def run(workers: int) -> None:
    core.setup(False)
    core.guard(seconds=60)
    configs = identities()
    schedule = core.schedule()["blind"]
    require(len(schedule) == 256, "blind schedule")
    core.freeze("switch", FILES, dict(policies=configs, plans=schedule, contrasts=PAIRS, seed=SEED))
    games = {}
    with ProcessPoolExecutor(max_workers=workers, initializer=init, initargs=(configs,)) as pool:
        for arm in ("R", "O"):
            games[arm] = compute(pool, workers, schedule, configs[arm])
    core.guard(seconds=15)
    require(configs == identities(), "changed selection")
    if any(store.record("audit/blind/" + arm) is None for arm in ("B", "S")):
        print("switch R and O verified, awaiting original blind audits", flush=True)
        return
    cases, policies = cross.analysis.verified("blind", ["B", "S"])
    for arm in ("B", "S"):
        require(policies[arm] == configs[arm], "reused policy")
        games[arm] = [cross.compact(case[arm]) for case in cases]
        cross.validate(games[arm], configs[arm], schedule)
        store.record(
            "switch/" + arm + "/done", dict(policy=configs[arm], games=games[arm], reused=True)
        )
    for i, case in enumerate(cases):
        require(case["spec"] == schedule[i], "unaligned table")
        for arm in ("R", "O"):
            case[arm] = games[arm][i]
    results = stats.compare(cases, PAIRS, SEED)
    store.record("switch/done", dict(results=results, policies=configs, seed=SEED, contrasts=PAIRS))
    print("switch complete", len(cases), "tables", flush=True)


def launch(workers: int) -> None:
    """Own the only switch writer with the same native Job and deadlines as followup."""
    from experiment_ops.native import Job, controller_lock

    core.guard(seconds=60)
    core.pilot.source(ROOT, list(dict.fromkeys(core.FILES + FILES)))
    core.setup(False)
    with controller_lock(store.ROOTS[1] / core.RUN / "control/switch"):
        start = time.time()
        stop = time.monotonic() + core.END - start
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", PATH, "--workers", str(workers)],
                cwd=ROOT,
                env=dict(os.environ, PR_SPRINT_SWITCH_CONTROLLER=core.RUN),
                creationflags=0x00000004,
            )
            job.resume(proc)
            while proc.poll() is None:
                if time.time() >= core.END or time.monotonic() >= stop:
                    raise TimeoutError("switch external cutoff")
                time.sleep(0.25)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            job.close()
            if proc is not None:
                code = proc.wait(timeout=5)
                store.record(
                    f"control/switch/{int(start * 1000)}",
                    dict(
                        command=sys.argv[1:],
                        started=start,
                        finished=time.time(),
                        exit_code=code,
                        closed=True,
                    ),
                )
                print("switch exit", code, "seconds", round(time.time() - start), flush=True)
        raise SystemExit(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    count = parser.parse_args().workers
    require(1 <= count <= 12, "worker count")
    if os.environ.pop("PR_SPRINT_SWITCH_CONTROLLER", None) == core.RUN:
        run(count)
    else:
        launch(count)
