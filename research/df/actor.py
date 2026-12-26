"""One actor observation at a time; no debug channel in the decision path."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from typing import Any

import numpy as np
import psutil
from features import features
from metrics import Tracker

import r40_game as rg
from land_memory import Memory, projection
from land_ops import (
    ASSETS,
    encode,
    guard,
    pack,
    read,
    require,
    rules,
    sha,
    unpack,
)

cache: dict = {}
fingerprint = ""


def init() -> None:
    global fingerprint
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    from r40_plan import ROOTS

    rg.experts.ROOTS = tuple(ROOTS)
    rg.init()
    fingerprint = sha(encode(rules()))
    import torch

    torch.use_deterministic_algorithms(True)


def models(spec: tuple, arm: str) -> list:
    from inputs import ECO, SRC
    from network import Economic

    from land_model import Branch
    from land_ops import ARMS, FIX, old

    require(arm in ARMS + FIX + ["B10"], "label")
    domain = (
        ECO if arm.endswith("0") and arm != "B10" else SRC if arm in ("P", "B10") else "R" + arm[-1]
    )
    key = (spec, arm, domain, arm[0], "B" if arm == "B10" else "C", len(spec))
    if key not in cache:
        if len(cache) > 12:
            cache.clear()
        parents = json.loads(read("parents.json"))
        if arm in parents:
            require(spec == tuple(map(tuple, parents[arm])), "manifest identity")
        result: list = []
        for path, h in spec:
            is_old = [path, h] in parents["P"] + parents["B10"]
            raw = old(path, SRC) if is_old else old(path, ECO) if domain == ECO else read(path)
            require(sha(raw) == h, "hash")
            c = unpack(raw)
            if arm in ("P", "B10"):
                require([path, h] in parents[arm], "frozen")
                net = Branch()
            else:
                net = Economic()
                if is_old:
                    require([path, h] in parents["P"], "C10")
                    c["model"].update(
                        {"entity.weight": net.entity.weight, "option.weight": net.option.weight}
                    )
                else:
                    require(
                        c["arm"] == arm[0]
                        and (
                            (domain == ECO and c["cursor"] == 12288)
                            or (domain != ECO and c["label"] == arm)
                        )
                        and c["land"] == "C"
                        and c["schema"] == "economic-v1",
                        "arm",
                    )
            require(c["rep"] == len(result) + 1 or len(spec) == 1, "member order")
            net.load_state_dict(c["model"], strict=True)
            result.append(net.eval())
        cache[key] = result
    return cache[key]


def probs(nets: list, x: list, n: int) -> Any:
    import torch

    values = [net(*x) for net in nets]
    require(all(torch.isfinite(v).all() and torch.isfinite(y).all() for v, y in values), "finite")
    return torch.stack([s[0, :n].double().softmax(0) for s, _ in values]).mean(0)


def play(arg: tuple) -> tuple:
    import torch

    import full_evolver_policy as f
    from n09_random_evolver_audit import strategy
    from puerto_rico.rl.expert_pool_storage_v2 import Lane
    from sprint_features import augment

    plan, arm, spec, sample, probe = arg
    guard(True)
    start = time.perf_counter()
    from land_ops import ARMS, FIX

    require(
        (plan["panel"] == "FIX" and arm in FIX)
        or (plan["panel"] == "REP" and arm in ARMS)
        or (sample and plan["panel"] == "R" + arm[-1]),
        "panel identity",
    )
    nets = models(spec, arm)
    require(len(nets) == (1 if sample else 3), "mode")
    seat = plan["seat"]
    others = tuple(j for j in range(4) if j != seat)
    mix = plan["domain"].endswith("MIX")
    if mix:
        from puerto_rico.bots.random_bot import RandomBot

        bot = RandomBot(seed=plan["random_seed"])
        lineup = plan["lineup"]
        others = tuple((seat + k) % 4 for k, v in enumerate(lineup, 1) if isinstance(v, int))
        bseat = (seat + 1 + lineup.index("B10")) % 4
        rseat = (seat + 1 + lineup.index("Random")) % 4
        bnets = models(tuple(map(tuple, json.loads(read("parents.json"))["B10"])), "B10")
    tracker = Tracker(seat)
    pool, rows, seeds = rg.opponents(plan, others)
    for j in others:
        expected = (
            plan["lineup"][(j - seat) % 4 - 1] if plan["lineup"] else strategy(plan["namespace"], j)
        )
        require(
            rows[str(j)] == expected and seeds[str(j)] == rg.ui._policy_seed(plan["namespace"], j),
            "stream",
        )

    class Table(Lane):
        def _make_bots(self) -> None:
            from puerto_rico.core.replay import state_hash

            require(state_hash(self.env.state) == plan["opening"], "opening")
            self.memory = Memory(projection(self.env.state, 0))
            self.prefix = hashlib.sha256()

        def step(self, a: int) -> None:
            tracker.before(self.env, a)
            super().step(a)
            tracker.after(self.env.state)
            self.prefix.update(int(a).to_bytes(8, "little"))
            self.memory.update(projection(self.env.state, self.memory.seq))
            if probe:
                from land_review import oracle

                oracle(self.env.state, self.memory)

        def advance(self) -> None:
            while not self.env.done:
                a = pool.apply(rg.ui.make_frame(self.env, others))
                if self.env.agent_selection == seat:
                    require(a is None, "actor")
                    return
                if mix and self.env.agent_selection in (bseat, rseat):
                    who = self.env.agent_selection
                    mask = self.env.action_mask(who)
                    if who == rseat:
                        a = bot.act({}, self.env.state.pending_decision, mask)
                    else:
                        with torch.inference_mode():
                            ids = f.legal_ids(mask)
                            a = ids[0]
                            if len(ids) > 1:
                                st = self.env.state
                                data = augment(
                                    st,
                                    self.env._micro,
                                    mask,
                                    ids,
                                    f.encode(st, self.env._micro, mask, ids),
                                )
                                values = [
                                    torch.from_numpy(t[None])
                                    for t in (*data, self.memory.features("B"))
                                ]
                                a = ids[int(probs(bnets, values, len(ids)).argmax())]
                require(a is not None, "opponent")
                self.step(a)
                self.expert_actions += 1

    table = Table(ASSETS, plan)
    env = table.env
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "schema",
    )
    rng = torch.Generator().manual_seed(plan["sampling_seed"])
    trajectory = []
    trace = []
    categories = []
    prefixes = []

    errors = [0.0, 0.0]
    checks = 0
    phases: Counter = Counter()

    with torch.inference_mode():
        while not env.done:
            mask = env.action_mask(seat)
            ids = f.legal_ids(mask)
            index = 0
            if len(ids) > 1:
                kind = env.state.pending_decision.kind.value
                phases[kind] += 1
                data = augment(
                    env.state, env._micro, mask, ids, f.encode(env.state, env._micro, mask, ids)
                )
                raw = table.memory.features("C")
                data = (*data, raw)
                if arm != "P":
                    data = (*data, *features(env.state, env._micro, ids, arm[0]))
                x = [torch.from_numpy(t[None]) for t in data]
                if sample:
                    logits, v = nets[0](*x)
                    require(torch.isfinite(logits).all() and torch.isfinite(v).all(), "scores")
                    index = int(torch.multinomial(logits.softmax(1), 1, generator=rng).item())
                    trajectory.append(
                        (*data, index, float(logits.log_softmax(1)[0, index]), float(v[0]))
                    )
                else:
                    dist = probs(nets, x, len(ids))
                    index = int(dist.argmax())
                    if (
                        probe
                        and arm != "P"
                        and spec == tuple(map(tuple, json.loads(read("parents.json"))["P"]))
                    ):
                        originals = models(spec, "P")
                        for u, w in zip(nets, originals, strict=True):
                            checks += 1
                            for col, (lhs, rhs) in enumerate(zip(u(*x), w(*x[:4]), strict=True)):
                                errors[col] = max(errors[col], float((lhs - rhs).abs().max()))
                                require(float((lhs - rhs).abs().max()) <= 1e-6, "zero")
                        require(
                            index == int(probs(originals, x[:4], len(ids)).argmax()), "agreement"
                        )
            from features import ActionCodec, B, BuildBuilding, ChoosePlantation, ChooseRole

            category = "other"
            if env._micro is None:
                action = ActionCodec.decode(ids[index], env.state)
                if isinstance(action, ChooseRole):
                    category = "role"
                if isinstance(action, BuildBuilding) and action.building == B.SMALL_MARKET:
                    category = "small_market"
                if (
                    isinstance(action, ChoosePlantation)
                    and action.take_quarry
                    and not env.state.players[seat].quarries
                ):
                    category = "first_quarry"
            elif env.state.pending_decision.kind.value == "colonist_allocation":
                category = "staff"
            categories.append(category)
            prefixes.append(table.prefix.hexdigest()[:24])
            trace.append(ids[index])
            table.step(ids[index])
            table.advance()
    result = table.result()
    scores = result["scores"]
    margin = scores[seat] - (sum(scores.values()) - scores[seat]) / 3
    reward = rg.bonus_reward(
        (2.5 - result["rank"]) / 1.5 + 0.25 * max(-1.0, min(1.0, margin / 20)), result["win"]
    )
    result.update(
        arm=arm,
        feature=arm[0],
        land="C",
        categories=categories,
        prefixes=prefixes,
        weights=spec,
        worker=os.getpid(),
        rules=fingerprint,
        rows=rows,
        streams=seeds,
        phases=phases,
        zero_checks=checks,
        max_error=errors,
        diagnosis=tracker.finish(env.state),
        focal_ids=trace,
        shuffles=table.memory.shuffles,
        choices=sum(phases.values()),
        reward=reward,
        seconds=time.perf_counter() - start,
    )
    if not sample:
        return result, b""
    batch = [torch.from_numpy(np.stack(col)) for col in zip(*trajectory, strict=True)]
    batch.append(torch.full((len(trajectory),), reward, dtype=torch.float32))
    return result, pack(batch)
