"""Check CUDA tensor operations without games, optimizers, or parameter updates."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
from pathlib import Path

import torch


def verify() -> dict[str, object]:
    """Exercise the small-network primitives needed by the proposed learner."""
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in this interpreter")
    torch.set_num_threads(1)
    torch.manual_seed(731)
    torch.cuda.manual_seed_all(731)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    device = torch.device("cuda:0")
    torch.cuda.set_device(device)
    torch.cuda.reset_peak_memory_stats(device)

    left = torch.randn(128, 128)
    right = torch.randn(128, 128)
    torch.testing.assert_close(torch.from_numpy(left.numpy()), left, atol=0, rtol=0)
    expected = left @ right
    actual = (left.to(device) @ right.to(device)).cpu()
    torch.testing.assert_close(actual, expected, atol=1e-4, rtol=1e-4)

    layer = torch.nn.TransformerEncoderLayer(
        d_model=128, nhead=4, dim_feedforward=256, dropout=0, batch_first=True
    )
    model = torch.nn.TransformerEncoder(layer, num_layers=2).to(device)
    before = {key: value.detach().clone() for key, value in model.state_dict().items()}
    features = torch.randn(8, 32, 128, device=device)
    padding = torch.zeros(8, 32, dtype=torch.bool, device=device)
    padding[:, -4:] = True
    output = model(features, src_key_padding_mask=padding)
    output.square().mean().backward()
    if not all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()):
        raise RuntimeError("Non-finite or missing FP32 gradient")
    fp32_gradient_ok = True

    bf16_ok = False
    if torch.cuda.is_bf16_supported():
        model.zero_grad(set_to_none=True)
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            mixed_output = model(features, src_key_padding_mask=padding)
            loss = mixed_output.float().square().mean()
        loss.backward()
        if not torch.isfinite(loss) or not all(
            p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()
        ):
            raise RuntimeError("Non-finite or missing BF16 gradient")
        bf16_ok = True

    mask = torch.tensor([[True, False, True, False]], device=device)
    logits = torch.randn(1, 4, device=device).masked_fill(~mask, -torch.inf)
    probabilities = torch.softmax(logits, dim=-1)
    samples = torch.multinomial(probabilities, 128, replacement=True)
    if not mask.gather(1, samples).all():
        raise RuntimeError("Masked sampling produced an illegal index")

    rng = torch.cuda.get_rng_state(device)
    draw = torch.rand(32, device=device)
    torch.cuda.set_rng_state(rng, device)
    torch.testing.assert_close(draw, torch.rand(32, device=device), atol=0, rtol=0)
    scratch = Path(__file__).resolve().parents[1] / "runs/engineering_validation/gpu_smoke_temp"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=scratch, prefix="synthetic-", suffix=".pt") as checkpoint:
        torch.save(model.state_dict(), checkpoint)
        checkpoint.flush()
        checkpoint.seek(0)
        restored = torch.load(checkpoint, map_location=device, weights_only=True)
        for key, value in before.items():
            torch.testing.assert_close(restored[key], value, atol=0, rtol=0)
    torch.cuda.synchronize(device)
    return {
        "status": "PASS",
        "python": platform.python_version(),
        "executable": sys.executable,
        "torch": torch.__version__,
        "compiled_cuda": torch.version.cuda,
        "device": torch.cuda.get_device_name(device),
        "capability": torch.cuda.get_device_capability(device),
        "compiled_architectures": torch.cuda.get_arch_list(),
        "fp32_matmul_matches_cpu": True,
        "numpy_tensor_bridge": True,
        "fp32_attention_backward": fp32_gradient_ok,
        "bf16_attention_backward": bf16_ok,
        "legal_mask_sampling": True,
        "cuda_rng_restore": True,
        "tensor_checkpoint_roundtrip": True,
        "parameters_unchanged": True,
        "peak_allocated_mib": round(torch.cuda.max_memory_allocated(device) / 2**20, 2),
        "peak_reserved_mib": round(torch.cuda.max_memory_reserved(device) / 2**20, 2),
        "games": 0,
        "optimizer_steps": 0,
        "scope": "synthetic primitives only; not training/recovery/performance qualification",
    }


def main() -> None:
    """Write optional local evidence only after all checks succeed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify()
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
