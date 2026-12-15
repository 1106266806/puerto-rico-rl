"""Matched early building triples using the original Elite trajectories.

Eligibility depends on the first focal build opportunity and visible resources.
One action is chosen in each of the three legal subsets. Only that decision
can be overridden. Opponents and the frozen reference react to the new state.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import sprint_core as core
import sprint_play as play
import sprint_preference as pref
import sprint_probe as probe
import sprint_stats as stats
from full_evolver_audit import audit
from n09_random_evolver import ROOT, require
from sprint_core import store

PATH = "scripts/sprint_mill.py"
FILES = list(
    dict.fromkeys(pref.FILES + probe.FILES + [PATH, "prompts/prompt244_MATCHED_EARLY_MILL.md"])
)
ARMS = ("M", "A", "P")
SEED, DRAWS, LIMIT = 20261231, 20_000, 256
PROTOCOL = dict(
    source="pairs/base",
    count=768,
    limit=LIMIT,
    seed=SEED,
    draws=DRAWS,
    eligibility="First focal build opportunity in rounds 1-2, all three subsets nonempty",
    order="Ascending original table index, independent of scores",
    action="Elite argmax per subset, ties by lowest action ID, then resume Elite",
    contrasts=["M_vs_A", "M_vs_P"],
    family_alpha=0.05,
    min_gain=0.10,
    resampling="For each draw, seats 0..3 in order, n_s randrange(n_s) each, common triples",
    scope="Conditional one-decision effects with adaptive opponents in the original pair domain.",
)


def digest(data: Any) -> str:
    return store.sha(json.dumps(data, sort_keys=True, allow_nan=False).encode())


def identities() -> tuple[dict, dict, list[dict]]:
    """Bind to prior Elite games only. Do not read model-selection or test outcomes."""
    freeze = store.record("identity/pairs")
    done = store.record("pairs/done")
    parent = store.record("candidates/Elite")
    require(freeze and done and parent, "incomplete reference")
    plans = [core.prev.spec(core.RUN, "preference", i) for i in range(pref.COUNT)]
    require(
        freeze["run"] == parent["run"] == core.RUN == store.RUN
        and done["parent"] == freeze["info"]["parent"] == parent
        and parent["arm"] == "Elite"
        and parent["features"]
        and len(done["hashes"]) == len(plans) == PROTOCOL["count"]
        and freeze["info"]["schedule"] == plans
        and all(len({p[key] for p in plans}) == len(plans) for key in ("seed", "namespace")),
        "reference identity",
    )
    return parent, dict(code=freeze["code"], hashes=done["hashes"]), plans


def source(plan: dict, parent: dict, expected: str) -> dict:
    item = store.record(pref.path(plan["index"]))
    require(item is not None and item["sha"] == expected, "pair identity")
    game = item["base"]
    pref.ev.check(game, plan, dict(parent, arm="Base"))
    return game


def subsets(state: Any, seat: int, actions: tuple) -> dict | None:
    """Match a legal small mill to the presence of its crop, as in the teacher probe."""
    from puerto_rico.core.actions import BuildBuilding, PassOptionalAction
    from puerto_rico.core.enums import BuildingKind as B
    from puerto_rico.core.enums import PlantationType as T
    from puerto_rico.rl.action_codec import ActionCodec as Codec

    fields = {t.kind for t in state.players[seat].plantations}
    matching = {
        mill
        for tile, mill in ((T.INDIGO, B.SMALL_INDIGO_PLANT), (T.SUGAR, B.SMALL_SUGAR_MILL))
        if tile in fields
    }
    groups: dict[str, list[int]] = {k: [] for k in ARMS}
    for action in actions:
        require(
            isinstance(action, (BuildBuilding, PassOptionalAction)), "unexpected builder option"
        )
        if isinstance(action, PassOptionalAction):
            group = "P"
        else:
            group = "M" if action.building in matching else "A"
        groups[group].append(Codec.encode(action))
    require(
        len(groups["P"]) <= 1 and len({i for g in groups.values() for i in g}) == len(actions),
        "builder legal set",
    )
    return {k: sorted(g) for k, g in groups.items()} if all(groups.values()) else None


def opportunity(plan: dict, game: dict) -> dict | None:
    """Stop at the first chance even if ineligible. Never condition on the actual choice."""
    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.enums import DecisionKind as D
    from puerto_rico.core.replay import action_from_dict

    state = new_game(seed=plan["seed"])
    seat = plan["seat"]
    for t, raw in enumerate(game["actions"]):
        if state.round_index > 2:
            return None
        d = state.pending_decision
        require(d is not None, "early termination")
        if d.actor == seat and d.kind == D.CHOOSE_BUILDING_OR_PASS:
            groups = subsets(state, seat, legal_actions(state, seat))
            if groups is None:
                return None
            return dict(
                spec=plan,
                semantic_index=t,
                round=state.round_index,
                groups=groups,
                prefix=digest(game["actions"][:t]),
            )
        apply_action(state, action_from_dict(raw))
    return None


def screen(parent: dict, witness: dict, plans: list[dict]) -> dict:
    """Commit the complete outcome-independent schedule before producing any new games."""
    eligible = []
    for i, plan in enumerate(plans):
        if i % 32 == 0:
            core.guard(seconds=60)
        game = source(plan, parent, witness["hashes"][i])
        case = opportunity(plan, game)
        if case is not None:
            case["source_pointer"] = witness["hashes"][i]
            eligible.append(case)
    require(bool(eligible), "no eligible early mill opportunities")
    return dict(scanned=len(plans), eligible=len(eligible), cases=eligible[:LIMIT])


def decision(groups: dict, keys: list[int], scores: list[float]) -> dict:
    """Use the highest scoring legal member of each disjoint subset."""
    import math

    legal = sorted(k for arm in ARMS for k in groups[arm])
    require(
        all(groups[arm] for arm in ARMS)
        and len(groups["P"]) == 1
        and len(set(legal)) == len(legal) == len(keys) == len(scores)
        and legal == keys
        and all(math.isfinite(z) for z in scores),
        "invalid build candidates",
    )
    positions = {
        arm: max((i for i, key in enumerate(keys) if key in groups[arm]), key=scores.__getitem__)
        for arm in ARMS
    }
    top = max(range(len(keys)), key=scores.__getitem__)
    (original,) = [arm for arm in ARMS if positions[arm] == top]
    return dict(
        original=original,
        keys=keys,
        scores=scores,
        positions=positions,
        ids={arm: keys[i] for arm, i in positions.items()},
    )


class Intervention:
    """Apply a single override to the first non-forced build and retain its input."""

    def __init__(self, case: dict, arm: str | None) -> None:
        import full_evolver_policy as f
        from puerto_rico.core.enums import DecisionKind

        self.column = f.KINDS.index(DecisionKind.CHOOSE_BUILDING_OR_PASS)
        self.case = case
        self.arm = arm
        self.calls = self.changes = 0
        self.event: dict | None = None
        self.inputs: tuple = ()

    def eval(self) -> None:
        pref._model.eval()

    def __call__(self, x: Any, keys: Any, extra: Any) -> tuple:
        import torch

        import full_evolver_policy as f

        scores, value = pref._model(x, keys, extra)
        require(len(x) == 1 and bool(torch.isfinite(scores).all()), "non-finite logits")
        if self.event is None and x[0, 0, self.column].item() == 1:
            ids = keys[0].tolist()
            valid = [k for k in ids if k != f.ACTIONS]
            require(ids == valid + [f.ACTIONS] * (len(ids) - len(valid)), "padding")
            event = decision(self.case["groups"], valid, scores[0, : len(valid)].tolist())
            require(
                round(float(x[0, 0, 16]) * 20) == self.case["round"]
                and int(scores[0].argmax()) == event["positions"][event["original"]],
                "baseline greedy position",
            )
            self.inputs = tuple(t.clone() for t in (x, keys, extra))
            h = hashlib.sha256()
            for t in self.inputs:
                h.update(t.numpy().tobytes())
            self.event = dict(**event, j=self.calls, input_sha=h.hexdigest())
            if self.arm is not None:
                require(self.arm != event["original"], "redundant forced rollout")
                scores = scores.clone()
                scores[0, event["positions"][self.arm]] = scores.max() + 1
                self.changes += 1
        self.calls += 1
        return scores, value

    def check(self, reference: Intervention | None = None) -> None:
        import torch

        require(
            self.event is not None and self.changes == int(self.arm is not None), "override count"
        )
        if reference is not None:
            require(
                self.event == reference.event
                and all(
                    torch.equal(a, b) for a, b in zip(self.inputs, reference.inputs, strict=True)
                ),
                "different pre-decision observations, legal actions or logits",
            )


def verify(game: dict, case: dict, arm: str | None, reference: Intervention | None) -> Intervention:
    """Replay every semantic action, checking all non-forced focal choices against Elite."""
    import torch

    from puerto_rico.core.replay import action_from_dict
    from puerto_rico.rl.action_codec import ActionCodec as Codec

    # The historic audit reserves bare "A" for a different, non-network baseline.
    name = "Base" if arm is None else "Mill_" + arm
    spec = dict(pref._parent, arm=name)
    plan = case["spec"]
    pref.ev.check(game, plan, spec)
    checker = Intervention(case, arm)

    def greedy(data: tuple, selected: int) -> None:
        tensors = [torch.from_numpy(t[None]) for t in data]
        with torch.inference_mode():
            logits, _ = checker(*tensors)
        require(int(logits[0].argmax()) == selected, "unexplained trajectory choice")

    result = audit(game, plan, spec["sha"], name, {}, greedy)
    checker.check(reference)
    t = case["semantic_index"]
    event = checker.event
    require(event is not None, "missing build")
    label = event["original"] if arm is None else arm
    require(
        result["hash"] == game["state_hash"]
        and sum(result["counts"].values()) == checker.calls
        and digest(game["actions"][:t]) == case["prefix"]
        and Codec.encode(action_from_dict(game["actions"][t])) == event["ids"][label],
        "semantic intervention mismatch",
    )
    return checker


def path(case: dict) -> str:
    return f"mill/cases/{case['spec']['index']:04d}"


def task(case: dict) -> dict:
    """Replay the old baseline and produce or verify exactly two alternate trajectories."""
    core.guard(seconds=60)
    plan = case["spec"]
    base = source(plan, pref._parent, case["source_pointer"])
    current = opportunity(plan, base)
    require(
        current and dict(current, source_pointer=case["source_pointer"]) == case, "changed case"
    )
    saved = store.record(path(case))
    enabled = gc.isenabled()
    gc.disable()
    try:
        with play.features(pref._parent["features"]):
            reference = verify(base, case, None, None)
            event = reference.event
            require(event is not None, "missing baseline decision")
            original = event["original"]
            games = {}
            checked = {original: reference.calls}
            for arm in ARMS:
                if arm == original:
                    continue
                core.guard(seconds=45)
                if saved is None:
                    policy = Intervention(case, arm)
                    game = pref.run_one(plan, "Mill_" + arm, policy)
                    policy.check(reference)
                else:
                    game = saved["games"][arm]
                t = case["semantic_index"]
                require(
                    game["rows"] == base["rows"]
                    and game["actions"][:t] == base["actions"][:t]
                    and game["actions"][t] != base["actions"][t],
                    "first difference is not the assigned action",
                )
                checker = verify(game, case, arm, reference)
                if saved is None:
                    require(policy.calls == checker.calls, "online replay length")
                games[arm] = game
                checked[arm] = checker.calls
            output = dict(
                case=case,
                event=event,
                base_hash=base["state_hash"],
                parent_sha=pref._parent["sha"],
                checked=checked,
                games=games,
            )
            require(saved is None or output == saved, "recovered triple differs")
            return output
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def compact(case: dict, parent: dict, record: dict) -> dict:
    """Recover the original arm directly from its existing dual receipt."""
    plan = case["spec"]
    base = source(plan, parent, case["source_pointer"])
    event = record["event"]
    original = event["original"]
    expected = decision(case["groups"], event["keys"], event["scores"])
    require(
        record["case"] == case
        and record["base_hash"] == base["state_hash"]
        and record["parent_sha"] == parent["sha"]
        and all(event[k] == expected[k] for k in expected)
        and original in ARMS
        and set(record["games"]) == set(ARMS) - {original}
        and set(record["checked"]) == set(ARMS)
        and min(record["checked"].values()) > 0,
        "incomplete triple",
    )
    row = dict(spec=plan, original=original, round=case["round"], input_sha=event["input_sha"])
    for arm in ARMS:
        name = "Base" if arm == original else "Mill_" + arm
        game = base if arm == original else record["games"][arm]
        pref.ev.check(game, plan, dict(parent, arm=name))
        stats._check_game(game, name, plan, base["rows"])
        row[arm] = {key: game[key] for key in ("rank", "win", "scores", "state_hash")}
    return row


def compare(rows: list[dict]) -> dict:
    """Paired, seat-stratified draws with each seat's actual number of eligible scenarios."""
    import numpy as np

    require(len(rows) > 0 and len({r["spec"]["index"] for r in rows}) == len(rows), "case IDs")
    ordered = sorted(rows, key=lambda r: (r["spec"]["seat"], r["spec"]["index"]))
    counts = [sum(r["spec"]["seat"] == s for r in ordered) for s in range(4)]
    require(sum(counts) == len(rows), "absolute seats")
    arms = {k: stats._summary(ordered, k) for k in ARMS}
    delta = np.array([[r[k]["rank"] - r["M"]["rank"] for r in ordered] for k in ("A", "P")])
    rng = random.Random(SEED)
    boot = np.empty((2, DRAWS))
    sizes = [n for n in counts for _ in range(n)]
    starts = np.repeat(np.cumsum([0, *counts[:-1]]), counts)
    for start in range(0, DRAWS, 512):
        count = min(512, DRAWS - start)
        idx = (
            np.fromiter(
                (rng.randrange(n) for _ in range(count) for n in sizes),
                dtype=int,
                count=count * len(rows),
            ).reshape(count, len(rows))
            + starts
        )
        boot[:, start : start + count] = delta[:, idx].mean(axis=2)
    limits = np.quantile(boot, [0.0125, 0.9875], axis=1, method="linear")
    out = {}
    for j, arm in enumerate(("A", "P")):
        gain = float(delta[j].mean())
        lo, hi = limits[:, j].tolist()
        groups = np.split(delta[j], np.cumsum(counts)[:-1])
        out["M_vs_" + arm] = dict(
            gain=gain,
            ci=[lo, hi],
            outcomes=[int((np.sign(delta[j]) == x).sum()) for x in (1, 0, -1)],
            first_gain=arms["M"]["first"] - arms[arm]["first"],
            vp_gain=arms["M"]["vp"] - arms[arm]["vp"],
            margin_gain=arms["M"]["margin"] - arms[arm]["margin"],
            gain_by_seat=[float(v.mean()) if len(v) else None for v in groups],
            expand=gain >= PROTOCOL["min_gain"] and lo > 0,
        )
    return dict(arms=arms, comparisons=out)


