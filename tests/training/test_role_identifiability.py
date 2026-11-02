"""Scientific corner cases and replay/transaction failure boundaries."""

from __future__ import annotations

import copy
import gzip
import json
import pickle
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import Refused, checked, publish_bytes
from scripts import role_ident_ops as ops
from scripts.role_ident_replay import add_events, counters_new, replay
from scripts.role_ident_stats import reward, state_statistics

from puerto_rico.core.enums import Good
from puerto_rico.core.events import GoodsShipped, VictoryPointsEarned


def fixture(roles: dict[int, list[int]]) -> tuple[Any, Any]:
    root = dict(legal=list(roles), greedy=0, seat=0, table="T1", index=0, parity=0)
    records = []
    for a, ranks in roles.items():
        for rep, rank in enumerate(ranks):
            others = [1, 2, 3]
            order = others[: rank - 1] + [0] + others[rank - 1 :]
            groups = [[x] for x in order]
            records.append(dict(role=a, repeat=rep, game=dict(rank=rank, ranking_groups=groups)))
    return root, records


def test_all_ties_not_informative() -> None:
    root, records = fixture({0: [4] * 4, 1: [4] * 4, 2: [4] * 4})
    s = state_statistics(root, records)
    assert s["all_mean_tied"] and s["top_gap"] == 0 and s["best_size"] == 3
    assert s["primary"]["candidate"] == 1
    assert s["primary"]["candidate_retained"]
    assert s["primary"]["uninformative"]


def test_unique_best_and_paired_noise() -> None:
    root, records = fixture({0: [4] * 4, 1: [1] * 4, 2: [2] * 4})
    s = state_statistics(root, records)
    assert s["best"] == [1] and s["primary"]["candidate"] == 1
    assert s["primary"]["confirmation_rank_gain"] == 3
    assert not s["primary"]["uninformative"]
    assert s["roles"][1]["positive"] == 4


def test_winner_reversal_and_equal_tie_sensitivity() -> None:
    root, records = fixture({0: [3] * 4, 1: [1, 1, 4, 4], 2: [2] * 4})
    s = state_statistics(root, records)
    assert s["primary"]["candidate"] == 1
    assert s["primary"]["negative"] and not s["primary"]["candidate_retained"]
    root, records = fixture({0: [3] * 4, 1: [1, 1, 4, 4], 2: [1, 1, 1, 1]})
    s = state_statistics(root, records)["primary"]
    assert s["selection_tied"] and s["candidate"] == 1
    assert s["equal_tie_rank_gain"] != s["confirmation_rank_gain"]


def test_dense_reward_not_competition_rank() -> None:
    assert reward([[1, 2], [0], [3]], 0) == 0
    assert 1 + len([1, 2]) == 3
    assert reward([[1], [0, 2], [3]], 0) == 0
    assert reward([[0, 1, 2, 3]], 0) == 1


@pytest.mark.parametrize("corrupt", ["missing", "duplicate", "role", "greedy"])
def test_reject_domain_corruption(corrupt: str) -> None:
    root, records = fixture({0: [3] * 4, 1: [1] * 4})
    if corrupt == "missing":
        records.pop()
    elif corrupt == "duplicate":
        records.append(records[0])
    elif corrupt == "role":
        records[0]["role"] = 6
    else:
        root["greedy"] = 6
    with pytest.raises(ValueError):
        state_statistics(root, records)


def test_shipment_and_vp_event_not_double_counted() -> None:
    c = counters_new()
    add_events(
        c,
        [
            GoodsShipped(1, 1, 0, 0, Good.CORN, 3, 0, 4),
            VictoryPointsEarned(2, 1, 0, 0, 4, "shipment"),
        ],
    )
    assert c[0]["public_vp"] == 4 and c[0]["shipped"] == 3
    assert c[0]["shipment_vp"] == 4


