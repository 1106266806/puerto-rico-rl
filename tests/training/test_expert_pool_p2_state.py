"""Type fidelity at unassigned, micro-decision and role-boundary restart points."""

import copy
from pathlib import Path

import pytest
from scripts.qualify_expert_pool_p2 import equal

from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.rl import expert_pool_p2_state as codec
from puerto_rico.rl.expert_pool_p2 import Lane, training_episode

ASSETS = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")


def test_raw_types_not_assignment_types_and_no_legacy_export(monkeypatch):
    original = FrozenExpert(ASSETS, "E6", 73, 0)
    runtime = codec._runtime(original)
    values = [0, False, True, 1, -7, 0.0, -0.0, runtime.Single(1.25), "", None]
    original.policy.engine.globals["blngame_over"].value = 0
    for i, v in enumerate(values, 1):
        ref = runtime.Ref("variant")
        ref.value = v
        original.policy.engine.cells["P1", 2501, i] = ref
    declarations = [
        ("single", 0),
        ("single", runtime.Single(1.25)),
        ("double", 0),
        ("double", 1.25),
        ("boolean", False),
        ("integer", 0),
        ("variant", None),
    ]
    for i, (kind, value) in enumerate(declarations, 1):
        ref = runtime.Ref(kind)
        ref.value = value
        original.policy.engine.cells["P1", 2502, i] = ref
    monkeypatch.setattr(FrozenExpert, "snapshot", lambda self: pytest.fail("lossy export used"))
    snapshot = codec.capture(original)
    restored = FrozenExpert(ASSETS, "E6", 999, 0)
    codec.restore(restored, snapshot)
    equal(codec.capture(restored), snapshot)
    assert type(restored.policy.engine.globals["blngame_over"].value) is int
    for i, v in enumerate(values, 1):
        actual = restored.policy.engine.cells["P1", 2501, i].value
        assert type(actual) is type(v)
        assert actual == v
    for i, (kind, value) in enumerate(declarations, 1):
        ref = restored.policy.engine.cells["P1", 2502, i]
        assert ref.kind == kind and type(ref.value) is type(value) and ref.value == value
    original.policy.engine.globals["blngame_over"].value = False
    codec.restore(restored, codec.capture(original))
    assert type(restored.policy.engine.globals["blngame_over"].value) is bool


@pytest.mark.parametrize(
    "damage", ["tag", "missing", "kind", "array", "identity", "seat_type", "codec"]
)
def test_bad_typed_state_rejected_before_mutation(damage):
    expert = FrozenExpert(ASSETS, "E6", 17, 0)
    before = codec.capture(expert)
    bad = copy.deepcopy(before)
    if damage == "tag":
        bad["vm"]["globals"]["blngame_over"]["data"] = ("future", 0)
    elif damage == "missing":
        del bad["vm"]["rng"]
    elif damage == "kind":
        bad["vm"]["globals"]["blngame_over"]["kind"] = "integer"
    elif damage == "array":
        row = next(r for r in bad["vm"]["globals"].values() if r["bounds"] is not None)
        row["data"].pop()
    elif damage == "identity":
        bad["policy_id"] = "E1973"
    elif damage == "seat_type":
        bad["seat"] = False
    else:
        bad["codec"] = "zlib-pickle-v1"
    with pytest.raises(ValueError):
        codec.restore(expert, bad)
    equal(codec.capture(expert), before)


@pytest.mark.parametrize("seat", range(4))
def test_unchanged_expert_actions_across_cold_mayor_storage_and_roles(seat):
    from scripts.expert_pool_admission import fixture

    for name in ("mayor", "storage"):
        env = fixture(name, seat)
        original = FrozenExpert(ASSETS, "E6", 101, seat)
        original.notify(env.state)
        while env.agent_selection == seat and not env.done:
            saved = codec.dumps(original)
            recovered = FrozenExpert(ASSETS, "E6", 999, seat)
            codec.restore(recovered, codec.loads(saved))
            expected = original.act_env(env)
            assert recovered.act_env(env) == expected
            equal(codec.capture(original), codec.capture(recovered))
            env.step(expected)
            if env._micro is None:
                break


