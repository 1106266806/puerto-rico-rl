"""Regression coverage for the real intermediate checkpoint inference boundary."""

from __future__ import annotations

import ast
import dataclasses
import inspect
from pathlib import Path
from typing import Any

import pytest
from scripts import evaluate_stage_f31 as original
from scripts import postprocess_stage_f31 as repair
from scripts import train_stage_f31 as runner
from scripts.stage_f31 import config_for_model


@pytest.fixture
def checkpoint() -> tuple[Path, Any]:
    parent = runner.runtime_inputs(runner.RUN_ROOT)[1]
    return runner.RUN_ROOT / "formal/s0R/milestone_000131072.pt", config_for_model("s0R", parent)


def test_actual_failure_and_strict_readonly_repair(
    checkpoint: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from puerto_rico.rl.ppo import (
        build_policy,
        configure_torch_threads,
        load_checkpoint,
        require_torch,
    )

    configure_torch_threads(1)
    torch = require_torch()
    path, config = checkpoint
    before = (repair.file_sha256(path), path.stat().st_mtime_ns)
    with torch.random.fork_rng(devices=[]):
        model = build_policy(config)
        with pytest.raises(AttributeError, match="load_state_dict"):
            load_checkpoint(path, model, None, config)
        rng = torch.get_rng_state().clone()
        monkeypatch.setattr(
            torch.optim.Adam, "step", lambda *_a, **_k: pytest.fail("optimizer stepped")
        )
        payload = repair.load_inference_checkpoint(path, model, config)
        torch.testing.assert_close(torch.get_rng_state(), rng, rtol=0, atol=0)
        for key, value in model.state_dict().items():
            torch.testing.assert_close(value, payload["model_state"][key], rtol=0, atol=0)
        assert all(p.grad is None for p in model.parameters())
    assert before == (repair.file_sha256(path), path.stat().st_mtime_ns)


def test_repair_keeps_config_rejection(checkpoint: tuple[Path, Any]) -> None:
    from puerto_rico.rl.ppo import build_policy

    path, config = checkpoint
    bad = dataclasses.replace(config, learning_rate=config.learning_rate * 2)
    with pytest.raises(ValueError, match="config mismatch"):
        repair.load_inference_checkpoint(path, build_policy(config), bad)


@pytest.mark.parametrize(
    "field",
    [
        "ruleset_version",
        "observation_schema_version",
        "action_schema_version",
        "ppo_schema_version",
    ],
)
def test_repair_keeps_schema_rejection(
    checkpoint: tuple[Path, Any], tmp_path: Path, field: str
) -> None:
    from puerto_rico.rl.ppo import build_policy, require_torch

    path, config = checkpoint
    torch = require_torch()
    payload = torch.load(path, weights_only=False, map_location="cpu")
    payload[field] = "wrong"
    damaged = tmp_path / "damaged.pt"
    torch.save(payload, damaged)
    with pytest.raises(ValueError, match="mismatch"):
        repair.load_inference_checkpoint(damaged, build_policy(config), config)


@pytest.mark.parametrize("name", ["summarize_complete", "same_state_mechanism"])
def test_scientific_body_matches_frozen_original(name: str) -> None:
    expected = inspect.getsource(getattr(original, name))
    expected = expected.replace(
        f"def {name}(root: Path)", f"def {name}(root: Path, output_dir: Path)"
    )
    if name == "summarize_complete":
        expected = expected.replace(
            "    from scripts.train_stage_f31 import run_validation\n\n"
            '    run_validation(root, "G5")',
            "    verify_saved_g5(root)",
        )
        expected = expected.replace(
            "same_state_mechanism(root)", "same_state_mechanism(root, output_dir)"
        )
    else:
        expected = expected.replace(
            'output = root / "same_state_mechanism.json"',
            'output = output_dir / "same_state_mechanism.json"',
        )
        expected = expected.replace(
            "from puerto_rico.rl.ppo import build_policy, load_checkpoint",
            "from puerto_rico.rl.ppo import build_policy",
        )
        expected = expected.replace(
            "load_checkpoint(path, model, None, config)",
            "load_inference_checkpoint(path, model, config)",
        )
    assert ast.dump(ast.parse(expected)) == ast.dump(
        ast.parse(inspect.getsource(getattr(repair, name)))
    )


def test_missing_g5_cannot_launch_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "run_validation", lambda *_a: pytest.fail("validation restarted"))
    with pytest.raises(FileNotFoundError):
        repair.verify_saved_g5(tmp_path)


def test_snapshot_detects_byte_and_mtime_changes(tmp_path: Path) -> None:
    import os

    path = tmp_path / "data.json"
    path.write_bytes(b"{}")
    before = repair.snapshot(tmp_path)
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert before != repair.snapshot(tmp_path)
    path.write_bytes(b"[]")
    assert before["data.json"]["sha256"] != repair.snapshot(tmp_path)["data.json"]["sha256"]
