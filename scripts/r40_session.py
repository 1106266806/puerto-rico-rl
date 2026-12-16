"""Serial GPU updates, bounded CPU waves and immutable commits."""

import gzip
import io
import json
import os
import random
import time
from collections import Counter
from typing import Any

import r40_game as rg
import r40_stats as stats
from r40_ops import DIRS, DRAIN, encode, guard, now, pair, read
from r40_plan import ELITE, require, sha


def pack(data: Any) -> bytes:
    import torch

    f = io.BytesIO()
    torch.save(data, f)
    return f.getvalue()


def unpack(data: bytes) -> Any:
    import torch

    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=True)


def checkpoint(name: str) -> tuple:
    raw = read(name)
    return name, sha(raw)


def durable(key: str, obj: dict, end: float) -> None:
    data = gzip.compress(encode(obj), compresslevel=1, mtime=0)
    digest = pair("objects/" + sha(data) + ".gz", data)
    require(now() < end, "late object")
    pair(key + ".ref", encode(dict(sha=digest, at=now(), end=end)))
    require(now() < end, "late pointer")


def load(key: str) -> Any:
    name = key + ".ref"
    if not (DIRS[0] / name).exists():
        if not (DIRS[1] / name).exists():
            return None
        # Recover a fully written backup intent only after validating its contents.
        from r40_ops import once

        intent = (DIRS[1] / name).read_bytes()
        prior = json.loads(intent)
        digest = prior["sha"]
        require(
            prior["at"] < prior["end"]
            and (DIRS[1] / name).stat().st_mtime < prior["end"]
            and sha(read("objects/" + digest + ".gz")) == digest,
            "orphan intent",
        )
        once(DIRS[0] / name, intent)
    ref = json.loads(read(name))
    require(ref["at"] < ref["end"] and (DIRS[1] / name).stat().st_mtime < ref["end"], "late")
    raw = read("objects/" + ref["sha"] + ".gz")
    require(sha(raw) == ref["sha"], "receipt")
    return json.loads(gzip.decompress(raw))


def compact(g: dict) -> dict:
    return {k: v for k, v in g.items() if k not in ("actions", "focal_ids", "phases")}


class Session:
    def __init__(self, pool: Any, rev: str, prefix: str, plan: dict) -> None:
        self.pool = pool
        self.folder = DIRS[0] / "ops" / rev
        self.prefix = prefix
        self.plan = plan
        self.count = 0
        self.production = prefix == "science"

    def lease(self, end: float) -> None:
        tmp = self.folder / "next.tmp"
        tmp.write_bytes(encode(dict(end=end)))
        from r40_ops import lease_lock

        with lease_lock(self.folder):
            os.replace(tmp, self.folder / "lease.json")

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
            tasks.append(self.pool.submit(rg.game, (p, DIRS[1] / path, digest, mode, end)))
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

    def evaluate(self, label: str, plans: list, model: tuple, blind: bool = False) -> list:
        key = self.prefix + "/" + label
        games = []
        for i in range(0, len(plans), 8):
            wave = plans[i : i + 8]
            names = [key + f"/{j:04}" for j in range(i, i + len(wave))]
            found = [load(n) for n in names]
            missing = [j for j, g in enumerate(found) if g is None]
            if missing:
                guard(260)
                end = now() + 260
                results = self.wave([wave[j] for j in missing], model, "eval", end)
                for j, (g, _) in zip(missing, results, strict=True):
                    durable(names[j], g, end)
                    found[j] = load(names[j])
                self.lease(DRAIN)
            for p, g in zip(wave, found, strict=True):
                require(g["spec"] == p and g["weights"] == model[1], "evaluation identity")
                if not blind:
                    games.append(compact(g))
            if i % 64 == 0:
                print(label, i + len(wave), time.strftime("%H:%M:%S"), flush=True)
        return games

    def train(self, label: str, plans: list, rep: int, bonus: bool, cold: bool = False) -> tuple:
        import torch

        from full_evolver_policy import Policy
        from sprint_features import VERSION
        from sprint_inference import FORMAT, SCHEMA

        require(len(plans) % 16 == 0, "batch")
        key = self.prefix + "/" + label
        parent = ("inputs/elite.pt", ELITE)
        seed = self.plan["shuffle"][str(rep)]
        random.seed(seed[0])
        torch.manual_seed(seed[0])
        net = Policy().cuda()
        net.load_state_dict(unpack(read(parent[0]))["model"], strict=True)
        require(all(p.requires_grad for p in net.parameters()), "trainability")
        opt = torch.optim.AdamW(net.parameters(), lr=0.00003, weight_decay=0.01)
        allgames: list[dict] = []
        steps = choices = 0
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
                    cursor=(j + 1) * 16,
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
            out["steps"] == steps and out["choices"] == choices and out["cursor"] == len(plans),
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
            steps=steps,
            choices=choices,
            model=frozen,
            last_checkpoint=parent,
        )
        pair(key + "/summary.json", encode(summary))
        return frozen, parent
