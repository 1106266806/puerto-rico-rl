"""Independent experiment identities, durable commits and crossed inference."""

from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from experiment_ops.core import Deadline, Refused, encoded, publish, sha
from f21_lr_retention import control, statistics, storage
from f21_lr_retention.protocol import (
    SCIENCE,
    WINDOW,
    game_seed,
    load,
    models,
    task_keys,
    training_seed,
)


def manifest(tmp_path: Path) -> dict[str, Any]:
    roots = {name: str(tmp_path / name) for name in ("primary", "backup", "evidence")}
    for root in roots.values():
        Path(root).mkdir()
    return {
        **roots,
        "schema": 1,
        "protocol": "F21_LR_RETENTION_01",
        "domain": "qualification",
        "binding": "a" * 64,
        "repository": str(Path.cwd()),
        "science": copy.deepcopy(SCIENCE),
        "window": WINDOW,
        "source_hashes": {},
        "inputs": {
            "f21.pt": "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349",
            "ppo_config.json": "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437",
        },
    }


def commit_one(m: dict[str, Any], label: str, update: int, previous: str | None) -> Path:
    directory = storage.case(m, label) / "updates" / f"u{update:04}"
    directory.mkdir(parents=True)
    state = directory / "state.pt"
    state.write_bytes(b"opaque checkpoint " + str(update).encode())
    storage.commit(
        m,
        directory,
        {"state.pt": state},
        {
            "case": label,
            "update": update,
            "samples": update * 2048,
            "previous_receipt": previous,
            "state_file": "state.pt",
        },
        Deadline(time.time() + 30),
    )
    return directory


def test_frozen_scientific_budget_and_task_keys() -> None:
    assert SCIENCE["updates"] * SCIENCE["samples_per_update"] * 6 == 6291456
    assert len(task_keys("DEV")) * 4 == 448
    assert len(task_keys("HOLDOUT")) * 4 == 7168
    assert len(models()) == 7
    assert len(set(task_keys("HOLDOUT"))) == 1792


def test_seed_domains_and_pairing_are_explicit() -> None:
    seeds = [training_seed(d, r) for d in ("main", "qualification") for r in range(3)]
    assert len(set(seeds)) == 6
    # At most one new episode per collected sample, including initial vector lanes.
    largest_training_environment_seed = max(seeds) + 1_000_003 * (1048576 + 4)
    assert largest_training_environment_seed < game_seed("DEV", 0)
    assert game_seed("DEV", 7) < game_seed("HOLDOUT", 0) < game_seed("qualification", 0)
    with pytest.raises(Refused):
        game_seed("HOLDOUT", 128)


