"""F45 exact signs, independent audit and bounded admission tests."""

import numpy as np
import pytest
from scripts.f45_protocol import formal_budget, require_agent
from scripts.f45_statistics import compare, independent_summary, paired_summary


@pytest.fixture(scope="module")
def draws():
    return np.random.default_rng(44044).integers(0, 64, size=(10000, 64), dtype=np.int64)


@pytest.mark.parametrize("value", [-1, 0, 1])
def test_exact_constant(value, draws):
    a = np.full((3, 2, 64, 4), value, dtype=np.int64)
    result = paired_summary(a, draws)
    compare(independent_summary(a, draws), result)
    assert result["D01_minus_X01"]["point"] == [0.0] * 4
    assert result["D01_minus_X01"]["loo_sign_flips"] == [0] * 4


def test_fraction_cancellation(draws):
    a = np.zeros((3, 2, 64, 4), dtype=int)
    a[0, 1, :6, 0] = -1
    a[1, 1, 6:12, 0] = 1
    out = paired_summary(a, draws)
    compare(independent_summary(a, draws), out)
    assert out["D01_minus_X01"]["point"][3] == 0
    assert out["D01_minus_X01"]["loo_sign_flips"][3] == 0
    for order in ([2, 0, 1], [1, 2, 0]):
        assert paired_summary(a[order], draws)["D01_minus_X01"]["point"][3] == 0


def test_single_outlier_and_leave_one_zero(draws):
    a = np.zeros((3, 2, 64, 4), dtype=int)
    a[:, :, 0, :] = 1
    out = paired_summary(a, draws)
    compare(independent_summary(a, draws), out)
    assert out["table_results"]["leave_one_seed_out"][0][0][0] == 0
    assert out["table_results"]["loo_sign_flips"][0][0] == 0


def test_full_error_path():
    with pytest.raises(
        ValueError, match=r"last_place_gain.D01_minus_X01.loo_sign_flips\[3\].*expected=0; actual=6"
    ):
        compare(
            {"D01_minus_X01": {"loo_sign_flips": [0, 0, 0, 0]}},
            {"D01_minus_X01": {"loo_sign_flips": [0, 0, 0, 6]}},
            "last_place_gain",
        )


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0.1, 4])
def test_reject_invalid_outcomes(bad, draws):
    a = np.zeros((3, 2, 64, 4))
    a.flat[0] = bad
    with pytest.raises(ValueError):
        paired_summary(a, draws)
    with pytest.raises(ValueError):
        independent_summary(a, draws)


def test_negative_zero(draws):
    a = np.full((3, 2, 64, 4), -0.0)
    assert paired_summary(a, draws)["table_results"]["loo_sign_flips"] == [[0, 0]] * 4


def test_model_and_budget():
    require_agent("gpt-6-astra", "high")
    with pytest.raises(ValueError):
        require_agent("gpt-6.1-sol", "xhigh")
    from scripts.f45_context import CAL_END

    assert not formal_budget(CAL_END + 1, 1, 1, 1, 1)["fits"]
    with pytest.raises(ValueError):
        formal_budget(CAL_END, float("nan"), 1, 1, 1)


def test_real_f44_exact_zero_regression(draws):
    # This is a historical regression fixture, not a supplemental audit receipt.
    from scripts.f45_context import F44_INPUT, read

    old = read(F44_INPUT / "analysis_result.json")
    values = np.asarray(old["summaries"]["last_place_gain"]["table_results"]["per_seed"][:3])
    sums = np.rint(values * 4).astype(np.int64)
    assert np.max(np.abs(values * 4 - sums)) <= 1e-12
    delta = np.zeros((3, 2, 64, 4), dtype=np.int64)
    for c in range(3):
        for t in range(2):
            for seed in range(64):
                n = int(sums[c, t, seed])
                delta[c, t, seed, : abs(n)] = 1 if n > 0 else -1
    result = paired_summary(delta, draws)
    compare(independent_summary(delta, draws), result)
    target = result["D01_minus_X01"]
    assert target["point"][3] == 0.0
    assert target["loo_sign_flips"][3] == 0
    loo = target["leave_one_seed_out"][3]
    assert (sum(x > 0 for x in loo), sum(x < 0 for x in loo), sum(x == 0 for x in loo)) == (
        6,
        10,
        48,
    )


