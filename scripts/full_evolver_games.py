"""Serial random-Evolver rollouts, eight on-policy PPO updates and paired tests."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import full_evolver_train as train
import n09_random_evolver as pilot
from n09_evolver_clone import ROOTS, protect
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy

store = train.store
UPDATES = 8
PAIRS = 24
EXTRA = [
    "scripts/full_evolver_games.py",
    "scripts/n09_random_evolver_audit.py",
    "scripts/final_noon_settler.py",
]


def spec(split: str, i: int) -> dict:
    def key(label: str) -> str:
        return hashlib.sha256(f"{train.RUN}/{split}/{label}/{i}".encode()).hexdigest()

    return dict(index=i, seat=i % 4, seed=int(key("game")[:15], 16), namespace=key("pool"))


def plans() -> dict:
    schedule = {
        "ppo": [spec("ppo", i) for i in range(4 * UPDATES)],
        "test": [spec("test", i) for i in range(PAIRS)],
    }
    old = [pilot.spec(i) for i in range(64)]
    for i in range(24):
        old.append(
            dict(
                seed=int(
                    hashlib.sha256(
                        f"N09_RANDOM_EVOLVER_ROLE_CLONE_01/match/game/{i}".encode()
                    ).hexdigest()[:15],
                    16,
                ),
                namespace=hashlib.sha256(
                    f"N09_RANDOM_EVOLVER_ROLE_CLONE_01/match/pool/{i}".encode()
                ).hexdigest(),
            )
        )
    all_specs = old + schedule["ppo"] + schedule["test"]
    for key in ("namespace", "seed"):
        require(len({p[key] for p in all_specs}) == len(all_specs), "domain overlap")
    return schedule


def full_game(worker: Any, ui: Any, assets: Path, plan: dict, model: Any, sample: bool) -> tuple:
    import numpy as np
    import torch

    import full_evolver_policy as f
    from puerto_rico.rl.expert_pool_storage_v2 import Lane

    seat = plan["seat"]
    others = tuple(j for j in range(4) if j != seat)
    pool = ui.EvolverPolicyState(assets, others, plan["namespace"])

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
    rng = torch.Generator().manual_seed(
        plan.get("sampling_seed", train.SEED + 1000 + plan["index"])
    )
    trajectory = []
    trace = []
    model.eval()
    with torch.inference_mode():
        while not env.done:
            require(env.agent_selection == seat, "actor")
            mask = env.action_mask(seat)
            ids = f.legal_ids(mask)
            index = 0
            if len(ids) > 1:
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
    result["rows"] = {str(s): strategy(plan["namespace"], s) for s in others}
    if not sample:
        return result, None
    scores = result["scores"]
    margin = scores[seat] - (sum(scores.values()) - scores[seat]) / 3
    reward = (2.5 - result["rank"]) / 1.5 + 0.25 * max(-1.0, min(1.0, margin / 20))
    result.update(reward=reward, choices=len(trajectory))
    batch = [torch.from_numpy(np.stack(col)) for col in zip(*trajectory, strict=True)]
    batch += [torch.full((len(trajectory),), reward, dtype=torch.float32)]
    return result, batch


def collect(ctx: tuple, plan: dict, arm: str, model: Any, identity: str) -> tuple:
    g, w, ui, assets = ctx
    sample = arm == "rollout"
    path = ("ppo/game" if sample else "test/") + f"{plan['index']:02d}" + arm
    result = store.record(path)
    if result is None:
        protect(sample)
        w.core.lease = g.n03.Deadline(g.n03.WORK_CUTOFF, 240)
        w.core.guard()
        if arm == "A":
            result = pilot.play(g, w, ui, assets, plan)
        else:
            result, batch = full_game(w, ui, assets, plan, model, sample)
            if sample:
                blob = train.pack(batch)
                store.pair(path + ".pt", blob)
                result["batch_sha"] = store.sha(blob)
        result.update(arm=arm, weights=identity)
        result = store.record(path, result)
    require(
        result["weights"] == identity
        and result["arm"] == arm
        and result["spec"] == plan
        and result["replay_verified"],
        "binding",
    )
    batch = train.restore(path + ".pt", result["batch_sha"]) if sample else None
    return result, batch


def optimize(model: Any, optimizer: Any, groups: list, step: int) -> dict:
    import numpy as np
    import torch

    protect(True)
    x, k, e, y, old, value, ret = [torch.cat(col).cuda() for col in zip(*groups, strict=True)]
    old, value = old.float(), value.float()
    adv = ret - value
    adv = (adv - adv.mean()) / (adv.std(unbiased=False) + 1e-8)
    model.train()

    def prediction(idx):
        logits, v = model(x[idx], k[idx], e[idx])
        logp = logits.log_softmax(1)
        lp = logp.gather(1, y[idx, None]).squeeze(1)
        entropy = -(logp.exp() * logp).sum(1)
        return lp, v, entropy

    with torch.no_grad():
        for start in range(0, len(y), 128):
            idx = slice(start, start + 128)
            lp, base, _ = prediction(idx)
            torch.testing.assert_close(lp, old[idx], atol=2e-4, rtol=1e-4)
            torch.testing.assert_close(base, value[idx], atol=2e-4, rtol=1e-4)
    rng = torch.Generator().manual_seed(train.SEED + step)
    metrics = []
    for _ in range(2):
        for idx in torch.randperm(len(y), generator=rng).split(128):
            idx = idx.cuda()
            lp, v, entropy = prediction(idx)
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
    return dict(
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


def run(ctx: tuple, bc: dict, schedule: dict, start: float, scale: Any = None) -> None:
    from statistics import mean

    import torch

    from full_evolver_policy import Policy

    original = Policy().eval()
    frozen = bc["best"]
    original.load_state_dict(train.restore(frozen["path"], frozen["sha"]))
    require(torch.count_nonzero(original.value.weight) == 0, "value start")
    model = Policy().cuda()
    model.load_state_dict(original.state_dict())
    opt = torch.optim.AdamW(model.parameters(), lr=0.00003, weight_decay=0.01)
    cpu = Policy().eval()
    identity = frozen["sha"]
    updates, remainder = divmod(len(schedule["ppo"]), 4)
    require(updates > 0 and not remainder, "incomplete seat blocks")
    for j in range(updates):
        unit = f"ppo/step{j + 1:02d}"
        info = store.record(unit)
        if info is None:
            cpu.load_state_dict(train.weights(model))
            samples = []
            outcomes = []
            for plan in schedule["ppo"][4 * j : 4 * j + 4]:
                game, tensors = collect(ctx, plan, "rollout", cpu, identity)
                samples.append(tensors)
                outcomes.append(game)
                print(
                    "rollout",
                    plan["index"] + 1,
                    "seconds",
                    round(time.monotonic() - start),
                    flush=True,
                )
            stats = optimize(model, opt, samples, j)
            data = train.pack(dict(model=train.weights(model), optimizer=opt.state_dict()))
            store.pair(unit + ".pt", data)
            info = store.record(
                unit,
                dict(
                    **stats,
                    index=j + 1,
                    previous=identity,
                    sha=store.sha(data),
                    mean_rank=mean(r["rank"] for r in outcomes),
                    mean_reward=mean(r["reward"] for r in outcomes),
                ),
            )
        require(info["previous"] == identity and info["index"] == j + 1, "update chain")
        identity = info["sha"]
        obj = train.restore(unit + ".pt", identity)
        model.load_state_dict(obj["model"])
        opt.load_state_dict(obj["optimizer"])
        print("PPO", j + 1, info["n"], info["steps"], round(info["mean_reward"], 3), flush=True)
    cpu.load_state_dict(train.weights(model))
    require(
        any(
            not torch.equal(x, y)
            for x, y in zip(cpu.layers.parameters(), original.layers.parameters(), strict=True)
        ),
        "no policy update",
    )
    store.record("ppo/locked", dict(sha=identity, source=frozen["sha"], updates=updates))
    del obj, model, opt
    torch.cuda.empty_cache()
    if scale is not None:
        scale.evaluate(ctx, cpu, identity, schedule, start)
        return
    for i, plan in enumerate(schedule["test"]):
        games = []
        for arm, net, tag in [
            ("A", None, "N09_P"),
            ("B", original, frozen["sha"]),
            ("C", cpu, identity),
        ]:
            game, _ = collect(ctx, plan, arm, net, tag)
            games.append(game)
        require(games[0]["rows"] == games[1]["rows"] == games[2]["rows"], "opponent mismatch")
        print("test triples", i + 1, "seconds", round(time.monotonic() - start), flush=True)


def launch(old: Any, scale: Any = None) -> None:
    import puerto_rico.server as srv

    start = time.monotonic()
    train.device()
    bc_files = train.FILES + ([] if scale is None else scale.bc_files)
    files = bc_files + EXTRA + ([] if scale is None else scale.files)
    code = pilot.source(ROOT, files)
    bc = store.record("bc/done")
    require(bc is not None, "BC not complete")
    subprocess.run(
        ["git", "diff", "--exit-code", bc["code"], code, "--", *bc_files],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
    server = "src/puerto_rico/server"
    ui_files = [server + "/battle_evolver_" + x + ".py" for x in ("assets", "policy")]
    require(pilot.source(pilot.UX, ui_files) == pilot.UX_COMMIT, "UI source")
    srv.__path__.append(str(pilot.UX / server))
    from puerto_rico.server import battle_evolver_assets as loader
    from puerto_rico.server import battle_evolver_policy as ui

    require(all(Path(x.__file__).parent == pilot.UX / server for x in (loader, ui)), "UI module")
    assets = pilot.UX / "runs/battle_evolver/package/assets"
    digest = loader.verify_evolver_assets(assets)
    prior = pilot.receipt(ROOTS, "manifest")
    require(prior["assets"] == digest and prior["code"] == store.PILOT_CODE, "UI identity")
    old.prepare()
    g = old.archive()
    g.n03.WORK_CUTOFF = time.time() + 7200
    w = g.Worker(900, production=True)
    require(g.policy_identity(w.context) == prior["policy"], "incumbent")
    schedule = plans() if scale is None else scale.plans()
    for group in schedule.values():
        require(not set(g.SEEDS).intersection(p["seed"] for p in group), "old seed")
    fixture = pilot.play(g, w, ui, assets, pilot.spec(0))
    reference = pilot.receipt(ROOTS, "games/000")
    for key in ("rows", "state_hash", "actions", "rank", "changes"):
        require(fixture[key] == reference[key], "fixture " + key)
    previous = store.record("schedule")
    if previous:
        subprocess.run(
            ["git", "diff", "--exit-code", previous["code"], code, "--", *files],
            cwd=ROOT,
            check=True,
            timeout=30,
        )
        code = previous["code"]
    store.record(
        "schedule",
        dict(
            code=code,
            bc=bc["best"]["sha"],
            policy=prior["policy"],
            schedule=schedule,
            ui=pilot.UX_COMMIT,
            assets=digest,
            fixture=fixture["state_hash"],
        ),
    )
    print("verified baseline and random pool", flush=True)
    run((g, w, ui, assets), bc, schedule, start, scale)


def main() -> None:
    store.low_priority(gpu=True)
    store.RUN = train.RUN
    sys.path.insert(0, str(ROOT))
    import final_noon_settler as old

    old.archive()
    from experiment_ops.native import controller_lock

    with controller_lock(ROOTS[1] / train.RUN):
        launch(old)


if __name__ == "__main__":
    main()