@pytest.mark.parametrize("policy", ["E6", "E1973", "E1996", "E1910"])
def test_lane_checkpoint_and_exact_vm_state(policy):
    spec = training_episode(1, 71)
    spec["opponents"] = (policy,) * 3
    lane = Lane(ASSETS, spec)
    saved = lane.snapshot()
    other = Lane.restore(ASSETS, saved)
    equal(other.snapshot(), saved)
    # Saving must not consume draws or mutate any state.
    equal(lane.snapshot(), saved)
    action = next(i for i, legal in enumerate(lane.frame()["mask"]) if legal)
    assert lane.transition(action) == other.transition(action)
    equal(lane.snapshot(), other.snapshot())


def test_legacy_lane_checkpoint_refused():
    lane = Lane(ASSETS, training_episode(0, 71))
    state = lane.snapshot()
    state["expert_state_codec"] = "zlib-pickle-v1"
    with pytest.raises(ValueError, match="lossy"):
        Lane.restore(ASSETS, state)


def test_capture_containers_are_owned():
    expert = FrozenExpert(ASSETS, "E6", 71, 0)
    snapshot = codec.capture(expert)
    array = next(v for v in snapshot["vm"]["globals"].values() if v["bounds"] is not None)
    array["data"].clear()
    array["bounds"].clear()
    snapshot["vm"]["cells"].clear()
    assert expert.policy.engine.cells
    assert all(item.data for item in expert.policy.engine.globals.values() if hasattr(item, "data"))


def test_compact_cells_share_only_immutable_values_and_keep_byref_aliases():
    a, b = FrozenExpert(ASSETS, "E6", 71, 0), FrozenExpert(ASSETS, "E1973", 71, 0)
    runtime = codec._runtime(a)
    codec.compact(a)
    codec.compact(b)
    cells, other = a.policy.engine.cells, b.policy.engine.cells
    assert cells.base is other.base
    with pytest.raises(TypeError):
        cells.base["P1", 1, 1] = ("variant", "mutation")
    key = next(iter(cells))
    original = other[key].value
    first, alias = cells[key], cells[key]
    assert isinstance(first, runtime.Ref)
    first.set("private write")
    assert alias.value == "private write" and other[key].value == original
    new_key = ("P1", 9000, 1)
    cells.setdefault(new_key, runtime.Ref()).set(runtime.Single(1.25))
    assert type(cells[new_key].value) is runtime.Single and new_key not in other
    before = codec.capture(a)
    restored = FrozenExpert(ASSETS, "E6", 999, 0)
    codec.compact(restored)
    codec.restore(restored, before)
    equal(codec.capture(restored), before)
    assert b.policy.engine.cells[key].value == original
    array_a = a.policy.engine.globals["intpossible_results"].data
    array_b = b.policy.engine.globals["intpossible_results"].data
    assert array_a.base is array_b.base
    index = next(iter(array_a))
    prior = array_b[index].value
    first, alias = array_a[index], array_a[index]
    first.set(7)
    assert alias.value == 7 and array_b[index].value == prior
    saved = codec.capture(a)
    codec.restore(restored, saved)
    equal(codec.capture(restored), saved)


@pytest.mark.parametrize("policy", ["E6", "E1973", "E1996", "E1910"])
@pytest.mark.parametrize("seat", range(4))
def test_compact_expert_matches_unmodified_reference(policy, seat):
    from scripts.expert_pool_admission import fixture

    for name in ("role", "mayor", "storage"):
        env = fixture(name, seat)
        original = FrozenExpert(ASSETS, policy, 41, seat)
        compact = FrozenExpert(ASSETS, policy, 41, seat)
        codec.compact(compact)
        original.notify(env.state)
        compact.notify(env.state)
        assert original.act_env(env) == compact.act_env(env)
        equal(codec.capture(original), codec.capture(compact))
