"""Four-layer public role selection by behavior cloning from Report299 opponents."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import psutil

import n09_random_evolver as pilot
from n09_random_evolver import ROOT, require

RUN = "N09_RANDOM_EVOLVER_ROLE_CLONE_01"
ROOTS = (Path("D:/PuertoRicoArtifacts"), ROOT / "PuertoRicoArtifactBackup")
SEED = 20261215
N = 24
EPOCHS = 24
FILES = [
    "scripts/n09_evolver_clone.py",
    "scripts/n09_random_evolver.py",
    "scripts/n08y_role_models.py",
    "scripts/n08y_builder_heads.py",
    "prompts/prompt227_N09_FOUR_LAYER_EVOLVER_CLONING.md",
]
PILOT_CODE = "bed992c2451af2b633cb630e22a06b8b77d10398"


def low_priority(gpu: bool = False) -> None:
    """Retain the calling process's CUDA visibility only for the training job."""
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    require(bool(pilot.limit_cpu()), "CPU job")
    if gpu:
        if visible is None:
            os.environ.pop("CUDA_VISIBLE_DEVICES", None)
        else:
            os.environ["CUDA_VISIBLE_DEVICES"] = visible
        os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"


def protect(gpu: bool = False) -> None:
    end = time.monotonic() + 600
    while True:
        for disk, reserve in zip("CDF", (15, 30, 15), strict=True):
            require(shutil.disk_usage(disk + ":/").free >= reserve * 2**30, "reserve " + disk)
        enough = psutil.virtual_memory().available >= 6 * 2**30
        if gpu:
            import torch

            enough = enough and torch.cuda.mem_get_info()[0] >= 1.5 * 2**30
        if enough:
            return
        require(time.monotonic() < end, "resource pause exceeded")
        print("waiting for spare memory", flush=True)
        time.sleep(15)


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pair(name: str, raw: bytes | None = None) -> bytes | None:
    """Write by rename on each volume and check distinct file identity and bytes."""
    p, q = [base / RUN / name for base in ROOTS]
    if raw is None and not (p.exists() or q.exists()):
        return None
    if raw is not None:
        for path in (p, q):
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                tmp = path.with_suffix(".part")
                with tmp.open("wb") as out:
                    out.write(raw)
                    out.flush()
                    os.fsync(out.fileno())
                tmp.rename(path)
            require(path.read_bytes() == raw, "existing record differs: " + name)
    data = q.read_bytes()
    require(not p.samefile(q) and p.read_bytes() == data, "dual receipt: " + name)
    return data


def record(name: str, value: dict | None = None) -> dict | None:
    raw = None
    if value is not None:
        raw = gzip.compress(json.dumps(value, sort_keys=True, allow_nan=False).encode(), mtime=0)
    data = pair(name + ".json.gz", raw)
    return json.loads(gzip.decompress(data)) if data is not None else None


def features(state: Any) -> tuple:
    """Encode only pre-decision public entities. No logit or action hints."""
    import numpy as np

    import n08y_role_models as m
    from puerto_rico.rl.observation import observe

    who = state.pending_decision.actor
    mask = m.ActionCodec.legal_action_mask(state)
    legal = np.array([mask[a] for a in m.ROLE_IDS], dtype=bool)
    require(legal.sum() == sum(mask) and legal.any(), "legal role set")
    rows = m.encode_rows(observe(state, who), who, legal, np.zeros(7), int(legal.argmax()))
    for start in (m.ENTITIES, m.ENTITIES + m.MAX_FIELDS):
        rows[m.ROLE_START : m.ROLE_START + 7, start + 2 : start + 4] = 0
    return rows, legal


def dataset() -> tuple:
    import numpy as np

    import n08y_role_models as m
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.replay import action_from_dict, state_hash

    old = pilot.receipt(ROOTS, "manifest")
    require(old["code"] == PILOT_CODE and old["ui"] == pilot.UX_COMMIT, "source")
    items = []
    ends = []
    for i in range(64):
        if i % 8 == 0:
            protect()
        game = pilot.receipt(ROOTS, f"games/{i:03d}")
        plan = pilot.spec(i)
        require(plan == game["spec"] == old["schedule"][i], "pilot case")
        state = new_game(seed=plan["seed"])
        for raw in game["actions"]:
            dec = state.pending_decision
            if dec.kind == m.DecisionKind.CHOOSE_ROLE and dec.actor != plan["seat"]:
                rows, legal = features(state)
                label = m.ROLE_SLOT[m.ActionCodec.encode(action_from_dict(raw))]
                require(legal[label], "illegal teacher")
                items.append((rows, legal, label))
            apply_action(state, action_from_dict(raw))
        require(state.game_over and state_hash(state) == game["state_hash"], "pilot replay")
        ends.append(len(items))
    arrays = tuple(np.stack(x) for x in zip(*items, strict=True))
    require(np.isfinite(arrays[0]).all() and min(np.diff([0, *ends])) > 0, "empty game")
    return arrays, ends


