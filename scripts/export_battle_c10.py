"""Export only the three Report317 C10 model states from matching independent copies."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.server.battle_c10_worker import MEMBERS, WEIGHTS_SHA, shapes  # noqa: E402

LOCK_SHA = "6bd226bf75a986fd3589e170342fa0ef637043abf682a59e4780c774494cee03"


def export(primary: Path, backup: Path, target: Path) -> None:
    """Require both raw sources, exact parent order and the pre-registered tensor fingerprint."""
    import torch

    torch.set_num_threads(1)

    def verified(name: str, expected: str) -> bytes:
        a, b = primary / name, backup / name
        data = a.read_bytes()
        if a.samefile(b) or data != b.read_bytes() or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"paired input mismatch: {name}")
        return data

    spec = json.loads(verified("locked.json", LOCK_SHA))
    if spec["C10"] != [[f"models/{h}.pt", h] for h in MEMBERS]:
        raise ValueError("wrong C10 model order")
    flat = bytearray()
    for name, h in spec["C10"]:
        checkpoint = torch.load(
            io.BytesIO(verified(name, h)), map_location="cpu", weights_only=True
        )
        if (checkpoint["arm"], checkpoint["cursor"], checkpoint["schema"]) != (
            "C",
            10240,
            "land-v1-basic-4p-v2-3-2",
        ):
            raise ValueError("wrong model or cursor")
        state = checkpoint["model"]
        if {k: tuple(v.shape) for k, v in state.items()} != shapes():
            raise ValueError("C10 tensor names or dimensions differ")
        for key in sorted(state):
            tensor = state[key]
            if tensor.dtype != torch.float32 or not torch.isfinite(tensor).all():
                raise ValueError(f"invalid tensor {key}")
            flat.extend(tensor.detach().cpu().numpy().astype("<f4").tobytes())
    if hashlib.sha256(flat).hexdigest() != WEIGHTS_SHA:
        raise ValueError("portable weights mismatch")
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("xb") as stream:
        stream.write(flat)
    print(f"Verified C10, 3 members, {len(flat)} bytes, SHA256 {WEIGHTS_SHA}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path)
    parser.add_argument("backup", type=Path)
    parser.add_argument("target", type=Path)
    arguments = parser.parse_args()
    export(arguments.primary, arguments.backup, arguments.target)
