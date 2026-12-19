"""Teacher-forced inference on archived trajectories. Never execute an alternative move."""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from readback import BC, OUT, ROOT, Readback, Row, save, select, state_hash, verify

os.environ.update(
    LAND_WINDOW="LAND_EXT_1218_1517_S", CUDA_VISIBLE_DEVICES="", NUMEXPR_NUM_THREADS="1"
)
sys.path[:0] = [str(ROOT / "research/land_scale"), str(ROOT)]
import actor  # noqa:E402
import numpy as np  # noqa:E402
import torch  # noqa:E402

import full_evolver_policy as f  # noqa:E402
import land_ops as op  # noqa:E402
from land_memory import Memory, projection  # noqa:E402
from sprint_features import augment  # noqa:E402

__all__ = ["Memory", "NETS", "init", "np", "projection", "replay", "run", "score", "torch"]
NETS: dict[str, list[Any]] = {}


def init() -> None:
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    op.rules()
    lock = op.read("locked.json")
    verify(lock == (ROOT / "reports/evidence/land317/locked.json").read_bytes(), "locked identity")
    for a in BC:
        nets = actor.models(tuple(map(tuple, json.loads(lock)[a])), a[0])
        verify(len(nets) == 3 and all(not net.training for net in nets), "ensemble")
        NETS[a] = nets


def score(batch: list[tuple[Row, Any, Any, Any]]) -> None:
    """Order BB, BC, B0, CB, CC, C0. Single-position rechecks of effects and near ties."""
    n = len(batch)
    x = [torch.from_numpy(np.stack([q[1][j] for q in batch])) for j in range(3)]
    b = torch.from_numpy(np.stack([q[2] for q in batch]))
    c = torch.from_numpy(np.stack([q[3] for q in batch]))
    mem = torch.cat((b, c, torch.zeros_like(b)))
    data = [t.repeat((3,) + (1,) * (t.ndim - 1)) for t in x]
    results = []
    for a in BC:
        preds = [net(*data, mem) for net in NETS[a]]
        verify(all(torch.isfinite(y).all() and torch.isfinite(v).all() for y, v in preds), "logits")
        results.append(torch.stack([y.double().softmax(1) for y, _ in preds]).mean(0))
    probs = torch.cat(results).reshape(6, n, -1).permute(1, 0, 2)
    idx = probs.argmax(2)
    keys = x[1][:, None, :].expand_as(probs)
    best = keys.gather(2, idx[:, :, None])
    # Equal keys for identical visible tiles are aliases with exactly the same logits.
    gap = (probs.max(2).values - probs.masked_fill(keys == best, -1).max(2).values).min(1).values
    for j, (row, _, _, _) in enumerate(batch):
        ids = row["ids"]
        native = 0 if row["actor"] == BC[0] else 4
        top = [ids[k] for k in idx[j].tolist()]
        p = probs[j, :, : len(ids)]
        if (
            gap[j].item() < 1e-4
            or top[native] != row["actual"]
            or len(set(top[:3])) > 1
            or len(set(top[3:])) > 1
        ):
            one = [t[j : j + 1] for t in x]
            p = torch.stack(
                [
                    actor.probs(NETS[a], one, mem[h * n + j : h * n + j + 1], len(ids))
                    for a in BC
                    for h in range(3)
                ]
            )
            top = [ids[k] for k in p.argmax(1).tolist()]
            row["single"] = True
        verify(top[native] == row["actual"], "original policy does not match log")
        row["top"] = top
        row["tv"] = [
            round(float((p[s] - p[t]).abs().sum()) / 2, 9)
            for s, t in ((0, 4), (0, 1), (4, 3), (0, 2), (4, 5))
        ]
        if row["same"]:
            verify(top[0] == top[1] and top[3] == top[4], "equal memory")
    batch.clear()


def replay(z: Row, batch: list[tuple[Row, Any, Any, Any]]) -> Row:
    plan = z["spec"]
    env: Any = Readback()
    env.reset(seed=plan["seed"])
    mem = Memory(projection(env.state, 0))
    rows = []
    for j, a in enumerate(z["actions"]):
        who = plan["seats"][env.agent_selection]
        if who in BC:
            mask = env.action_mask()
            ids = f.legal_ids(mask)
            verify(a in ids, "legal")
            if len(ids) > 1:
                st = env.state
                kind = st.pending_decision.kind.value
                data = augment(st, env._micro, mask, ids, f.encode(st, env._micro, mask, ids))
                b, c = mem.features("B"), mem.features("C")
                row: Row = dict(
                    step=j,
                    turn=st.round_index,
                    actor=who,
                    kind=kind,
                    ids=ids,
                    actual=a,
                    same=bool(np.array_equal(b, c)),
                    discard=mem.d.total(),
                    left=mem.u.total(),
                )
                if kind == "choose_plantation_or_quarry":
                    row["tiles"] = [g.value for g in st.face_up_plantations]
                if kind == "choose_role":
                    row["held"] = st.players[env.agent_selection].total_goods
                rows.append(row)
                batch.append((row, data, b, c))
                if len(batch) >= 96:
                    score(batch)
        env.step(a)
        mem.update(projection(env.state, mem.seq))
    verify(
        env.terminated and not env.truncated and state_hash(env.state) == z["terminal"], "terminal"
    )
    return dict(
        uid=plan["uid"], i=plan["i"], group=plan["group"], focal=plan["candidate"], rows=rows
    )


def run(block: int) -> tuple[int, int]:
    with torch.inference_mode():
        batch: list[tuple[Row, Any, Any, Any]] = []
        records = [replay(z, batch) for z in select(block)]
        if batch:
            score(batch)
    save("policy", block, records)
    return block, sum(len(r["rows"]) for r in records)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=5, initializer=init) as pool:
        for result in pool.map(run, range(38)):
            print("verified score block", result, flush=True)
