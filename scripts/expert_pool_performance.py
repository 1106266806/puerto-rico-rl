"""Measured fixed-trajectory and synthetic workloads; no game policy updates."""

from __future__ import annotations

import copy
import json
import multiprocessing as mp
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np
import psutil
import torch

from puerto_rico.bots.expert_pool.inference import ReferenceNetwork
from puerto_rico.bots.expert_pool.observation import ENTITY_SLOTS, ENTITY_WIDTH, encode
from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import configure_torch_threads, encode_policy_observation


def resources(device: str) -> dict[str, int]:
    process = psutil.Process(int(os.environ.get("P0P1_SCOPE_PID", os.getpid())))
    rss = process.memory_info().rss
    for child in process.children(recursive=True):
        try:
            rss += child.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    available = psutil.virtual_memory().available
    if rss > 6 * 2**30 or available < 6 * 2**30:
        raise MemoryError("RAM pressure: stop dispatch and preserve results")
    result = {"tree_rss": rss, "system_available": available}
    if device == "cuda":
        free, total = torch.cuda.mem_get_info()
        result.update(
            cuda_allocated=torch.cuda.memory_allocated(),
            cuda_reserved=torch.cuda.memory_reserved(),
            cuda_free=free,
        )
        if result["cuda_allocated"] > 4 * 2**30 or free < 1.5 * 2**30:
            raise MemoryError("GPU pressure: stop dispatch and preserve results")
    return result


def sync(device: str) -> None:
    if device == "cuda":
        torch.cuda.synchronize()


def producer(traces: list[dict[str, Any]], queue: Any) -> None:
    configure_torch_threads(1)
    try:
        for trace in traces:
            env = PuertoRicoEnv()
            env.reset(seed=trace["seed"])
            batch = []
            for action in trace["micro_actions"]:
                frame = encode(env, env.agent_selection)
                batch.append((frame.entities, frame.padding, frame.action_mask))
                env.step(action)
                if len(batch) == 16:
                    queue.put(("batch", batch))
                    batch = []
            if batch:
                queue.put(("batch", batch))
            if state_hash(env.state) != trace["state_hash"]:
                raise ValueError("performance trajectory diverged")
            queue.put(("game", len(trace["micro_actions"]), len(trace["semantic_actions"])))
    except BaseException as error:
        queue.put(("error", repr(error)))
    finally:
        queue.put(("done",))


def pipeline(traces: list[dict[str, Any]], kind: str, device: str, workers: int) -> dict[str, Any]:
    configure_torch_threads(1)
    torch.manual_seed(9104000)
    model = ReferenceNetwork(kind).to(device).eval()
    ctx = mp.get_context("spawn")
    queue = ctx.Queue(maxsize=4)
    processes = [
        ctx.Process(target=producer, args=(traces[i::workers], queue)) for i in range(workers)
    ]
    start = time.perf_counter()
    waiting = 0
    games = steps = semantic = done = 0
    latencies = []
    peaks = {}
    for p in processes:
        p.start()
    try:
        while done < workers:
            before = time.perf_counter()
            message = queue.get(timeout=180)
            waiting += time.perf_counter() - before
            if message[0] == "error":
                raise RuntimeError(message[1])
            if message[0] == "done":
                done += 1
                continue
            if message[0] == "game":
                games += 1
                steps += message[1]
                semantic += message[2]
                continue
            batch = message[1]
            t = time.perf_counter()
            x = torch.as_tensor(np.stack([b[0] for b in batch]), device=device)
            padding = torch.as_tensor(np.stack([b[1] for b in batch]), device=device)
            mask = torch.as_tensor(np.stack([b[2] for b in batch]), device=device)
            with torch.inference_mode():
                logits = model(x, padding)
                if not torch.isfinite(logits).all():
                    raise FloatingPointError("pipeline logits")
                logits.masked_fill(~mask, -torch.inf).argmax(-1).cpu()
            sync(device)
            latencies.append(time.perf_counter() - t)
            current = resources(device)
            for k, v in current.items():
                peaks[k] = max(peaks.get(k, 0), v)
        for p in processes:
            p.join(timeout=10)
            if p.exitcode != 0:
                raise RuntimeError("producer did not exit cleanly")
    finally:
        for p in processes:
            if p.is_alive():
                p.terminate()
            p.join(timeout=10)
        queue.close()
    elapsed = time.perf_counter() - start
    return {
        "games": games,
        "micro_steps": steps,
        "semantic_steps": semantic,
        "seconds": elapsed,
        "games_per_second": games / elapsed,
        "decisions_per_second": semantic / elapsed,
        "micro_steps_per_second": steps / elapsed,
        "ipc_wait_seconds": waiting,
        "batch_latency_p50": float(np.percentile(latencies, 50)),
        "batch_latency_p95": float(np.percentile(latencies, 95)),
        "resources": peaks,
    }


def synthetic(kind: str, device: str, batch: int) -> dict[str, Any]:
    configure_torch_threads(1)
    torch.manual_seed(9105000)
    model = ReferenceNetwork(kind).to(device).train()
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
    x = torch.randn(batch, ENTITY_SLOTS, ENTITY_WIDTH, device=device)
    padding = torch.zeros(batch, ENTITY_SLOTS, dtype=torch.bool, device=device)
    times = []
    for i in range(60):
        sync(device)
        start = time.perf_counter()
        optimizer.zero_grad(set_to_none=True)
        loss = model(x, padding).square().mean()
        if not torch.isfinite(loss):
            raise FloatingPointError("synthetic loss")
        loss.backward()
        if not all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()):
            raise FloatingPointError("synthetic gradients")
        optimizer.step()
        sync(device)
        if i >= 10:
            times.append(time.perf_counter() - start)
        resources(device)
    return {
        "optimizer_steps": 60,
        "warmup": 10,
        "measured": 50,
        "updates_per_second": 50 / sum(times),
        "p50": float(np.percentile(times, 50)),
        "p95": float(np.percentile(times, 95)),
        "resources": resources(device),
        "scope": "disposable_random_network_only",
    }


