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

import r40_game as rg
from land_memory import Memory, projection
from land_ops import (
    ASSETS,
    DIRS,
    FULL,
    SCHEMA,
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
    from land_model import Branch
    from night_ensemble import NightEnsemble

    if (spec, arm) not in cache:
        cache.clear()
        if arm == "N0":
            require(spec == ("N0",), "N0")
            result = [x.net for x in NightEnsemble(DIRS[1] / "cold").members]
        else:
            result = []
            for path, h in spec:
                raw = read(path)
                require(sha(raw) == h, "weight")
                c = unpack(raw)
                net = Branch()
                if h in FULL:
                    net.load_state_dict({**c["model"], "memory.weight": net.memory.weight})
                else:
                    require(c["schema"] == SCHEMA and c["arm"] == arm, "arm")
                    net.load_state_dict(c["model"], strict=True)
                result.append(net.eval())
        cache[(spec, arm)] = result
    return cache[(spec, arm)]


def probs(nets: list, x: list, m: Any, n: int) -> Any:
    import torch

    values = [net(*x) if m is None else net(*x, m) for net in nets]
    require(all(torch.isfinite(s).all() and torch.isfinite(v).all() for s, v in values), "ensemble")
    return torch.stack([s[0, :n].double().softmax(0) for s, _ in values]).mean(0)


def channel(label: str, sample: bool) -> str:
    require(
        label in (("A", "C", "B") if sample else ("N0", "A6", "C6", "B6", "A10", "C10", "B10")),
        "label",
    )
    return "N0" if label == "N0" else label[0]


def play(arg: tuple) -> tuple:
    import torch

    import full_evolver_policy as f
    from n09_random_evolver_audit import strategy
    from puerto_rico.rl.expert_pool_storage_v2 import Lane
    from sprint_features import augment

    plan, label, spec, sample, probe = arg
    arm = channel(label, sample)
    extra = None
    if not sample and label in ("C6", "B6") and plan["domain"].endswith("DEV"):
        locks = json.loads(read("engineering/locks.json" if probe else "locked.json"))
        extra = models(tuple(tuple(i) for i in locks[arm + "10"]), arm)
    guard(True)
    start = time.perf_counter()
    nets = models(spec, arm)
    require(len(nets) == (1 if sample else 3), "mode")
    seat = plan["seat"]
    others = tuple(j for j in range(4) if j != seat)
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
            self.memory = Memory(projection(self.env.state, 0))
            self.prefix = hashlib.sha256()

        def step(self, a: int) -> None:
            super().step(a)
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
    diag = []
    phases: Counter = Counter()
    dev = plan["domain"].endswith("DEV")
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
                x = [torch.from_numpy(t[None]) for t in data]
                mem = table.memory
                raw = np.zeros((14, 4), np.float32) if arm in ("A", "N0") else mem.features(arm)
                m = torch.from_numpy(raw[None]) if arm != "N0" else None
                if sample:
                    logits, v = nets[0](*x, m)
                    require(torch.isfinite(logits).all() and torch.isfinite(v).all(), "scores")
                    index = int(torch.multinomial(logits.softmax(1), 1, generator=rng).item())
                    trajectory.append(
                        (*data, raw, index, float(logits.log_softmax(1)[0, index]), float(v[0]))
                    )
                else:
                    dist = probs(nets, x, m, len(ids))
                    index = int(dist.argmax())
                    if dev:
                        info = dict(
                            prefix=table.prefix.hexdigest(),
                            at=len(table.actions),
                            kind=kind,
                            micro=env._micro is not None,
                            chosen=ids[index],
                            legal=ids,
                        )
                        if arm in ("C", "B"):
                            alt_input = mem.features("C") if arm == "B" else np.zeros_like(raw)
                            alt = torch.from_numpy(alt_input[None])
                            contrast = {}
                            for tag, modelset in [(label, nets), (arm + "10", extra)]:
                                if modelset is None:
                                    continue
                                ref = dist if modelset is nets else probs(modelset, x, m, len(ids))
                                changed = probs(modelset, x, alt, len(ids))
                                contrast[tag] = dict(
                                    tv=float((ref - changed).abs().sum() / 2),
                                    changed=int(ref.argmax() != changed.argmax()),
                                )
                            info.update(
                                contrast=contrast,
                                discard=mem.d.total(),
                                remaining=mem.u.total(),
                                hacienda=kind == "hacienda_option",
                            )
                        diag.append(info)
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
        arm=label,
        weights=spec,
        worker=os.getpid(),
        rules=fingerprint,
        rows=rows,
        streams=seeds,
        phases=phases,
        diagnosis=diag,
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
