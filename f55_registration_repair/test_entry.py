"""Real child-process qualification of the separately authorized continuation entry."""

from __future__ import annotations

import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from scripts import training_process_safety as native
from scripts.f55_context import read
from scripts.f55_native import exit_population
from scripts.f55_protocol import env, publish, sha
from scripts.training_runtime_safety import ProcessIdentity

from f55_registration_repair import policy


def wait(path: Path, seconds: float = 40) -> dict[str, Any]:
    end = time.monotonic() + seconds
    while not path.exists():
        if time.monotonic() >= end:
            raise TimeoutError(f"fixture record absent: {path}")
        time.sleep(0.05)
    return dict(read(path))


def fixture(case: str = "normal", seconds: float = 8) -> tuple[Path, dict[str, str]]:
    root = policy.CONTROL / "development" / ("f_" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    environment = {
        **env(),
        "F55_CONT_FIXTURE": str(root),
        "F55_CONT_CASE": case,
        "F55_CONT_FIXTURE_SECONDS": str(seconds),
    }
    manifest = root / "entry_source.json"
    publish(manifest, dict(files={n: sha(policy.WORKSPACE / n) for n in policy.ENTRY_FILES}))
    environment["F55_CONT_FIXTURE_MANIFEST"] = str(manifest)
    environment["F55_CONT_ENTRY_SHA256"] = sha(manifest)
    from f55_registration_repair.entry import BOOT_LOADER

    bootstrap = policy.WORKSPACE / "f55_registration_repair/bootstrap.py"
    invocation = [
        sys.executable,
        "-B",
        "-c",
        BOOT_LOADER,
        str(bootstrap),
        sha(bootstrap),
        str(manifest),
        sha(manifest),
        "launch",
    ]
    result = subprocess.run(
        invocation,
        cwd=policy.WORKSPACE,
        env=environment,
        capture_output=True,
        timeout=35,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 0, (result.stdout.decode(), result.stderr.decode())
    return root, environment


def finished(root: Path) -> dict[str, Any]:
    proof = wait(root / "external_postcheck_result.json")
    own = read(root / "observer_native.json")
    deadline = time.monotonic() + 10
    while native.identity(own["pid"]) == ProcessIdentity(own["pid"], own["created_ticks"]):
        if time.monotonic() >= deadline:
            raise TimeoutError("fixture observer remained alive")
        time.sleep(0.05)
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (root / "native").glob("*.json")
        for v in [read(p)]
    }
    exact = exit_population(population)
    assert exact["survivors"] == []
    assert proof["status"] == "PASS"
    assert read(root / "driver_external_exit.json")["private_job_all_exited"] is True
    assert not (root / "controller.lock").exists()
    return proof


def test_retained_actual_core_and_full_q1_are_unchanged() -> None:
    policy.verify_base()
    q1 = read(policy.RUN_ROOT / "validation_v1.json")
    assert q1["coverage"]["executed_count"] == 1820
    assert q1["coverage"]["evidence_count"] == 5460
    assert all(
        v["returncode"] == 0 and v["exit_kind"] == "NATIVE_NORMAL_EXIT" for v in q1["results"]
    )
    assert sha(policy.RUN_ROOT / "report_receipt.json") == policy.OLD_RECEIPT_SHA


@pytest.mark.parametrize(
    "offset,accepted", [(0, True), (-0.001, True), (0.001, False), (7200, False)]
)
def test_full_data_envelope_boundary(offset: float, accepted: bool) -> None:
    now = policy.LAUNCH_END + offset
    if not accepted:
        with pytest.raises(TimeoutError):
            policy.schedule(now)
    else:
        value = policy.schedule(now)
        assert value["bank_finish_at"] - now == 7200
        assert value["pilot_finish_at"] - now == 14400
        assert value["cal_finish_at"] - now == 21600
        assert value["cal_finish_at"] <= policy.DATA_END
        assert value["deadline_at"] == 1792974600


def test_budget_matches_original_full_formula_before_old_data_bound() -> None:
    from scripts.f55_protocol import formal_budget

    now = policy.DATA_END - 10800
    args = (now, 1209.3268523216248, 392.45381784439087, 3992.891613006592, 8056.065043449402)
    old = formal_budget(*args)
    new = policy.budget(*args)
    assert all(new[k] == v for k, v in old.items())
    assert new["leases"]["audit"] <= policy.COMPUTE_END


def test_data_admission_lateness_is_at_most_two_hours_and_hard_cutoffs_remain() -> None:
    args = (1209.3268523216248, 392.45381784439087, 3992.891613006592, 8056.065043449402)
    accepted = policy.budget(policy.DATA_END, *args)
    assert accepted["fits"] is True
    assert policy.budget(policy.DATA_END + 0.001, *args)["fits"] is False
    assert policy.DATA_END - accepted["original_data_end"] == 7200
    assert accepted["leases"]["audit"] <= policy.COMPUTE_END
    assert accepted["leases"]["safety"] <= policy.OBSERVER_END
    assert policy.budget(policy.DATA_END, 7200, *args[1:])["fits"] is False


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, 0, "1200"])
def test_unknown_or_invalid_budget_evidence_is_rejected(value: Any) -> None:
    with pytest.raises(ValueError):
        policy.budget(policy.DATA_END, value, 392, 3992, 8056)


