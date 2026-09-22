from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from scripts import diagnose_stage_f18 as f

from puerto_rico.core.actions import ProduceGoods, SellGood, ShipGoods
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv


def phase_env(role, kind, context=None):
    env = PuertoRicoEnv()
    env.state = new_game(seed=180, governor=0)
    env.state.current_actor = 0
    env.state.current_role = role
    env.state.phase = Phase(role.value)
    env.state.phase_context = {"chooser": 0, "order": [0, 1, 2, 3], "cursor": 0, **(context or {})}
    env.state.pending_decision = DecisionRequest(actor=0, kind=kind, round_index=1, role=role)
    return env


def totals():
    return dict.fromkeys(
        ("production", "trade_income", "shipping_vp", "factory_income", "sold", "shipped"), 0.0
    )


def test_slot_mapping_duplicate_crop_short_market_and_optional_actions():
    env = phase_env(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    env.state.face_up_plantations = [PlantationType.CORN, PlantationType.SUGAR, PlantationType.CORN]
    assert f.choices(env, 0) == {"corn": 17, "sugar": 18}
    assert env.action_mask(0)[16] and env.action_mask(0)[112]
    assert not env.action_mask(0)[20]
    assert f.action_label(env, 17) == "corn"
    env.state.face_up_plantations.reverse()
    env.state.face_up_plantations[0], env.state.face_up_plantations[1] = (
        env.state.face_up_plantations[1],
        env.state.face_up_plantations[0],
    )
    assert f.action_label(env, 17) == "sugar"
    for action in (16, 17, 18, 19, 112, 113, 123):
        assert ActionCodec.encode(ActionCodec.decode(action)) == action


def test_unique_market_permutations_and_inverse_preserve_engine_state():
    env = phase_env(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    env.state.face_up_plantations = [PlantationType.CORN, PlantationType.SUGAR, PlantationType.CORN]
    before = state_hash(env.state)
    original = env.state.face_up_plantations[:]
    variants = f.permutations_for(original)
    assert len(variants) == 3 and tuple(original) in variants
    for v in variants:
        env.state.face_up_plantations[:] = v
        for crop, action in f.choices(env, 0).items():
            assert f.action_label(env, action) == crop
            assert env.action_mask(0)[action]
    env.state.face_up_plantations[:] = original
    assert before == state_hash(env.state)
    probs = np.zeros(ActionCodec.action_space_size)
    probs[17:20] = [0.2, 0.5, 0.3]
    assert f.crop_probabilities(env, probs) == {"corn": 0.5, "sugar": 0.5}


@pytest.mark.parametrize("occupied", [0, 1])
def test_factory_income_uses_actual_occupancy(occupied):
    env = phase_env(Role.CRAFTSMAN, DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION, {"produced": {}})
    p = env.state.players[0]
    p.plantations = [IslandTile(PlantationType.CORN, 1), IslandTile(PlantationType.INDIGO, 1)]
    p.buildings = [
        BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT, 1),
        BuildingInstance(BuildingKind.FACTORY, occupied),
    ]
    t = totals()
    f.metrics_step(env, ActionCodec.encode(ProduceGoods()), 0, t, set())
    assert t["production"] == 2 and t["factory_income"] == occupied


def test_factory_presence_does_not_stick_after_occupancy_changes():
    for occupied in (1, 0, 1):
        env = phase_env(Role.CRAFTSMAN, DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION, {"produced": {}})
        p = env.state.players[0]
        p.plantations = [IslandTile(PlantationType.CORN, 1), IslandTile(PlantationType.INDIGO, 1)]
        p.buildings = [
            BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT, 1),
            BuildingInstance(BuildingKind.FACTORY, occupied),
        ]
        t = totals()
        f.metrics_step(env, ActionCodec.encode(ProduceGoods()), 0, t, set())
        assert t["factory_income"] == occupied


def test_trade_and_shipping_real_event_values():
    env = phase_env(Role.TRADER, DecisionKind.CHOOSE_GOOD_OR_PASS)
    env.state.players[0].goods[Good.COFFEE] = 1
    t = totals()
    f.metrics_step(env, ActionCodec.encode(SellGood(Good.COFFEE)), 0, t, set())
    assert t["trade_income"] == 5 and t["sold"] == 1
    env = phase_env(Role.CAPTAIN, DecisionKind.CHOOSE_SHIPMENT, {"captain_privilege_used": False})
    env.state.players[0].goods[Good.CORN] = 3
    t = totals()
    f.metrics_step(env, ActionCodec.encode(ShipGoods(Good.CORN, 0)), 0, t, set())
    assert t["shipped"] == 3 and t["shipping_vp"] == 4