def test_manifest_refuses_changed_science_and_deadline(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    m["science"]["updates"] = 511
    p = tmp_path / "m.json"
    publish(p, m)
    with pytest.raises(Refused, match="protocol/deadline"):
        load(p, sha(p), verify_sources=False)


def test_manifest_binding_and_root_alias_refused(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    m["backup"] = m["primary"]
    p = tmp_path / "m.json"
    publish(p, m)
    with pytest.raises(Refused):
        load(p, sha(p), verify_sources=False)


def test_content_addressed_commit_and_independent_copies(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    directory = commit_one(m, "s0A", 1, None)
    row = storage.verify(m, directory)
    relative = directory.relative_to(m["primary"])
    receipt = (
        Path(m["backup"]) / relative / "receipts" / (sha(directory / "receipt.json") + ".json")
    )
    assert receipt.read_bytes() == encoded(row)
    assert not (receipt.parent.parent / "receipt.json").exists()
    assert storage.progress(m, "s0A")[0] == 1


def test_wrong_backup_payload_is_never_accepted(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    directory = commit_one(m, "s0A", 1, None)
    mirror = Path(m["backup"]) / directory.relative_to(m["primary"]) / "state.pt"
    mirror.write_bytes(b"wrong checkpoint")
    with pytest.raises(Refused, match="SHA mismatch"):
        storage.progress(m, "s0A")


def test_receipt_chain_rejects_missing_and_recounted_update(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    directory = commit_one(m, "s0A", 1, None)
    commit_one(m, "s0A", 3, sha(directory / "receipt.json"))
    with pytest.raises(Refused, match="discontinuity"):
        storage.progress(m, "s0A")


def test_uncommitted_attempt_does_not_advance_cursor(tmp_path: Path) -> None:
    m = manifest(tmp_path)
    directory = storage.case(m, "s0A") / "updates/u0001/attempts/interrupted"
    directory.mkdir(parents=True)
    (directory / "state.pt").write_bytes(b"not committed")
    assert storage.progress(m, "s0A") == (0, None)
    assert (directory / "state.pt").exists()


def synthetic_rows(*, replicate_gains: tuple[int, int, int] = (1, 1, 1)) -> list[dict[str, Any]]:
    rows = []
    for model, table, index in task_keys("HOLDOUT"):
        for seat in range(4):
            rank = 3
            if model != "F21" and model[2] == "B":
                rank -= replicate_gains[int(model[1])]
            rows.append(
                {
                    "model": model,
                    "table": table,
                    "seed_index": index,
                    "seat": seat,
                    "rank": rank,
                    "joint_first": int(rank == 1),
                    "score_margin": -rank,
                }
            )
    return rows


def test_crossed_bootstrap_and_numeric_audit() -> None:
    result = statistics.summarize(synthetic_rows())
    assert result["method_positive_signal"] is True
    effect = result["effects"]["B_vs_A/rank/strategic"]
    assert effect["gain"] == 1 and effect["ci95"] == [1.0, 1.0]
    assert result["independent_numeric_audit"] is True
    assert result["independent_training_pairs"] == 3


def test_training_seed_variation_is_not_hidden_by_many_games() -> None:
    result = statistics.summarize(synthetic_rows(replicate_gains=(1, -1, 0)))
    effect = result["effects"]["B_vs_A/rank/strategic"]
    assert effect["ci95"][0] < 0 < effect["ci95"][1]
    assert result["gates"]["consistency"] is False
    assert result["method_positive_signal"] is False


@pytest.mark.parametrize("defect", ["duplicate", "missing"])
def test_statistics_refuses_incomplete_or_duplicate_rows(defect: str) -> None:
    rows = synthetic_rows()
    if defect == "duplicate":
        rows[-1] = rows[0]
    else:
        rows.pop()
    with pytest.raises(Refused):
        statistics.summarize(rows)


def test_native_service_deadline_reclaims_real_child(tmp_path: Path, monkeypatch: Any) -> None:
    m = manifest(tmp_path)
    publish(tmp_path / "m.json", m)
    monkeypatch.setattr(
        control, "command", lambda *args: [sys.executable, "-B", "-c", "import time;time.sleep(30)"]
    )
    with pytest.raises(TimeoutError):
        control.envelope(m, tmp_path / "m.json", "test_observer", time.time() + 0.3)
    closed = json.loads(
        (Path(m["evidence"]) / "main/test_observer_envelope/closed.json").read_bytes()
    )
    assert closed["all_job_processes_exited"] is True
    from scripts.training_process_safety import identity

    launch = json.loads(
        (Path(m["evidence"]) / "main/test_observer_envelope/launch.json").read_bytes()
    )
    observed = identity(launch["pid"])
    assert observed is None or observed.created_ticks != int(launch["created_ticks"])


def test_native_controller_lock_refuses_second_owner(tmp_path: Path) -> None:
    from experiment_ops.native import controller_lock

    with controller_lock(tmp_path):
        with pytest.raises(Refused):
            with controller_lock(tmp_path):
                pass


def test_legacy_frozen_science_and_original_prompts_preserved() -> None:
    start = Path("runs/engineering_validation/f21_lr_retention01/starting_state.json")
    if not start.exists():
        pytest.skip("development snapshot only exists in this authorized execution")
    baseline = json.loads(start.read_bytes())
    for group in ("source_hashes", "original_untracked"):
        for name, fingerprint in baseline[group].items():
            assert sha(Path(name)) == fingerprint


@pytest.mark.parametrize("defect", ["extra", "missing", "duplicate"])
def test_final_audit_refuses_any_task_inventory_difference(defect: str) -> None:
    original = sorted(storage.expected_transaction_keys())
    assert len(original) == 4976
    storage.require_exact_transaction_keys(original)
    altered = list(original)
    if defect == "extra":
        altered.append("training/unregistered/updates/u0001/receipt.json")
    elif defect == "missing":
        altered.pop()
    else:
        altered[-1] = altered[0]
    with pytest.raises(Refused, match="inventory differs"):
        storage.require_exact_transaction_keys(altered)
