"""Synchronous two-worker PPO with complete, barrier-boundary recovery state."""

from __future__ import annotations

import copy
import gc
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import psutil
import torch

from puerto_rico.rl.expert_pool_credit import (
    CONTRACT,
    INPUT_CONTRACT,
    ActorCritic,
    Lane,
    seed,
    training_episode,
)
from puerto_rico.rl.expert_pool_credit_gae import compute_gae
from puerto_rico.rl.expert_pool_credit_gradients import record as gradient_record


def configure() -> None:
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False


def worker(
    connection: Any, assets: str, identities: list[int], run_seed: int, saved: Any, group: str
) -> None:
    run_worker(
        connection,
        assets,
        identities,
        run_seed,
        saved,
        Lane,
        lambda index: training_episode(index, run_seed, group[-1]),
    )


def run_worker(
    connection: Any,
    assets: str,
    identities: list[int],
    run_seed: int,
    saved: Any,
    lane_type: type[Lane],
    episode: Callable[[int], dict[str, Any]],
) -> None:
    configure()
    from puerto_rico.rl.expert_pool_credit import seed
    from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert

    M = ("s0M", "s1M", "s2M")

    worker_seed = seed("worker-rng", run_seed, identities)
    random.seed(worker_seed)
    np.random.seed(worker_seed)
    torch.manual_seed(worker_seed)
    for policy_id in M:
        FrozenExpert(Path(assets), policy_id)
    lanes = (
        [lane_type(Path(assets), episode(i)) for i in identities]
        if saved is None
        else [lane_type.restore(Path(assets), item) for item in saved["lanes"]]
    )
    if saved is not None:
        random.setstate(saved["random"])
        np.random.set_state(saved["numpy"])
        torch.set_rng_state(saved["torch"])
    try:
        while True:
            command, argument = connection.recv()
            if command == "frame":
                connection.send([lane.frame() for lane in lanes])
            elif command == "act":
                rows = []
                for lane, action in zip(lanes, argument, strict=True):
                    before = lane.expert_actions
                    reward, done = lane.transition(int(action))
                    row = {
                        "semantic_commit": lane.last_semantic_commit,
                        "reward": reward,
                        "done": done,
                        "expert_actions": lane.expert_actions - before,
                        "game": lane.result() if done else None,
                    }
                    row["next"] = None if done else lane.frame()
                    rows.append(row)
                connection.send(rows)
            elif command == "reset":
                for local, specification in argument.items():
                    lanes[int(local)] = lane_type(Path(assets), specification)
                connection.send(
                    {
                        int(local): {
                            "frame": lanes[int(local)].frame(),
                            "expert_actions": lanes[int(local)].expert_actions,
                        }
                        for local in argument
                    }
                )
            elif command == "snapshot":
                connection.send(
                    {
                        "lanes": [lane.snapshot() for lane in lanes],
                        "random": random.getstate(),
                        "numpy": np.random.get_state(),
                        "torch": torch.get_rng_state(),
                    }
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
    worker_entry: Callable[..., None] | None = None
    worker_context: tuple[Any, ...] = ()

    def __init__(self, assets: Path, run_seed: int, saved: Any = None, group: str = "C0S") -> None:
        ctx = mp.get_context("spawn")
        self.pipes, self.processes = [], []
        try:
            for index in range(2):
                parent, child = ctx.Pipe()
                try:
                    process = ctx.Process(
                        target=self.worker_entry or worker,
                        args=(
                            child,
                            str(assets),
                            [index * 2, index * 2 + 1],
                            run_seed,
                            None if saved is None else saved[index],
                            group,
                            *self.worker_context,
                        ),
                    )
                    process.start()
                except BaseException:
                    parent.close()
                    raise
                finally:
                    child.close()
                self.pipes.append(parent)
                self.processes.append(process)
        except BaseException:
            self.broken = True
            self.close()
            raise

    def exchange(self, command: str, arguments: Any = None, timeout: float = 120) -> list[Any]:
        results: list[Any] = [None, None]
        errors: list[BaseException] = []

        def communicate(index: int) -> None:
            try:
                pipe = self.pipes[index]
                pipe.send((command, None if arguments is None else arguments[index]))
                results[index] = pipe.recv()
            except BaseException as error:
                errors.append(error)

        threads = [threading.Thread(target=communicate, args=(i,), daemon=True) for i in range(2)]
        end = time.monotonic() + timeout
        for thread in threads:
            thread.start()
        while any(thread.is_alive() for thread in threads):
            if errors or not all(p.is_alive() for p in self.processes) or time.monotonic() >= end:
                self.broken = True
                raise RuntimeError("worker exited or bounded IPC failed")
            for thread in threads:
                thread.join(timeout=0.02)
        if errors:
            self.broken = True
            raise RuntimeError("worker IPC error") from errors[0]
        for value in results:
            if isinstance(value, dict) and "worker_error" in value:
                self.broken = True
                raise RuntimeError(value["worker_error"])
        return results

    def close(self) -> None:
        for pipe in [] if getattr(self, "broken", False) else self.pipes:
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
            initial_peak = torch.cuda.max_memory_allocated()
            self.maximum["cuda_peak_allocated"] = initial_peak
            if initial_peak > 4 * 2**30:
                raise MemoryError("GPU initialization allocation exceeded envelope")
            torch.cuda.reset_peak_memory_stats()

    def check(self) -> dict[str, Any]:
        signal = os.environ.get("P2_RESOURCE_SIGNAL")
        if signal and Path(signal).exists():
            raise MemoryError("independent native monitor reported a resource trip")
        root = psutil.Process(
            int(os.environ.get("P2_JOB_ROOT_PID", os.environ.get("P2_SCOPE_PID", os.getpid())))
        )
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


def transition_trace(rows: list[dict[str, Any]]) -> str:
    """Canonical values, independent of pickle memo/alias representation."""
    digest = hashlib.sha256()

    def feed(value: Any) -> None:
        if isinstance(value, np.ndarray):
            digest.update(json.dumps([str(value.dtype), value.shape]).encode() + b";")
            digest.update(value.tobytes(order="C"))
        elif isinstance(value, dict):
            for key in sorted(value):
                digest.update(str(key).encode() + b":")
                feed(value[key])
        elif isinstance(value, (list, tuple)):
            digest.update(str(len(value)).encode() + b"[")
            for item in value:
                feed(item)
        else:
            digest.update(json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + b";")

    for row in rows:
        feed({k: v for k, v in row.items() if k not in ("log_probs", "values")})
    return digest.hexdigest()


class Trainer:
    input_contract = INPUT_CONTRACT
    extra_observation_keys: tuple[str, ...] = ()
    semantic_gamma: float | None = None
    model_factory: Callable[[str], torch.nn.Module] | None = None
    worker_factory: Callable[..., Workers] | None = None

    def __init__(
        self,
        kind: str,
        run_seed: int,
        assets: Path,
        device: str = "cuda",
        saved: Any = None,
        group: str = "C0S",
        diagnostics: bool = True,
    ) -> None:
        configure()
        if group not in ("C0S", "C1M", "C1S", "C0M"):
            raise ValueError("unknown credit group")
        self.group, self.diagnostics = group, diagnostics
        self.kind, self.run_seed, self.device = kind, run_seed, device
        random.seed(run_seed)
        np.random.seed(run_seed)
        torch.manual_seed(seed("initialization", run_seed))
        self.model = (self.model_factory or ActorCritic)(kind).to(device)
        torch.manual_seed(seed("learner-training", run_seed))
        self.activation_max: dict[str, float] = {}
        self.gradient_max: dict[str, float] = {}

        def activation_hook(name: str) -> Any:
            def collect(_module: Any, _inputs: Any, output: Any) -> None:
                maximum = float(output.detach().abs().max())
                if not np.isfinite(maximum):
                    raise FloatingPointError("nonfinite activation: " + name)
                self.activation_max[name] = max(self.activation_max.get(name, 0.0), maximum)

            return collect

        self.hooks = []
        for name, module in self.model.named_modules():
            if isinstance(module, torch.nn.Linear):
                self.hooks.append(module.register_forward_hook(activation_hook(name)))
        self.optimizer = torch.optim.Adam(
            self.model.parameters(), lr=3e-4, betas=(0.9, 0.999), eps=1e-5, weight_decay=0
        )
        self.updates = 0
        self.next_episode = 4
        self.phase = "COLLECTING"
        self.pre_update = None
        self.consistent = True
        self.partial: list[dict[str, Any]] = []
        if saved is not None:
            if (
                saved.get("group") != group
                or saved.get("input_contract") != self.input_contract
                or saved["contract"] != CONTRACT
                or (saved["kind"], saved["run_seed"])
                != (
                    kind,
                    run_seed,
                )
            ):
                raise ValueError("checkpoint training identity mismatch")
            self.model.load_state_dict(saved["model"], strict=True)
            self.optimizer.load_state_dict(saved["optimizer"])
            self.updates, self.partial = saved["updates"], saved["partial"]
            self.next_episode = saved["next_episode"]
            self.phase = saved["phase"]
        self.workers = (self.worker_factory or Workers)(
            assets, run_seed, None if saved is None else saved["workers"], group
        )
        try:
            self.frames = sum(self.workers.exchange("frame"), [])
        except BaseException:
            self.workers.close()
            raise
        if saved is not None:
            random.setstate(saved["random"])
            np.random.set_state(saved["numpy"])
            torch.set_rng_state(saved["torch"].cpu())
            if device == "cuda":
                torch.cuda.set_rng_state_all([v.cpu() for v in saved["cuda"]])
        try:
            self.resources = Resources(device)
            self.resources.check()
        except BaseException:
            self.close()
            raise

    def tensors(self, frames: list[dict[str, Any]]) -> tuple[torch.Tensor, ...]:
        return tuple(
            torch.as_tensor(np.stack([f[key] for f in frames]), device=self.device)
            for key in ("entities", "padding", "mask", *self.extra_observation_keys)
        )

    def assign_episodes(self, following: list[dict[str, Any]]) -> list[dict[int, Any]]:
        assignments: list[dict[int, Any]] = [{}, {}]
        for environment, row in enumerate(following):
            if row["done"]:
                assignments[environment // 2][environment % 2] = training_episode(
                    self.next_episode, self.run_seed, self.group[-1]
                )
                self.next_episode += 1
        return assignments

    def rng(self) -> dict[str, Any]:
        return {
            "random": random.getstate(),
            "numpy": np.random.get_state(),
            "torch": torch.get_rng_state(),
            "cuda": torch.cuda.get_rng_state_all() if self.device == "cuda" else [],
        }

    def restore_rng(self, state: dict[str, Any]) -> None:
        random.setstate(state["random"])
        np.random.set_state(state["numpy"])
        torch.set_rng_state(state["torch"].cpu())
        if self.device == "cuda":
            torch.cuda.set_rng_state_all([v.cpu() for v in state["cuda"]])

    def unit(
        self, lease: Any, steps: int = 512, progress: Any = None, interrupt: Any = None
    ) -> dict[str, Any]:
        self.progress, self.interrupt = progress, interrupt
        self.optimizer_step_calls = self.optimizer_steps_completed = 0
        try:
            return self._unit(lease, steps)
        except BaseException as error:
            print(
                json.dumps(
                    {
                        "event": "P2_UNIT_INTERRUPTED",
                        "exception": type(error).__name__,
                        "policy_updates_completed": self.updates,
                        "partial_barriers": len(self.partial),
                        "optimizer_step_calls": self.optimizer_step_calls,
                        "optimizer_steps_completed": self.optimizer_steps_completed,
                        "phase": self.phase,
                    }
                ),
                file=sys.stderr,
                flush=True,
            )
            if self.pre_update is not None:
                self.model.load_state_dict(self.pre_update["model"])
                self.optimizer.load_state_dict(self.pre_update["optimizer"])
                self.restore_rng(self.pre_update["rng"])
                self.pre_update = None
                self.phase = "ROLLOUT_READY"
            if isinstance(error, (MemoryError, TimeoutError)):
                # Unwound _unit frames otherwise retain the large working tensors
                # while we construct an emergency checkpoint. The required rollout
                # and pre-update model/Adam/RNG are already owned by self above.
                traceback.clear_frames(error.__traceback__)
                gc.collect()
                if self.device == "cuda":
                    torch.cuda.empty_cache()
            if (
                progress is not None
                and self.consistent
                and not getattr(self.workers, "broken", False)
            ):
                progress(self.snapshot(), "INTERRUPTED")
            raise

    def _unit(self, lease: Any, steps: int = 512) -> dict[str, Any]:
        if len(self.partial) > steps:
            raise ValueError("partial rollout exceeds fixed length")
        start = time.perf_counter()
        self.activation_max, self.gradient_max = {}, {}
        if len(self.partial) < steps:
            self.phase = "COLLECTING"
        for index in range(len(self.partial), steps):
            lease.check()
            if index % 16 == 0:
                self.resources.check()
            entities, padding, mask, *extra = self.tensors(self.frames)
            with torch.inference_mode():
                logits, values = self.model(entities, padding, *extra)
                distribution = torch.distributions.Categorical(
                    logits=logits.masked_fill(~mask, -torch.inf)
                )
                actions = distribution.sample()
                log_prob = distribution.log_prob(actions)
            chosen = actions.cpu().tolist()
            self.consistent = False
            following = sum(self.workers.exchange("act", [chosen[:2], chosen[2:]]), [])
            assignments = self.assign_episodes(following)
            if any(assignments):
                resets = self.workers.exchange("reset", assignments)
                for environment, row in enumerate(following):
                    replacement = resets[environment // 2].get(environment % 2)
                    if replacement is not None:
                        row["next"] = replacement["frame"]
                        row["expert_actions"] += replacement["expert_actions"]
            self.partial.append(
                {
                    "frames": self.frames,
                    "policy_version": self.updates,
                    "actions": chosen,
                    "log_probs": log_prob.cpu().numpy(),
                    "values": values.cpu().numpy(),
                    "rewards": [v["reward"] for v in following],
                    "dones": [v["done"] for v in following],
                    "semantic_commit": [v["semantic_commit"] for v in following],
                    "gamma_t": [
                        (0.99 ** int(v["semantic_commit"]) if self.group[1] == "1" else 0.99)
                        if self.semantic_gamma is None
                        else self.semantic_gamma ** int(v["semantic_commit"])
                        for v in following
                    ],
                    "lambda_t": [
                        0.95 ** int(v["semantic_commit"]) if self.group[1] == "1" else 0.95
                        for v in following
                    ],
                    "games": [v["game"] for v in following if v["game"] is not None],
                    "expert_actions": sum(v["expert_actions"] for v in following),
                }
            )
            self.frames = [v["next"] for v in following]
            self.consistent = True
            if self.interrupt is not None:
                self.interrupt("collection", index + 1)
        lease.check()
        collection_seconds = time.perf_counter() - start
        rows = self.partial
        frames = [frame for row in rows for frame in row["frames"]]
        entities, padding, mask, *extra = self.tensors(frames)
        actions = torch.as_tensor(
            np.array([r["actions"] for r in rows]).reshape(-1), device=self.device
        )
        old_log = torch.as_tensor(
            np.array([r["log_probs"] for r in rows]).reshape(-1), device=self.device
        )
        with torch.inference_mode():
            next_entities, next_padding, _, *next_extra = self.tensors(self.frames)
            _, last = self.model(next_entities, next_padding, *next_extra)
        advantages, returns = compute_gae(
            np.array([r["rewards"] for r in rows]),
            np.array([r["values"] for r in rows]),
            np.array([r["dones"] for r in rows]),
            last.cpu().numpy(),
            gamma=(np.array([r["gamma_t"] for r in rows]) if self.group[1] == "1" else 0.99),
            gae_lambda=(np.array([r["lambda_t"] for r in rows]) if self.group[1] == "1" else 0.95),
        )
        advantage = torch.as_tensor(advantages.reshape(-1), device=self.device)
        advantage = (advantage - advantage.mean()) / (advantage.std(unbiased=False) + 1e-8)
        target = torch.as_tensor(returns.reshape(-1), device=self.device)
        # Recompute in the same micro-batches used for updates, with frozen rollout weights.
        with torch.inference_mode():
            for begin in range(0, len(actions), 256):
                batch = slice(begin, begin + 256)
                logits, _ = self.model(entities[batch], padding[batch], *(v[batch] for v in extra))
                log = torch.distributions.Categorical(
                    logits=logits.masked_fill(~mask[begin : begin + 256], -torch.inf)
                ).log_prob(actions[begin : begin + 256])
                torch.testing.assert_close(log, old_log[begin : begin + 256], atol=1e-5, rtol=1e-5)
        self.phase = "ROLLOUT_READY"
        if self.progress is not None:
            self.progress(self.snapshot(), "ROLLOUT_READY")
        self.pre_update = {
            "model": cpu_state(self.model.state_dict()),
            "optimizer": cpu_state(self.optimizer.state_dict()),
            "rng": self.rng(),
        }
        self.phase = "UPDATING"
        update_start = time.perf_counter()
        metrics = []
        credit_gradients = None
        for _ in range(4):
            permutation = torch.randperm(len(actions), device=self.device)
            for begin in range(0, len(actions), 256):
                lease.check()
                ids = permutation[begin : begin + 256]
                logits, value = self.model(entities[ids], padding[ids], *(v[ids] for v in extra))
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
                if self.diagnostics and self.updates + 1 in (1, 32, 64) and not metrics:
                    index_values = ids.cpu().tolist()
                    credit_gradients = gradient_record(
                        self.model,
                        ratio,
                        advantage[ids],
                        value,
                        target[ids],
                        distribution.entropy(),
                        [frames[i]["decision"] for i in index_values],
                        [int(mask[i].sum()) == 1 for i in index_values],
                    )
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                for name, parameter in self.model.named_parameters():
                    if parameter.grad is not None:
                        magnitude = float(torch.linalg.vector_norm(parameter.grad))
                        self.gradient_max[name] = max(self.gradient_max.get(name, 0.0), magnitude)
                norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), 0.5, error_if_nonfinite=True
                )
                self.optimizer_step_calls += 1
                self.optimizer.step()
                self.optimizer_steps_completed += 1
                if not all(torch.isfinite(p).all() for p in self.model.parameters()):
                    raise FloatingPointError("nonfinite updated parameters")
                post_norm = torch.linalg.vector_norm(
                    torch.stack(
                        [
                            torch.linalg.vector_norm(p.grad)
                            for p in self.model.parameters()
                            if p.grad is not None
                        ]
                    )
                )
                if not torch.isfinite(post_norm) or post_norm > 0.50001:
                    raise FloatingPointError("gradient clipping contract violated")
                if not all(
                    torch.isfinite(v).all()
                    for state in self.optimizer.state.values()
                    for v in state.values()
                    if isinstance(v, torch.Tensor)
                ):
                    raise FloatingPointError("nonfinite Adam state")
                metrics.append(
                    (
                        float(loss.detach()),
                        float(norm),
                        float(entropy.detach()),
                        float(policy.detach()),
                        float(value_loss.detach()),
                        float(post_norm),
                        float(((ratio - 1) - ratio.log()).mean().detach()),
                        float(((ratio - 1).abs() > 0.2).float().mean().detach()),
                        float(ratio.detach().min()),
                        float(ratio.detach().max()),
                    )
                )
                if self.interrupt is not None:
                    self.interrupt("optimization", len(metrics))
                self.resources.check()
        resource_result = self.resources.check()
        trace_digest = transition_trace(rows)
        parameter_change = max(
            float((p.detach().cpu() - self.pre_update["model"][name]).abs().max())
            for name, p in self.model.named_parameters()
        )
        self.updates += 1
        self.partial = []
        self.pre_update = None
        self.phase = "COMMIT_READY"
        return {
            "group": self.group,
            "credit_gradients": credit_gradients,
            "semantic_commits": sum(sum(r["semantic_commit"]) for r in rows),
            "nonforced": int((mask.sum(1) > 1).sum()),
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
            "metrics_min": np.min(metrics, axis=0).tolist(),
            "metrics_max": np.max(metrics, axis=0).tolist(),
            "trace_sha256": trace_digest,
            "max_parameter_change": parameter_change,
            "activation_max": dict(self.activation_max),
            "parameter_gradient_max": dict(self.gradient_max),
            "resources": resource_result,
            "optimizer_steps": len(metrics),
            "policy_version": self.updates - 1,
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT,
            "group": self.group,
            "input_contract": self.input_contract,
            "phase": self.phase,
            "next_episode": self.next_episode,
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
        for hook in self.hooks:
            hook.remove()
        self.hooks.clear()
