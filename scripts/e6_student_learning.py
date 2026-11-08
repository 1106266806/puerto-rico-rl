"""Semantic-decision weighted masked behavior cloning; PPO is never invoked."""

from __future__ import annotations

import copy
import math
import os
import random

os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

import numpy as np
import torch
from torch.nn import functional as F

from scripts.e6_student_query import seed

LAYERS = ("role", "plantation", "mayor", "building", "trade", "shipping", "storage", "other")
KINDS = {
    "choose_role": "role",
    "choose_plantation_or_quarry": "plantation",
    "colonist_allocation": "mayor",
    "choose_building_or_pass": "building",
    "choose_good_or_pass": "trade",
    "choose_shipment": "shipping",
    "wharf_option": "shipping",
    "wharf_shipment": "shipping",
    "storage_plan": "storage",
}


def layer(kind):
    return KINDS.get(kind, "other")


def rows(decisions):
    """Each decision receives equal mass, independent of its micro-plan length."""
    if not decisions:
        raise ValueError("empty semantic batch")
    result = []
    for decision in decisions:
        valid = [r for r in decision["steps"] if not r["forced"]]
        if not valid:
            raise ValueError("forced decision cannot consume supervised quota")
        for row in valid:
            if not row["mask"][row["action"]]:
                raise ValueError("supervised action outside legal mask")
            result.append((row, 1.0 / (len(decisions) * len(valid))))
    return result


def prepare_chunk(part, device):
    data = [row for row, _ in part]
    return (
        torch.as_tensor(np.stack([r["entities"] for r in data]), device=device),
        torch.as_tensor(np.stack([r["padding"] for r in data]), device=device),
        torch.as_tensor(np.stack([r["mask"] for r in data]), device=device),
        torch.tensor([r["action"] for r in data], dtype=torch.long, device=device),
        torch.tensor([w for _, w in part], dtype=torch.float32, device=device),
    )


def backward_chunk(model, part, device):
    entities, padding, mask, actions, weights = prepare_chunk(part, device)
    logits, _ = model(entities, padding)
    losses = F.cross_entropy(logits.masked_fill(~mask, -torch.inf), actions, reduction="none")
    weighted = (losses * weights).sum()
    if not weighted.isfinite():
        raise FloatingPointError("nonfinite masked semantic CE")
    weighted.backward()
    return float(weighted.detach())


def paired_sample(rounds, parent, update):
    """Fixed number of uniform variates per slot pairs A/B without equal datasets."""
    if not rounds:
        raise ValueError("no completed dataset round")
    rng = random.Random(seed("sampler", parent, update))
    selected = []
    for category in LAYERS:
        for _ in range(8):
            u_round, u_kind, u_index = rng.random(), rng.random(), rng.random()
            dataset = rounds[min(int(u_round * len(rounds)), len(rounds) - 1)]
            pool = [r for r in dataset if layer(r["kind"]) == category]
            if category == "other":
                kinds = sorted({r["kind"] for r in pool})
                if not kinds:
                    raise ValueError("DATA_COVERAGE_INSUFFICIENT: other")
                chosen = kinds[min(int(u_kind * len(kinds)), len(kinds) - 1)]
                pool = [r for r in pool if r["kind"] == chosen]
            if not pool:
                raise ValueError("DATA_COVERAGE_INSUFFICIENT: " + category)
            selected.append(pool[min(int(u_index * len(pool)), len(pool) - 1)])
    return selected, rng.getstate()


