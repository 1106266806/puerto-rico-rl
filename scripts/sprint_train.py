"""Matched four-layer imitation arms with exact whole-table labels and resumable epochs."""

from __future__ import annotations

import argparse
import math
import sys
import tempfile
import time
from contextlib import ExitStack
from typing import Any

import sprint_cache as cache
import sprint_core as core
from n09_random_evolver import ROOT, require
from sprint_core import prev, store

DOC = "prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md"
FILES = cache.FILES + [DOC, "scripts/sprint_train.py"]
ARMS = ("Plain", "Public", "Elite", "Repeat")
BATCH = 512
EPOCHS = 12
train = prev.train


def device() -> None:
    core.setup(True)
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    require(
        torch.cuda.is_available() and torch.cuda.mem_get_info()[0] >= 2 * 2**30, "VRAM admission"
    )
    torch.cuda.set_per_process_memory_fraction(0.30)
    torch.use_deterministic_algorithms(True)
    core.guard(True)


def arrays(info: dict, plain: bool, stack: ExitStack) -> tuple:
    """Map expendable expanded tensors on F, backed by verified compressed dual shards."""
    import numpy as np
    import torch

    n = info["train"]
    buffers = []
    first = 0
    for item in info["shards"][1:]:
        if not buffers or item["index"] % 12 == 0:
            core.guard(True)
        batch = cache.load(item, plain)
        if not buffers:
            for a in batch:
                file = stack.enter_context(tempfile.TemporaryFile(dir=store.ROOTS[1] / core.RUN))
                buffers.append(np.memmap(file, dtype=a.dtype, mode="w+", shape=(n, *a.shape[1:])))
        for dest, source in zip(buffers, batch, strict=True):
            dest[first : first + item["n"]] = source
        first += item["n"]
    require(n == first and n == 445070, "training count")
    for a in buffers:
        a.flush()
    dev = cache.load(info["shards"][0], plain)
    require(
        len(dev[0]) == 3995 and np.all((buffers[-1] >= 1) & (buffers[-1] <= 4)), "target bounds"
    )
    return [torch.from_numpy(a) for a in buffers], [torch.from_numpy(a).cuda() for a in dev]


def rate(epoch: int) -> float:
    return 0.00008 + 0.00036 * (1 + math.cos(math.pi * (epoch - 1) / (EPOCHS - 1)))


def validate(net: Any, dev: list) -> tuple:
    import torch
    from torch.nn.functional import cross_entropy

    net.eval()
    with torch.inference_mode():
        z = torch.cat(
            [net(*[a[i : i + BATCH] for a in dev[:3]])[0] for i in range(0, len(dev[0]), BATCH)]
        )
        loss = cross_entropy(z, dev[3])
        hit = z.argmax(1) == dev[3]
        require(torch.isfinite(loss).item(), "validation")
        return loss.item(), hit


