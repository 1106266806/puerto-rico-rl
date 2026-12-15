"""Matched one-decision interventions and reference-relative preference optimization."""

from __future__ import annotations

import argparse
import gc
import json
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import sprint_arena as arena
import sprint_core as core
import sprint_eval as ev
import sprint_play as play
import sprint_train as bc
from full_evolver_audit import audit
from n09_random_evolver import require
from sprint_core import prev, store

FILES = list(
    dict.fromkeys(
        arena.FILES
        + bc.FILES
        + [
            "scripts/full_evolver_audit.py",
            "scripts/sprint_eval.py",
            "scripts/sprint_preference.py",
            "scripts/sprint_followup.py",
            "prompts/prompt235_MATCHED_PREFERENCE.md",
        ]
    )
)
KINDS = ("choose_role", "choose_building_or_pass", "choose_plantation_or_quarry", "choose_shipment")
COUNT = 768
SPLIT = 640
SEED = 20261226
_model: Any = None
_parent: dict = {}


def plans() -> list:
    cases = [prev.spec(core.RUN, "preference", i) for i in range(COUNT)]
    prior = prev.Expanded()
    other = [p for _, _, p in prior.sources] + sum(prior.plans().values(), [])
    other += (
        sum(core.schedule().values(), []) + sum(arena.extra.plans().values(), []) + arena.plans()
    )
    for key in ("seed", "namespace"):
        ids = {p[key] for p in cases}
        require(len(ids) == COUNT and ids.isdisjoint(p[key] for p in other), "overlap")
    return cases


def select(plan: dict, events: list) -> dict:
    group = (plan["index"] // 4) % 4
    kinds = [KINDS[0]] if group < 2 else [KINDS[1]] if group == 2 else list(KINDS[2:])
    preferred = [c for c in events if c["kind"] in kinds]
    narrow = [c for c in preferred if c["gap"] <= 1.5]
    candidates = narrow or preferred or events
    require(bool(candidates), "no intervention")
    i = int(store.sha(("pair/" + plan["namespace"]).encode())[:16], 16) % len(candidates)
    return dict(**candidates[i], pool_size=len(candidates), bucket=group)


def options(x: Any, keys: Any, scores: Any, j: int) -> dict | None:
    import full_evolver_policy as f

    kind = f.KINDS[int(x[0, 0, : len(f.KINDS)].argmax())].value
    if kind not in KINDS:
        return None
    k = keys[0].tolist()
    logits = scores[0].tolist()
    a = max(range(len(k)), key=logits.__getitem__)
    other = [b for b, item in enumerate(k) if item != f.ACTIONS and item != k[a]]
    if not other:
        return None
    b = max(other, key=logits.__getitem__)
    return dict(
        j=j, kind=kind, a=a, b=b, base_key=k[a], alternate_key=k[b], gap=logits[a] - logits[b]
    )


class Decision:
    def __init__(self, change: dict | None) -> None:
        self.change = change
        self.events: list = []
        self.j = 0
        self.changed = False

    def eval(self) -> None:
        _model.eval()

    def __call__(self, x: Any, k: Any, e: Any) -> tuple:
        logits, v = _model(x, k, e)
        if self.change is None:
            event = options(x, k, logits, self.j)
            if event:
                self.events.append(event)
        elif self.change["j"] == self.j:
            event = options(x, k, logits, self.j)
            require(
                event and all(event[key] == self.change[key] for key in event),
                "counterfactual options",
            )
            logits = logits.clone()
            logits[0, self.change["b"]] = logits.max() + 1.0
            self.changed = True
        self.j += 1
        return logits, v


def init(parent: dict) -> None:
    global _model, _parent
    play.init()
    _model = play.model_for(parent)
    _parent = parent


def run_one(plan: dict, arm: str, policy: Decision) -> dict:
    _, worker, ui, deadline = play._context
    worker.core.lease = deadline(core.STOP, 240)
    game, _ = play.jobs.full_game(worker, ui, play.experts.ASSETS, plan, policy, False)
    game.update(arm=arm, weights=_parent["sha"])
    return json.loads(json.dumps(game, allow_nan=False))


def replay(game: dict, plan: dict, event: dict, arm: str) -> tuple:
    import torch

    j = 0
    sample = None
    choices = []

    def verify(data: tuple, y: int) -> None:
        nonlocal j, sample
        inputs = [torch.from_numpy(a[None]) for a in data]
        with torch.inference_mode():
            z, _ = _model(*inputs)
            top = int(z[0].argmax())
            if arm == "Base":
                item = options(*inputs[:2], z, j)
                if item:
                    choices.append(item)
            if j == event["j"]:
                require(top == event["a"], "source action")
                sample = tuple(t.clone() for t in inputs)
                if arm == "Alternate":
                    top = event["b"]
            require(top == y, "choice replay")
        j += 1

    ev.check(game, plan, dict(_parent, arm=arm))
    audit(game, plan, _parent["sha"], arm, {}, verify)
    if arm == "Base":
        require(event == select(plan, choices), "selection replay")
    require(sample is not None, "missing intervention")
    return sample


def pair(plan: dict) -> tuple:
    import torch

    core.guard(seconds=65)
    enabled = gc.isenabled()
    gc.disable()
    try:
        with play.features(_parent["features"]):
            first = Decision(None)
            a = run_one(plan, "Base", first)
            event = select(plan, first.events)
            second = Decision(event)
            b = run_one(plan, "Alternate", second)
            require(second.changed and a["rows"] == b["rows"], "arm binding")
            differences = [
                i
                for i, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=False))
                if x != y
            ]
            require(bool(differences), "no semantic divergence")
            t = differences[0]
            require(a["actions"][:t] == b["actions"][:t], "different prefixes")
            old = replay(a, plan, event, "Base")
            new = replay(b, plan, event, "Alternate")
            require(
                all(torch.equal(x, y) for x, y in zip(old, new, strict=True)), "different input"
            )
            blob = bc.train.pack(old)
            return dict(
                base=a, alternate=b, event=event, semantic_index=t, sha=store.sha(blob)
            ), blob
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def path(i: int) -> str:
    return f"pairs/{i:04d}"


