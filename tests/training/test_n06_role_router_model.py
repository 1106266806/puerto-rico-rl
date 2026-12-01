"""Synthetic qualification for N06 without any reading of live N05 results."""

from __future__ import annotations

import math
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from experiment_ops.core import Refused, publish
from scripts import n06_role_router_model as router
from scripts.n05_role_economy_policy import ROLE_IDS, select_role_action

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

FOCAL = 2


def _public_fixture(*, seed: int = 37, governor: int = FOCAL) -> GameState:
    state = new_game(seed=seed, governor=governor)
    own, other = state.players[FOCAL], state.players[3]
    for player, cash in zip(state.players, (3, 6, 12, 9), strict=True):
        player.doubloons = cash
        player.plantations.clear()
    own.buildings = [
        BuildingInstance(BuildingKind.GUILD_HALL),
        BuildingInstance(BuildingKind.WHARF, 1),
    ]
    own.quarries = [IslandTile(PlantationType.QUARRY, 1), IslandTile(PlantationType.QUARRY, 0)]
    own.plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    other.buildings = [BuildingInstance(BuildingKind.WHARF, 1)]
    own.goods[Good.TOBACCO] = 4
    other.goods[Good.COFFEE], other.goods[Good.CORN] = 8, 1
    state.cargo_ships[0].good = Good.TOBACCO
    state.cargo_ships[0].load = state.cargo_ships[0].capacity
    state.goods_supply[Good.CORN] = 5
    state.role_bonuses.update({Role.CAPTAIN: 2, Role.CRAFTSMAN: 3, Role.BUILDER: 4})
    return state


def _scores(original: int) -> list[float]:
    logits = [-20.0] * ActionCodec.action_space_size
    logits[original] = 10.0
    return logits


def test_ordered_public_features_include_wharf_max_and_ignore_hidden_fields() -> None:
    state = _public_fixture()
    decision = state.pending_decision
    assert decision is not None
    mask = ActionCodec.legal_action_mask(state)
    observation = observe(state, FOCAL)
    original = ROLE_IDS[Role.TRADER]
    role = select_role_action(
        observation, decision, mask, _scores(original), original_action_id=original, arm="A"
    )
    expected = [
        state.round_index,
        12,
        6,
        3,
        1,
        4,
        9,
        4,
        4,
        8,
        2,
        3,
        2,
        state.vp_supply,
        state.colonist_supply,
        state.colonist_ship,
        0,
        1,
        0,
        0,
        0,
        0,
        1,
        0,
        0,
    ]
    assert len(router.FEATURE_NAMES) == len(set(router.FEATURE_NAMES)) == 25
    assert router.FEATURE_NAMES[-7:] == tuple(f"original_role_{role.value}" for role in Role)
    values = router.feature_vector(observation, original, role.evidence)
    assert values.dtype == np.float64
    np.testing.assert_array_equal(values, expected)
    observation["seed"] = 3
    observation["events"] = [{"secret": 588}]
    observation["players"][0]["secret_vp"] = 499
    role.evidence["terminal_scores"] = [42, 13, 55, 33]
    np.testing.assert_array_equal(
        router.feature_vector(observation, original, role.evidence), expected
    )
    role.evidence["ending_events"] = [{"condition": "vp_supply_exhausted"}]
    with pytest.raises(ValueError, match="nonending"):
        router.feature_vector(observation, original, role.evidence)


def test_three_ridge_heads_use_equal_total_table_weight_and_weighted_intercepts() -> None:
    tables = ("T_S", "T_S", "T_S", "T_S", "T_X", "T_X", "T_E", "T_E6")
    values = [[i, 0.3] + [7] * 23 for i in range(len(tables))]
    labels = [[i % 3 - 1, i % 4 - 2, i % 5 - 2] for i in range(len(tables))]
    weights = router.table_weights(tables)
    assert list(weights) == [0.5] * 4 + [1.0] * 2 + [2.0] * 2
    assert all(
        sum(w for w, t in zip(weights, tables, strict=True) if t == table) == 2
        for table in router.TABLES
    )
    fitted = router.fit_ridge(values, labels, tables)
    x, y = np.asarray(values)[:, 0], np.asarray(labels)
    center = np.average(x, weights=weights)
    scale = math.sqrt(np.average((x - center) ** 2, weights=weights))
    z = (x - center) / scale
    intercepts = np.average(y, axis=0, weights=weights)
    expected = (z * weights) @ (y - intercepts) / (np.sum(z * weights * z) + 32)
    np.testing.assert_allclose(fitted.intercepts, intercepts, atol=1e-15, rtol=0)
    np.testing.assert_allclose(
        [head[0] for head in fitted.coefficients], expected, atol=1e-15, rtol=0
    )
    assert fitted.feature_scale[1:] == (1.0,) * 24
    assert fitted.feature_mean[1:] == (0.3,) + (7.0,) * 23
    assert all(head[1:] == (0.0,) * 24 for head in fitted.coefficients)
    with pytest.raises(ValueError, match="all four"):
        router.fit_ridge(values[:-1], labels[:-1], tables[:-1])


def test_exact_priority_and_strict_switch_threshold() -> None:
    above = math.nextafter(0.10, math.inf)
    assert router.route_scores({"B": 0.10, "C": 0.0, "D": 0.10}) == "A"
    assert router.route_scores({"D": above, "C": above, "B": above}) == "B"
    assert router.route_scores({"B": 0.1, "C": above, "D": above}) == "C"
    assert router.route_scores({"B": 0.1, "C": 0.1, "D": above}) == "D"
    with pytest.raises(ValueError, match="finite"):
        router.route_scores({"B": 0.1, "C": math.nan, "D": above})