class Learner:
    """FP32 actor-only Adam, with resumable partial semantic batches."""

    def __init__(self, model, identity, device="cuda"):
        torch.set_num_threads(1)
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.use_deterministic_algorithms(True)
        self.model = model.to(device).train()
        self.identity, self.device = identity, device
        self.parameters = [
            p for name, p in self.model.named_parameters() if not name.startswith("value.")
        ]
        for name, p in self.model.named_parameters():
            p.requires_grad_(not name.startswith("value."))
        self.optimizer = torch.optim.Adam(
            self.parameters,
            lr=3e-4,
            betas=(0.9, 0.999),
            eps=1e-5,
            weight_decay=0,
        )
        self.updates, self.pending = 0, None

    def update(self, decisions, chunk=256, check=lambda: None, interrupt=None):
        if type(chunk) is not int or not 1 <= chunk <= 256:
            raise ValueError("supervised chunk bound")
        planned = rows(decisions)
        ids = [r["uid"] for r in decisions]
        if self.pending is None:
            self.optimizer.zero_grad(set_to_none=True)
            self.pending = dict(ids=ids, cursor=0, loss=0.0, update=self.updates)
        elif self.pending["ids"] != ids or self.pending["update"] != self.updates:
            raise ValueError("partial batch identity conflict")
        while self.pending["cursor"] < len(planned):
            check()
            cursor = self.pending["cursor"]
            part = planned[cursor : cursor + chunk]
            self.pending["loss"] += backward_chunk(self.model, part, self.device)
            self.pending["cursor"] += len(part)
            if interrupt is not None:
                interrupt(self)
        norm = torch.nn.utils.clip_grad_norm_(self.parameters, 0.5, error_if_nonfinite=True)
        self.optimizer.step()
        if not all(torch.isfinite(p).all() for p in self.parameters):
            raise FloatingPointError("nonfinite supervised model")
        result = dict(
            update=self.updates + 1,
            semantic_decisions=len(decisions),
            micro_rows=len(planned),
            ce=self.pending["loss"],
            norm=float(norm),
        )
        self.updates += 1
        self.pending = None
        return result

    def snapshot(self):
        def cpu(value):
            if isinstance(value, torch.Tensor):
                return value.detach().cpu().clone()
            if isinstance(value, dict):
                return {k: cpu(v) for k, v in value.items()}
            if isinstance(value, list):
                return [cpu(v) for v in value]
            if isinstance(value, tuple):
                return tuple(cpu(v) for v in value)
            return copy.deepcopy(value)
        return dict(
            contract="e6-semantic-bc-v1",
            identity=self.identity,
            updates=self.updates,
            model={k: cpu(v) for k, v in self.model.state_dict().items()},
            optimizer=cpu(self.optimizer.state_dict()),
            gradients={
                n: None if p.grad is None else cpu(p.grad) for n, p in self.model.named_parameters()
            },
            pending=copy.deepcopy(self.pending),
            torch_rng=torch.get_rng_state().clone(),
            cuda_rng=[x.clone() for x in torch.cuda.get_rng_state_all()]
            if self.device == "cuda"
            else [],
            python_rng=random.getstate(),
            numpy_rng=np.random.get_state(),
        )

    def restore(self, value):
        if value.get("contract") != "e6-semantic-bc-v1" or value["identity"] != self.identity:
            raise ValueError("learner checkpoint identity mismatch")
        if set(value["model"]) != set(self.model.state_dict()) or set(value["gradients"]) != set(
            dict(self.model.named_parameters())
        ):
            raise ValueError("learner checkpoint parameter mismatch")
        if type(value["updates"]) is not int or value["updates"] < 0:
            raise ValueError("learner update cursor invalid")
        self.model.load_state_dict(value["model"], strict=True)
        self.optimizer.load_state_dict(value["optimizer"])
        for name, p in self.model.named_parameters():
            g = value["gradients"][name]
            p.grad = None if g is None else g.to(self.device).clone()
        self.updates, self.pending = value["updates"], copy.deepcopy(value["pending"])
        torch.set_rng_state(value["torch_rng"])
        if self.device == "cuda":
            torch.cuda.set_rng_state_all(value["cuda_rng"])
        random.setstate(value["python_rng"])
        np.random.set_state(value["numpy_rng"])

    def metrics(self, decisions):
        total, correct, n = 0.0, 0, 0
        planned = rows(decisions)
        with torch.inference_mode():
            for i in range(0, len(planned), 256):
                entities, padding, mask, actions, weights = prepare_chunk(
                    planned[i : i + 256], self.device
                )
                logits, _ = self.model(entities, padding)
                logits = logits.masked_fill(~mask, -torch.inf)
                total += float((F.cross_entropy(logits, actions, reduction="none") * weights).sum())
                correct += int((logits.argmax(-1) == actions).sum())
                n += len(actions)
        if not math.isfinite(total):
            raise FloatingPointError("nonfinite diagnostic CE")
        return dict(ce=total, top1=correct / n, nonforced_micro_rows=n)