def fake_tasks(split):
    from scripts.f45_context import PROTOCOL, SCOPE
    from scripts.stage_f39_f41 import OLD_TABLES, RUN_IDS

    models = ("P", "H", "s0C", "s0K") if split == "CAL" else ("P", "H", *RUN_IDS)
    count = 6 if split == "CAL" else 32
    return [
        dict(
            task_id=f"{split}/{i:03d}/{t}/{m}",
            kind=split,
            model_id=m,
            table_id=t,
            seed_index=i,
            seed=100 + i,
            focal_seats=[0, 1, 2, 3],
            model_binding={"id": m},
            protocol=PROTOCOL,
            scope=SCOPE,
            **{k: "A" * 64 for k in ("source_hash", "input_hash", "seed_hash", "window_hash")},
        )
        for i in range(count)
        for t in OLD_TABLES
        for m in models
    ]


@pytest.mark.parametrize("split,count,recorded", [("CAL", 672, 128), ("DEV", 7168, 1024)])
def test_complete_tasks_and_trace_subset(split, count, recorded):
    from scripts.f45_evaluation import trace_required, validate_task_set

    tasks = fake_tasks(split)
    validate_task_set(tasks)
    assert len(tasks) == count
    assert 4 * sum(trace_required(s) for s in tasks) == recorded
    for broken in (tasks[:-1], tasks + tasks[:1], [tasks[0]] * len(tasks)):
        with pytest.raises(ValueError):
            validate_task_set(broken)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_hash", "B" * 64),
        ("seed", 999),
        ("model_binding", {"id": "wrong"}),
        ("focal_seats", [0, 1, 2]),
        ("scope", "DEV"),
        ("task_id", "wrong"),
        ("seed", True),
        ("window_hash", "bad"),
    ],
)
def test_reject_corrupt_task_binding(field, value):
    from scripts.f45_evaluation import validate_task_set

    tasks = fake_tasks("CAL")
    tasks[1][field] = value
    with pytest.raises(ValueError):
        validate_task_set(tasks)


def test_seed_formats_and_stage_allowlist():
    from scripts.f45_context import SCOPE, require_stage
    from scripts.f45_seeds import parse_manifest

    for bad in (
        {"unknown": [1, 2]},
        {"namespaces": {"x": {"base": True, "count": 1}}},
        {"namespaces": {"x": {"base": 1, "count": 0}}},
    ):
        with pytest.raises(ValueError):
            parse_manifest(bad)
    require_stage(SCOPE, "budget")
    for stage in ("CONFIRM", "F44", "deploy"):
        with pytest.raises(ValueError):
            require_stage(SCOPE, stage)


def test_numeric_failure_preserves_independent_history(monkeypatch, tmp_path):
    from scripts import f45_supplement as s

    monkeypatch.setattr(s, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(s, "verify_source", lambda: None)
    monkeypatch.setattr(s, "load_verified", lambda finish: None)
    monkeypatch.setattr(
        s, "numeric", lambda finish: (_ for _ in ()).throw(ValueError("numeric path"))
    )
    monkeypatch.setattr(s, "check_old_history", lambda finish: {"status": "PASS", "files": 240615})
    import time

    with pytest.raises(ValueError, match="science prohibited"):
        s.audit(time.time() + 60)
    assert s.read(tmp_path / "f44_supplement_numeric_audit.json")["status"] == "FAIL"
    assert s.read(tmp_path / "f44_supplement_history_audit.json")["status"] == "PASS"


def test_input_identity_failure_stops_supplement(monkeypatch, tmp_path):
    from scripts import f45_supplement as s

    monkeypatch.setattr(s, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(s, "verify_source", lambda: None)
    monkeypatch.setattr(
        s, "load_verified", lambda finish: (_ for _ in ()).throw(ValueError("identity"))
    )
    import time

    with pytest.raises(ValueError, match="identity"):
        s.audit(time.time() + 60)
    assert not list(tmp_path.glob("*.json"))


def test_frozen_artifact_guard_rejects_seed_drift(monkeypatch, tmp_path):
    import scripts.f45_protocol as p

    run = tmp_path / "run"
    run.mkdir()
    (tmp_path / "code.py").write_text("x = 1\n")
    (tmp_path / "seed.json").write_text('{"seed": 1}')
    monkeypatch.setattr(p, "WORKSPACE", tmp_path)
    monkeypatch.setattr(p, "RUN_ROOT", run)
    monkeypatch.setattr(p, "source_files", lambda: ["code.py"])
    monkeypatch.setattr(p, "artifact_files", lambda: ["seed.json"])
    monkeypatch.setattr(p, "runtime_identity", lambda: {"python": "test"})
    p.freeze_source()
    p.verify_source()
    (tmp_path / "seed.json").write_text('{"seed": 2}')
    with pytest.raises(ValueError, match="frozen execution artifacts changed"):
        p.verify_source()
