from __future__ import annotations

import copy
import random
from collections import Counter

import pytest
from scripts import diagnose_stage_f19 as f

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import GOODS_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv


@pytest.fixture(scope="module")
def specs():
    # This is an explicit local frozen-diagnostic gate: missing inputs are failures.
    result, counts = f.unit_specs()
    assert counts == f.EXPECTED_COUNTS
    return result


def test_selection_uses_only_starting_crop_labels_and_retains_equal_choices():
    record = {
        "choices": {"corn": 17, "sugar": 18},
        "models": {"VANILLA": {"label": "corn"}, "G1": {"label": "corn"}},
    }
    assert f.comparable(record)
    record["terminal"] = object()
    assert f.comparable(record)
    record["models"]["VANILLA"]["label"] = "quarry"
    assert not f.comparable(record)
    record["models"]["VANILLA"]["label"] = "corn"
    record["choices"] = {"corn": 17}
    assert not f.comparable(record)


def test_fixed_task_union_and_source_references(specs):
    assert len(specs) == len({s["key"] for s in specs}) == 540
    assert sum(s["execute"] for s in specs) == 360
    assert sum(s["trace"] for s in specs) == 240
    assert sum(s["compare"] for s in specs) == 502
    assert sum(not s["execute"] for s in specs) == 180
    for s in specs:
        if not s["execute"]:
            assert s["old_path"] and s["old_sha256"]


def test_public_capacity_staffing_and_supply_semantics():
    env = PuertoRicoEnv()
    env.reset(seed=19)
    p = env.state.players[0]
    p.plantations = [IslandTile(PlantationType.CORN, 1), IslandTile(PlantationType.INDIGO, 1)]
    p.buildings = [BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT, 0)]
    a = f.opportunity_snapshot(env, 0)
    assert a["goods"]["corn"]["theoretical_capacity"] == 1
    assert a["goods"]["indigo"]["theoretical_capacity"] == 0
    p.buildings[0].colonists = 1
    b = f.opportunity_snapshot(env, 0)
    assert b["goods"]["indigo"]["theoretical_capacity"] == 1
    p.buildings[0].colonists = 0
    assert f.opportunity_snapshot(env, 0)["goods"]["indigo"]["theoretical_capacity"] == 0
    env.state.players[1].goods[Good.CORN] = GOODS_CATALOG[Good.CORN].supply
    c = f.opportunity_snapshot(env, 0)
    assert c["goods"]["corn"]["theoretical_capacity"] == 1
    assert c["goods"]["corn"]["public_token_supply"] == 0
    assert c["goods"]["corn"]["token_upper_bound"] == 0


def test_projection_never_initializes_micro_or_reads_hidden_information(monkeypatch):
    env = PuertoRicoEnv()
    env.reset(seed=19)
    env.state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.COLONIST_ALLOCATION, round_index=1, role=Role.MAYOR
    )

    def forbidden_micro():
        raise AssertionError("trace tried to initialize a micro-decision")

    monkeypatch.setattr(env, "_ensure_micro", forbidden_micro)
    before = state_hash(env.state)
    projected = f.opportunity_snapshot(env, 0)
    assert before == state_hash(env.state) and env._micro is None
    for player in env.state.players[1:]:
        player.secret_vp += 7
    env.state.plantation_deck.reverse()
    env.state.rng = random.Random(912)
    assert projected == f.opportunity_snapshot(env, 0)


def test_other_players_role_opportunity_is_not_focal():
    env = PuertoRicoEnv()
    env.reset(seed=19)
    actor = env.agent_selection
    focal = (actor + 1) % 4
    action = ActionCodec.encode(ChooseRole(Role.CRAFTSMAN))
    record = f.role_opportunity(env, actor, focal, action, 0)
    assert not record["focal_turn"] and record["actor"] == actor
    assert "craftsman" in record["legal_roles"]
    assert record["chosen_role"] == "craftsman"


