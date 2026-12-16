"""Independent extension and equal-probability ensemble study."""

from __future__ import annotations

import json
import os
import random
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import r40_game as rg
import r40_stats as stats
from night40_review import receipt
from r40_driver import equivalent
from r40_freeze import git
from r40_ops import DIRS, DRAIN, HARD, encode, exclusive, guard, now, pair, read, supervise
from r40_plan import ELITE, require, sha
from r40_session import Session, checkpoint, compact, durable, load, pack, unpack
from sprint_robust import perturb

ID = "PR_EVOLVER_R40_FACTORIAL_01"
DOC = "prompts/prompt251_R40_DURATION_ENSEMBLE.md"
ORDER = ["Elite", "S", "M", "L", "N"]


def key(*parts: Any) -> str:
    return sha("/".join(map(str, [ID, *parts])).encode())


def schedules() -> dict:
    history = json.loads(read("inputs/schedule.json"))
    rows = history["parts"]["train"]
    plans = {}

    def case(name: str, i: int) -> dict:
        n = key(name, i, i % 4)
        p = dict(
            index=i,
            seat=i % 4,
            seed=int(key(n, "env")[:15], 16),
            namespace=key(n, "pool"),
            sampling_seed=int(key(n, "policy")[:15], 16),
            lineup=None,
        )
        if name.startswith("train"):
            p["lineup"] = [random.Random(key(n, "row", j)).choice(rows) for j in (1, 2, 3)]
        elif name.startswith("E6"):
            p["lineup"] = [6] * 3
        elif name.startswith("Strategic"):
            p["opponents"] = ["Strategic"] * 3
        return p

    for s in ("1", "2", "3", "probe"):
        label = "train" + s
        plans[label] = [case(label, i) for i in range(32 if s == "probe" else 2048)]
    for name in [*list("ABCD"), "E6", "Strategic", "probe", "E6probe", "Strategicprobe"]:
        plans[name] = [
            case(name, i)
            for i in range(8 if name.endswith("probe") else 512 if len(name) == 1 else 128)
        ]
    for field in ("seed", "namespace"):
        vals = [g[field] for d in (plans, history["plans"]) for group in d.values() for g in group]
        require(len(vals) == len(set(vals)), "schedule overlap")
    return dict(
        plans=plans,
        shuffle={
            str(j): [int(key("shuffle", j, i)[:15], 16) for i in range(128)] for j in (1, 2, 3, 4)
        },
    )


class Ensemble:
    def __init__(self, spec: tuple) -> None:
        from sprint_inference import SprintPolicy

        path, digest = spec
        raw = read(path)
        require(sha(raw) == digest, "ensemble")
        members = json.loads(raw)["members"]
        require(len(members) == 3 and len(set(h for p, h in members)) == 3, "members")
        self.policies = [SprintPolicy(DIRS[1] / p, h) for p, h in members]

    def eval(self) -> Any:
        return self

    def __call__(self, *args: Any) -> tuple:
        import torch

        results = [p.net(*args) for p in self.policies]
        return torch.stack([s.double().softmax(1) for s, v in results]).mean(0), torch.stack(
            [v for s, v in results]
        ).mean(0)

    def inputs(self, *args: Any) -> tuple:
        return self.policies[0].inputs(*args)

    def act_env(self, env: Any) -> int:
        mask = env.action_mask()
        ps = [p.probabilities(env.state, env._micro, mask) for p in self.policies]
        return max(ps[0], key=lambda i: sum(d[i] for d in ps))


def play(arg: tuple) -> tuple:
    p, path, digest, mode, end = arg
    if path.suffix == ".json" and digest not in rg._cached:
        rg._cached.clear()
        rg._cached[digest] = Ensemble((path.relative_to(DIRS[1]).as_posix(), digest))
    return rg.game(arg)


def ensemble(path: str, members: list) -> tuple:
    return path, pair(
        path,
        encode(
            dict(
                members=members, aggregation="float64 mean legal probabilities", tie="min legal id"
            )
        ),
    )


def init() -> None:
    rg.init()


