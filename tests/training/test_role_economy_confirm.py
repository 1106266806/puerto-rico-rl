"""Pure specification checks: no games, model loading or qualification dispatch."""

import ast
import copy
import hashlib
import itertools
import json
import subprocess
import sys
from fractions import Fraction
from typing import Any

import numpy as np
import pytest
from scripts import role_economy_confirm as confirm


@pytest.fixture
def spec():
    return confirm.load_spec()


def ranks(spec, values=None):
    values = values or {"B": 4, "S": 4, "R": 3, "E": 4, "J": 2}
    return [
        dict(task=confirm.ID, domain="P", table=t, index=i, seat=i % 4, ranks=dict(values))
        for t, i in confirm.schedule(spec)
    ]


def test_full_schedule_pairing_and_dev_only(spec):
    plan = confirm.build_plan(spec)
    order = confirm.schedule(spec)
    assert len(order) == len(set(order)) == 192
    assert order == [(confirm.TABLES[(j + i) % 6], i) for i in range(32) for j in range(6)]
    assert plan["target_continuations"] == 960
    assert len(plan["scenarios"]) == 198
    for table in confirm.TABLES:
        rows = [confirm.scenario(spec, "P", table, i) for i in range(32)]
        assert [row["seat"] for row in rows] == [0, 1, 2, 3] * 8
        pool = spec["dev_combinations"][table]
        for i, row in enumerate(rows):
            combination = int((i + 0.5) * len(pool) // 32)
            assert row["combination"] == combination
            assert row["opponents"] == list(list(itertools.permutations(pool[combination]))[i % 6])
        if table == "T5":
            assert {p for row in rows for p in row["opponents"]} == {"E59", "E469"}


def test_snapshot_matches_existing_dev_function_and_credit_seed(spec):
    # Execute just frozen pure definitions, avoiding all model/engine imports.
    namespace = dict(itertools=itertools, hashlib=hashlib, json=json, Any=Any)
    for path, selected in (
        ("src/puerto_rico/rl/expert_pool_p2.py", ("M", "E", "combinations")),
        ("src/puerto_rico/rl/expert_pool_credit.py", ("ID", "seed")),
    ):
        tree = ast.parse((confirm.ROOT / path).read_text(encoding="utf8"))
        nodes = [
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef)
            and n.name in selected
            or isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in selected for t in n.targets)
        ]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), path, "exec"), namespace)
    for table in confirm.TABLES:
        actual = sorted(namespace["combinations"](table, "dev"))
        assert [list(v) for v in actual] == spec["dev_combinations"][table]
        for i in range(32):
            row = confirm.scenario(spec, "P", table, i)
            for seat, value in row["opponent_seeds"].items():
                assert value == namespace["seed"]("opponent", row["stream"], table, i, int(seat))


def test_all_seed_domains_are_fresh_and_deterministic(spec):
    plan = confirm.build_plan(spec)
    assert plan == confirm.build_plan(spec)
    assert len(plan["seeds"]) == len(set(plan["seeds"])) == 991
    assert all(0 <= value <= 0x7FFFFFFF for value in plan["seeds"])
    raw = json.dumps([confirm.ID, 10000000, "P", "game", "T1", 0], separators=(",", ":")).encode()
    assert confirm.seed(spec, "P", "game", "T1", 0) == (
        int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF
    )
    assert confirm.scenario(spec, "Q", "T3", 0)["seat"] == 2
    assert (
        confirm.scenario(spec, "Q", "T3", 0)["seed"] != confirm.scenario(spec, "P", "T3", 0)["seed"]
    )


@pytest.mark.parametrize(
    "domain,table,index",
    [
        ("P", "T1", 32),
        ("Q", "T1", 1),
        ("P", "T0", 0),
        ("TEST", "T1", 0),
        ("P", "T1", -1),
        ("P", "T1", True),
        ("P", "T1", 0.5),
    ],
)
def test_invalid_identity_rejected(spec, domain, table, index):
    with pytest.raises(ValueError):
        confirm.scenario(spec, domain, table, index)


@pytest.mark.parametrize(
    "key,value",
    [
        ("samples_per_table", 8),
        ("runtime_enabled", True),
        ("window", {"hard_end": "2026-11-04"}),
        ("ppo_updates", 1),
        ("seed_base", 9900000),
        ("bootstrap_repetitions", 100),
        ("task", "EXPERT_POOL_ROLE_ECONOMY_PROBE_01"),
        ("schema_version", True),
    ],
)
def test_scientific_or_execution_scope_changes_rejected(spec, tmp_path, key, value):
    spec[key] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(spec), encoding="utf8")
    with pytest.raises(ValueError):
        confirm.load_spec(path)


