"""Research-only adapter. The battle checkout stays read-only."""

import io
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from experiment_ops.core import Deadline

import sprint_experts as experts
import sprint_play as play
from n09_random_evolver_audit import strategy
from r40_plan import ASSETS, require, sha

ui: Any
loader: Any


def init() -> None:
    global ui, loader
    experts.init()
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    from puerto_rico.rl import expert_pool_storage_v2 as storage
    from puerto_rico.server import battle_evolver_assets as loader
    from puerto_rico.server import battle_evolver_policy as ui

    class TableEnv(storage.PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    storage.PuertoRicoEnv = TableEnv


def opponents(plan: dict, others: tuple) -> tuple:
    namespace = plan["namespace"]
    pool = ui.EvolverPolicyState(ASSETS, others, namespace)
    runtime, adapter = loader._load_modules(ASSETS.resolve())
    rows = {}
    seeds = {}
    for seat in others:
        seed = ui._policy_seed(namespace, seat)
        seeds[str(seat)] = seed
        rng = runtime.VBRng(seed)
        draws = [6 + int(runtime.binary("*", rng.random(), 2000)) for _ in range(4)]
        row = draws[seat]
        require(row == strategy(namespace, seat), "VB draw")
        if plan["lineup"] is not None:
            row = plan["lineup"][(seat - plan["seat"]) % 4 - 1]
            require(6 <= row <= 2005, "invalid row")
            policy = adapter.EvolverPolicy(ASSETS / "model", seed=seed, row=row)
            for _ in draws:
                policy.engine.rnd()
            loader._attach_transport_compatibility(policy, adapter.GOODS)
            pool._policies[seat] = policy
        rows[str(seat)] = row
    return pool, rows, seeds


def bonus_reward(original: float, share: float) -> float:
    return 0.6 * original + 0.4 * (share - 0.25) / 0.75


def full_game(worker: Any, bonus: bool, plan: dict, model: Any, sample: bool) -> tuple:
    import numpy as np
    import torch

    import full_evolver_policy as f
    from puerto_rico.rl.expert_pool_storage_v2 import Lane

    seat = plan["seat"]
    others = tuple(j for j in range(4) if j != seat)
    pool, rows, seeds = opponents(plan, others)

    class Table(Lane):
        def _make_bots(self) -> None:
            self.pool = pool

        def advance(self) -> None:
            while not self.env.done:
                if self.micro_actions % 32 == 0:
                    worker.core.guard()
                a = self.pool.apply(ui.make_frame(self.env, others))
                if self.env.agent_selection == seat:
                    require(a is None, "AI leakage")
                    return
                require(a is not None, "AI missing")
                self.step(a)
                self.expert_actions += 1

    table = Table(worker.core.assets, plan)
    env = table.env
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "engine",
    )
    rng = torch.Generator().manual_seed(plan["sampling_seed"])
    trajectory = []
    phases = []
    trace = []
    model.eval()
    with torch.inference_mode():
        while not env.done:
            require(env.agent_selection == seat, "actor")
            mask = env.action_mask(seat)
            ids = f.legal_ids(mask)
            index = 0
            if len(ids) > 1:
                phases.append(env.state.pending_decision.kind.value)
                data = f.encode(env.state, env._micro, mask, ids)
                logits, v = model(*[torch.from_numpy(x[None]) for x in data])
                require(
                    bool(torch.isfinite(logits).all()) and bool(torch.isfinite(v).all()), "scores"
                )
                if sample:
                    index = int(torch.multinomial(logits.softmax(1), 1, generator=rng).item())
                    trajectory.append(
                        (*data, index, float(logits.log_softmax(1)[0, index]), float(v[0]))
                    )
                else:
                    index = int(logits.argmax(1).item())
            trace.append(ids[index])
            table.step(ids[index])
            table.advance()
    result = table.result()
    result["focal_ids"] = trace
    result.update(rows=rows, streams=seeds, phases=phases)
    if not sample:
        return result, None
    scores = result["scores"]
    margin = scores[seat] - (sum(scores.values()) - scores[seat]) / 3
    reward = (2.5 - result["rank"]) / 1.5 + 0.25 * max(-1.0, min(1.0, margin / 20))
    if bonus:
        reward = bonus_reward(reward, result["win"])
    result.update(reward=reward, choices=len(trajectory))
    batch = [torch.from_numpy(np.stack(col)) for col in zip(*trajectory, strict=True)]
    batch += [torch.full((len(trajectory),), reward, dtype=torch.float32)]
    return result, batch


