"""Replay expert actions and fit the full four-layer behavioral policy."""

from __future__ import annotations

import io
import sys
from typing import Any

import n09_evolver_clone as store
import n09_random_evolver as pilot
from n09_random_evolver import ROOT, require

RUN = "FULL_EVOLVER_BC_PPO_01"
SEED = 20261216
FILES = [
    "prompts/prompt228_FULL_TRANSFORMER_BC_PPO.md",
    "scripts/full_evolver_policy.py",
    "scripts/full_evolver_train.py",
    "scripts/n09_random_evolver.py",
    "scripts/n09_evolver_clone.py",
    "src/puerto_rico",
    "experiment_ops",
]


def init() -> None:
    store.low_priority(True)
    store.RUN = RUN
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def device() -> None:
    import torch

    store.protect()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    require(
        torch.cuda.is_available() and torch.cuda.mem_get_info()[0] >= 2 * 2**30, "GPU admission"
    )
    torch.cuda.set_per_process_memory_fraction(0.15)


def pack(data: Any) -> bytes:
    import torch

    buf = io.BytesIO()
    torch.save(data, buf)
    return buf.getvalue()


def weights(model: Any) -> dict:
    return {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}


def restore(path: str, expected: str) -> Any:
    import torch

    raw = store.pair(path)
    require(raw is not None and store.sha(raw) == expected, "file identity " + path)
    return torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)


def examples(i: int) -> tuple:
    """Materialize witnesses before each demonstrated choice, never after it."""
    return replay_examples(pilot.receipt(store.ROOTS, f"games/{i:03d}"), pilot.spec(i))


def replay_examples(game: dict, spec: dict) -> tuple:
    """Extract only the three opponent seats, checking the semantic replay."""
    import full_evolver_policy as f
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    require(game["spec"] == spec, "pilot spec")
    state = new_game(seed=spec["seed"])
    entries = []
    forced = 0
    for item in game["actions"]:
        d = state.pending_decision
        action = action_from_dict(item)
        if d.actor != spec["seat"]:
            composite = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
            micro = f.Codec.begin_micro(state, d) if composite else None
            for a in f.micro_ids(micro, action):
                mask = (
                    f.Codec.micro_action_mask(micro)
                    if composite
                    else f.Codec.legal_action_mask(state)
                )
                ids = f.legal_ids(mask)
                require(a in ids, "teacher illegal")
                if len(ids) > 1:
                    entries.append(
                        (*f.encode(state, micro, mask, ids), ids.index(a), f.KINDS.index(d.kind))
                    )
                else:
                    forced += 1
                if composite:
                    decoded = f.Codec.apply_micro_action(micro, a)
            if composite:
                require(decoded == action, "macro round trip")
        apply_action(state, action)
    require(state.game_over and state_hash(state) == game["state_hash"], "source replay")
    return entries, forced