@pytest.mark.parametrize(
    "fault", ["missing", "duplicate", "old_task", "Q", "arm", "seat", "rank", "index"]
)
def test_incomplete_mixed_or_duplicate_data_refused(spec, fault):
    rows = ranks(spec)
    if fault == "missing":
        rows.pop()
    elif fault == "duplicate":
        rows[-1] = copy.deepcopy(rows[0])
    elif fault == "old_task":
        rows[0]["task"] = "EXPERT_POOL_ROLE_ECONOMY_PROBE_01"
    elif fault == "Q":
        rows[0]["domain"] = "Q"
    elif fault == "arm":
        rows[0]["ranks"].pop("J")
    elif fault == "seat":
        rows[0]["seat"] = 2
    elif fault == "rank":
        rows[0]["ranks"]["B"] = True
    else:
        rows[0]["index"] = True
    with pytest.raises(ValueError):
        confirm.validate_rank_records(spec, rows)


def test_32_block_effect_signs_and_independent_bootstrap(spec):
    rows = ranks(spec)
    for row in rows:
        if row["table"] == "T6":
            row["ranks"]["J"] = 3
    blocks = confirm.paired_blocks(spec, rows, confirm.GROUPS["main"])
    assert blocks["R_vs_S"] == [1] * 32
    assert blocks["interaction"] == [Fraction(4, 5)] * 32
    actual = confirm.summarize_ranks(spec, rows)
    assert actual["groups"]["main"]["joint_replication"]
    assert actual["groups"]["without_T6"]["interaction"]["mean"] == 1
    assert actual["groups"]["T6"]["interaction"]["signal"] == "INSUFFICIENT"
    # Nonconstant blocks catch an accidental bootstrap of 8 or unpaired rows.
    for row in rows:
        row["ranks"] = {a: 3 for a in confirm.ARMS}
        row["ranks"]["S"] = 2 + row["index"] % 3
    actual = confirm.summarize_ranks(spec, rows)["groups"]["main"]["R_vs_S"]
    rng = np.random.default_rng(confirm.seed(spec, "bootstrap"))
    means = []
    raw = [i % 3 - 1 for i in range(32)]
    for _ in range(10000):
        indices = rng.integers(0, 32, 32)
        means.append(sum(raw[i] for i in indices) / 32)
    assert actual["ci95"] == np.quantile(means, [0.025, 0.975]).tolist()
    assert actual["blocks"] == [str(v) for v in raw]


def test_joint_requires_both_effects(spec):
    # Interaction is positive but J is worse than B: never call joint replication.
    rows = ranks(spec, {"B": 1, "S": 2, "R": 3, "E": 3, "J": 2})
    group = confirm.summarize_ranks(spec, rows)["groups"]["main"]
    assert group["interaction"]["signal"] == "POSITIVE"
    assert group["J_vs_B"]["signal"] == "REVERSE"
    assert not group["joint_replication"]


@pytest.mark.parametrize(
    "bounds,expected",
    [
        ([0, 1], "INSUFFICIENT"),
        ([-1, 0], "INSUFFICIENT"),
        ([0, 0], "INSUFFICIENT"),
        ([0.1, 1], "POSITIVE"),
        ([-2, -1], "REVERSE"),
    ],
)
def test_interval_endpoints(bounds, expected):
    assert confirm.classify_interval(bounds) == expected


@pytest.mark.parametrize("bounds", [[float("nan"), 1], [0, float("inf")], [1, 0], [0]])
def test_bad_intervals(bounds):
    with pytest.raises(ValueError):
        confirm.classify_interval(bounds)


def test_baseline_sha_mismatch_and_old_seed_collision(spec, tmp_path):
    anchor = tmp_path / "anchor.py"
    anchor.write_text("# frozen\n", encoding="utf8")
    freeze = tmp_path / "freeze.json"
    freeze.write_text(
        json.dumps({"commit": "test", "files": {"anchor.py": confirm.digest(anchor)}})
    )
    old = tmp_path / "scenarios.json"
    old.write_text(json.dumps({"seeds": []}))
    spec["baseline"] = dict(
        source_commit="test",
        freeze_path=str(freeze),
        freeze_sha256=confirm.digest(freeze),
        scenarios_path=str(old),
        scenarios_sha256=confirm.digest(old),
        source_files={"anchor.py": confirm.digest(anchor)},
    )
    assert confirm.verify_baseline(spec, tmp_path)["status"] == "PASS"
    old.write_text(json.dumps({"seeds": [confirm.seed(spec, "bootstrap")]}))
    spec["baseline"]["scenarios_sha256"] = confirm.digest(old)
    with pytest.raises(ValueError, match="collision"):
        confirm.verify_baseline(spec, tmp_path)
    anchor.write_text("# changed\n", encoding="utf8")
    with pytest.raises(ValueError, match="SHA mismatch"):
        confirm.verify_baseline(spec, tmp_path)


def test_run_refused_even_without_assets_or_config(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(confirm.ROOT / "scripts/role_economy_confirm.py"), "run"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode == 2 and "Execution disabled" in proc.stderr
    assert list(tmp_path.iterdir()) == []


def test_import_does_not_load_runtime_libraries():
    code = (
        "import sys; from scripts import role_economy_confirm; "
        "assert not any(n in sys.modules for n in ('torch', 'numpy', 'puerto_rico.core.engine'))"
    )
    subprocess.run([sys.executable, "-c", code], cwd=confirm.ROOT, check=True, timeout=10)