def optimize(model: Any, optimizer: Any, groups: list, step: int) -> dict:
    import numpy as np
    import torch

    require(len(groups) == 16, "batch width")
    x, k, e, y, old, value, ret = [torch.cat(col).cuda() for col in zip(*groups, strict=True)]
    old, value = old.float(), value.float()
    adv = ret - value
    adv = (adv - adv.mean()) / (adv.std(unbiased=False) + 1e-8)
    model.train()

    def prediction(idx: Any) -> tuple:
        logits, v = model(x[idx], k[idx], e[idx])
        logp = logits.log_softmax(1)
        lp = logp.gather(1, y[idx, None]).squeeze(1)
        entropy = -(logp.exp() * logp).sum(1)
        return lp, v, entropy, logits.argmax(1)

    initial = []
    with torch.no_grad():
        for start in range(0, len(y), 128):
            idx = slice(start, start + 128)
            lp, base, _, modes = prediction(idx)
            initial.append(modes)
            torch.testing.assert_close(lp, old[idx], atol=2e-4, rtol=1e-4)
            torch.testing.assert_close(base, value[idx], atol=2e-4, rtol=1e-4)
    rng = torch.Generator().manual_seed(step)
    metrics = []
    for _ in range(2):
        for idx in torch.randperm(len(y), generator=rng).split(128):
            idx = idx.cuda()
            lp, v, entropy, _ = prediction(idx)
            delta = lp - old[idx]
            ratio = delta.exp()
            obj = torch.minimum(ratio * adv[idx], ratio.clamp(0.8, 1.2) * adv[idx])
            vf = (v - ret[idx]).square().mean()
            loss = -obj.mean() + 0.5 * vf - 0.005 * entropy.mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            metrics.append(
                [
                    float(t.detach())
                    for t in (
                        loss,
                        vf,
                        entropy.mean(),
                        ((ratio - 1) - delta).mean(),
                        ((ratio - 1).abs() > 0.2).float().mean(),
                    )
                ]
            )
    require(bool(np.isfinite(metrics).all()), "invalid update")
    with torch.no_grad():
        after = torch.cat([prediction(slice(i, i + 128))[3] for i in range(0, len(y), 128)])
    return dict(
        changed=float((after != torch.cat(initial)).float().mean()),
        n=len(y),
        steps=len(metrics),
        metric_means=dict(
            zip(
                ["loss", "value_mse", "entropy", "approx_kl", "clip_fraction"],
                np.mean(metrics, axis=0).tolist(),
                strict=True,
            )
        ),
    )


_cached: dict = {}


def game(arg: tuple) -> tuple:
    import torch

    import sprint_extra
    from full_evolver_policy import Policy

    plan, path, digest, mode, end = arg
    deadline = Deadline(end, 240)
    if digest not in _cached:
        raw = Path(path).read_bytes()
        require(sha(raw) == digest, "model digest")
        net = Policy().eval()
        net.load_state_dict(
            torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)["model"], strict=True
        )
        _cached.clear()
        _cached[digest] = net
    model = _cached[digest]
    worker = SimpleNamespace(core=SimpleNamespace(assets=ASSETS, guard=deadline.check))
    with play.features(True):
        if "opponents" in plan:
            with torch.inference_mode():
                result = sprint_extra.model_game(plan, worker, model)
            result.update(rows={}, streams={})
            batch = None
        else:
            result, batch = full_game(worker, mode == "bonus", plan, model, mode != "eval")
    result.update(
        weights=digest, last=int(plan["seat"] in result["ranking_groups"][-1]), pid=os.getpid()
    )
    deadline.check()
    buf = io.BytesIO()
    if batch is not None:
        torch.save(batch, buf)
    return result, buf.getvalue()