def fit(arm: str, data: list, dev: list, info: dict) -> None:
    import torch
    from torch.nn.functional import cross_entropy

    from full_evolver_policy import KINDS, Policy

    seed = 20261219 if arm == "Repeat" else 20261216
    start = time.monotonic()
    torch.manual_seed(seed)
    net = Policy().cuda()
    require(sum(p.numel() for p in net.parameters()) == 186562, "parameters")
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate(1), weight_decay=0.01, fused=True)
    rng = torch.Generator().manual_seed(seed)
    rank_scale = torch.tensor(
        [0, 2, 1.25, 0.75, 0.5] if arm == "Elite" else [0, 1, 1, 1, 1],
        device="cuda",
        dtype=torch.float32,
    )
    n = len(data[0])
    history = []
    root = "bc/" + arm
    for epoch in range(1, EPOCHS + 1):
        core.guard(True, 65)
        path = f"{root}/{epoch:02d}"
        row = store.record(path)
        if row is not None:
            obj = train.restore(row["path"], row["sha"])
            net.load_state_dict(obj["model"])
            optimizer.load_state_dict(obj["optimizer"])
            rng.set_state(obj["rng"])
            torch.set_rng_state(obj["cpu_rng"])
            torch.cuda.set_rng_state(obj["cuda_rng"])
            history.append(row)
            continue
        net.train()
        for group in optimizer.param_groups:
            group["lr"] = rate(epoch)
        total = torch.zeros(3, device="cuda")
        indices = torch.randperm(n, generator=rng).split(BATCH)
        for j, index in enumerate(indices):
            if j % 128 == 0:
                core.guard(True)
            x, keys, extra, y, rank = [
                data[k].index_select(0, index).cuda(non_blocking=True) for k in (0, 1, 2, 3, 5)
            ]
            scores, _ = net(x, keys, extra)
            raw = cross_entropy(scores, y, reduction="none")
            w = rank_scale[rank]
            loss = (raw * w).sum() / w.sum()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            total[0] += raw.detach().sum()
            total[1] += (scores.argmax(1) == y).sum()
            total[2] += loss.detach() * len(index)
        ce, hits = validate(net, dev)
        snapshot = train.pack(
            dict(
                model=train.weights(net),
                optimizer=optimizer.state_dict(),
                rng=rng.get_state(),
                cpu_rng=torch.get_rng_state(),
                cuda_rng=torch.cuda.get_rng_state(),
            )
        )
        store.pair(path + ".pt", snapshot)
        row = dict(
            epoch=epoch,
            lr=rate(epoch),
            steps=len(indices),
            path=path + ".pt",
            sha=store.sha(snapshot),
            train_ce=float(total[0]) / n,
            train_acc=float(total[1]) / n,
            objective=float(total[2]) / n,
            dev_ce=ce,
            dev_hits=int(hits.sum()),
            dev_acc=float(hits.float().mean()),
        )
        store.record(path, row)
        history.append(row)
        print(
            arm,
            epoch,
            round(ce, 5),
            row["dev_hits"],
            "seconds",
            round(time.monotonic() - start, 2),
            flush=True,
        )
    best = min(history, key=lambda x: x["dev_ce"])
    recovered = train.restore(best["path"], best["sha"])["model"]
    net.load_state_dict(recovered)
    ce, hits = validate(net, dev)
    require(
        abs(ce - best["dev_ce"]) < 1e-6 and int(hits.sum()) == best["dev_hits"], "frozen validation"
    )
    kind = {}
    for j, d in enumerate(KINDS):
        mask = dev[4] == j
        kind[d.value] = dict(
            train=int((data[4] == j).sum()), dev=int(mask.sum()), hits=int(hits[mask].sum())
        )
    result = dict(
        arm=arm, run=core.RUN, features=arm != "Plain", path=best["path"], sha=best["sha"]
    )
    store.record(
        root + "/done",
        dict(
            seed=seed,
            train=n,
            dev=info["dev"],
            history=history,
            best=best,
            by_kind=kind,
            policy=result,
        ),
    )
    store.record("candidates/" + arm, result)
    print("verified", arm, best["epoch"], "peak", torch.cuda.max_memory_allocated(), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arms", nargs="+", choices=ARMS)
    args = parser.parse_args()
    device()
    import torch

    info = store.record("cache/done")
    require(info and info["train"] == 445070, "cache completion")
    for arm in args.arms:
        core.freeze(
            "bc/" + arm,
            FILES,
            dict(
                arm=arm,
                shards=[s["sha"] for s in info["shards"]],
                gpu=torch.cuda.get_device_name(0),
                torch=str(torch.__version__),
            ),
        )
    for plain in (False, True):
        names = [
            a for a in args.arms if (a == "Plain") == plain and not store.record("candidates/" + a)
        ]
        if not names:
            continue
        with ExitStack() as stack:
            data, dev = arrays(info, plain, stack)
            print("ready", names, info["train"], flush=True)
            for arm in names:
                fit(arm, data, dev, info)
                torch.cuda.empty_cache()
            del data, dev


if __name__ == "__main__":
    main()
