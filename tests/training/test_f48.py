"""Deterministic F48 regression cases; old failure evidence remains immutable."""

from __future__ import annotations

import json
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from scripts.f48_delivery import append_diagnostics, atomic_once, diagnose, minimal_failure
from scripts.f48_pause import PauseOnce
from scripts.f48_protocol import formal_budget, require_agent


@pytest.mark.parametrize("first", [4, 5, 6, 7])
@pytest.mark.parametrize("order", [tuple(range(8)), (3, 1, 0, 2, 7, 5, 6, 4)])
def test_once_pause_event_orders(first: int, order: tuple[int, ...]) -> None:
    pause = PauseOnce(threshold=first)
    counts: Counter[int] = Counter()
    flight = {str(i) for i in order[:first]}
    for item in order[:first]:
        counts[item] += 1
        flight.remove(str(item))
        pause.after_commit(sum(counts.values()), 8)
    assert pause.injected and pause.requested and pause.wave_done(first, 8, flight)
    pause.resume()
    # First worker becomes ready alone after resume. Its commit must not re-arm pause.
    for item in order[first:]:
        flight.add(str(item))
        assert not pause.wave_done(sum(counts.values()), 8, flight)
        counts[item] += 1
        flight.remove(str(item))
        pause.after_commit(sum(counts.values()), 8)
        assert not pause.requested
    assert counts == Counter(range(8)) and not flight and pause.wave_done(8, 8, flight)


def test_resume_without_pause_rejected() -> None:
    with pytest.raises(AssertionError):
        PauseOnce().resume()


def test_all_commits_with_inflight_not_complete() -> None:
    assert not PauseOnce().wave_done(8, 8, {"pending"})


@pytest.mark.parametrize(
    "error", [OSError(1114, "DLL initialization 0xC0000142"), subprocess.TimeoutExpired(["git"], 1)]
)
def test_minimal_failure_survives_external_command_error(
    tmp_path: Path, monkeypatch: Any, error: Exception
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        assert (tmp_path / "minimal_content_receipt.json").is_file()
        raise error

    monkeypatch.setattr(subprocess, "run", fail)
    receipt = minimal_failure(
        tmp_path,
        failure={"error": "R2 failed"},
        deadline=time.time() + 60,
        receipts={},
        missing=["R2"],
    )
    result = append_diagnostics(tmp_path, tmp_path, time.time() + 10)
    assert all(v["status"] == "UNAVAILABLE" for v in result.values())
    assert receipt["content_status"] == "DELIVERED"
    assert receipt["external_exit_status"] == "NOT_VERIFIED" and not receipt["safe_to_sleep"]
    saved = json.loads((tmp_path / "minimal_failure.json").read_text())
    assert saved["status"] == "INCOMPLETE" and saved["effects"] == "SEALED"


def test_nonzero_diagnostic_is_unavailable(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 3221225794, b"", b"failure"),
    )
    assert diagnose(["git"], tmp_path, time.time() + 2)["status"] == "UNAVAILABLE"


def test_partial_atomic_write_never_publishes_receipt(tmp_path: Path, monkeypatch: Any) -> None:
    import os

    def fail(*a: Any, **k: Any) -> None:
        raise OSError("injected publication failure")

    monkeypatch.setattr(os, "link", fail)
    with pytest.raises(OSError):
        atomic_once(tmp_path / "result.json", {"status": "PASS"})
    assert not (tmp_path / "result.json").exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_receipt_never_overwrites(tmp_path: Path) -> None:
    p = tmp_path / "result.json"
    digest = atomic_once(p, {"status": "FAIL"})
    with pytest.raises(FileExistsError):
        atomic_once(p, {"status": "PASS"})
    assert json.loads(p.read_text())["status"] == "FAIL" and len(digest) == 64


def test_budget_uses_complete_r1_and_fixed_reserves() -> None:
    from scripts.f48_context import R1_END

    b = formal_budget(R1_END - 1, 6700)
    assert b["r2_seconds"] == 9000 and b["required_seconds"] == 32400
    assert b["fits"]
    assert not formal_budget(R1_END + 1, 6700)["fits"]
    with pytest.raises(ValueError):
        formal_budget(R1_END, float("nan"))


def test_model_handoff_has_no_fallback() -> None:
    require_agent("gpt-6-astra", "high", "repair")
    require_agent("gpt-6.1-sol", "xhigh", "execution")
    with pytest.raises(ValueError):
        require_agent("gpt-6-astra", "high", "execution")


def test_exact_cancel_shared_h_permutation() -> None:
    import numpy as np
    from scripts.f46_statistics import compare, independent, paired

    rng = np.random.default_rng(46046)
    draws = rng.integers(0, 32, (10000, 32))
    repeats = rng.integers(0, 3, (10000, 3))
    x = np.zeros((3, 32, 4), dtype=np.int64)
    x[:, :16] = 1
    x[:, 16:] = -1
    a = paired(x, draws, repeats)
    assert a["exact_point"]["numerator"] == 0 and a["exact_sign"] == 0 and a["loo_sign_flips"] == 0
    assert compare(a, independent(x, draws, repeats))["max_absolute_error"] <= 1e-12
    permutation = np.arange(31, -1, -1)
    inverse = np.argsort(permutation)
    b = paired(x[:, permutation], inverse[draws], repeats)
    assert a["point"] == b["point"] and a["descriptive_95_ci"] == b["descriptive_95_ci"]