class Work(Session):
    def __init__(self, pool: Any, rev: str, prefix: str, plan: dict) -> None:
        super().__init__(pool, rev, prefix, plan)
        self.production = prefix == "FCT/study"

    def wave(self, plans: list, model: tuple, mode: str, outer: float) -> list:
        guard(240)
        end = min(now() + 240, outer)
        self.lease(end)
        path, digest = model
        require(sha(read(path)) == digest, "frozen weight")
        tasks = []
        for p in plans:
            if not self.production:
                self.count += 1
                require(self.count <= 128, "qualification budget")
            tasks.append(self.pool.submit(play, (p, DIRS[1] / path, digest, mode, end)))
        results = [f.result(timeout=max(0.01, end - now())) for f in tasks]
        for p, (g, _) in zip(plans, results, strict=True):
            require(
                g["spec"] == p
                and g["weights"] == digest
                and g["replay_verified"]
                and abs(stats.units(g) / 12 - g["win"]) < 1e-10,
                "game",
            )
            g.pop("pid")
        require(now() < end, "late game")
        self.lease(outer)
        return results

    def train(self, label: str, plans: list, rep: int, bonus: bool, cold: bool = False) -> tuple:
        import torch

        from full_evolver_policy import Policy
        from sprint_features import VERSION
        from sprint_inference import FORMAT, SCHEMA

        require(len(plans) % 16 == 0, "batch")
        key = self.prefix + "/" + label
        source = 2 if rep == 4 else rep
        prior = receipt(f"C{source}/step128")
        parent = tuple(prior["model"])
        initial = unpack(read(parent[0]))
        require(
            initial["rep"] == source
            and initial["bonus"]
            and initial["cursor"] == 2048
            and initial["complete_games"],
            "resume origin",
        )
        seed = self.plan["shuffle"][str(rep)]
        random.seed(seed[0])
        torch.manual_seed(seed[0])
        net = Policy().cuda()
        net.load_state_dict(unpack(read(parent[0]))["model"], strict=True)
        require(all(p.requires_grad for p in net.parameters()), "trainability")
        opt = torch.optim.AdamW(net.parameters(), lr=0.00003, weight_decay=0.01)
        allgames: list[dict] = []
        steps, choices = initial["steps"], initial["choices"]
        phases: Counter = Counter()

        def restore(source: tuple) -> None:
            raw = read(source[0])
            require(sha(raw) == source[1], "checkpoint")
            obj = unpack(raw)
            net.load_state_dict(obj["model"], strict=True)
            opt.load_state_dict(obj["optimizer"])
            torch.set_rng_state(obj["cpu"])
            torch.cuda.set_rng_state(obj["gpu"])
            random.setstate(obj["python"])
            require(
                len(opt.state) == len(list(net.parameters()))
                and all(int(v["step"]) == obj["steps"] for v in opt.state.values()),
                "AdamW restore",
            )

        restore(parent)
        for j in range(len(plans) // 16):
            tag = key + f"/step{j + 1:03}"
            batch = plans[16 * j : 16 * j + 16]
            info = load(tag)
            if cold and j == 0:
                info = load(self.prefix + "/" + label.removesuffix("_cold") + "/step001")
                require(info is not None, "cold start")
            if info is None:
                guard(480)
                end = now() + 480
                self.lease(end)
                mode = "bonus" if bonus else "warm"
                results = self.wave(batch[:8], parent, mode, end) + self.wave(
                    batch[8:], parent, mode, end
                )
                games = [g for g, _ in results]
                groups = [unpack(b) for _, b in results]
                require(torch.cuda.mem_get_info()[0] >= 1.5 * 2**30, "GPU reserve")
                report = rg.optimize(net, opt, groups, seed[j])
                require(all(torch.isfinite(p).all() for p in net.parameters()), "weights")
                require(report["n"] == sum(g["choices"] for g in games), "trajectory count")
                state = dict(
                    model=net.state_dict(),
                    optimizer=opt.state_dict(),
                    cpu=torch.get_rng_state(),
                    gpu=torch.cuda.get_rng_state(),
                    python=random.getstate(),
                    cursor=2048 + (j + 1) * 16,
                    steps=steps + report["steps"],
                    choices=choices + report["n"],
                    parent=parent[1],
                    complete_games=True,
                    shuffle=seed[j],
                    rep=rep,
                    bonus=bonus,
                )
                raw = pack(state)
                path = "models/" + sha(raw) + ".pt"
                digest = pair(path, raw)
                require(sha(read(path)) == digest, "model pair")
                info = dict(
                    games=games,
                    model=[path, digest],
                    parent=parent[1],
                    report=report,
                    rep=rep,
                    bonus=bonus,
                    idx=j,
                )
                durable(tag, info, end)
                self.lease(DRAIN)
                info = load(tag)
                print(label, j + 1, report["n"], time.strftime("%H:%M:%S"), flush=True)
            require(
                info["idx"] == j
                and info["rep"] == rep
                and info["bonus"] == bonus
                and info["parent"] == parent[1]
                and [g["spec"] for g in info["games"]] == batch
                and all(g["weights"] == parent[1] for g in info["games"]),
                "chain",
            )
            parent = tuple(info["model"])
            steps += info["report"]["steps"]
            choices += info["report"]["n"]
            for g in info["games"]:
                phases.update(g["phases"])
            allgames.extend(map(compact, info["games"]))
            if self.production or cold:
                restore(parent)
        out = unpack(read(parent[0]))
        require(
            out["steps"] == steps
            and out["choices"] == choices
            and out["cursor"] == 2048 + len(plans),
            "counter",
        )
        artifact = pack(
            dict(
                format=FORMAT,
                schema=SCHEMA,
                features=VERSION,
                model=out["model"],
                source=dict(sha=parent[1], label=label),
            )
        )
        path = key + "/inference.pt"
        if not (DIRS[0] / path).exists():
            pair(path, artifact)
        from sprint_inference import SprintPolicy

        frozen = checkpoint(path)
        verify = SprintPolicy(DIRS[1] / path, frozen[1])
        for k, v in verify.net.state_dict().items():
            require(torch.equal(v, out["model"][k]), "export")
        summary = dict(
            **stats.summary(allgames),
            phases=dict(phases),
            steps=steps - initial["steps"],
            choices=choices - initial["choices"],
            model=frozen,
            last_checkpoint=parent,
        )
        pair(key + "/summary.json", encode(summary))
        return frozen, parent


def check(game: dict, model: tuple) -> dict:
    from sprint_inference import SprintPolicy

    _policy = (
        Ensemble(model)
        if model[0].endswith(".json")
        else SprintPolicy(DIRS[1] / model[0], model[1])
    )
    plan = game["spec"]
    import numpy as np

    from full_evolver_policy import Codec, micro_ids
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    guard(45)

    class Table(PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    env = Table()
    env.reset(seed=plan["seed"])
    counts: Counter[str] = Counter()
    times = []
    trace: list[int] = []
    for item in game["actions"]:
        action = action_from_dict(item)
        d = env.state.pending_decision
        macro = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
        micro = Codec.begin_micro(env.state, d) if macro else None
        for a in micro_ids(micro, action):
            mask = env.action_mask(env.agent_selection)
            require(mask[a], "replay mask")
            if d.actor == plan["seat"]:
                if len(trace) % 32 == 0:
                    guard()
                start = time.perf_counter_ns()
                move = _policy.act_env(env)
                elapsed = time.perf_counter_ns() - start
                require(move == a, "decision changed")
                if sum(mask) > 1:
                    times.append(elapsed)
                    original = _policy.inputs(env.state, env._micro, mask)
                    alt = perturb(env.state)
                    modified = _policy.inputs(alt, env._micro, mask)
                    require(
                        all(np.array_equal(x, y) for x, y in zip(original, modified, strict=True)),
                        "private information dependence",
                    )
                    counts[d.kind.value] += 1
                trace.append(move)
            env.step(a)
        require(env._last_action == action, "semantic action")
    require(
        env.done
        and env.terminated
        and state_hash(env.state) == game["state_hash"]
        and trace == game["focal_ids"],
        "terminal replay",
    )
    return dict(counts=dict(counts), ns=times, steps=len(trace), hash=game["state_hash"])


def contrasts(groups: list) -> dict:
    import numpy as np

    rng = np.random.default_rng(2026121703)
    bootstrap = np.zeros((20000, 5))
    batch = []
    require(len(groups) == 4, "four batches")
    for blocks in groups:
        require(len(blocks) == 5 and all(len(x) == 512 for x in blocks), "complete")
        for i, matched in enumerate(zip(*blocks, strict=True)):
            for g in matched:
                require(
                    g["spec"] == matched[0]["spec"]
                    and g["spec"]["seat"] == i % 4
                    and g["rows"] == matched[0]["rows"]
                    and g["streams"] == matched[0]["streams"],
                    "paired",
                )
        scores = np.asarray([[stats.units(g) for g in x] for x in blocks]).T
        for j in range(4):
            sample = scores[j::4]
            for start in range(0, 20000, 250):
                idx = rng.integers(128, size=(250, 128))
                bootstrap[start : start + 250] += sample[idx].sum(1) / (12 * 2048)
        batch.append({k: stats.summary(x) for k, x in zip(ORDER, blocks, strict=True)})
    totals = {k: stats.summary([g for b in groups for g in b[i]]) for i, k in enumerate(ORDER)}

    def diff(x: Any) -> dict:
        e, s, m, longer, n = x.T
        return {
            "mix": (m - s + n - longer) / 2,
            "duration": (longer - s + n - m) / 2,
            "interaction": n - longer - m + s,
            "M-S": m - s,
            "L-S": longer - s,
            "N-S": n - s,
            "M-Elite": m - e,
            "L-Elite": longer - e,
            "N-Elite": n - e,
        }

    observed = diff(np.array([totals[k]["share"] for k in ORDER]))
    intervals = {
        k: dict(
            delta=float(observed[k]),
            ci=np.quantile(v, [0.025 / 9, 0.025, 0.975, 1 - 0.025 / 9]).tolist(),
        )
        for k, v in diff(bootstrap).items()
    }
    return dict(
        totals=totals,
        batches=batch,
        intervals=intervals,
        passed={k: sum(b[k]["units"] * 5 >= 2 * 512 * 12 for b in batch) for k in ORDER},
    )


def qualify(s: Work, old: list) -> None:
    plans = s.plan["plans"]
    frozen, a = s.train("extra", plans["trainprobe"], 4, True)
    _, b = s.train("extra_cold", plans["trainprobe"], 4, True, True)
    equivalent(unpack(read(a[0])), unpack(read(b[0])))
    for k in ["games", "report"]:
        equivalent(load(s.prefix + "/extra/step002")[k], load(s.prefix + "/extra_cold/step002")[k])
    groups = []
    for name, members in (("M", old), ("N", [old[0], frozen, old[2]])):
        model = ensemble(s.prefix + "/" + name + ".json", members)
        for t in ("probe", "E6probe", "Strategicprobe"):
            tag = t + name
            rows = s.evaluate(tag, plans[t], model)
            if t == "probe":
                groups.append(rows * 64)
            for i in range(4):
                check(load(s.prefix + f"/{tag}/{i:04}"), model)
    outcome = contrasts([[groups[0]] * 5] * 4)
    require(
        all(d["delta"] == 0 and d["ci"] == [0, 0, 0, 0] for d in outcome["intervals"].values()),
        "paired fixture",
    )
    require(s.count == 96, "engineering count")


def produce(s: Work, old: list) -> None:
    plans = s.plan["plans"]
    extended = []
    for i in range(1, 4):
        model, _ = s.train("L" + str(i), plans["train" + str(i)], i, True)
        extended.append(model)
    models = dict(
        Elite=("inputs/elite.pt", ELITE),
        S=old[1],
        M=ensemble(s.prefix + "/M.json", old),
        L=extended[1],
        N=ensemble(s.prefix + "/N.json", extended),
    )
    pair(
        "FCT/lock.json",
        encode(dict(models=models, sequence=ORDER, analysis=sha(Path(__file__).read_bytes()))),
    )
    for t in ["A", "B", "C", "D", "E6", "Strategic"]:
        for k in ORDER:
            s.evaluate(t + "/" + k, plans[t], models[k], True)
    groups = []
    stress = {}
    for t in ["A", "B", "C", "D", "E6", "Strategic"]:
        group = []
        for k in ORDER:
            games = []
            for i, p in enumerate(plans[t]):
                g = load(s.prefix + f"/{t}/{k}/{i:04}")
                require(g["weights"] == models[k][1] and g["spec"] == p, "model lock")
                if i < 4:
                    check(g, models[k])
                games.append(compact(g))
            group.append(games)
        if len(t) == 1:
            groups.append(group)
        else:
            stress[t] = {k: stats.summary(g) for k, g in zip(ORDER, group, strict=True)}
    results = contrasts(groups)
    results["transfer"] = stress
    pair("FCT/results.json", encode(results))
    print("complete", flush=True)


def work(mode: str, rev: str) -> None:
    import psutil
    import torch

    guard(480)
    head = git("rev-parse", "HEAD")
    require(
        git("branch", "--show-current") == "codex/next-generation-ai"
        and not git("diff", "HEAD", "--name-only"),
        "source",
    )
    for p in ["scripts/night_factor.py", DOC]:
        require(git("rev-parse", "HEAD:" + p) == git("hash-object", p), "commit")
    git("merge-base", "--is-ancestor", "ce674e5", head)
    require(
        not git(
            "diff", "ce674e5", "HEAD", "--name-only", "src", "scripts/r40*", "scripts/night40*"
        ),
        "dependency",
    )
    require(json.loads(read("ops/r2prod01/observer/closed.json"))["empty"], "R2 active")
    require(torch.cuda.mem_get_info()[0] >= 2 * 2**30, "VRAM")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(0.30)
    ledger = json.loads(read("checksums.json"))
    old = []
    for i in range(1, 4):
        path = f"science/C{i}/inference.pt"
        require(sha(read(path)) == ledger[path], "weights")
        parent = receipt(f"C{i}/step128")["model"]
        require(sha(read(parent[0])) == ledger[parent[0]] == parent[1], "AdamW")
        old.append(checkpoint(path))
    plan = schedules()
    proof = dict(
        commit=head,
        id=ID,
        design=sha(Path(DOC).read_bytes()),
        code=sha(Path(__file__).read_bytes()),
        models=old,
        plan=pair("FCT/plan.json", encode(plan)),
    )
    floor = 15.25
    if mode == "production":
        verified = json.loads(read("FCT/qualified.json"))
        require(
            encode(verified["proof"]) == encode(proof) and verified["count"] == 96, "qualification"
        )
        for layer in ("driver", "observer"):
            closed = json.loads(read("ops/" + verified["rev"] + "/" + layer + "/closed.json"))
            require(closed["empty"] and closed["exit_code"] == 0, "exit")
            floor = max(floor, closed["launch_gib"])
        pair("FCT/freeze.json", encode(proof))
    require(psutil.virtual_memory().available >= floor * 2**30, "RAM")
    with ProcessPoolExecutor(8, initializer=init) as pool:
        if mode == "probe":
            s = Work(pool, rev, "FCT/" + rev, plan)
            qualify(s, old)
            pair("FCT/qualified.json", encode(dict(proof=proof, count=s.count, rev=rev)))
        else:
            require(mode == "production", "production mode")
            produce(Work(pool, rev, "FCT/study", plan), old)


def main() -> None:
    mode, rev = sys.argv[1:3]
    require(rev.isalnum() and rev.startswith("fct"), "rev")
    folder = DIRS[0] / "ops" / rev
    if mode == "work":
        with exclusive(DIRS[0] / "science.lock"):
            work(sys.argv[3], rev)
        return
    if mode == "observer":
        phase = sys.argv[3]
        sys.exit(
            supervise(
                [sys.executable, "-u", __file__, "work", rev, phase],
                folder / "driver",
                DRAIN,
                2680 if phase != "production" else 36000,
                True,
            )
        )
    require(mode in ("probe", "production"), "mode")
    from r40_ops import ORIGIN

    os.environ.update(
        R40_ORIGIN=str(ORIGIN),
        CUBLAS_WORKSPACE_CONFIG=":4096:8",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    with exclusive(DIRS[0] / "controller.lock"):
        code = supervise(
            [sys.executable, "-u", __file__, "observer", rev, mode],
            folder / "observer",
            HARD,
            2700 if mode != "production" else 36100,
        )
        for path in folder.rglob("*"):
            if path.is_file():
                pair(path.relative_to(DIRS[0]).as_posix(), path.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    main()
