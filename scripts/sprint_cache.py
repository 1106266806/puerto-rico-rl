"""Replay expert labels in small shards and verify backwards feature compatibility."""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor

import sprint_core as core
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy
from sprint_core import prev, store

FILES = [
    "scripts/sprint_cache.py",
    "scripts/sprint_features.py",
    "scripts/sprint_data.py",
    "scripts/sprint_experts.py",
]
FIELDS = ("x", "keys", "extra", "label", "kind", "rank")


def init() -> None:
    core.setup()
    sys.path.insert(0, str(ROOT / "src"))
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)


def sources() -> list:
    old = prev.Expanded()
    ppo = old.plans()["ppo"]
    schedule = core.schedule()
    require(store.record("identity/data")["info"]["schedule"] == schedule, "schedule drift")
    original = old.sources
    items = original[132:] + original[:132]
    items.extend((prev.RUN, f"ppo/game{i:02d}rollout", p) for i, p in enumerate(ppo))
    items.extend((core.RUN, f"experts/{i:04d}", p) for i, p in enumerate(schedule["experts"]))
    require(len(items) == 1040, "source count")
    return items


def encode(source: tuple) -> tuple:
    import full_evolver_policy as f
    import sprint_features as features
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    run, path, plan = source
    game = prev.old(run, path)
    seats = [j for j in range(4) if run == core.RUN or j != plan["seat"]]
    require(
        game["spec"] == plan
        and game["replay_verified"]
        and game["rows"] == {str(j): strategy(plan["namespace"], j) for j in seats},
        "teacher identity",
    )
    ranks = {
        s: 1 + sum(map(len, game["ranking_groups"][:j]))
        for j, g in enumerate(game["ranking_groups"])
        for s in g
    }
    state = new_game(seed=plan["seed"])
    data = []
    forced = 0
    for item in game["actions"]:
        d = state.pending_decision
        action = action_from_dict(item)
        if d.actor in seats:
            macro = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
            micro = f.Codec.begin_micro(state, d) if macro else None
            for a in f.micro_ids(micro, action):
                mask = (
                    f.Codec.micro_action_mask(micro) if macro else f.Codec.legal_action_mask(state)
                )
                ids = f.legal_ids(mask)
                require(a in ids, "illegal expert label")
                if len(ids) > 1:
                    arr = features.augment(
                        state, micro, mask, ids, f.encode(state, micro, mask, ids)
                    )
                    data.append((*arr, ids.index(a), f.KINDS.index(d.kind), ranks[d.actor]))
                else:
                    forced += 1
                if macro:
                    decoded = f.Codec.apply_micro_action(micro, a)
            if macro:
                require(decoded == action, "micro mismatch")
        apply_action(state, action)
    require(state.game_over and state_hash(state) == game["state_hash"], "terminal replay")
    require([list(g) for g in state.ranking_groups] == game["ranking_groups"], "ranking labels")
    return data, forced


def pack(arrays: list) -> bytes:
    import numpy as np

    out = io.BytesIO()
    np.savez(out, **dict(zip(FIELDS, arrays, strict=True)))
    return zlib.compress(out.getvalue(), 1)


def unpack(raw: bytes) -> list:
    import numpy as np

    with np.load(io.BytesIO(zlib.decompress(raw)), allow_pickle=False) as data:
        return [data[k] for k in FIELDS]


def load(item: dict, plain: bool = False) -> list:
    raw = store.pair(item["path"])
    require(raw and store.sha(raw) == item["sha"], "cache checksum")
    arrays = unpack(raw)
    if plain:
        import sprint_features as features

        features.strip(*arrays[:3], arrays[4])
    return arrays


def task(job: tuple) -> tuple:
    import numpy as np

    index, group = job
    core.guard(seconds=45)
    rows = []
    counts = []
    skipped = 0
    for source in group:
        data, n = encode(source)
        counts.append(len(data))
        rows.extend(data)
        skipped += n
    arrays = [np.stack(col) for col in zip(*rows, strict=True)]
    require(all(np.isfinite(a).all() for a in arrays), "nonfinite")
    raw = pack(arrays)
    return dict(
        index=index,
        counts=counts,
        forced=skipped,
        n=len(rows),
        path=f"cache/shard{index:03d}.npz.z",
        sha=store.sha(raw),
    ), raw


def verify(shards: list) -> None:
    import numpy as np

    identity = prev.old(prev.RUN, "bc/identity")
    digests = [hashlib.sha256() for _ in range(5)]
    validation = load(shards[0], True)
    require(shards[0]["n"] == identity["dev"] == 3995, "validation")
    for item in shards[1:18]:
        arrays = load(item, True)
        for h, a in zip(digests, arrays[:5], strict=True):
            h.update(np.ascontiguousarray(a))
    for h, a in zip(digests, validation[:5], strict=True):
        h.update(np.ascontiguousarray(a))
    require([h.hexdigest() for h in digests] == identity["inputs"], "base features changed")
    require(sum(t["n"] for t in shards[1:18]) == 43988, "prior train")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    require(1 <= args.workers <= 10, "workers")
    start = time.monotonic()
    core.setup()
    sys.path.insert(0, str(ROOT / "src"))
    items = sources()
    core.freeze("cache", FILES, dict(sources=items, fields=FIELDS))
    groups = (
        [items[:12]]
        + [items[i : min(i + 8, 144)] for i in range(12, 144, 8)]
        + [items[i : i + 8] for i in range(144, len(items), 8)]
    )
    require(len(groups) == 130 and sum(groups, []) == items, "sharding")
    shards = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init) as pool:
        for first in range(0, len(groups), args.workers * 2):
            core.guard(seconds=60)
            work = []
            for i in range(first, min(first + 2 * args.workers, len(groups))):
                key = f"cache/shard{i:03d}"
                item = store.record(key)
                work.append((key, item, None if item else pool.submit(task, (i, groups[i]))))
            for key, item, future in work:
                if item is None:
                    item, raw = future.result(timeout=240)
                    store.pair(item["path"], raw)
                    store.record(key, item)
                require(
                    item["index"] == len(shards)
                    and store.sha(store.pair(item["path"])) == item["sha"],
                    "cache receipt",
                )
                shards.append(item)
            print(
                "shards",
                len(shards),
                "examples",
                sum(r["n"] for r in shards),
                "seconds",
                round(time.monotonic() - start, 1),
                flush=True,
            )
    verify(shards)
    require(
        store.record("experts/done") and sum(len(x["counts"]) for x in shards) == 1040, "completion"
    )
    store.record(
        "cache/done",
        dict(
            shards=shards,
            train=sum(x["n"] for x in shards[1:]),
            dev=shards[0]["n"],
            forced=sum(x["forced"] for x in shards),
        ),
    )
    print("cache and prior features verified", flush=True)


if __name__ == "__main__":
    main()