def fit(commit: str, expanded: Any = None) -> None:
    import numpy as np
    import torch
    from torch.nn import functional as F

    import full_evolver_policy as f

    device()
    manifest = pilot.receipt(store.ROOTS, "manifest")
    require(
        manifest["code"] == store.PILOT_CODE and manifest["ui"] == pilot.UX_COMMIT, "data source"
    )
    rows = []
    ends = []
    forced = 0
    for i in range(64 if expanded is None else expanded.size):
        if i % 8 == 0:
            store.protect(True)
        batch, skip = examples(i) if expanded is None else expanded.examples(i)
        forced += skip
        rows.extend(batch)
        ends.append(len(rows))
        if i % 16 == 15:
            print("validated games", i + 1, "examples", len(rows), flush=True)
    n = ends[51 if expanded is None else expanded.split - 1]
    arrays = [np.stack(col) for col in zip(*rows, strict=True)]
    del rows
    require(all(np.isfinite(a).all() for a in arrays), "invalid training inputs")
    if expanded is not None:
        expanded.verify(arrays, ends, n)
    store.protect(True)
    x, k, e, y, kind = [torch.from_numpy(a).cuda() for a in arrays]
    count = len(y) - n
    model = f.Policy().cuda()
    optim = torch.optim.AdamW(model.parameters(), lr=0.0005, weight_decay=0.01)
    rng = torch.Generator().manual_seed(SEED)
    identity = dict(
        code=commit,
        train=n,
        dev=count,
        ends=ends,
        forced=forced,
        inputs=[store.sha(a.tobytes()) for a in arrays],
        seed=SEED,
        params=sum(p.numel() for p in model.parameters()),
        gpu=torch.cuda.get_device_name(0),
        torch=str(torch.__version__),
    )
    store.record("bc/identity", identity)
    print("GPU", identity["gpu"], "train/dev", n, count, "params", identity["params"], flush=True)

    def check(current, data):
        current.eval()
        with torch.inference_mode():
            return torch.cat(
                [current(*[a[j : j + 128] for a in data])[0].cpu() for j in range(0, count, 128)]
            )

    inputs = [a[n:] for a in (x, k, e)]
    target = y[n:].cpu()
    history = []
    for epoch in range(1, 17):
        store.protect(True)
        if expanded is not None:
            previous = store.record(f"bc/metric{epoch:02d}")
            if previous is not None:
                model.load_state_dict(restore(previous["path"], previous["sha"]))
                state = restore(f"bc/resume{epoch:02d}.pt", previous["resume_sha"])
                optim.load_state_dict(state["optimizer"])
                rng.set_state(state["rng"])
                history.append(previous)
                continue
        model.train()
        total = torch.zeros(2, device="cuda")
        for j, idx in enumerate(torch.randperm(n, generator=rng).split(128)):
            if j % 64 == 0:
                store.protect(True)
            idx = idx.cuda()
            pred, _ = model(x[idx], k[idx], e[idx])
            loss = F.cross_entropy(pred, y[idx])
            optim.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optim.step()
            total[0] += loss.detach() * len(idx)
            total[1] += (pred.argmax(1) == y[idx]).sum()
        out = check(model, inputs)
        blob = pack(weights(model))
        path = f"bc/epoch{epoch:02d}.pt"
        store.pair(path, blob)
        row = dict(
            epoch=epoch,
            path=path,
            sha=store.sha(blob),
            train_ce=float(total[0]) / n,
            train_acc=float(total[1]) / n,
            dev_ce=float(F.cross_entropy(out, target)),
            dev_acc=float((out.argmax(1) == target).float().mean()),
        )
        if expanded is not None:
            snapshot = pack(dict(optimizer=optim.state_dict(), rng=rng.get_state()))
            store.pair(f"bc/resume{epoch:02d}.pt", snapshot)
            row["resume_sha"] = store.sha(snapshot)
        store.record(f"bc/metric{epoch:02d}", row)
        history.append(row)
        print("epoch", epoch, round(row["dev_ce"], 4), round(row["dev_acc"], 4), flush=True)
    best = min(history, key=lambda r: r["dev_ce"])
    cpu = f.Policy()
    cpu.load_state_dict(restore(best["path"], best["sha"]))
    logits = check(cpu, [a.cpu() for a in inputs])
    require(abs(float(F.cross_entropy(logits, target)) - best["dev_ce"]) < 1e-4, "reload")
    hits = logits.argmax(1) == target
    by_kind = {}
    for j, d in enumerate(f.KINDS):
        selected = kind[n:].cpu() == j
        by_kind[d.value] = dict(
            train=int((kind[:n] == j).sum()),
            dev=int(selected.sum()),
            hits=int(hits[selected].sum()),
        )
    store.record(
        "bc/done",
        dict(
            **identity,
            history=history,
            best=best,
            by_kind=by_kind,
            peak=torch.cuda.max_memory_allocated(),
        ),
    )
    print("BC verified", best, flush=True)


def main() -> None:
    init()
    from experiment_ops.native import controller_lock

    with controller_lock(store.ROOTS[1] / RUN):
        commit = pilot.source(ROOT, FILES)
        require(store.record("bc/done") is None, "already trained")
        fit(commit)


if __name__ == "__main__":
    main()