def collect(parent: dict, schedule: list, workers: int) -> None:
    start = time.monotonic()
    hashes = []
    with ProcessPoolExecutor(max_workers=workers, initializer=init, initargs=(parent,)) as pool:
        for j in range(0, COUNT, workers * 3):
            core.guard(seconds=90)
            group = schedule[j : j + workers * 3]
            todo = [p for p in group if not store.record(path(p["index"]))]
            for plan, (item, raw) in zip(todo, pool.map(pair, todo, timeout=420), strict=True):
                filename = path(plan["index"])
                store.pair(filename + ".pt", raw)
                store.record(filename, item)
            for p in group:
                name = path(p["index"])
                item = store.record(name)
                require(store.sha(store.pair(name + ".pt")) == item["sha"], "input receipt")
                for k in ("base", "alternate"):
                    ev.check(item[k], p, dict(parent, arm=k.title()))
                hashes.append(item["sha"])
            print(
                "paired games",
                len(hashes),
                "/",
                COUNT,
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    store.record("pairs/done", dict(parent=parent, hashes=hashes))


def fit(parent: dict, schedule: list) -> None:
    bc.device()
    import torch
    from torch.nn import functional as F

    saved = store.record("pairs/done")
    require(
        saved and saved["parent"] == parent and len(saved["hashes"]) == COUNT, "pairs incomplete"
    )
    data = []
    actions = []
    target = []
    for i, p in enumerate(schedule):
        item = store.record(path(i))
        require(saved["hashes"][i] == item["sha"] and item["base"]["spec"] == p, "dataset")
        data.append(bc.train.restore(path(i) + ".pt", item["sha"]))
        actions.append([item["event"]["a"], item["event"]["b"]])
        diff = item["base"]["rank"] - item["alternate"]["rank"]
        target.append(1.0 if diff > 0 else 0.5 if diff == 0 else 0.0)
    x, k, e = [torch.cat(col).cuda() for col in zip(*data, strict=True)]
    ids = torch.tensor(actions, device="cuda")
    y = torch.tensor(target, device="cuda")
    torch.manual_seed(SEED)
    net = play.model_for(parent).cuda().eval()
    with torch.no_grad():
        ref = torch.cat(
            [net(x[j : j + 64], k[j : j + 64], e[j : j + 64])[0] for j in range(0, COUNT, 64)]
        )
        ref_lp = ref.log_softmax(1)
        ref_dist = ref_lp.exp()
        require(bool(torch.isfinite(ref).all()), "reference logits")
    opt = torch.optim.AdamW(net.parameters(), lr=0.00003, weight_decay=0.01)
    rng = torch.Generator().manual_seed(SEED)

    def losses(ix):
        z = net(x[ix], k[ix], e[ix])[0]
        lp = z.log_softmax(1)
        pred = (z - ref[ix]).gather(1, ids[ix])
        score = pred[:, 1] - pred[:, 0]
        kl = (ref_dist[ix] * (ref_lp[ix] - lp)).sum(1)
        return F.binary_cross_entropy_with_logits(score, y[ix]), kl.mean(), score

    history = []
    for epoch in range(1, 17):
        core.guard(True)
        root = f"pref/epoch{epoch:02d}"
        row = store.record(root)
        if row:
            obj = bc.train.restore(row["path"], row["sha"])
            net.load_state_dict(obj["model"])
            opt.load_state_dict(obj["optimizer"])
            rng.set_state(obj["rng"])
            history.append(row)
            continue
        net.train()
        for ix in torch.randperm(SPLIT, generator=rng).split(64):
            entropy, kl, _ = losses(ix.cuda())
            loss = entropy + 0.1 * kl
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0, error_if_nonfinite=True)
            opt.step()
        net.eval()
        with torch.inference_mode():
            tr, _, _ = losses(slice(0, SPLIT))
            dev, div, z = losses(slice(SPLIT, None))
            mask = y[SPLIT:] != 0.5
            correct = ((z > 0) == (y[SPLIT:] == 1)) & mask
        blob = bc.train.pack(
            dict(model=bc.train.weights(net), optimizer=opt.state_dict(), rng=rng.get_state())
        )
        store.pair(root + ".pt", blob)
        row = dict(
            epoch=epoch,
            train_bce=float(tr),
            dev_bce=float(dev),
            kl=float(div),
            correct=int(correct.sum()),
            non_ties=int(mask.sum()),
            path=root + ".pt",
            sha=store.sha(blob),
        )
        store.record(root, row)
        history.append(row)
        print("preference", epoch, round(row["dev_bce"], 5), flush=True)
    best = min(history, key=lambda r: r["dev_bce"])
    net.load_state_dict(bc.train.restore(best["path"], best["sha"])["model"])
    with torch.inference_mode():
        require(
            abs(float(losses(slice(SPLIT, None))[0]) - best["dev_bce"]) < 1e-6, "preference reload"
        )
    candidate = dict(parent, arm="Pair", path=best["path"], sha=best["sha"], run=core.RUN)
    store.record("pref/done", dict(parent=parent, history=history, best=best, policy=candidate))
    store.record("candidates/Pair", candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--stage", choices=["collect", "fit"], required=True)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "workers")
    parent = store.record("screen")["winner"]
    schedule = plans()
    core.freeze("pairs", FILES, dict(parent=parent, schedule=schedule, split=SPLIT))
    if args.stage == "collect":
        core.setup(False)
        collect(parent, schedule, args.workers)
    else:
        fit(parent, schedule)
