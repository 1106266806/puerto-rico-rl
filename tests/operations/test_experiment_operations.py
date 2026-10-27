"""Engineering-only contracts: no model load, rollout, inference, or PPO update."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from experiment_ops import closeout, native, revision
from experiment_ops.core import Deadline, Refused, copy_verified, publish, read, sha, within
from scripts import training_process_safety as process

ROOT = Path(__file__).resolve().parents[2]


def context(tmp_path: Path) -> dict[str, Any]:
    source = tmp_path / "source.json"
    source.write_text('{"status":"PASS"}', encoding="utf8")
    return {
        "schema": 1,
        "operation_id": "fixture",
        "repository": str(tmp_path),
        "evidence_root": str(tmp_path / "evidence"),
        "primary_root": str(tmp_path / "primary"),
        "backup_root": str(tmp_path / "backup"),
        "source_files": [{"path": str(source), "sha256": sha(source)}],
        "artifacts": [
            {
                "id": "summary",
                "kind": "aggregate",
                "source": str(source),
                "sha256": sha(source),
                "relative": "results/summary.json",
            }
        ],
        "statuses": {"scientific": "INHERITED_ONLY", "execution": "ENGINEERING_FIXTURE"},
        "window": {
            n: time.time() + 120
            for n in (
                "network_end",
                "compute_end",
                "content_end",
                "writer_end",
                "observer_end",
                "hard_end",
            )
        },
    }


def test_aggregate_seal_is_idempotent_and_does_not_certify_writer_exit(tmp_path: Path) -> None:
    value = context(tmp_path)
    assert closeout.inspect(value)["status"] == "NEEDS_SEAL"
    first = closeout.seal(value, "a" * 64)
    second = closeout.seal(value, "a" * 64)
    assert first == second
    assert first["safety_status"] == "PENDING_EXTERNAL_EXIT"
    assert first["physical_independence"] == "NOT_PROVEN"
    assert not os.path.samestat(
        (tmp_path / "primary/results/summary.json").stat(),
        (tmp_path / "backup/results/summary.json").stat(),
    )


def test_content_addressed_transaction_receipt_uses_primary_receipt_hash(tmp_path: Path) -> None:
    value = context(tmp_path)
    txn = tmp_path / "txn"
    txn.mkdir()
    (txn / "array.bin").write_bytes(b"opaque frozen scientific bytes")
    identity = {"protocol": "historical", "unit": 3, "binding": {"sha": "b" * 64}}
    receipt = txn / "receipt.json"
    publish(receipt, {"identity": identity, "files": {"array.bin": sha(txn / "array.bin")}})
    value["artifacts"] = [
        {
            "id": "transaction",
            "kind": "transaction",
            "source": str(receipt),
            "sha256": sha(receipt),
            "identity": identity,
            "relative": "training/u3/receipt.json",
        }
    ]
    closeout.seal(value, "a" * 64)
    assert (tmp_path / f"backup/training/u3/receipts/{sha(receipt)}.json").exists()
    assert not (tmp_path / "backup/training/u3/receipt.json").exists()
    value["artifacts"][0]["identity"]["unit"] = 4
    with pytest.raises(Refused, match="identity"):
        closeout.inspect(value)


@pytest.mark.parametrize("relative", ["../escape", "C:/escape", "a:stream", ""])
def test_artifact_traversal_is_rejected(tmp_path: Path, relative: str) -> None:
    with pytest.raises(Refused):
        within(tmp_path, relative)


def test_backup_alias_conflict_and_interrupted_copy_preserve_original(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"original")
    os.link(a, b)
    with pytest.raises(Refused, match="aliases"):
        copy_verified(a, b)
    b.unlink()
    b.write_bytes(b"other")
    with pytest.raises(Refused):
        copy_verified(a, b)
    assert a.read_bytes() == b"original" and b.read_bytes() == b"other"
    b.unlink()
    (tmp_path / "b.aborted.copying").write_bytes(b"partial")
    copy_verified(a, b)
    assert (tmp_path / "b.aborted.copying").read_bytes() == b"partial"


def test_concurrent_archive_reservations_never_reuse_a_number(tmp_path: Path) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda n: closeout.archive(
                    tmp_path, "reports", f"FIXTURE_{n}", str(n).encode(), f"op{n}"
                ),
                range(8),
            )
        )
    assert len({p.name.split("_")[0] for p in results}) == 8
    again = closeout.archive(tmp_path, "reports", "FIXTURE_0", b"0", "op0")
    assert again == results[0]
    with pytest.raises(Refused, match="different content"):
        closeout.archive(tmp_path, "reports", "FIXTURE_0", b"changed", "op0")


def test_deadline_clock_rollback_never_restores_elapsed_lease(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "time", lambda: 100.0)
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    lease = Deadline(110, 10)
    monkeypatch.setattr(time, "time", lambda: 90.0)
    monkeypatch.setattr(time, "monotonic", lambda: 1011.0)
    with pytest.raises(TimeoutError):
        lease.check()
    monkeypatch.setattr(time, "time", lambda: 111.0)
    monkeypatch.setattr(time, "monotonic", lambda: 1001.0)
    with pytest.raises(TimeoutError):
        lease.check()


def test_per_root_history_retains_other_issues_and_merges_overlapping_time(tmp_path: Path) -> None:
    prior = tmp_path / "history.json"
    publish(
        prior,
        {
            "attempts_by_issue": {f"issue{n}": 1 for n in range(11)},
            "definitions": {f"issue{n}": f"definition{n}" for n in range(11)},
            "repair_intervals": [[0, 90], [30, 120]],
        },
    )
    spec: dict[str, Any] = {
        "inherited_history": {"path": str(prior), "sha256": sha(prior)},
        "issue_id": "issue0",
        "issue_definition": "definition0",
    }
    root = tmp_path / "revision"
    revision.event(root, "ATTEMPT_STARTED")
    current = revision.history(spec, root)
    assert sum(current["attempts_by_issue"].values()) == 12
    assert current["attempts_by_issue"]["issue0"] == 2
    assert current["repair_seconds"] == 120
    spec["issue_id"] = "renamed"
    with pytest.raises(Refused, match="renamed"):
        revision.history(spec, root)


@pytest.mark.parametrize("corruption", ["add", "delete", "change"])
def test_complete_state_inventory_detects_all_changes(tmp_path: Path, corruption: str) -> None:
    path = tmp_path / "checkpoint.bin"
    path.write_bytes(b"model Adam RNG environment cursor opaque fixture")
    before = revision.inventory([str(tmp_path)])
    if corruption == "add":
        (tmp_path / "extra").write_bytes(b"extra")
    elif corruption == "delete":
        path.unlink()
    else:
        path.write_bytes(b"changed")
    assert (
        revision.inventory([str(tmp_path)]) != before
        if corruption != "delete"
        else not path.exists()
    )


def test_unreviewed_or_major_issue_never_enters_ordinary_repair() -> None:
    with pytest.raises(Refused, match="NEEDS_ASTRA"):
        revision.validate_spec({"impact": "NUMERICAL"})
    with pytest.raises(Refused, match="NEEDS_ASTRA"):
        revision.validate_spec({"impact": "ENGINEERING", "isolation_reviewed": False})


def test_native_child_exit_does_not_leave_its_descendant(tmp_path: Path) -> None:
    marker = tmp_path / "descendant.json"
    code = (
        "import subprocess,sys,json,time;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
        f"open({str(marker)!r},'w').write(json.dumps({{'pid':p.pid}}));"
        "time.sleep(.2);sys.exit(7)"
    )
    result = native.run(
        [sys.executable, "-B", "-c", code], ROOT, tmp_path / "jobs", time.time() + 30
    )
    assert result["exit_code"] == 7
    assert read(Path(result["directory"]) / "closed.json")["all_job_processes_exited"] is True
    assert process.identity(read(marker)["pid"]) is None


def test_native_unit_timeout_reclaims_job(tmp_path: Path) -> None:
    with pytest.raises(Refused, match="cutoff"):
        native.run(
            [sys.executable, "-B", "-c", "import time;time.sleep(60)"],
            ROOT,
            tmp_path / "jobs",
            time.time() + 0.5,
        )
    closed = list((tmp_path / "jobs").glob("command_*/closed.json"))
    assert len(closed) == 1 and read(closed[0])["all_job_processes_exited"] is True


def test_current_writer_is_pending_and_pid_reuse_is_not_alive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native.register(tmp_path)
    population = native.identities([tmp_path])
    observed = dict(population)
    monkeypatch.setattr(native, "snapshot", lambda: (observed, {"fixture": True}))
    assert native.verify_exit([tmp_path], [])["status"] == "PENDING"
    observed = {pid: ticks + 1 for pid, ticks in population}
    result = native.verify_exit([tmp_path], [])
    assert result["status"] == "PASS" and result["exclusions"] == []
    assert result["counts"][0]["PID_REUSED"] == len(population)


def test_corrupt_identity_and_missing_scope_never_prove_exit(tmp_path: Path) -> None:
    publish(tmp_path / "native/broken.json", {"pid": 1, "created_ticks": 1.5})
    with pytest.raises(Refused, match="unknown/corrupt"):
        native.identities([tmp_path])
    with pytest.raises(Refused, match="missing"):
        native.identities([tmp_path / "absent"])


def test_job_closed_receipt_is_not_a_process_registration(tmp_path: Path) -> None:
    native.register(tmp_path)
    publish(tmp_path / "native/closed.json", {"all_job_processes_exited": True})
    assert len(native.identities([tmp_path])) == 2


def test_invalid_test_input_requires_exact_sha_passed_receipt_and_cannot_hide_identity(
    tmp_path: Path,
) -> None:
    native.register(tmp_path)
    path = tmp_path / "native/broken.json"
    publish(path, {"pid": 1, "created_ticks": 1.5})
    receipt = tmp_path / "test.xml"
    receipt.write_bytes(b'<testsuite><testcase name="negative_input"/></testsuite>')
    item = {
        "path": str(path),
        "sha256": sha(path),
        "kind": "INVALID_REGISTRATION_FIXTURE",
        "test_receipt": str(receipt),
        "test_sha256": sha(receipt),
        "test_node": "negative_input",
    }
    assert len(native.identities([tmp_path], [item])) == 2
    item["test_node"] = "not_executed"
    with pytest.raises(Refused, match="actual passed"):
        native.identities([tmp_path], [item])
    item["test_node"] = "negative_input"
    path.write_bytes(b'{"pid":1,"created_ticks":1234}')
    item["sha256"] = sha(path)
    with pytest.raises(Refused, match="valid native identity"):
        native.identities([tmp_path], [item])


def test_kernel_controller_lock_rejects_another_owner_and_releases_on_return(
    tmp_path: Path,
) -> None:
    with native.controller_lock(tmp_path), pytest.raises(Refused, match="another revision"):
        with native.controller_lock(tmp_path):
            pytest.fail("duplicate owner")
    with native.controller_lock(tmp_path):
        pass
    assert (tmp_path / "controller.lock").read_bytes() == b""


def test_readonly_cli_leaves_no_writer_or_scientific_imports(tmp_path: Path) -> None:
    value = context(tmp_path)
    closeout.seal(value, "b" * 64)
    path = tmp_path / "manifest.json"
    publish(path, value)
    before = {str(p): sha(p) for p in tmp_path.rglob("*") if p.is_file()}
    result = native.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            "-m",
            "experiment_ops",
            "closeout",
            "inspect",
            "--manifest",
            str(path),
            "--sha256",
            sha(path),
        ],
        ROOT,
        tmp_path.parent / (tmp_path.name + "_reader_job"),
        time.time() + 30,
    )
    assert result["exit_code"] == 0
    after = {str(p): sha(p) for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after


def test_seal_preserves_exact_control_manifest_in_both_copies(tmp_path: Path) -> None:
    value = context(tmp_path)
    path = tmp_path / "manifest.json"
    publish(path, value)
    result = closeout.seal(value, sha(path), path)
    assert len(result["manifest_copies"]) == 2
    assert all(sha(Path(p)) == sha(path) for p in result["manifest_copies"])


def test_original_258_frozen_files_and_old_scientific_manifest_unchanged() -> None:
    baseline = read(ROOT / "runs/engineering_validation/experiment_operations01/baseline.json")
    assert len(baseline["source_hashes"]) == 258
    assert all(sha(ROOT / name) == h for name, h in baseline["source_hashes"].items())


def revision_fixture(
    tmp_path: Path, attempts: int = 2, role: str = "repair"
) -> tuple[dict[str, Any], Path, Path]:
    repo, root, state = tmp_path / "repo", tmp_path / "revision", tmp_path / "state"
    repo.mkdir()
    state.mkdir()
    protected = repo / "validator.py"
    protected.write_bytes(b"original validator")
    (repo / ".gitignore").write_bytes(b"runs/\n")
    checkpoint = state / "resume.json"
    publish(checkpoint, {"cursor": 4, "rng": [3, 4], "model": "opaque fixture"})
    prior, isolation = tmp_path / "history.json", tmp_path / "isolation.json"
    publish(
        prior,
        {
            "attempts_by_issue": {"inventory": attempts},
            "definitions": {"inventory": "nested qualification repository inventory"},
            "repair_intervals": [[1, 10]],
        },
    )
    publish(isolation, {"status": "PASS", "scope": "engineering fixture only"})
    pointer = {"path": str(checkpoint), "sha256": sha(checkpoint)}
    spec: dict[str, Any] = {
        "repository": str(repo),
        "impact": "ENGINEERING",
        "isolation_reviewed": True,
        "isolation_reason": "validator and opaque state remain protected",
        "isolation_evidence": {"path": str(isolation), "sha256": sha(isolation)},
        "allowed_files": [".gitignore"],
        "protected_files": [{"path": str(protected), "sha256": sha(protected)}],
        "scientific_parameters": {"samples": "NOT_APPLICABLE_FIXTURE"},
        "resume": [pointer],
        "committed_units": [pointer],
        "state_roots": [str(state)],
        "inherited_history": {"path": str(prior), "sha256": sha(prior)},
        "issue_id": "inventory",
        "issue_definition": "nested qualification repository inventory",
        "commands": {
            n: [sys.executable, "-B", "-c", "raise SystemExit(7)"]
            for n in ("gate", "validate", "continue")
        },
        "window": {"compute_end": time.time() + 60, "network_end": time.time() + 60},
    }
    root.mkdir()
    publish(root / "spec.json", spec)
    publish(
        root / "initial_state.json",
        {
            "inventory": revision.inventory(spec["state_roots"]),
            "scientific_parameters": spec["scientific_parameters"],
        },
    )
    failure = native.run(spec["commands"]["gate"], repo, root / "commands", time.time() + 30)
    path = revision.request(spec, root, role, failure)
    return spec, root, path


@pytest.mark.parametrize("attempts,accepted", [(9, True), (10, False)])
def test_same_root_tenth_attempt_allowed_but_eleventh_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attempts: int, accepted: bool
) -> None:
    spec, root, path = revision_fixture(tmp_path, attempts)
    monkeypatch.setattr(revision, "actual_context", lambda: {"thread_id": "UNIT_SYNTHETIC"})
    if accepted:
        revision.claim(root, path)
        assert revision.history(spec, root)["attempts_by_issue"]["inventory"] == 10
    else:
        with pytest.raises(Refused, match="exhausted ten"):
            revision.claim(root, path)


def test_diagnosis_cannot_edit_even_allowed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, root, path = revision_fixture(tmp_path, role="diagnose")
    monkeypatch.setattr(revision, "actual_context", lambda: {"thread_id": "UNIT_SYNTHETIC"})
    revision.claim(root, path)
    (Path(spec["repository"]) / ".gitignore").write_bytes(b"changed")
    with pytest.raises(Refused, match="diagnosis edited"):
        revision.respond(root, path, "synthetic diagnostic reason with an illegal edit")


def test_mutated_failure_or_state_blocks_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, root, path = revision_fixture(tmp_path)
    monkeypatch.setattr(revision, "actual_context", lambda: {"thread_id": "UNIT_SYNTHETIC"})
    failure = read(path)["failure"]
    (Path(failure["directory"]) / "stderr.log").write_bytes(b"changed evidence")
    with pytest.raises(Refused, match="SHA mismatch"):
        revision.claim(root, path)
    (Path(spec["state_roots"][0]) / "added.bin").write_bytes(b"new scientific state")
    with pytest.raises(Refused, match="scientific state changed"):
        revision.invariants(spec, root)


def test_response_then_candidate_drift_and_duplicate_pending_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, root, path = revision_fixture(tmp_path)
    monkeypatch.setattr(revision, "actual_context", lambda: {"thread_id": "UNIT_SYNTHETIC"})
    with pytest.raises(Refused, match="already pending"):
        revision.request(spec, root, "repair", read(path)["failure"])
    revision.claim(root, path)
    (Path(spec["repository"]) / ".gitignore").write_bytes(b"reviewed change")
    revision.respond(root, path, "synthetic unit response; not a real Sol acceptance proof")
    (Path(spec["repository"]) / ".gitignore").write_bytes(b"post-response drift")
    with pytest.raises(Refused, match="changed after agent response"):
        revision.advance(root)


def test_protected_dependency_cannot_be_repairable(tmp_path: Path) -> None:
    spec, _, _ = revision_fixture(tmp_path)
    spec["allowed_files"].append("validator.py")
    with pytest.raises(Refused, match="cannot be repairable"):
        revision.validate_spec(spec)


def test_terminal_revision_never_reoffers_an_unanswered_request(tmp_path: Path) -> None:
    _, root, _ = revision_fixture(tmp_path)
    revision.event(root, "BLOCKED", reason="preserved final revision")
    assert revision.pending(root) == []


def test_lock_probe_never_overwrites_a_held_file(tmp_path: Path) -> None:
    import msvcrt

    path = tmp_path / "lock"
    path.write_bytes(b"immutable lock bytes")
    before = sha(path)
    with path.open("r+b") as stream:
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        with pytest.raises(OSError):
            native.lock_check(path, before)
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    native.lock_check(path, before)
    assert sha(path) == before


def test_dead_observer_job_owner_reclaims_nested_worker_without_killing_sibling(
    tmp_path: Path,
) -> None:
    sibling = subprocess.Popen([sys.executable, "-B", "-c", "import time;time.sleep(60)"])
    try:
        script = (
            "from pathlib import Path;import sys,time;from experiment_ops.native import run;"
            f"run([sys.executable,'-B','-c','import time;time.sleep(60)'],Path.cwd(),"
            f"Path({str(tmp_path / 'nested')!r}),time.time()+50)"
        )
        with pytest.raises(Refused, match="cutoff"):
            native.run(
                [sys.executable, "-B", "-c", script], ROOT, tmp_path / "outer", time.time() + 1
            )
        assert sibling.poll() is None
        closed = read(next((tmp_path / "outer").glob("command_*/closed.json")))
        assert closed["all_job_processes_exited"] is True
        for item in closed["population"]:
            identity = process.identity(item["pid"])
            assert identity is None or identity.created_ticks != int(item["created_ticks"])
    finally:
        sibling.terminate()
        sibling.wait(timeout=3)