def test_trace_does_not_change_actions_rng_windows_or_policy_call_count(specs, monkeypatch):
    spec = next(s for s in specs if s["record"]["ecology"] == "M2_SSS" and s["policy"] == "D0")
    record = spec["record"]
    crop = sorted(record["choices"])[0]
    seed = f.f18.CF_SEEDS[0]
    original_policies = f.f18.policies_for
    original_step = f.f18.metrics_step
    calls = Counter()
    sequences = []
    rng_states = []

    class Counted:
        def __init__(self, inner):
            self.inner = inner

        def act(self, *args):
            calls["act"] += 1
            return self.inner.act(*args)

    def counted_policies(*args):
        return [Counted(p) for p in original_policies(*args)]

    def logged_step(env, action, *args):
        sequences[-1].append((env.agent_selection, action))
        original_step(env, action, *args)
        if env.done:
            rng_states.append(env.state.rng.getstate())

    monkeypatch.setattr(f.f18, "policies_for", counted_policies)
    monkeypatch.setattr(f.f18, "metrics_step", logged_step)
    sequences.append([])
    plain = f.continuation(record, crop, seed, "D0", False)
    assert calls["act"] == plain["decisions"]
    calls.clear()
    sequences.append([])
    traced = f.continuation(record, crop, seed, "D0", True)
    assert calls["act"] == traced["decisions"]
    f.verify_against_old(traced, plain)
    f.verify_against_old(traced, f.old_rows(spec)[(crop, seed)])
    assert sequences[0] == sequences[1] and rng_states[0] == rng_states[1]
    assert traced["trace"]["role_decisions"]


def paired_rows(rank, margin, phases=(), production=0, trade=0, shipping=0):
    return [
        {
            "cf_seed": s,
            "terminal": {"rank": rank, "score_margin": margin},
            "windows": {
                "terminal": {
                    "phases": list(phases),
                    "metrics": {
                        "production": production,
                        "trade_income": trade,
                        "shipping_vp": shipping,
                    },
                }
            },
        }
        for s in f.f18.CF_SEEDS
    ]


def test_pair_sign_equal_action_zero_and_incomplete_pair_rejection():
    v = paired_rows(3, -5)
    g = paired_rows(2, -2)
    assert f.comparison_gain({"vanilla": v, "g1": g}, "rank") == 1
    assert f.comparison_gain({"vanilla": v, "g1": g}, "score_margin") == 3
    assert f.comparison_gain({"vanilla": v, "g1": v}, "rank") == 0
    with pytest.raises(ValueError, match="incomplete"):
        f.comparison_gain({"vanilla": v, "g1": g[:-1]}, "rank")


def test_original_seed_clusters_and_paired_interaction():
    a = f.seed_clustered_ci([(1, 0), (2, 1)])
    b = f.seed_clustered_ci([(1, 0)] * 100 + [(2, 1)])
    assert a["mean"] == b["mean"] == 0.5
    assert a["ci95"] == b["ci95"] and b["n_original_seeds"] == 2
    records = [
        {
            "D0": {"seed": 1, "rank_gain": 0.5},
            "StrategicHeuristicBot": {"seed": 1, "rank_gain": -0.25},
        }
    ]
    assert f.paired_interaction(records, "rank_gain") == [(1, -0.75)]
    with pytest.raises(ValueError, match="nonfinite"):
        f.seed_clustered_ci([(1, float("nan"))])


def test_phase_positive_and_same_seed_pair_coverage_are_different():
    v = paired_rows(2, 0, phases=["craftsman"])
    g = paired_rows(2, 0)
    result = f.coverage_for({"vanilla": v, "g1": g}, "craftsman", "production")
    assert result["vanilla_phase"] and not result["vanilla_positive"]
    assert not result["same_seed_both_phase"]
    v[0]["windows"]["terminal"]["phases"] = []
    g[0]["windows"]["terminal"]["phases"] = ["craftsman"]
    result = f.coverage_for({"vanilla": v, "g1": g}, "craftsman", "production")
    assert result["vanilla_phase"] and result["g1_phase"]
    assert not result["same_seed_both_phase"]