def fixed(root: Path, device: str) -> dict[str, Any]:
    configure_torch_threads(1)
    result = {
        "_environment": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "device": device,
        }
    }
    for name in ("s0M", "s1M", "s2M"):
        policy = FrozenExpert(root, name).policy
        model = copy.deepcopy(policy.model).to(device)
        env = PuertoRicoEnv()
        observation, _ = env.reset(seed=9104001)
        base = encode_policy_observation(observation)
        for batch in (1, 16, 64, 256):
            x = torch.as_tensor(np.repeat(base[None], batch, axis=0), device=device)
            sync(device)
            start = time.perf_counter()
            with torch.inference_mode():
                logits, _ = model(x)
            sync(device)
            result[f"{name}_{batch}"] = {
                "seconds": time.perf_counter() - start,
                "first_logits": logits[0].cpu().tolist(),
                "all_rows_same": bool(
                    torch.allclose(logits, logits[:1].expand_as(logits), atol=1e-4, rtol=1e-4)
                ),
            }
    return result


def compare_fixed(reference: dict[str, Any], candidate: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare fixed tolerances and retain near-tie action differences."""
    reports = []
    env = PuertoRicoEnv()
    env.reset(seed=9104001)
    mask = np.asarray(env.action_mask(), dtype=bool)
    for key, left in reference.items():
        if key.startswith("_"):
            continue
        right = candidate[key]
        a = np.asarray(left["first_logits"])
        b = np.asarray(right["first_logits"])
        if not left["all_rows_same"] or not right["all_rows_same"]:
            raise ValueError(f"batch equivalence failed: {key}")
        if (
            not np.all(np.isfinite(a))
            or not np.all(np.isfinite(b))
            or not np.allclose(a, b, atol=1e-4, rtol=1e-4)
        ):
            raise FloatingPointError(f"fixed logits outside frozen tolerance: {key}")
        ids = (int(np.where(mask, a, -np.inf).argmax()), int(np.where(mask, b, -np.inf).argmax()))
        values = np.sort(a[mask])
        gap = float(values[-1] - values[-2])
        if ids[0] != ids[1] and gap > 2 * (1e-4 + 1e-4 * max(abs(values[-1]), abs(values[-2]))):
            raise FloatingPointError(f"non-tie action disagreement: {key}")
        reports.append(
            {
                "key": key,
                "max_abs_error": float(np.max(np.abs(a - b))),
                "selected": ids,
                "reference_margin": gap,
                "near_tie_disagreement": ids[0] != ids[1],
            }
        )
    return reports


def run(m: dict[str, Any]) -> None:
    from expert_pool_p0p1 import commit, existing

    root = Path(m["primary"])
    traces = []
    for table in ("M", "E", "X", "S"):
        for index in range(3):
            traces.append(existing(m, f"baseline/s0M_{table}_{index:02}_0"))
    if any(t is None for t in traces):
        raise ValueError("missing fixed trajectories")
    for device in ("cpu", "cuda"):
        key = f"fixed/{device}"
        if existing(m, key) is None:
            commit(m, key, fixed(root, device))
    old = root / "control/fixed_old_cpu.json"
    if not old.exists():
        subprocess.run(
            [
                "C:/Python/Python314/python.exe",
                str(Path(__file__).resolve()),
                "--fixed",
                str(root),
                str(old),
            ],
            check=True,
            timeout=180,
        )
    commit(m, "fixed/old_cpu", json.loads(old.read_text(encoding="utf-8")))
    for kind in ("mlp", "transformer"):
        for device in ("cpu", "cuda"):
            for workers in (1, 2, 4):
                for repeat in range(3):
                    key = f"pipeline/{kind}_{device}_{workers}_{repeat}"
                    if existing(m, key) is None:
                        commit(m, key, pipeline(traces, kind, device, workers))
            for batch in (64, 256):
                for repeat in range(3):
                    key = f"synthetic/{kind}_{device}_{batch}_{repeat}"
                    if existing(m, key) is None:
                        commit(m, key, synthetic(kind, device, batch))
    comparisons = []
    for kind in ("mlp", "transformer"):
        for workers in (1, 2, 4):
            ratios = [
                existing(m, f"pipeline/{kind}_cuda_{workers}_{r}")["games_per_second"]
                / existing(m, f"pipeline/{kind}_cpu_{workers}_{r}")["games_per_second"]
                for r in range(3)
            ]
            comparisons.append(
                {
                    "kind": kind,
                    "workers": workers,
                    "ratios": ratios,
                    "gpu_recommended": median(ratios) >= 1.1 and min(ratios) >= 0.95,
                }
            )
    commit(
        m,
        "performance/summary",
        {
            "comparisons": comparisons,
            "fixed_comparisons": {
                "old_to_new_cpu": compare_fixed(
                    existing(m, "fixed/old_cpu"), existing(m, "fixed/cpu")
                ),
                "cpu_to_gpu": compare_fixed(existing(m, "fixed/cpu"), existing(m, "fixed/cuda")),
            },
            "game_training_updates": 0,
            "synthetic_steps": 2 * 2 * 2 * 3 * 60,
        },
    )


if __name__ == "__main__":
    Path(sys.argv[3]).write_text(json.dumps(fixed(Path(sys.argv[2]), "cpu")), encoding="utf-8")
