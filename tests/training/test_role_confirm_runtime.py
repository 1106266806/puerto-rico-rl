"""New-window domain, pairing, gates and native safety without production sampling."""

import copy
import time
from pathlib import Path

import pytest
from experiment_ops.core import Refused, checked, publish, sha
from experiment_ops.native import controller_lock
from scripts import p2_native
from scripts import role_confirm_runtime as ops
from scripts.role_confirm_analysis import independent_audit, learning_gate, summaries


@pytest.mark.parametrize("arm", ops.ARMS)
@pytest.mark.parametrize("kind", ["choose_role", "storage_plan"])
@pytest.mark.parametrize("first", [True, False])
def test_runtime_route(arm, kind, first):
    role = kind == "choose_role"
    expected = {"B": False, "S": role and first, "R": role, "E": not role, "J": True}[arm]
    assert ops.routed(arm, kind, first) == expected


def test_exact_approved_seed_plan_and_new_deadline():
    plan = ops.science.build_plan(ops.SPEC)
    assert len(ops.schedule()) == 192 and len(set(ops.schedule())) == 192
    for row in plan["scenarios"]:
        actual = ops.spec(row["domain"], row["table"], row["index"])
        assert all(actual[k] == row[k] for k in actual)
    assert ops.cutoff("08:30") - ops.cutoff("07:30") == 3600
    assert ops.cutoff("08:30") > 1793800000
    end = ops.cutoff("07:30")
    assert ops.dispatch_allowed(end - 1021)
    assert not ops.dispatch_allowed(end - 1020)
    assert not ops.dispatch_allowed(end - 1500, 1200)


def synthetic_rows():
    rows = []
    for table, index in ops.schedule():
        seat = index % 4
        outcomes = {}
        for arm, rank in {"B": 4, "S": 4, "R": 3, "E": 4, "J": 2}.items():
            others = [s for s in range(4) if s != seat]
            scores = {
                seat: 40,
                **{s: 70 - j * 10 if j < rank - 1 else 30 - j * 10 for j, s in enumerate(others)},
            }
            order = sorted(scores, key=lambda s: scores[s], reverse=True)
            game = dict(
                spec=dict(seat=seat),
                scores={str(s): v for s, v in scores.items()},
                ranking_groups=[[s] for s in order],
                rank=rank,
                win=int(rank == 1),
                terminal_rank=1 - 2 * (rank - 1) / 3,
                replaced=1,
                different=1,
            )
            metrics = {
                k: 0
                for k in (
                    "occupied_buildings",
                    "buildings",
                    "produced",
                    "sale_income",
                    "shipped",
                    "public_vp",
                    "building_points",
                    "large_bonus",
                    "score",
                )
            }
            terminal = dict(completed_round=10, players=[dict(metrics=metrics) for _ in range(4)])
            trace = dict(
                terminal=dict(tie_resources=[0] * 4),
                root_round=1,
                boundaries={
                    "phase_end": None,
                    "round_end": None,
                    "next_round_end": None,
                    "terminal": terminal,
                },
            )
            outcomes[arm] = dict(game=game, trajectory=trace)
        rows.append(dict(table=table, index=index, seat=seat, outcomes=outcomes))
    return rows


def test_192_root_statistics_and_independent_raw_score_audit():
    rows = synthetic_rows()
    groups = {
        "main": summaries(rows, ("T1", "T2", "T3", "T4", "T6")),
        "without_T6": summaries(rows, ("T1", "T2", "T3", "T4")),
    }
    assert groups["main"]["roots"] == 160
    assert groups["main"]["primary"]["R_vs_S"]["mean"] == 1
    assert len(groups["main"]["primary"]["interaction"]["exact_blocks"]) == 32
    assert independent_audit(rows, groups)["status"] == "PASS"
    assert learning_gate(groups)["R"] and learning_gate(groups)["J"]
    groups["main"]["absolute"]["B"]["score"] += 1
    with pytest.raises(ValueError, match="independent"):
        independent_audit(rows, groups)


@pytest.mark.parametrize("defect", ["missing", "duplicate", "wrong_score", "wrong_rank"])
def test_synthetic_data_failures(defect):
    rows = synthetic_rows()
    if defect == "missing":
        rows.pop()
    elif defect == "duplicate":
        rows[-1] = copy.deepcopy(rows[0])
    elif defect == "wrong_score":
        rows[0]["outcomes"]["B"]["game"]["scores"]["0"] = True
    else:
        rows[0]["outcomes"]["B"]["game"]["rank"] = 1
    with pytest.raises(ValueError):
        summaries(rows, ops.TABLES)


@pytest.mark.parametrize("which", ["R_S", "R_B", "R_four", "J_interaction", "J_B", "J_four"])
def test_gate_zero_endpoint_blocks_only_affected_route(which):
    positive = dict(ci95=[0.1, 0.3])
    group = dict(
        primary={"R_vs_S": copy.deepcopy(positive), "interaction": copy.deepcopy(positive)},
        comparisons={a + "_vs_B": {"rank": copy.deepcopy(positive)} for a in ("R", "J")},
    )
    groups = dict(main=copy.deepcopy(group), without_T6=copy.deepcopy(group))
    target = {
        "R_S": groups["main"]["primary"]["R_vs_S"],
        "R_B": groups["main"]["comparisons"]["R_vs_B"]["rank"],
        "R_four": groups["without_T6"]["comparisons"]["R_vs_B"]["rank"],
        "J_interaction": groups["main"]["primary"]["interaction"],
        "J_B": groups["main"]["comparisons"]["J_vs_B"]["rank"],
        "J_four": groups["without_T6"]["comparisons"]["J_vs_B"]["rank"],
    }[which]
    target["ci95"] = [0, 0.3]
    result = learning_gate(groups)
    assert not result[which[0]]
    assert result["J" if which.startswith("R") else "R"]


def test_immutable_dual_publication_and_wrong_sha(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    publish(a, dict(x=1))
    publish(b, dict(x=1))
    checked(b, sha(a))
    with pytest.raises(Refused):
        publish(a, dict(x=2))
    with pytest.raises(Refused):
        checked(b, "0" * 64)


def test_native_single_owner_and_timeout_cleanup(tmp_path):
    import sys

    with controller_lock(tmp_path / "lock"):
        with pytest.raises(Refused):
            with controller_lock(tmp_path / "lock"):
                pass
    with pytest.raises(Refused, match="bounded P2 command failed"):
        p2_native.run(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            Path.cwd(),
            tmp_path / "process",
            time.time() + 0.3,
            0.3,
        )
    closed = list((tmp_path / "process").rglob("closed.json"))
    assert closed
