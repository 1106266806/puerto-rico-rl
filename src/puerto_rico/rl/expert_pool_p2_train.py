"""Synchronous two-worker PPO with complete, barrier-boundary recovery state."""

from __future__ import annotations

import copy
import multiprocessing as mp
import os
import random
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import psutil
import torch

from puerto_rico.rl.expert_pool_p2 import CONTRACT, ActorCritic, Lane, training_episode
from puerto_rico.rl.ppo import compute_gae


def configure() -> None:
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False


def worker(connection: Any, assets: str, identities: list[int], run_seed: int, saved: Any) -> None:
    configure()
    generation = [0, 0] if saved is None else list(saved["generation"])
    lanes = (
        [Lane(Path(assets), training_episode(i, run_seed)) for i in identities]
        if saved is None
        else [Lane.restore(Path(assets), item) for item in saved["lanes"]]
    )
    try:
        while True:
            command, argument = connection.recv()
            if command == "frame":
                connection.send([lane.frame() for lane in lanes])
            elif command == "act":
                rows = []
                for local, (lane, action) in enumerate(zip(lanes, argument, strict=True)):
                    before = lane.expert_actions
                    reward, done = lane.transition(int(action))
                    row = {
                        "reward": reward,
                        "done": done,
                        "expert_actions": lane.expert_actions - before,
                        "game": lane.result() if done else None,
                    }
                    if done:
                        generation[local] += 1
                        lanes[local] = Lane(
                            Path(assets),
                            training_episode(identities[local] + 4 * generation[local], run_seed),
                        )
                        row["expert_actions"] += lanes[local].expert_actions
                    row["next"] = lanes[local].frame()
                    rows.append(row)
                connection.send(rows)
            elif command == "snapshot":
                connection.send(
                    {"generation": generation, "lanes": [lane.snapshot() for lane in lanes]}
                )
            elif command == "close":
                connection.send(True)
                return
            else:
                raise ValueError(command)
    except EOFError:
        return
    except BaseException:
        connection.send({"worker_error": traceback.format_exc()})
    finally:
        connection.close()


class Workers:
    def __init__(self, assets: Path, run_seed: int, saved: Any = None) -> None:
        ctx = mp.get_context("spawn")
        self.pipes, self.processes = [], []
        for index in range(2):
            parent, child = ctx.Pipe()
            process = ctx.Process(
                target=worker,
                args=(
                    child,
                    str(assets),
                    [index * 2, index * 2 + 1],
                    run_seed,
                    None if saved is None else saved[index],
                ),
            )
            process.start()
            child.close()
            self.pipes.append(parent)
            self.processes.append(process)

    def exchange(self, command: str, arguments: Any = None, timeout: float = 120) -> list[Any]:
        for index, pipe in enumerate(self.pipes):
            pipe.send((command, None if arguments is None else arguments[index]))
        end = time.monotonic() + timeout
        values = []
        for process, pipe in zip(self.processes, self.pipes, strict=True):
            while not pipe.poll(0.05):
                if not process.is_alive() or time.monotonic() >= end:
                    raise RuntimeError("worker exited or IPC barrier timed out")
            value = pipe.recv()
            if isinstance(value, dict) and "worker_error" in value:
                raise RuntimeError(value["worker_error"])
            values.append(value)
        return values

    def close(self) -> None:
        for pipe in self.pipes:
            try:
                pipe.send(("close", None))
            except (BrokenPipeError, EOFError, OSError):
                pass
        for process in self.processes:
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            if process.is_alive():
                raise RuntimeError("worker did not exit")
        for pipe in self.pipes:
            pipe.close()