def test_api_unknown_permission_staleness_or_forgery_are_rejected() -> None:
    request = dict(requested_at=100, expires_at=200)
    for evidence, observed in [
        (dict(ordinaryUsageAllowed=False), 150),
        (dict(ordinaryUsageAllowed=True), 150),
        (
            dict(
                ordinaryUsageAllowed=True,
                primary=dict(windowDurationMins=10080, usedPercent=40, resetsAt=300),
            ),
            99,
        ),
    ]:
        with pytest.raises(ValueError):
            policy.validate_observation(
                request,
                dict(
                    source="codex_get_usage_limits",
                    observed_at=observed,
                    weekly_used_percent=40,
                    api_evidence=evidence,
                ),
                150,
            )
    valid_engineering = dict(
        source="codex_get_usage_limits",
        observed_at=150,
        weekly_used_percent=80,
        api_evidence=dict(
            ordinaryUsageAllowed=True,
            primary=dict(windowDurationMins=10080, usedPercent=80, resetsAt=300),
        ),
        engineering_only="NOT_REAL_API",
    )
    policy.validate_observation(request, valid_engineering, 150)


def test_extension_literal_and_actual_source_tampering_reject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "scope"
    root.mkdir()
    control = root / "control"
    control.mkdir()
    for name in policy.ENTRY_FILES:
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((policy.WORKSPACE / name).read_bytes())
    qualification = control / "qualification.json"
    publish(qualification, dict(status="PASS", scope="ENGINEERING_NOT_REAL_QUALIFICATION"))
    retained = root / "retained.txt"
    retained.write_text("engineering authority", encoding="utf-8")
    monkeypatch.setattr(policy, "RETAINED_FILES", ("retained.txt",))
    manifest = dict(
        retained_authorities={"retained.txt": sha(retained)},
        core_source_sha256=policy.CORE_SHA,
        files={n: sha(root / n) for n in policy.ENTRY_FILES},
        deadline_at=policy.DEADLINE,
        data_end=policy.DATA_END,
        qualification_sha256=sha(qualification),
    )
    publish(control / "source_manifest.json", manifest)
    monkeypatch.setattr(policy, "WORKSPACE", root)
    monkeypatch.setattr(policy, "CONTROL", control)
    monkeypatch.setenv("F55_CONT_ENTRY_SHA256", sha(control / "source_manifest.json"))
    policy.verify_extension()
    p = root / "f55_registration_repair/entry.py"
    p.write_bytes(p.read_bytes() + b"\n# engineering altered source\n")
    with pytest.raises(ValueError, match="execution source changed"):
        policy.verify_extension()


