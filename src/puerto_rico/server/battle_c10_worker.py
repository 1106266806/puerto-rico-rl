"""C10 frozen NumPy inference. In production this file runs inside its own Windows LPAC."""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if __name__ == "__main__":
    for _key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[_key] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

MEMBERS = (
    "e436a53fcd8cfe7889bfa571018edf855d9452339244bf30f383b54e18cba5b0",
    "6dc8e52d0e59dbc12d2432b57f065f7f1984cf798bae9cd2a424902160355e47",
    "e5b30b0ee60cb696d5335b1a730e238129337765a8f9aa94f0f789727250eb79",
)
WEIGHTS_SHA = "8fc8c9dde6c3af4f463c035cac08796c1d4068036826a576af7763362ea205a9"
PROTOCOL = "c10-three-member-numpy-v1"
Weights = dict[str, np.ndarray]


def shapes() -> dict[str, tuple[int, ...]]:
    """Unambiguous order for the raw little-endian FP32 export. No pickle or parameters file."""
    dims: dict[str, tuple[int, ...]] = {
        "types": (14, 64),
        "memory.weight": (64, 4),
        "embed.weight": (257, 64),
    }

    def affine(name: str, size: int, width: int | None = None) -> None:
        dims[name + ".bias"] = (size,)
        dims[name + ".weight"] = (size, width) if width else (size,)

    affine("project", 64, 128)
    affine("context.0", 64, 192)
    affine("context.1", 64)
    affine("detail", 64, 32)
    affine("policy.0", 64, 192)
    affine("policy.2", 1, 64)
    affine("value", 1, 64)
    for i in range(4):
        layer = f"layers.{i}."
        dims[layer + "self_attn.in_proj_weight"] = (192, 64)
        dims[layer + "self_attn.in_proj_bias"] = (192,)
        affine(layer + "self_attn.out_proj", 64, 64)
        affine(layer + "linear1", 128, 64)
        affine(layer + "linear2", 64, 128)
        affine(layer + "norm1", 64)
        affine(layer + "norm2", 64)
    return dims


def load_models(path: Path) -> list[Weights]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != WEIGHTS_SHA:
        raise ValueError("C10 weights failed verification")
    result: list[Weights] = []
    offset = 0
    for _ in MEMBERS:
        model: Weights = {}
        for name, shape in sorted(shapes().items()):
            count = math.prod(shape)
            model[name] = np.frombuffer(raw, "<f4", count, offset).reshape(shape)
            offset += count * 4
        result.append(model)
    if offset != len(raw):
        raise ValueError("unexpected C10 tensor dimensions")
    return result


def softmax(x: np.ndarray) -> np.ndarray:
    v = np.exp(x - x.max(axis=-1, keepdims=True))
    return np.asarray(v / v.sum(axis=-1, keepdims=True))


def forward(
    weights: Weights, x: np.ndarray, keys: np.ndarray, extra: np.ndarray, memory: np.ndarray
) -> tuple[np.ndarray, float]:
    """Four pre-norm Transformer blocks, then the original GELU policy and value heads."""

    def affine(name: str, z: np.ndarray) -> np.ndarray:
        return z @ weights[name + ".weight"].T + weights[name + ".bias"]

    def norm(name: str, z: np.ndarray) -> np.ndarray:
        centered = z - z.mean(axis=-1, keepdims=True)
        scale = np.sqrt((centered * centered).mean(axis=-1, keepdims=True) + np.float32(1e-5))
        return np.asarray(centered / scale * weights[name + ".weight"] + weights[name + ".bias"])

    hidden = affine("project", x) + weights["types"] + memory @ weights["memory.weight"].T
    for layer in range(4):
        base = f"layers.{layer}."
        attention = base + "self_attn."
        z = norm(base + "norm1", hidden)
        qkv = z @ weights[attention + "in_proj_weight"].T + weights[attention + "in_proj_bias"]
        q, k, v = qkv.reshape(14, 3, 4, 16).transpose(1, 2, 0, 3)
        scores = softmax((q * 0.25) @ k.swapaxes(1, 2))
        context = (scores @ v).transpose(1, 0, 2).reshape(14, 64)
        hidden = hidden + affine(attention + "out_proj", context)
        projected = affine(base + "linear1", norm(base + "norm2", hidden))
        hidden = hidden + affine(base + "linear2", np.maximum(0, projected))

    h = norm("context.1", affine("context.0", hidden[[0, 1, -1]].reshape(1, 192)))
    c = weights["embed.weight"][keys] + affine("detail", extra)
    joint = np.concatenate((c, np.broadcast_to(h, c.shape), c * h), axis=1)
    z = affine("policy.0", joint)
    erf = np.fromiter(
        (math.erf(float(v) / math.sqrt(2)) for v in z.flat), dtype=np.float32, count=z.size
    ).reshape(z.shape)
    logits = affine("policy.2", z * 0.5 * (1.0 + erf))[:, 0]
    return logits, float(affine("value", h)[0, 0])


def distribution(models: list[Weights], data: dict[str, Any]) -> np.ndarray:
    if len(models) != 3 or set(data) != {"ids", "x", "keys", "extra", "memory"}:
        raise ValueError("C10 decision contract mismatch")
    ids = data["ids"]
    if (
        not isinstance(ids, list)
        or not 2 <= len(ids) <= 24
        or any(type(i) is not int or i < 0 for i in ids)
        or ids != sorted(set(ids))
    ):
        raise ValueError("invalid legal action IDs")
    n = len(ids)
    keys = np.asarray(data["keys"])
    if (
        keys.shape != (24,)
        or keys.dtype.kind != "i"
        or np.any(keys[:n] < 0)
        or np.any(keys[:n] >= 256)
        or np.any(keys[n:] != 256)
    ):
        raise ValueError("invalid candidate keys")
    inputs = []
    for name, shape in (("x", (14, 128)), ("extra", (24, 32)), ("memory", (14, 4))):
        arr = np.asarray(data[name], dtype=np.float32)
        if arr.shape != shape or not np.isfinite(arr).all():
            raise ValueError("invalid C10 feature")
        inputs.append(arr)
    x, details, land = inputs
    probs = []
    for weights in models:
        logits, value = forward(weights, x, keys[:n], details[:n], land)
        if not np.isfinite(logits).all() or not math.isfinite(value):
            raise ValueError("invalid C10 output")
        probs.append(softmax(logits.astype(np.float64)))
    return np.asarray(np.stack(probs).mean(axis=0))


def main() -> None:
    if TYPE_CHECKING:
        from puerto_rico.server.isolated_policy_worker import MAX_MESSAGE, emit, probe
    else:
        from isolated_policy_worker import MAX_MESSAGE, emit, probe

    mode = sys.argv[1]
    models = []
    if mode == "probe":
        emit({"mode": mode, "ready": True})
    elif mode == "infer":
        models = load_models(Path(__file__).with_name("c10.f32"))
        emit({"mode": mode, "ready": True, "protocol": PROTOCOL, "weights": WEIGHTS_SHA})
    else:
        raise ValueError("invalid C10 mode")
    while raw := sys.stdin.buffer.readline(MAX_MESSAGE + 1):
        if len(raw) > MAX_MESSAGE:
            raise ValueError("C10 message too large")
        packet = json.loads(raw)
        if not isinstance(packet, dict):
            raise ValueError("invalid C10 message")
        if mode == "probe":
            emit(probe(packet))
        else:
            index = int(distribution(models, packet).argmax())
            emit({"action_id": packet["ids"][index]})


if __name__ == "__main__":
    main()
