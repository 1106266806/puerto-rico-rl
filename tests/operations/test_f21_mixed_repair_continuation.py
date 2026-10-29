"""Cross-window identity, duplicate dispatch and repair boundaries."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import Refused, publish
from f21_mixed_repair_continuation import control, protocol, supervision


@pytest.mark.parametrize(
    ("now", "last", "pending", "expected"),
    [
        (100, 100, None, "CURRENT"),
        (1900, 100, 100, "PENDING_RISK"),
        (3700, 100, 100, "SUPERVISION_LOST"),
        (99, 100, None, "CLOCK_ANOMALY"),
        (100, 100, 101, "CLOCK_ANOMALY"),
    ],
)
def test_local_freshness_without_model(
    now: float, last: float, pending: float | None, expected: str
) -> None:
    assert supervision.classify(now, last, pending) == expected


def test_new_cutoff_is_exact_and_old_science_unchanged() -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from f21_mixed_repair.protocol import WINDOW as old

    assert all(protocol.WINDOW[k] == v + 86400 for k, v in old.items())
    assert (
        datetime.fromtimestamp(protocol.WINDOW["hard_end"], ZoneInfo("Asia/Shanghai")).isoformat()
        == "2026-10-30T08:30:00+08:00"
    )


def test_execution_binding_covers_window_roots_and_added_sources() -> None:
    m: dict[str, Any] = {
        k: "x"
        for k in (
            "binding",
            "window_id",
            "window",
            "primary",
            "backup",
            "evidence",
            "execution_sources",
            "parent_manifest",
            "migration",
            "support_repository",
            "inherited_history",
            "inherited_cases",
            "predecessor_request",
            "authorized_at",
        )
    }
    fingerprint = protocol.execution_binding(m)
    for key in m:
        assert protocol.execution_binding(dict(m, **{key: "changed"})) != fingerprint


def test_unit_does_not_start_without_full_lease(monkeypatch: Any) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("dispatch crossed unit reserve")

    monkeypatch.setattr(control, "run", forbidden)
    with pytest.raises(Refused, match="reserve"):
        control.raw_unit({"window": {"compute_end": time.time() + 929}}, Path("m"), "train")


def test_pair_jobs_all_close_before_repair(monkeypatch: Any) -> None:
    completed: list[str] = []
    repaired: list[str] = []

    def run(m: Any, path: Any, kind: str, *args: str) -> dict[str, Any]:
        completed.append(kind)
        return {"exit_code": 2 if kind == "failed" else 0}

    def recover(m: Any, path: Any, kind: str, args: Any, result: Any) -> None:
        assert set(completed) == {"failed", "healthy"}
        repaired.append(kind)

    monkeypatch.setattr(control, "raw_unit", run)
    monkeypatch.setattr(control, "recover_transport", recover)
    control.batch({"domain": "main"}, Path("m"), [("failed", []), ("healthy", [])])
    assert repaired == ["failed"]


@pytest.mark.parametrize("phase", [None, "SCIENCE", "UNKNOWN"])
def test_scientific_or_unknown_failure_never_enters_support_repair(
    tmp_path: Path, phase: str | None
) -> None:
    publish(tmp_path / "closed.json", {"all_job_processes_exited": True})
    publish(tmp_path / "stdout.log", {"phase": phase, "issue": "startup_argv"})
    with pytest.raises(Refused, match="NEEDS_ASTRA"):
        control.recover_transport({}, Path("m"), "train", [], {"directory": str(tmp_path)})


def test_unclosed_job_cannot_enter_repair(tmp_path: Path) -> None:
    publish(tmp_path / "closed.json", {"all_job_processes_exited": False})
    publish(tmp_path / "stdout.log", {"phase": "SUPPORT_GATE", "issue": "startup_argv"})
    with pytest.raises(Refused, match="NEEDS_ASTRA"):
        control.recover_transport({}, Path("m"), "train", [], {"directory": str(tmp_path)})


def test_pending_scan_reads_real_responses_not_old_status(tmp_path: Path) -> None:
    from f21_mixed_repair_continuation.__main__ import status

    publish(tmp_path / "repairs/a/requests/0000/request.json", {"role": "diagnose"})
    publish(tmp_path / "repairs/a/requests/0001/request.json", {"role": "repair"})
    publish(tmp_path / "repairs/a/requests/0000/response.json", {"actual": True})
    m = {"evidence": str(tmp_path), "domain": "qualification"}
    result = status(m)
    assert len(result["pending"]) == 1 and "0001" in result["pending"][0]
