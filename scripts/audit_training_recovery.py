"""Read-only F34 checkpoint recovery using the real model/Adam/collector loaders.

Never calls a controller, collect(), backward(), optimizer.step(), or a saver.
This audits existing evidence; it does not authorize resuming the audited experiment.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from puerto_rico.rl.ppo import (  # noqa: E402
    _config_from_payload,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
)
from scripts import train_stage_f34 as runner  # noqa: E402
from scripts.stage_f34 import RUN_IDS, RecoveryIdentity  # noqa: E402
from scripts.training_recovery_checks import (  # noqa: E402
    validate_complete_payload,
    verify_restored_runtime,
)


def restore_copy(path: Path, expected_sha: str, namespace_count: int) -> dict[str, Any]:
    """Read a trusted hash-bound local copy; return exact loaded-state evidence."""
    if hashlib.sha256(path.read_bytes()).hexdigest().lower() != expected_sha.lower():
        raise ValueError("checkpoint hash mismatch before deserialization")
    torch = require_torch()
    configure_torch_threads(1)
    payload = torch.load(path, map_location="cpu", weights_only=False)
    validate_complete_payload(payload)
    identity = RecoveryIdentity(**payload["stage_f24_state"]["recovery_identity"])
    identity.validate()
    runner.GenerationStore(path.parent, identity)._validate_payload(payload, payload)
    config = _config_from_payload(payload["config"])
    if config.device != "cpu":
        raise ValueError("this frozen recovery protocol supports CPU RNG only")
    model = build_policy(config)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    load_checkpoint(path, model, optimizer, config)
    collector = runner.build_runtime_collector(
        model, config, identity, namespace_count, payload["stage_f24_state"]
    )
    components = verify_restored_runtime(payload, model, optimizer, collector)
    # Probe the next values in memory, without stepping games or saving RNG state.
    probe = {
        "python": random.random(),
        "numpy": float(np.random.random()),
        "torch": torch.rand(4).tolist(),
        "environments": [lane.env.state.rng.random() for lane in collector.lanes],
    }
    if hashlib.sha256(path.read_bytes()).hexdigest().lower() != expected_sha.lower():
        raise ValueError("checkpoint changed during restore")
    return {
        "components": components,
        "next_rng_probe": probe,
        "run_id": identity.run_id,
        "added_samples": payload["stage_f24_state"]["added_samples"],
        "updates": payload["stage_f24_state"]["added_updates"],
        "checkpoint_sha256": expected_sha.lower(),
        "training_updates_executed": 0,
    }


def audit(root: Path, run_id: str, output: Path) -> dict[str, Any]:
    """Verify original transaction/input bindings, then restore an isolated copy."""
    root, output = root.resolve(), output.resolve()
    if output.is_relative_to(root) or not output.is_relative_to(ROOT / "runs"):
        raise ValueError("audit output must be a separate project runs/ directory")
    run = root / "formal" / run_id
    pointer_raw = (run / "latest.json").read_bytes()
    pointer = json.loads(pointer_raw)
    path = (run / pointer["current"]["relative_path"]).resolve()
    if not path.is_relative_to(run) or path.is_symlink():
        raise ValueError("checkpoint path escape")
    expected_sha = pointer["current"]["sha256"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest().lower() != expected_sha.lower():
        raise ValueError("committed checkpoint damaged")
    payload = require_torch().load(path, map_location="cpu", weights_only=False)
    identity = RecoveryIdentity(**payload["stage_f24_state"]["recovery_identity"])
    store = runner.GenerationStore(run, identity)
    assert store.pointer() == pointer  # Read-only; deliberately never reconcile historical files.
    bindings = {}
    for key, name in (
        ("manifest_hash", "manifest.json"),
        ("source_hash", "source_manifest.json"),
        ("input_hash", "input_manifest.json"),
        ("seed_hash", "seed_manifest.json"),
        ("plan_hash", "frozen_plan.json"),
    ):
        if runner.file_sha256(root / name) != getattr(identity, key):
            raise ValueError(f"historical binding differs: {name}")
        bindings[name] = runner.file_sha256(root / name)
    runner.runtime_inputs(root)  # Hash all actual frozen model/pool assets before loading.
    current = pointer["current"]
    receipt = runner.read_json(store.receipt_path(current["update_count"]))
    if any(
        receipt[k] != current[k] for k in ("sha256", "task_id", "added_samples", "update_count")
    ):
        raise ValueError("checkpoint and committed receipt differ")
    if payload["stage_f24_state"]["recovery_identity"] != dataclasses.asdict(identity):
        raise ValueError("recovery identity differs")
    namespace = runner.read_json(root / "seed_manifest.json")["namespaces"][
        f"TRAIN_s{identity.replicate}"
    ]
    output.mkdir(parents=True, exist_ok=False)
    copied = output / "checkpoint.pt"
    copied.write_bytes(raw)
    result = restore_copy(copied, expected_sha, int(namespace["count"]))
    if (run / "latest.json").read_bytes() != pointer_raw or path.read_bytes() != raw:
        raise ValueError("source transaction changed during audit")
    result.update(
        status="PASS",
        source=str(path),
        bindings=bindings,
        namespace_count=int(namespace["count"]),
        historical_execution_restarted=False,
    )
    (output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--run-id", choices=RUN_IDS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.root, args.run_id, args.output)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