def test_immutable_resume_and_sha_failure(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(ops, "PRIMARY", tmp_path / "a")
    monkeypatch.setattr(ops, "BACKUP", tmp_path / "b")
    ops.commit_unit("units/test.gz", dict(x=1))
    ops.commit_unit("units/test.gz", dict(x=1))
    assert ops.unit("units/test.gz") == dict(x=1)
    with pytest.raises(Refused):
        ops.commit_unit("units/test.gz", dict(x=2))
    (tmp_path / "b/units/test.gz").write_bytes(b"broken")
    with pytest.raises(Refused):
        ops.unit("units/test.gz")


def test_alias_rejected(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    monkeypatch.setattr(ops, "BACKUP", tmp_path)
    with pytest.raises(ValueError, match="aliased"):
        ops.put("a.json", dict(a=1))


def test_bad_input_sha(tmp_path: Path) -> None:
    p = tmp_path / "source"
    publish_bytes(p, b"abc")
    with pytest.raises(Refused):
        checked(p, "0" * 64)


@pytest.fixture
def saved() -> Any:
    base = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_VALUE_01")
    root = pickle.loads(gzip.decompress((base / "roots/A/T1/00_0.pkl.gz").read_bytes()))
    branch = json.loads((base / "branches/A/T1/00_0.json").read_bytes())
    return root, branch["records"][0]


def test_real_saved_trajectory_and_boundary_order(saved: Any) -> None:
    root, record = saved
    trace = replay(record["game"], root, record["role"], lambda: None)
    b = trace["boundaries"]
    assert b["phase_end"]["action_offset"] <= b["round_end"]["action_offset"]
    assert b["round_end"]["action_offset"] <= b["terminal"]["action_offset"]
    for p in b["terminal"]["players"]:
        m = p["metrics"]
        assert m["score"] == m["vp"] + m["building_points"] + m["large_bonus"]


@pytest.mark.parametrize("corrupt", ["prefix", "first", "hash", "score"])
def test_real_replay_rejects_corruption(saved: Any, corrupt: str) -> None:
    root, record = copy.deepcopy(saved)
    game = record["game"]
    if corrupt == "prefix":
        game["actions"][0] = {}
    elif corrupt == "first":
        game["actions"][len(root["snapshot"]["actions"])]["role"] = "unknown"
    elif corrupt == "hash":
        game["state_hash"] = "0" * 64
    else:
        game["scores"]["0"] += 1
    with pytest.raises(ValueError):
        replay(game, root, record["role"], lambda: None)


def test_immediate_phase_and_early_terminal_null(monkeypatch: Any) -> None:
    from scripts import role_ident_replay as module

    from puerto_rico.core.actions import ChooseRole
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import Role
    from puerto_rico.core.replay import state_hash
    from puerto_rico.core.scoring import final_scores, rank_by_player, ranking_groups

    initial = new_game(seed=1, governor=0)
    initial.selected_roles = [Role.SETTLER, Role.MAYOR, Role.BUILDER]
    initial.available_roles -= set(initial.selected_roles)
    initial.triggered_end_conditions.add("fixture")
    end = copy.deepcopy(initial)
    apply_action(end, ChooseRole(Role.PROSPECTOR))
    groups = ranking_groups(end.players, final_scores(end.players))
    pos = next(i for i, g in enumerate(groups) if 0 in g)
    game = dict(
        spec=dict(seed=1, seat=0),
        actions=[dict(action_type="choose_role", role="prospector")],
        state_hash=state_hash(end),
        scores={str(k): v for k, v in final_scores(end.players).items()},
        ranking_groups=groups,
        rank=rank_by_player(end.players, final_scores(end.players))[0],
        win=1 / len(groups[0]) if pos == 0 else 0,
        terminal_rank=float(reward(groups, 0)),
    )
    root = dict(snapshot=dict(actions=[]), seat=0, legal=[3, 4, 5, 6])
    monkeypatch.setattr(module, "new_game", lambda **kwargs: copy.deepcopy(initial))
    trace = module.replay(game, root, 6, lambda: None)
    assert trace["boundaries"]["phase_end"]["terminal"]
    assert trace["boundaries"]["round_end"]["terminal"]
    assert trace["boundaries"]["next_round_end"] is None


def test_partial_transaction_can_finish_without_duplicate(tmp_path: Path, monkeypatch: Any) -> None:
    from experiment_ops.core import encoded

    monkeypatch.setattr(ops, "PRIMARY", tmp_path / "a")
    monkeypatch.setattr(ops, "BACKUP", tmp_path / "b")
    value = dict(x=1)
    publish_bytes(ops.PRIMARY / "units/partial.gz", gzip.compress(encoded(value), mtime=0))
    ops.commit_unit("units/partial.gz", dict(x=1, seconds=2))
    ops.commit_unit("units/partial.gz", dict(x=1, seconds=3))
    assert ops.unit("units/partial.gz") == value
    assert ops.get("receipts/units/partial.gz.json")["seconds"] == 2


def test_native_timeout_and_duplicate_lock(tmp_path: Path) -> None:
    import sys
    import time

    from experiment_ops.native import controller_lock
    from f21_mixed_repair_continuation import native_bound

    with controller_lock(tmp_path / "lock"):
        with pytest.raises(Refused, match="another revision controller"):
            with controller_lock(tmp_path / "lock"):
                pass
    with pytest.raises(Refused, match="bounded command failed"):
        native_bound.run(
            [sys.executable, "-c", "import time;time.sleep(4)"],
            ops.ROOT,
            tmp_path / "timeout",
            time.time() + 0.2,
            0.2,
        )
    closed = list((tmp_path / "timeout").glob("command_*/closed.json"))
    assert len(closed) == 1
    assert json.loads(closed[0].read_bytes())["all_job_processes_exited"]
