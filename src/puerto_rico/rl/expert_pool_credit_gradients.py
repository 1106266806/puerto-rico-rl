"""Shadow gradient measurements; autograd.grad never writes parameter .grad."""

from __future__ import annotations

from typing import Any

import torch


def record(
    model: Any,
    ratio: Any,
    advantage: Any,
    value: Any,
    target: Any,
    entropy: Any,
    decisions: list[str],
    forced: list[bool],
) -> dict[str, Any]:
    parameters = [p for name, p in model.named_parameters() if name.startswith("encoder.")]
    rows = {
        "actor": torch.maximum(-advantage * ratio, -advantage * ratio.clamp(0.8, 1.2)),
        "value": 0.25 * (value - target).square(),
        "entropy": -0.01 * entropy,
    }
    result = {}
    for label in sorted(set(zip(decisions, forced, strict=True))):
        ids = [i for i, pair in enumerate(zip(decisions, forced, strict=True)) if pair == label]
        vectors = {}
        for component, terms in rows.items():
            gradients = torch.autograd.grad(
                terms[ids].sum() / len(decisions), parameters, retain_graph=True, allow_unused=True
            )
            vectors[component] = torch.cat(
                [
                    (torch.zeros_like(p) if g is None else g).reshape(-1)
                    for p, g in zip(parameters, gradients, strict=True)
                ]
            ).detach()
        norms = {k: float(torch.linalg.vector_norm(v)) for k, v in vectors.items()}
        pairs = {}
        for a, b in (("actor", "value"), ("actor", "entropy"), ("value", "entropy")):
            pairs[a + "/" + b] = (
                float(torch.dot(vectors[a], vectors[b])) / (norms[a] * norms[b])
                if norms[a] and norms[b]
                else None
            )
        total = sum(vectors.values())
        result[f"{label[0]}/forced={label[1]}"] = dict(
            count=len(ids),
            weighted_component_norms=norms,
            cosine=pairs,
            combined_norm=float(torch.linalg.vector_norm(total)),
        )
    return result