def test_production_conversion_order_and_missing_window():
    env = PuertoRicoEnv()
    env.reset(seed=19)
    snapshot = f.opportunity_snapshot(env, 0)
    row = {
        "actor": 0,
        "windows": {
            "terminal": {
                "phases": ["craftsman", "trader"],
                "metrics": {"production": 1, "trade_income": 3, "shipping_vp": 0},
            },
            "two_full_rounds": {"available": False, "reason": "terminal_before_boundary"},
        },
        "trace": {
            "initial_public_after_forced_crop": snapshot,
            "role_decisions": [],
            "public_events": [
                {
                    "event": {"event_type": "good_sold", "player": 0, "sequence": 1},
                    "focal_public_after": snapshot,
                },
                {
                    "event": {"event_type": "goods_produced", "player": 0, "sequence": 2},
                    "focal_public_after": snapshot,
                },
            ],
        },
    }
    flags = f.trajectory_flags(row)
    assert not flags["conversion_event_after_production"]
    assert flags["production_without_later_conversion_before_terminal"]
    assert flags["terminal_before_two_full_rounds"] and not flags["actual_shipping_vp"]
    row["trace"]["public_events"][0]["event"]["sequence"] = 3
    assert f.trajectory_flags(row)["conversion_event_after_production"]


def test_resume_rejects_partial_mismatched_or_changed_source(specs, tmp_path, monkeypatch):
    spec = next(s for s in specs if not s["execute"])
    rows = list(f.old_rows(spec).values())
    shard = {
        "key": spec["key"],
        "input_digest": f.shard_digest(spec),
        "result": {"state_id": spec["record"]["state_id"], "policy": spec["policy"], "rows": rows},
    }
    f.validate_unit_shard(shard, spec)
    partial = copy.deepcopy(shard)
    partial["result"]["rows"].pop()
    with pytest.raises(ValueError, match="incomplete"):
        f.validate_unit_shard(partial, spec)
    changed = copy.deepcopy(shard)
    changed["result"]["rows"][0]["focal_policy"] = "RandomBot"
    with pytest.raises(ValueError, match="identity"):
        f.validate_unit_shard(changed, spec)
    manifest, _ = f.preflight(tmp_path)
    started = manifest["started_at"]
    assert f.preflight(tmp_path)[0]["started_at"] == started
    original = f.input_identity
    monkeypatch.setattr(
        f, "input_identity", lambda *a: {**original(*a), "source_sha256": "changed"}
    )
    with pytest.raises(ValueError, match="identity changed"):
        f.preflight(tmp_path)


def test_dispatch_deadline_never_sends_work_and_preserves_missing(specs, tmp_path, monkeypatch):
    spec = next(s for s in specs if s["execute"] and not s["trace"])

    def forbidden_worker(*args):
        raise AssertionError("sent work past dispatch deadline")

    monkeypatch.setattr(f, "unit_worker", forbidden_worker)
    result = f.dispatch(tmp_path, [spec], {"dispatch_deadline": 0, "hard_deadline": 0}, 1, False)
    assert result["status"] == "INCOMPLETE" and result["missing_keys"] == [spec["key"]]


def test_unfinished_summary_stays_incomplete(specs, tmp_path):
    f.preflight(tmp_path)
    result = f.summarize(tmp_path, specs)
    assert result["execution_status"] == "INCOMPLETE"
    assert len(result["missing_keys"]) == 360 and not result["training_authorized"]


def test_runtime_and_checkpoint_recording(tmp_path):
    with f.timed_phase(tmp_path, "unit_test"):
        pass
    timing = f.f18.read(tmp_path / "timings.json")[0]
    assert timing["seconds"] >= 0 and timing["status"] == "PASS"
    f.checkpoint(tmp_path, "G1", "PASS", "test", "pilot")
    assert f.f18.read(tmp_path / "checkpoints.json")["G1"]["next_step"] == "pilot"


def test_historical_output_directories_are_rejected_before_writes():
    for path in (f.OLD, f.OLD / "nested", f.OLD.parent):
        with pytest.raises(ValueError, match="protected historical"):
            f.validate_output_root(path)
    f.validate_output_root(f.OUT)