def run(workers: int) -> None:
    core.setup(False)
    core.guard(seconds=65)
    sys.path.insert(0, str(ROOT / "src"))
    parent, witness, plans = identities()
    code = core.freeze("mill", FILES, dict(parent=parent, pairs=witness, protocol=PROTOCOL))
    schedule = screen(parent, witness, plans)
    require(store.record("mill/schedule", schedule) == schedule, "changed eligibility")
    cases = schedule["cases"]
    print("mill selected", len(cases), "of", schedule["eligible"], "eligible", flush=True)
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(
        max_workers=workers, initializer=pref.init, initargs=(parent,)
    ) as pool:
        for i in range(0, len(cases), 2 * workers):
            core.guard(seconds=65)
            batch = cases[i : i + 2 * workers]
            for case, result in zip(batch, pool.map(task, batch, timeout=1080), strict=True):
                saved = store.record(path(case), result)
                require(saved == result, "triple receipt")
                rows.append(compact(case, parent, saved))
            print(
                "mill",
                len(rows),
                "/",
                len(cases),
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    core.guard()
    require(identities() == (parent, witness, plans), "changed source")
    require(len(rows) == min(LIMIT, schedule["eligible"]), "missing triples")
    results = compare(rows)
    output = dict(
        n=len(rows),
        eligible=schedule["eligible"],
        scanned=schedule["scanned"],
        seats=[sum(r["spec"]["seat"] == s for r in rows) for s in range(4)],
        original={arm: sum(r["original"] == arm for r in rows) for arm in ARMS},
        rounds={str(k): v for k, v in Counter(r["round"] for r in rows).items()},
        new_games=2 * len(rows),
        reused_games=len(rows),
        parent=parent,
        code=code,
        schedule_sha=digest(schedule),
        outcomes_sha=digest(rows),
        protocol=PROTOCOL,
        results=results,
        both_pass=all(c["expand"] for c in results["comparisons"].values()),
    )
    require(store.record("mill/done", output) == output, "mill seal")
    print("mill done", results["comparisons"], flush=True)


def launch(workers: int) -> None:
    """Own the only mill writer with the same native Job and deadlines as followup."""
    from experiment_ops.native import Job, controller_lock

    core.guard(seconds=60)
    core.pilot.source(ROOT, list(dict.fromkeys(core.FILES + FILES)))
    core.setup(False)
    with controller_lock(store.ROOTS[1] / core.RUN / "control/mill"):
        start = time.time()
        stop = time.monotonic() + core.END - start
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", PATH, "--workers", str(workers)],
                cwd=ROOT,
                env=dict(os.environ, PR_SPRINT_MILL_CONTROLLER=core.RUN),
                creationflags=0x00000004,
            )
            job.resume(proc)
            while proc.poll() is None:
                if time.time() >= core.END or time.monotonic() >= stop:
                    raise TimeoutError("mill external cutoff")
                time.sleep(0.25)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            job.close()
            if proc is not None:
                code = proc.wait(timeout=5)
                store.record(
                    f"control/mill/{int(start * 1000)}",
                    dict(
                        command=sys.argv[1:],
                        started=start,
                        finished=time.time(),
                        exit_code=code,
                        closed=True,
                    ),
                )
                print("mill exit", code, "seconds", round(time.time() - start), flush=True)
        raise SystemExit(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=5)
    count = parser.parse_args().workers
    require(1 <= count <= 12, "worker count")
    if os.environ.pop("PR_SPRINT_MILL_CONTROLLER", None) == core.RUN:
        run(count)
    else:
        launch(count)
