"""Receipt integrity and recovery for the mixed external-opponent evaluation."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import publish, read
from scripts.external_mixed_batch import accept_game, preflight, validate_game
from scripts.external_mixed_eval import schedule
from scripts.external_search_bridge import advance

from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.rl.env import PuertoRicoEnv


@pytest.fixture
def game(tmp_path: Path) -> tuple[Path, Path, dict[str, Any]]:
    root, backup = tmp_path / "primary", tmp_path / "backup"
    config = {"repository": str(tmp_path), "test": True}
    task = schedule(0, engineering=True)
    env = PuertoRicoEnv()
    env.reset(seed=task["seed"])
    rng = random.Random(81)
    while not env.done:
        advance(env, rng.choice([i for i, allowed in enumerate(env.action_mask()) if allowed]))
    assert env.state is not None
    result = {
        **task,
        "config_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        "scores": env.final_scores,
        "ranking_groups": env.ranking_groups,
        "state_hash": state_hash(env.state),
        "replay_verified": True,
        "actions": [action_to_dict(a) for a in env.state.semantic_actions],
    }
    publish(root / "games/game000.json", result)
    return root, backup, config


def test_complete_orphan_recovers_and_repeat_does_not_change_bytes(
    game: tuple[Path, Path, dict[str, Any]],
) -> None:
    root, backup, config = game
    assert not (root / "receipts/game000.json").exists()
    accept_game(root, backup, config, 0, True)
    before = (root / "receipts/game000.json").read_bytes()
    accept_game(root, backup, config, 0, True)
    assert (root / "receipts/game000.json").read_bytes() == before
    assert (backup / "receipts/game000.json").read_bytes() == before
    assert (backup / "games/game000.json").read_bytes() == (
        root / "games/game000.json"
    ).read_bytes()


def test_wrong_seed_and_changed_config_refused(game: tuple[Path, Path, dict[str, Any]]) -> None:
    root, _, config = game
    path = root / "games/game000.json"
    with pytest.raises(ValueError, match="identity"):
        validate_game(path, config, 1, True)
    with pytest.raises(ValueError, match="configuration"):
        validate_game(path, {**config, "test": False}, 0, True)


def test_forged_score_refused(game: tuple[Path, Path, dict[str, Any]]) -> None:
    root, _, config = game
    path = root / "games/game000.json"
    result = read(path)
    result["scores"]["0"] += 1
    corrupt = root / "corrupt.json"
    publish(corrupt, result)
    with pytest.raises(ValueError, match="scores"):
        validate_game(corrupt, config, 0, True)


def test_missing_asset_stops_before_worker_start(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="missing/nonregular"):
        preflight(
            {"repository": str(tmp_path), "assets": {str(tmp_path / "missing"): "0" * 64}},
            engineering=True,
        )


def test_formal_run_requires_frozen_identity(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="frozen"):
        preflight({"repository": str(tmp_path)}, engineering=False)