def new_model() -> Any:
    import n08y_role_models as m

    model = m.RoleScorer("D", width=64, layers=4)
    require(len(model.encoder) == 4 and m.parameters(model) == 152449, "architecture")
    return model


def reload_model(metadata: dict) -> Any:
    import torch

    raw = pair(f"model/epoch{metadata['best']:02d}.pt")
    require(raw is not None and sha(raw) == metadata["sha256"], "weights hash")
    model = new_model()
    model.load_state_dict(torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True))
    return model.eval()


def train(commit: str) -> None:
    import torch
    from torch.nn import functional as F

    import n08y_role_models as m

    protect()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    require(torch.cuda.is_available(), "CUDA unavailable")
    require(torch.cuda.mem_get_info()[0] >= 2 * 2**30, "GPU reserve on startup")
    torch.cuda.set_per_process_memory_fraction(0.15)
    print("GPU", torch.cuda.get_device_name(0), flush=True)
    arrays, ends = dataset()
    n = ends[51]
    x, legal, y = (torch.from_numpy(a).cuda() for a in arrays)
    print("replay PASS, train/dev", n, len(y) - n, flush=True)
    require(tuple(x.shape[1:]) == (15, 159), "entities")
    dev = slice(n, None)
    gold = x[dev, m.ROLE_START : m.ROLE_START + 7, m.ENTITIES + 1]
    heuristic = gold.masked_fill(~legal[dev], -torch.inf).argmax(1)
    model = new_model().cuda()
    optim = torch.optim.AdamW(model.parameters(), lr=0.0005, weight_decay=0.01)
    batch_rng = torch.Generator().manual_seed(SEED)
    history = []
    identity = dict(
        code=commit,
        epochs=EPOCHS,
        seed=SEED,
        train=n,
        validation=len(y) - n,
        source=PILOT_CODE,
        counts=ends,
        arrays=[sha(a.tobytes()) for a in arrays],
        heuristic_hits=int((heuristic == y[dev]).sum()),
        gpu=torch.cuda.get_device_name(0),
        torch=str(torch.__version__),
    )
    record("training", identity)

    def score(idx):
        return model(x[idx]).masked_fill(~legal[idx], -torch.inf)

    for epoch in range(1, EPOCHS + 1):
        protect(True)
        model.train()
        totals = torch.zeros(2, device="cuda")
        for group in torch.randperm(n, generator=batch_rng).split(64):
            idx = group.cuda()
            logits = score(idx)
            loss = F.cross_entropy(logits, y[idx])
            optim.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optim.step()
            totals[0] += loss.detach() * len(idx)
            totals[1] += (logits.argmax(1) == y[idx]).sum()
        model.eval()
        with torch.inference_mode():
            logits = score(dev)
            loss = float(F.cross_entropy(logits, y[dev]))
            hits = int((logits.argmax(1) == y[dev]).sum())
        buf = io.BytesIO()
        torch.save({k: v.detach().cpu() for k, v in model.state_dict().items()}, buf)
        data = buf.getvalue()
        info = dict(
            epoch=epoch,
            sha256=sha(data),
            train_ce=float(totals[0]) / n,
            train_acc=float(totals[1]) / n,
            dev_ce=loss,
            hits=hits,
        )
        pair(f"model/epoch{epoch:02d}.pt", data)
        record(f"metric/epoch{epoch:02d}", info)
        history.append(info)
        if epoch == 1 or epoch % 4 == 0:
            print(epoch, round(loss, 4), hits, flush=True)
    best = min(history, key=lambda h: h["dev_ce"])
    summary = dict(
        **identity,
        history=history,
        best=best["epoch"],
        sha256=best["sha256"],
        peak_bytes=torch.cuda.max_memory_allocated(),
    )
    restored = reload_model(summary)
    with torch.inference_mode():
        out = restored(x[dev].cpu()).masked_fill(~legal[dev].cpu(), -torch.inf)
        require(int((out.argmax(1) == y[dev].cpu()).sum()) == best["hits"], "CPU reload hits")
        require(
            abs(float(F.cross_entropy(out, y[dev].cpu())) - best["dev_ce"]) < 1e-4,
            "CPU reload loss",
        )
    record("trained", summary)
    print("verified", best, flush=True)


def main() -> None:
    low_priority(gpu=True)
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from experiment_ops.native import controller_lock

    with controller_lock(ROOTS[1] / RUN):
        commit = pilot.source(ROOT, FILES + ["src/puerto_rico", "experiment_ops"])
        require(record("trained") is None, "training already complete")
        train(commit)


if __name__ == "__main__":
    main()
