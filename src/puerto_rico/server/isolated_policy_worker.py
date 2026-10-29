"""Standalone LPAC worker copied into a dedicated package; no project imports.

Run only through windows_lpac. The host validates the OS token before resuming us.
The protocol transports fixed tensors and a legal mask, never engine state.
"""

from __future__ import annotations

import hashlib
import json
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

cast(Any, sys.stderr).reconfigure(encoding="utf-8")
PACKAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE / "runtime" / "Lib" / "site-packages"))
MAX_MESSAGE = 1_048_576


def emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, allow_nan=False, separators=(",", ":")), flush=True)


def probe(payload: dict[str, Any]) -> dict[str, Any]:
    if set(payload) != {"forbidden_files", "readonly_file", "scratch"}:
        raise ValueError("invalid isolation probe")
    denied = []
    for value in payload["forbidden_files"]:
        try:
            with open(value, "rb"):
                pass
        except OSError as exc:
            denied.append(
                {
                    "denied": isinstance(exc, PermissionError) and exc.errno == 13,
                    "winerror": exc.winerror,
                    "errno": exc.errno,
                }
            )
        else:
            denied.append({"denied": False, "winerror": 0})
    # Open-only access check cannot change the read-only package even if it fails isolation.
    try:
        with open(payload["readonly_file"], "r+b"):
            pass
    except OSError as exc:
        readonly = isinstance(exc, PermissionError) and exc.errno == 13
    else:
        readonly = False
    scratch = Path(payload["scratch"])
    scratch.write_text("LPAC scratch probe", encoding="utf-8")
    scratch_ok = scratch.read_text(encoding="utf-8") == "LPAC scratch probe"
    scratch.unlink()
    network = []
    for address in (("127.0.0.1", 9), ("1.1.1.1", 443)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
                connection.settimeout(1)
                connection.connect(address)
        except OSError as exc:
            network.append({"denied": exc.winerror == 10013, "winerror": exc.winerror})
        else:
            network.append({"denied": False, "winerror": 0})
    return {
        "file_checks": denied,
        "package_readonly": readonly,
        "scratch_writable": scratch_ok,
        "network_checks": network,
    }


def inference() -> tuple[Callable[[dict[str, Any]], dict[str, Any]], dict[str, Any]]:
    import numpy as np
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    spec = json.loads((PACKAGE / "spec.json").read_text(encoding="utf-8-sig"))
    weights = PACKAGE / "assets" / "weights.pt"
    with weights.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest().upper()
    if actual != spec["weights_sha256"]:
        raise ValueError("weights changed")

    class Policy(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            layers: list[Any] = []
            previous = sum(int(np.prod(spec["shapes"][key])) for key in spec["encoder_fields"])
            for width in spec["hidden_dims"]:
                layers.extend((nn.Linear(previous, width), nn.ReLU()))
                previous = width
            self.trunk = nn.Sequential(*layers)
            self.policy_head = nn.Linear(previous, spec["action_size"])
            self.value_head = nn.Linear(previous, 1)

        def forward(self, observations: Any) -> tuple[Any, Any]:
            hidden = self.trunk(observations)
            return self.policy_head(hidden), self.value_head(hidden).squeeze(-1)

    model = Policy().to("cpu")
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True), strict=True)
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)

    def act(payload: dict[str, Any]) -> dict[str, Any]:
        if set(payload) != {"observation", "legal_action_mask"}:
            raise ValueError("unexpected inference field")
        observation = payload["observation"]
        if set(observation) != set(spec["shapes"]):
            raise ValueError("unexpected observation field")
        arrays = {}
        for key, shape in spec["shapes"].items():
            array = np.asarray(observation[key], dtype=spec["dtypes"][key])
            if list(array.shape) != shape:
                raise ValueError("observation shape mismatch")
            arrays[key] = array
        if arrays["observation_schema_version"].tolist() != [2]:
            raise ValueError("observation schema mismatch")
        if not (arrays["players"][1:, 2] == -1).all():
            raise ValueError("opponent VP was exposed")
        if not (arrays["players"][1:, 3] == 1).all():
            raise ValueError("opponent VP hidden flag missing")
        mask = np.asarray(payload["legal_action_mask"], dtype=np.bool_)
        if (
            mask.shape != (spec["action_size"],)
            or not mask.any()
            or not np.array_equal(mask, arrays["action_mask"])
        ):
            raise ValueError("invalid legal mask")
        chunks = [
            np.asarray(arrays[key], dtype=np.float32).reshape(-1) / spec["field_scales"][key]
            for key in spec["encoder_fields"]
        ]
        encoded = np.concatenate(chunks, dtype=np.float32)
        if not np.isfinite(encoded).all():
            raise ValueError("nonfinite observation")
        with torch.inference_mode():
            tensor = torch.as_tensor(encoded, dtype=torch.float32, device="cpu").unsqueeze(0)
            logits, _ = model(tensor)
            if not torch.isfinite(logits).all():
                raise ValueError("nonfinite model output")
            legal = torch.as_tensor(mask, dtype=torch.bool, device="cpu").unsqueeze(0)
            masked = torch.where(legal, logits, torch.full_like(logits, -1.0e9))
            # Match the original PPO Categorical normalization, including tie behavior.
            action = int(torch.distributions.Categorical(logits=masked).probs.argmax(-1)[0])
        if not mask[action]:
            raise ValueError("model selected illegal action")
        return {"action_id": action}

    return act, {
        "ready": True,
        "mode": "infer",
        "weights_sha256": actual,
        "torch_threads": torch.get_num_threads(),
        "torch_interop_threads": torch.get_num_interop_threads(),
    }


def main() -> None:
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    mode = sys.argv[1]
    if mode == "probe":
        handler, ready = probe, {"ready": True, "mode": "probe"}
    elif mode == "infer":
        handler, ready = inference()
    else:
        raise ValueError("invalid mode")
    emit(ready)
    while True:
        line = sys.stdin.buffer.readline(MAX_MESSAGE + 1)
        if not line:
            return
        if len(line) > MAX_MESSAGE:
            raise ValueError("oversized request")
        payload = json.loads(line)
        if type(payload) is not dict:
            raise ValueError("request must be an object")
        emit(handler(payload))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        import traceback

        traceback.print_exc(file=sys.stderr)
        emit({"error": f"{type(error).__name__}: {error}"})
        raise SystemExit(1) from error
