from functools import lru_cache
from typing import Any

from land_ops import ASSETS, ROOTS, get, guard, pack, psutil, raw, require, rules, unpack

rg: Any
torch: Any
np: Any
Branch: Any
Economic: Any
features: Any
f: Any
augment: Any
Memory: Any
projection: Any
Lane: Any


def init():
    global rg, torch, np, Branch, Economic, features, f, augment, Memory, projection, Lane
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    import r40_game as rg

    rg.experts.ROOTS = tuple(ROOTS)
    rg.init()
    import numpy as np
    import torch
    from features import features
    from network import Economic

    import full_evolver_policy as f
    from land_memory import Memory, projection
    from land_model import Branch
    from puerto_rico.rl.expert_pool_storage_v2 import Lane
    from sprint_features import augment

    torch.use_deterministic_algorithms(True)
    require(
        torch.get_num_threads() == torch.get_num_interop_threads() == 1
        and not torch.cuda.is_initialized(),
        "worker",
    )
    rules()


@lru_cache(12)
def model(h, a):
    net = Economic() if a == "Q" else Branch()
    c = unpack(raw(h))
    require(c["arm"] == a, "load")
    net.load_state_dict(c["model"])
    return net.eval()


def play(arg):
    from puerto_rico.core.scoring import large_building_bonus

    plan, label, h, table, sample = arg
    guard()
    seat = plan["seat"]
    others = tuple(i for i in range(4) if i != seat)
    rows = streams = {}
    if table == "R":
        pool, rows, streams = rg.opponents(plan, others)
        require(all(rows[str(j)] == plan["lineup"][(j - seat) % 4 - 1] for j in others), "rows")
    else:
        nets = [model(v, table) for v in get("inputs.json")[table]]
    learner = model(h, "C")
    rng = torch.Generator().manual_seed(plan["sampling_seed"])
    trajectory = []
    trace = []

    class Game(Lane):
        def _make_bots(self):
            self.mem = [Memory(projection(self.env.state, 0)) for _ in range(4)]

        def advance(self):
            pass

    with torch.inference_mode():
        g = Game(ASSETS, plan)
        env = g.env
        require(
            (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
            == ("basic-4p-v2", 3, 2),
            "rules",
        )
        while not env.done:
            j = env.agent_selection
            mask = env.action_mask(j)
            ids = f.legal_ids(mask)
            a: Any = pool.apply(rg.ui.make_frame(env, others)) if table == "R" else None
            if j == seat or table != "R":
                require(a is None, "learner")
                a = ids[0]
                if len(ids) > 1:
                    s, m = env.state, env._micro
                    data = (
                        *augment(s, m, mask, ids, f.encode(s, m, mask, ids)),
                        g.mem[j].features("C"),
                    )
                    if j != seat and table == "Q":
                        data = (*data, *features(s, m, ids, "Q"))
                    x = [torch.from_numpy(v[None]) for v in data]
                    if j == seat and sample:
                        logits, value = learner(*x)
                        require(
                            torch.isfinite(logits).all() and torch.isfinite(value).all(), "numeric"
                        )
                        k = int(torch.multinomial(logits.softmax(1), 1, generator=rng).item())
                        trajectory.append(
                            (*data, k, float(logits.log_softmax(1)[0, k]), float(value[0]))
                        )
                    else:
                        ns = [learner] if j == seat else nets
                        prob = torch.stack(
                            [n(*x)[0][0, : len(ids)].double().softmax(0) for n in ns]
                        ).mean(0)
                        require(torch.isfinite(prob).all(), "probs")
                        k = int(prob.argmax())
                    a = ids[k]
            require(a in ids, "illegal")
            trace.append((int(j), int(a), len(ids), len(g.actions)))
            g.step(a)
            for z in [seat] if table == "R" else range(4):
                mem = g.mem[z]
                mem.update(projection(env.state, mem.seq))
        r = g.result()
        board = []
        for p in env.state.players:
            total = env.final_scores[p.seat]
            chips = p.secret_vp
            bonus = large_building_bonus(p)
            board.append([total, chips, total - chips - bonus, bonus, p.doubloons + p.total_goods])
        keys = [(v[0], v[4]) for v in board]
        best = max(keys)
        share = (keys[seat] == best) / keys.count(best)
        require(share == r["win"] and r["rank"] == 1 + sum(x > keys[seat] for x in keys), "share")
        choices = sum(j == seat and n > 1 for j, _, n, _ in trace)
        r.update(
            board=board,
            trace=trace,
            choices=choices,
            table=table,
            label=label,
            weight=h,
            rows=rows,
            streams=streams,
            reward=share,
        )
        if not sample:
            return r, b""
        require(choices == len(trajectory) > 0, "PPO decisions")
        batch = [torch.from_numpy(np.stack(v)) for v in zip(*trajectory, strict=True)]
        batch.append(torch.full((choices,), share, dtype=torch.float32))
        return r, pack(batch)