class Resources:
    def __init__(self, device: str) -> None:
        self.device = device
        self.maximum: dict[str, int] = {}
        self.minimum: dict[str, int] = {}
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()

    def check(self) -> dict[str, Any]:
        root = psutil.Process(int(os.environ.get("P2_SCOPE_PID", os.getpid())))
        rss = root.memory_info().rss
        for child in root.children(recursive=True):
            try:
                rss += child.memory_info().rss
            except psutil.NoSuchProcess:
                pass
        values = {"tree_rss": rss, "system_free": psutil.virtual_memory().available}
        if self.device == "cuda":
            free, _ = torch.cuda.mem_get_info()
            values.update(
                cuda_free=free,
                cuda_allocated=torch.cuda.memory_allocated(),
                cuda_reserved=torch.cuda.memory_reserved(),
                cuda_peak_allocated=torch.cuda.max_memory_allocated(),
            )
        for key, value in values.items():
            self.maximum[key] = max(self.maximum.get(key, value), value)
            self.minimum[key] = min(self.minimum.get(key, value), value)
        if rss > 6 * 2**30 or values["system_free"] < 6 * 2**30:
            raise MemoryError(f"RAM resource envelope exceeded: {values}")
        if self.device == "cuda" and (
            values["cuda_peak_allocated"] > 4 * 2**30 or values["cuda_free"] < 1.5 * 2**30
        ):
            raise MemoryError("GPU resource envelope exceeded")
        return {"maximum": self.maximum, "minimum": self.minimum}


def cpu_state(value: Any) -> Any:
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().clone()
    if isinstance(value, dict):
        return {k: cpu_state(v) for k, v in value.items()}
    if isinstance(value, list):
        return [cpu_state(v) for v in value]
    if isinstance(value, tuple):
        return tuple(cpu_state(v) for v in value)
    return copy.deepcopy(value)