def test_best_action_ties_and_same_action_aliases():
    best = f.best_labels({"corn": 0.5, "sugar": 0.5, "coffee": 0.1})
    assert best == ["corn", "sugar"]
    models = {"D0": "corn", "V2": "corn", "G1": "sugar"}
    assert all(crop in best for crop in models.values())


def test_original_seed_cluster_not_row_replication():
    a = f.clustered_ci([(1, 0.0), (2, 1.0)])
    b = f.clustered_ci([(1, 0.0)] * 100 + [(2, 1.0)])
    assert a["mean"] == b["mean"] == 0.5
    assert a["ci95"] == b["ci95"]
    assert not a["inference_valid"]
    assert a["n_original_seeds"] == 2


def test_stratification_seed_diversity_deterministic_not_lexical_head():
    rows = [
        {
            "state_id": f"{s}:{i}",
            "seed": s,
            "actor": i % 4,
            "strata": {"round_bucket": "early"},
            "models": {
                "VANILLA": {"label": ("corn", "indigo", "sugar", "tobacco", "coffee")[i % 5]}
            },
        }
        for s in range(24)
        for i in range(10)
    ]
    a = f.stratified_sample(rows, 60, 18018)
    assert a == f.stratified_sample(list(reversed(rows)), 60, 18018)
    counts = Counter(r["seed"] for r in a)
    assert len(counts) == 24 and max(counts.values()) - min(counts.values()) <= 1
    assert len({r["models"]["VANILLA"]["label"] for r in a}) == 5


def test_resume_shard_rejects_different_inputs_and_stops_dispatch(tmp_path):
    jobs = [("one", {"x": 1})]
    out = f.dispatch(tmp_path, "collect", jobs, 1, 0)
    assert out["status"] == "INCOMPLETE" and out["missing_keys"] == ["one"]
    f.write(
        f.shard_path(tmp_path, "collect", "one"), {"key": "one", "input_digest": f.digest({"x": 2})}
    )
    with pytest.raises(ValueError, match="mismatch"):
        f.dispatch(tmp_path, "collect", jobs, 1, 0)


def test_opponent_rotations_preserve_focal_and_frozen_identities():
    for ecology in f.ECOLOGIES:
        for seat in range(4):
            labels = f.assignment(ecology, seat, 0)
            assert labels[seat] == "D0"
            assert sorted(labels[:seat] + labels[seat + 1 :]) == sorted(
                f.F4_PROTOCOL_TEMPLATES[ecology][1:]
            )


@pytest.mark.parametrize(
    "round_now,done,current,two",
    [
        (1, False, False, False),
        (2, False, True, False),
        (3, False, True, False),
        (4, False, True, True),
        (1, True, True, False),
        (3, True, True, True),
    ],
)
def test_window_boundaries_terminal_and_two_complete_rounds(round_now, done, current, two):
    env = phase_env(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    env.state.round_index = round_now
    env.terminated = done
    t = totals()
    w = {"immediate": f.window(env, 0, t, set())}
    f.capture_boundaries(env, 0, 1, t, {"settler"}, w)
    assert ("current_round_end" in w) == current
    assert ("two_full_rounds" in w) == two
    t["production"] = 100
    assert w["immediate"]["metrics"]["production"] == 0


def test_real_frozen_identity_and_continuation_replay():
    if not (f.OUT / "smoke_episode.json").exists():
        pytest.skip("local model diagnostic smoke artifact unavailable")
    record = f.read(f.OUT / "smoke_episode.json")["rows"][0]
    result = f.permutation_record(record)
    assert result["eligible"] and result["permutations"] >= 2
    crop = next(iter(record["choices"]))
    first = f.continuation(record, crop, 1799999998, "D0")
    second = f.continuation(record, crop, 1799999998, "D0")
    assert first == second
    assert first["windows"]["immediate"]["snapshot"]["round"] < first["terminal"]["rounds"]
    assert all(not p.model.training for p in f.models().values())
    assert all(
        not parameter.requires_grad
        for p in f.models().values()
        for parameter in p.model.parameters()
    )


def test_detailed_staffing_strata_do_not_conflate_equal_worker_totals():
    from scripts.summarize_stage_f18_evidence import staffing_keys

    own = {
        "buildings": [
            {"kind": "small_indigo_plant", "colonists": 1},
            {"kind": "small_sugar_mill", "colonists": 0},
        ],
        "plantations": [{"kind": "corn", "colonists": 1}],
        "quarries": [],
        "san_juan_colonists": 0,
    }
    alternative = {
        **own,
        "buildings": [
            {"kind": "small_indigo_plant", "colonists": 0},
            {"kind": "small_sugar_mill", "colonists": 1},
        ],
    }
    assert (
        staffing_keys(own)["building_staffing"] != staffing_keys(alternative)["building_staffing"]
    )
    assert (
        staffing_keys(own)["plantation_staffing"]
        == staffing_keys(alternative)["plantation_staffing"]
    )