def _rows() -> list[dict[str, Any]]:
    return [
        {
            "table": table,
            "seed_index": index,
            "seat": seat,
            "fold": index % 6,
            "features": [1000 if index in (0, 6) else index + seat] + [0.0] * 24,
            "rank_A_minus_arm": {"B": 3 if index in (0, 6) else 1, "C": -1, "D": 0},
        }
        for index in range(12)
        for table in router.TABLES
        for seat in range(2 if table == "T_S" else 1)
    ]


def test_oof_normalizes_each_fold_and_preserves_n05_seed_groups(tmp_path: Path) -> None:
    rows = _rows()
    fit = router.grouped_oof(rows, 12)
    assert len(fit["folds"]) == 6 and len(fit["predictions"]) == len(rows)
    fold = fit["folds"][0]
    assert fold["validation_seed_indices"] == [0, 6]
    assert fold["validation_rows"] == 10 and fold["training_rows"] == 50
    assert fold["training_root_counts_by_table"] == {"T_S": 20, "T_X": 10, "T_E": 10, "T_E6": 10}
    assert fold["training_weight_per_table"] == 12.5
    assert fold["parameters"]["intercepts"]["B"] == 1.0
    assert fold["parameters"]["feature_mean"][0] == pytest.approx(6.125)

    model, oof, receipt = router.fit_artifacts(rows, {"source_commit": "1" * 40})
    assert router.fit_artifacts(rows, {"source_commit": "1" * 40}) == (model, oof, receipt)
    assert receipt["provenance"]["training_rows_sha256"] == router.digest(rows)
    assert receipt["full_fit_coverage"]["rooted"] == len(rows)
    assert len(oof["full_fit_scores"]) == len(rows)
    path = tmp_path / router.MODEL_BASENAME
    publish(path, model)
    loaded = router.load_model(path, receipt["artifacts"][router.MODEL_BASENAME])
    assert loaded.predict(rows[0]["features"]) == oof["full_fit_scores"][0]["scores"]
    with pytest.raises(Refused, match="SHA mismatch"):
        router.load_model(path, "0" * 64)


def test_public_root_replays_all_arms_before_any_outcome_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import n05_role_economy_games as runner

    seed = 37
    state = _public_fixture(seed=seed, governor=1)
    prefix_action = ChooseRole(Role.PROSPECTOR)
    apply_action(state, prefix_action)
    assert state.pending_decision is not None and state.pending_decision.actor == FOCAL
    prefix = [action_to_dict(prefix_action)]
    observation = observe(state, FOCAL)
    legal = ActionCodec.legal_action_mask(state)
    original = ROLE_IDS[Role.TRADER]
    scene = {}
    for arm in ("A", *router.TARGET_ARMS):
        entry = runner.role_entry(
            arm,
            1,
            router.digest(prefix),
            observation,
            state.pending_decision,
            legal,
            _scores(original),
            original,
        )
        action = action_to_dict(ActionCodec.decode(entry["actual_action_id"]))
        # The scene has no rank or terminal keys; successful extraction must not read them.
        scene[arm] = {"actions": [*prefix, action], "role_selections": [entry]}
    monkeypatch.setattr(
        runner.n03, "new_game", lambda *, seed: _public_fixture(seed=seed, governor=1)
    )
    spec = {"table": "T_X", "index": 2, "seed": seed, "seat": FOCAL}
    root = router.common_root_of_scene(scene, spec)
    assert root is not None and root["prefix_semantic_actions"] == 1 and root["fold"] == 2
    assert root["original_action_id"] == original
    assert root["features"][16:18] == [0.0, 1.0]
    crossed = deepcopy(scene)
    crossed["D"]["role_selections"][0]["public_hash"] = "different root"
    with pytest.raises(ValueError, match="public role root"):
        router.common_root_of_scene(crossed, spec)
    crossed = deepcopy(scene)
    crossed["B"]["actions"][0] = action_to_dict(ChooseRole(Role.MAYOR))
    with pytest.raises(ValueError, match="diverge before"):
        router.common_root_of_scene(crossed, spec)


def test_required_mirrored_exit_is_admitted_before_block_or_outcome_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import n05_role_economy_games as runner
    from scripts import n05_role_economy_summary as summaries

    binding = {
        "protocol": runner.PROTOCOL,
        "source_commit": "1" * 40,
        "selected_base": "s0M",
        "base_selection_sha256": "2" * 64,
        "execution_manifest_sha256": "3" * 64,
    }
    summary = {
        **binding,
        "schema": 1,
        "plan": {},
        "games": 3072,
        "paired_scenes": 768,
        "seed_blocks": 48,
        "table_seed_blocks": 192,
    }
    exit_record = {
        "status": "PENDING",
        "source_commit": binding["source_commit"],
        "successful_production_chunks": 100,
    }
    opened = []

    def dual_read(path: Path, expected: str):
        opened.append(path)
        if path == summaries.SUMMARY_PATH:
            return summary, expected
        assert path == router.N05_EXIT_PATH
        return exit_record, expected

    monkeypatch.setattr(runner, "paths", lambda path: path)
    monkeypatch.setattr(runner, "dual_read", dual_read)
    monkeypatch.setattr(runner, "plan", lambda: {})
    monkeypatch.setattr(
        runner, "load_base", lambda: SimpleNamespace(binding=lambda: binding, learned=None)
    )
    with pytest.raises(ValueError, match="complete D/F N05 replay and native exit"):
        router.verified_n05_rows("4" * 64, "5" * 64)
    assert opened == [summaries.SUMMARY_PATH, router.N05_EXIT_PATH]
