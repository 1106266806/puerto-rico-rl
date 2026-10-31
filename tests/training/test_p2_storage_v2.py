import pickle
from pathlib import Path

import pytest

from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State, integer_plan, validate

ASSETS = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")


@pytest.mark.parametrize(
    "counts,spaces,want",
    [
        ([0, 3, 10, 0, 0], 1, [0, 1, 10, 0, 0]),
        ([10, 10, 10, 2, 2], 3, [10, 10, 10, 0, 1]),
        ([10, 3, 3, 2, 2], 1, [10, 0, 0, 0, 1]),
        ([0, 0, 0, 0, 0], 3, [0, 0, 0, 0, 0]),
        ([10, 1, 0, 0, 0], 1, [10, 1, 0, 0, 0]),
        ([10, 0, 11, 0, 0], 0, [0, 0, 1, 0, 0]),
        ([9, 9, 9, 9, 9], 2, [0, 0, 1, 9, 9]),
    ],
)
def test_quantity_semantics(counts, spaces, want):
    assert integer_plan(counts, spaces) == want


@pytest.mark.parametrize(
    "counts",
    [[True, 0, 0, 0, 0], [11, 0, 0, 0, 0], [0, 0, 0, 10, 0], [-1, 0, 0, 0, 0], [1.0, 0, 0, 0, 0]],
)
def test_reject_illegal_counts(counts):
    with pytest.raises(ValueError):
        integer_plan(counts, 1)


def test_missing_counts_and_seat_rejected():
    with pytest.raises(ValueError):
        validate(dict(seat=False, goods={}, buildings=[]))
    with pytest.raises(ValueError):
        validate(dict(seat=0, goods={"corn": 1}, buildings=[]))


@pytest.mark.parametrize("seat", range(4))
def test_real_micro_storage_and_midqueue_restore(seat):
    from puerto_rico.core.decisions import DecisionRequest
    from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, Role
    from puerto_rico.core.model import BuildingInstance
    from puerto_rico.rl.env import PuertoRicoEnv

    env = PuertoRicoEnv()
    env.reset(seed=9300000)
    s = env.state
    p = s.players[seat]
    p.goods = {g: n for g, n in zip(Good, [0, 3, 10, 0, 0], strict=True)}
    for g, n in p.goods.items():
        s.goods_supply[g] -= n
    p.buildings = [BuildingInstance(BuildingKind.SMALL_WAREHOUSE, 1)]
    s.current_role = Role.CAPTAIN
    s.current_actor = seat
    s.phase = Phase.CAPTAIN
    s.phase_context = {"storage_order": [seat], "storage_cursor": 0}
    s.pending_decision = DecisionRequest(
        actor=seat,
        kind=DecisionKind.STORAGE_PLAN,
        round_index=1,
        role=Role.CAPTAIN,
        context={"goods": {g.value: n for g, n in p.goods.items()}, "bulk_limit": 1},
    )
    bot = FrozenExpert(ASSETS, "E1973", seat=seat)
    State.compact(bot)
    first = bot.act_env(env)
    env.step(first)
    before = State.dumps(bot)
    saved = pickle.dumps(env)
    restored = FrozenExpert(ASSETS, "E1973", seat=seat)
    State.compact(restored)
    State.restore(restored, State.loads(before))
    env2 = pickle.loads(saved)
    for _ in range(5):
        x = bot.act_env(env)
        y = restored.act_env(env2)
        assert x == y and env.action_mask()[x] and env2.action_mask()[y]
        env.step(x)
        env2.step(y)
    assert [p.goods[g] for g in Good] == [0, 1, 10, 0, 0]
    from puerto_rico.rl import expert_pool_p2_state as typed

    # Pickle memo/alias choices are not VM state; typed.capture explicitly tags values.
    assert typed.capture(bot) == typed.capture(restored)


def test_bad_envelope_refused():
    import zlib

    with pytest.raises(ValueError):
        State.loads(zlib.compress(pickle.dumps({"codec": State.CODEC})))


def test_readonly_double_copy_rejects_conflict(tmp_path):
    import time

    from scripts.p2_diag import put
    from scripts.p2_diag_storage_ops import both

    m = dict(
        primary=str(tmp_path / "p"),
        backup=str(tmp_path / "b"),
        window=dict(writer_end=time.time() + 60),
    )
    put(m, "test.json", dict(a=1))
    assert both(m, "test.json") == dict(a=1)
    (tmp_path / "b/test.json").write_text("{}")
    with pytest.raises(Exception, match="SHA mismatch"):
        both(m, "test.json")
    assert (tmp_path / "b/test.json").read_text() == "{}"


def test_inheritance_rejects_wrong_behavior_and_incomplete_proof(tmp_path, monkeypatch):
    import time

    from experiment_ops.core import publish, sha
    from scripts import p2_diag_storage_ops as ops
    from scripts.p2_diag import put

    monkeypatch.setattr(ops, "CONTROL", tmp_path / "control")
    revision = dict(behavior="v2", implementation_sha256="a" * 64)
    publish(ops.CONTROL / "revision_final.json", revision)
    m = dict(
        primary=str(tmp_path / "p"),
        backup=str(tmp_path / "b"),
        window=dict(writer_end=time.time() + 60),
    )
    mapping = dict(
        target_behavior="wrong",
        implementation_sha256="a" * 64,
        revision_sha256=sha(ops.CONTROL / "revision_final.json"),
    )
    put(m, "inheritance/A_init_argmax/T1/00.json", mapping)
    with pytest.raises(ValueError, match="behavior"):
        ops.read_block(m, "A_init_argmax", "T1", 0)
    mapping["target_behavior"] = "v2"
    put(m, "inheritance/A_init_argmax/T1/01.json", mapping)
    put(
        m,
        "control/inheritance_proof.json",
        dict(games=592, storage_decisions=1684, multidigit=1, units=[{}] * 148),
    )
    with pytest.raises(ValueError, match="domain"):
        ops.read_block(m, "A_init_argmax", "T1", 1)


def test_frozen_lane_and_sampling_ast_unchanged():
    import ast
    import inspect
    import textwrap

    from scripts import p2_diag as original
    from scripts import p2_diag_storage_eval as revised

    from puerto_rico.rl.expert_pool_p2 import Lane as OriginalLane
    from puerto_rico.rl.expert_pool_storage_v2 import Lane

    def tree(f):
        return ast.parse(textwrap.dedent(inspect.getsource(f)))

    assert ast.dump(tree(Lane)) == ast.dump(tree(OriginalLane))
    for name in ("choose", "seed", "put", "behavior_summary", "validate_game", "model_for"):
        assert ast.dump(tree(getattr(original, name))) == ast.dump(tree(getattr(revised, name)))
    expected = tree(original.evaluate_game)
    for node in ast.walk(expected):
        if isinstance(node, ast.ImportFrom) and node.module == "puerto_rico.rl.expert_pool_p2":
            node.module = "puerto_rico.rl.expert_pool_storage_v2"
    assert ast.dump(expected) == ast.dump(tree(revised.evaluate_game))