@pytest.mark.parametrize(
    "corruption", ["sha", "missing", "duplicate", "seat", "seed", "model", "boolean"]
)
def test_original_transaction_rejects_corruption(tmp_path: Any, corruption: str) -> None:
    import copy
    import json

    from scripts.f48_context import INPUT_ROOT
    from scripts.f48_data import tasks, transaction
    from scripts.f48_protocol import sha

    spec = tasks("CAL")[0]
    relative = Path("evaluation/CAL") / spec["model_id"] / spec["table_id"] / "seed_0000"
    directory = tmp_path / relative
    directory.mkdir(parents=True)
    shard = copy.deepcopy(
        json.loads((INPUT_ROOT / relative / "shard.json").read_text(encoding="utf-8"))
    )
    receipt = json.loads((INPUT_ROOT / relative / "commit.json").read_text(encoding="utf-8"))
    if corruption == "duplicate":
        shard["rows"][1] = copy.deepcopy(shard["rows"][0])
    elif corruption == "seat":
        shard["rows"][0]["players"][0]["seat"] = 1
    elif corruption == "seed":
        shard["spec"]["seed"] += 1
    elif corruption == "model":
        shard["spec"]["model_binding"]["role_source"]["checkpoint_sha256"] = "0" * 64
    elif corruption == "boolean":
        shard["rows"][0]["players"][0]["first_place"] = 1
    (directory / "shard.json").write_text(json.dumps(shard), encoding="utf-8")
    receipt["sha256"] = "0" * 64 if corruption == "sha" else sha(directory / "shard.json")
    (directory / "commit.json").write_text(json.dumps(receipt), encoding="utf-8")
    if corruption == "missing":
        (directory / "shard.json").unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        transaction(tmp_path, spec)


def test_quota_raw_window_must_match_and_be_known() -> None:
    from scripts.f48_quota import validate_api_evidence

    base = dict(
        weekly_used_percent=1,
        api_evidence={
            "secondary": {"windowDurationMins": 10080, "usedPercent": 1, "resetsAt": 1793000000}
        },
    )
    validate_api_evidence(base)
    for evidence in ({}, {"windowDurationMins": 10080, "usedPercent": 0, "resetsAt": 1793000000}):
        with pytest.raises(ValueError):
            validate_api_evidence(dict(base, api_evidence=evidence))


def test_abbreviated_test_identity_refuses_ambiguity() -> None:
    from scripts.f48_testmap import resolve_event

    assert resolve_event("::test_a", {"tests/a.py::test_a"}) == "tests/a.py::test_a"
    with pytest.raises(ValueError, match="uniquely"):
        resolve_event("::test_a", {"tests/a.py::test_a", "tests/b.py::test_a"})


def test_full_failure_report_survives_optional_git_errors(tmp_path: Path, monkeypatch: Any) -> None:
    from scripts import f48_backup as backup
    from scripts import f48_delivery as delivery
    from scripts import f48_run as run

    root, engineering = tmp_path / "run", tmp_path / "engineering"
    root.mkdir()
    engineering.mkdir()
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports/01_FIXTURE_REPORT.md").write_text("fixture", encoding="utf-8")
    (root / "input_manifest.json").write_text(json.dumps({"model_sources": {}}), encoding="utf-8")
    monkeypatch.setattr(run, "RUN_ROOT", root)
    monkeypatch.setattr(run, "ENGINEERING", engineering)
    monkeypatch.setattr(run, "WORKSPACE", tmp_path)
    (engineering / "quota_observations").mkdir()
    (engineering / "quota_observations/test.json").write_text(
        json.dumps(
            {
                "source": "codex_get_usage_limits",
                "weekly_used_percent": 7,
                "api_evidence": {"accountId": "LOCAL_ONLY_ACCOUNT_MARKER"},
            }
        ),
        encoding="utf-8",
    )

    (root / "budget.json").write_text(
        json.dumps(
            {
                "fits": True,
                "quota_observation": {
                    "source": "codex_get_usage_limits",
                    "weekly_used_percent": 7,
                    "api_evidence": {"accountId": "LOCAL_ONLY_BUDGET_ACCOUNT_MARKER"},
                },
            }
        ),
        encoding="utf-8",
    )

    def fail(*args: Any, **kwargs: Any) -> Any:
        assert (root / "report_receipt.json").exists()
        raise OSError("injected optional Git failure")

    monkeypatch.setattr(delivery, "registered_diagnostics", fail)
    monkeypatch.setattr(backup, "terminal_report", fail)
    result = run.report("synthetic R2 failure")
    assert result["result"] == "INCOMPLETE" and not result["safe_to_sleep"]
    assert Path(result["report"]).is_file()
    saved_report = Path(result["report"]).read_text(encoding="utf-8")
    assert "LOCAL_ONLY_ACCOUNT_MARKER" not in saved_report
    assert "LOCAL_ONLY_BUDGET_ACCOUNT_MARKER" not in saved_report
    assert '"local_raw_budget_sha256"' in saved_report
    assert (engineering / "delivery/minimal_content_receipt.json").exists()
    assert (engineering / "delivery/diagnostics_unavailable.json").exists()
    assert (engineering / "delivery/backup_unavailable.json").exists()
    assert run.postcheck()["status"] == "CONTENT_VERIFIED_PENDING_EXIT"


def test_short_acceptance_path_guard(tmp_path: Path, monkeypatch: Any) -> None:
    from scripts import f48_paths

    # Use the new-tree basetemp ancestor; adding another full test-name directory
    # here would correctly fail the production length guard before this assertion.
    monkeypatch.setattr(f48_paths, "WORKSPACE", tmp_path.parents[2])
    proof = f48_paths.preflight("R1")
    assert proof["journal_temp_length"] < 260
    Path(proof["basetemp"]).mkdir()
    with pytest.raises(FileExistsError):
        f48_paths.preflight("R1")
    Path(proof["basetemp"]).rmdir()
    monkeypatch.setattr(f48_paths, "WORKSPACE", tmp_path / ("x" * 200))
    with pytest.raises(ValueError, match="exceeds"):
        f48_paths.preflight("R2")
