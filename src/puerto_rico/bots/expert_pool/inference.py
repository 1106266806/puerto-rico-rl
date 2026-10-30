"""Bounded batch inference and disposable reference workloads for qualification."""

from __future__ import annotations

from queue import Full, Queue
from typing import cast

import numpy as np
import torch
from torch import nn

from .observation import ENTITY_SLOTS, ENTITY_WIDTH, EncodedDecision


class ReferenceNetwork(nn.Module):
    """Random benchmark fixture, never an admitted game policy."""

    def __init__(self, kind: str, actions: int = 3393) -> None:
        super().__init__()
        self.kind = kind
        self.encoder: nn.Module
        if kind == "mlp":
            self.encoder = nn.Sequential(
                nn.Flatten(),
                nn.Linear(ENTITY_SLOTS * ENTITY_WIDTH, 128),
                nn.ReLU(),
                nn.Linear(128, 128),
                nn.ReLU(),
            )
        elif kind == "transformer":
            self.input = nn.Linear(ENTITY_WIDTH, 128)
            self.encoder = nn.TransformerEncoder(
                nn.TransformerEncoderLayer(128, 4, 256, dropout=0, batch_first=True),
                2,
                enable_nested_tensor=False,
            )
        else:
            raise ValueError(kind)
        self.head = nn.Linear(128, actions)

    def forward(self, entities: torch.Tensor, padding: torch.Tensor) -> torch.Tensor:
        if self.kind == "mlp":
            features = self.encoder(entities.masked_fill(padding.unsqueeze(-1), 0))
        else:
            hidden = self.encoder(self.input(entities), src_key_padding_mask=padding)
            features = hidden.masked_fill(padding.unsqueeze(-1), 0).sum(1) / (~padding).sum(
                1, keepdim=True
            ).clamp_min(1)
        return cast(torch.Tensor, self.head(features))


class BatchInference:
    """An explicit bounded request queue; callers retain environment state."""

    def __init__(self, model: nn.Module, device: str = "cpu", capacity: int = 256) -> None:
        self.model = model.to(device).eval()
        self.device = device
        self.queue: Queue[tuple[str, EncodedDecision]] = Queue(maxsize=capacity)

    def submit(self, request_id: str, encoded: EncodedDecision) -> None:
        try:
            self.queue.put_nowait((request_id, encoded))
        except Full as error:
            raise RuntimeError("inference queue full: backpressure required") from error

    def flush(self) -> list[tuple[str, int]]:
        requests = []
        while not self.queue.empty():
            requests.append(self.queue.get_nowait())
        if not requests:
            return []
        entities = torch.as_tensor(np.stack([r.entities for _, r in requests]), device=self.device)
        padding = torch.as_tensor(np.stack([r.padding for _, r in requests]), device=self.device)
        masks = torch.as_tensor(np.stack([r.action_mask for _, r in requests]), device=self.device)
        if not masks.any(-1).all():
            raise ValueError("empty legal mask")
        with torch.inference_mode():
            logits = self.model(entities, padding)
            if not torch.isfinite(logits).all():
                raise FloatingPointError("nonfinite logits")
            selected = logits.masked_fill(~masks, -torch.inf).argmax(-1).cpu().tolist()
        return [(key, action) for (key, _), action in zip(requests, selected, strict=True)]