class Trainer:
    def __init__(
        self, kind: str, run_seed: int, assets: Path, device: str = "cuda", saved: Any = None
    ) -> None:
        configure()
        self.kind, self.run_seed, self.device = kind, run_seed, device
        random.seed(run_seed)
        np.random.seed(run_seed)
        torch.manual_seed(run_seed)
        self.model = ActorCritic(kind).to(device)
        self.optimizer = torch.optim.Adam(
            self.model.parameters(), lr=3e-4, betas=(0.9, 0.999), eps=1e-5, weight_decay=0
        )
        self.updates = 0
        self.partial: list[dict[str, Any]] = []
        if saved is not None:
            if saved["contract"] != CONTRACT or (saved["kind"], saved["run_seed"]) != (
                kind,
                run_seed,
            ):
                raise ValueError("checkpoint training identity mismatch")
            self.model.load_state_dict(saved["model"], strict=True)
            self.optimizer.load_state_dict(saved["optimizer"])
            self.updates, self.partial = saved["updates"], saved["partial"]
        self.workers = Workers(assets, run_seed, None if saved is None else saved["workers"])
        self.frames = sum(self.workers.exchange("frame"), [])
        if saved is not None:
            random.setstate(saved["random"])
            np.random.set_state(saved["numpy"])
            torch.set_rng_state(saved["torch"].cpu())
            if device == "cuda":
                torch.cuda.set_rng_state_all([v.cpu() for v in saved["cuda"]])
        self.resources = Resources(device)

    def tensors(self, frames: list[dict[str, Any]]) -> tuple[torch.Tensor, ...]:
        return tuple(
            torch.as_tensor(np.stack([f[key] for f in frames]), device=self.device)
            for key in ("entities", "padding", "mask")
        )

    def unit(self, lease: Any, steps: int = 512) -> dict[str, Any]:
        if len(self.partial) > steps:
            raise ValueError("partial rollout exceeds fixed length")
        start = time.perf_counter()
        for index in range(len(self.partial), steps):
            lease.check()
            if index % 16 == 0:
                self.resources.check()
            entities, padding, mask = self.tensors(self.frames)
            with torch.inference_mode():
                logits, values = self.model(entities, padding)
                distribution = torch.distributions.Categorical(
                    logits=logits.masked_fill(~mask, -torch.inf)
                )
                actions = distribution.sample()
                log_prob = distribution.log_prob(actions)
            chosen = actions.cpu().tolist()
            following = sum(self.workers.exchange("act", [chosen[:2], chosen[2:]]), [])
            self.partial.append(
                {
                    "frames": self.frames,
                    "actions": chosen,
                    "log_probs": log_prob.cpu().numpy(),
                    "values": values.cpu().numpy(),
                    "rewards": [v["reward"] for v in following],
                    "dones": [v["done"] for v in following],
                    "games": [v["game"] for v in following if v["game"] is not None],
                    "expert_actions": sum(v["expert_actions"] for v in following),
                }
            )
            self.frames = [v["next"] for v in following]
        lease.check()
        collection_seconds = time.perf_counter() - start
        rows = self.partial
        frames = [frame for row in rows for frame in row["frames"]]
        entities, padding, mask = self.tensors(frames)
        actions = torch.as_tensor(
            np.array([r["actions"] for r in rows]).reshape(-1), device=self.device
        )
        old_log = torch.as_tensor(
            np.array([r["log_probs"] for r in rows]).reshape(-1), device=self.device
        )
        with torch.inference_mode():
            _, last = self.model(*self.tensors(self.frames)[:2])
        advantages, returns = compute_gae(
            np.array([r["rewards"] for r in rows]),
            np.array([r["values"] for r in rows]),
            np.array([r["dones"] for r in rows]),
            last.cpu().numpy(),
        )
        advantage = torch.as_tensor(advantages.reshape(-1), device=self.device)
        advantage = (advantage - advantage.mean()) / (advantage.std(unbiased=False) + 1e-8)
        target = torch.as_tensor(returns.reshape(-1), device=self.device)
        # Recompute in the same micro-batches used for updates, with frozen rollout weights.
        with torch.inference_mode():
            for begin in range(0, len(actions), 256):
                logits, _ = self.model(entities[begin : begin + 256], padding[begin : begin + 256])
                log = torch.distributions.Categorical(
                    logits=logits.masked_fill(~mask[begin : begin + 256], -torch.inf)
                ).log_prob(actions[begin : begin + 256])
                torch.testing.assert_close(log, old_log[begin : begin + 256], atol=1e-5, rtol=1e-5)
        update_start = time.perf_counter()
        metrics = []
        for _ in range(4):
            permutation = torch.randperm(len(actions), device=self.device)
            for begin in range(0, len(actions), 256):
                lease.check()
                ids = permutation[begin : begin + 256]
                logits, value = self.model(entities[ids], padding[ids])
                distribution = torch.distributions.Categorical(
                    logits=logits.masked_fill(~mask[ids], -torch.inf)
                )
                ratio = (distribution.log_prob(actions[ids]) - old_log[ids]).exp()
                policy = torch.maximum(
                    -advantage[ids] * ratio, -advantage[ids] * ratio.clamp(0.8, 1.2)
                ).mean()
                value_loss = 0.5 * (value - target[ids]).square().mean()
                entropy = distribution.entropy().mean()
                loss = policy + 0.5 * value_loss - 0.01 * entropy
                if not torch.isfinite(loss):
                    raise FloatingPointError("nonfinite PPO loss")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), 0.5, error_if_nonfinite=True
                )
                self.optimizer.step()
                if not all(torch.isfinite(p).all() for p in self.model.parameters()):
                    raise FloatingPointError("nonfinite updated parameters")
                metrics.append((float(loss.detach()), float(norm), float(entropy.detach())))
                self.resources.check()
        self.updates += 1
        self.partial = []
        return {
            "updates": self.updates,
            "max_abs_input": float(entities.abs().max()),
            "max_abs_old_value": float(np.abs(np.array([r["values"] for r in rows])).max()),
            "max_abs_return": float(target.abs().max()),
            "samples": self.updates * steps * 4,
            "collection_seconds": collection_seconds,
            "update_seconds": time.perf_counter() - update_start,
            "seconds": time.perf_counter() - start,
            "expert_actions": sum(r["expert_actions"] for r in rows),
            "games": [g for r in rows for g in r["games"]],
            "metrics_mean": np.mean(metrics, axis=0).tolist(),
            "resources": self.resources.check(),
            "optimizer_steps": len(metrics),
            "policy_version": self.updates - 1,
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT,
            "kind": self.kind,
            "run_seed": self.run_seed,
            "model": cpu_state(self.model.state_dict()),
            "optimizer": cpu_state(self.optimizer.state_dict()),
            "updates": self.updates,
            "partial": self.partial,
            "workers": self.workers.exchange("snapshot"),
            "random": random.getstate(),
            "numpy": np.random.get_state(),
            "torch": torch.get_rng_state(),
            "cuda": torch.cuda.get_rng_state_all() if self.device == "cuda" else [],
        }

    def close(self) -> None:
        self.workers.close()