def test_real_normal_suspended_driver_job_held_handle_and_complete_exit() -> None:
    root, _ = fixture()
    finished(root)
    assert read(root / "driver_external_exit.json")["returncode"] == 0
    binding = read(root / "root_job_binding.json")
    assert binding["assigned_suspended_before_resume"] is True
    assert binding["held_handle_IsProcessInJob"] is True
    assert binding["kill_on_close"] is True
    assert (
        read(root / "commands/fixture/job_assignment.json")["assigned_suspended_before_resume"]
        is True
    )
    assert read(root / "commands/fixture/exit.json")["returncode"] == 0
    assert read(root / "report_receipt.json")["scientific_samples"] == 0


def test_real_child_failure_is_preserved_and_entire_job_exits() -> None:
    root, _ = fixture("failure")
    finished(root)
    assert read(root / "driver_external_exit.json")["returncode"] == 1
    assert read(root / "commands/fixture/exit.json")["returncode"] == 7
    assert (root / "driver_failure.json").exists()
    assert read(root / "delivery/minimal_failure.json")["safe_to_sleep"] is False


def test_real_native_deadline_reaps_hung_child_without_retry() -> None:
    root, _ = fixture("hang", 1.5)
    finished(root)
    assert read(root / "driver_external_exit.json")["returncode"] == 1
    assert len(list((root / "commands").iterdir())) == 1
    assert read(root / "driver_failure.json")["error_type"] in {"TimeoutError", "RuntimeError"}


def test_real_foreign_supervisor_identity_fails_closed() -> None:
    root, _ = fixture("foreign")
    finished(root)
    assert read(root / "driver_external_exit.json")["returncode"] == 1
    assert "supervisor" in read(root / "driver_failure.json")["error"]
    assert (root / "original_guardian_native.json").exists()


def test_real_observer_death_closes_private_job_and_all_descendants() -> None:
    root, _ = fixture("hang", 15)
    observer = wait(root / "observer_native.json")
    wait(root / "commands/fixture/launch.json")
    native.terminate(ProcessIdentity(observer["pid"], observer["created_ticks"]), time.time() + 5)
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (root / "native").glob("*.json")
        for v in [read(p)]
    }
    deadline = time.monotonic() + 8
    while any(native.identity(p.pid) == p for p in population):
        if time.monotonic() >= deadline:
            raise TimeoutError("private Job did not reap after observer death")
        time.sleep(0.05)
    exit_population(population)
    lock = root / "controller.lock"
    if lock.exists():
        original = read(lock)
        assert original["pid"] == read(root / "driver_native.json")["pid"]
        publish(
            root / "externally_reaped_fixture_lock.json",
            dict(original=original, proof="FULL_NATIVE_EXIT"),
        )
        lock.unlink()


def test_real_duplicate_launch_preserves_first_claim_and_refuses_restart() -> None:
    root, environment = fixture()
    finished(root)
    claim_sha = sha(root / "launch_claim.json")
    from f55_registration_repair.entry import BOOT_LOADER

    manifest = Path(environment["F55_CONT_FIXTURE_MANIFEST"])
    bootstrap = policy.WORKSPACE / "f55_registration_repair/bootstrap.py"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            BOOT_LOADER,
            str(bootstrap),
            sha(bootstrap),
            str(manifest),
            sha(manifest),
            "launch",
        ],
        cwd=policy.WORKSPACE,
        env=environment,
        capture_output=True,
        timeout=35,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode != 0
    assert sha(root / "launch_claim.json") == claim_sha
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (root / "native").glob("*.json")
        for v in [read(p)]
    }
    exit_population(population)


def test_real_bootstrap_literal_mismatch_rejects_before_entry_execution() -> None:
    from f55_registration_repair.entry import BOOT_LOADER

    bootstrap = policy.WORKSPACE / "f55_registration_repair/bootstrap.py"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            BOOT_LOADER,
            str(bootstrap),
            "0" * 64,
            "not_a_manifest",
            "0" * 64,
            "launch",
        ],
        cwd=policy.WORKSPACE,
        env=env(),
        capture_output=True,
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 78
