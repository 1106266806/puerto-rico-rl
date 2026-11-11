"""A disk repair cannot alter the original experiment or bypass evidence."""

from __future__ import annotations

import json
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from experiment_ops.core import Refused, sha
from scripts import e6_advice_selection_resume as resume


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n", encoding="utf8")
    return path


@pytest.fixture
def area(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    evidence = root / "runs/engineering_validation"
    scope = root / "logs"
    library = root / "torch/lib"
    for path in (evidence, scope, library):
        path.mkdir(parents=True)
    monkeypatch.setattr(resume.ops, "ROOT", root)
    monkeypatch.setattr(resume, "EVIDENCE_ROOT", evidence)
    monkeypatch.setattr(resume, "ALLOWED_SCOPES", (scope, library))
    monkeypatch.setattr(resume, "LIBRARY_SCOPE", library)
    return SimpleNamespace(root=root, evidence=evidence, scope=scope, library=library)


def prefix_proof(area):
    source = area.evidence / "prefix_audit.py"
    source.write_text("# Archived read-only comparison source\n", encoding="utf8")
    result = dict(
        status="PASS",
        manifest=resume.MANIFEST,
        failed_cursor=[264, 0],
        collection_games=384,
        complete_label_pairs=528,
        complete_source_games=264,
        committed_branches=1057,
        budget_counts=resume.EXPECTED_BUDGET,
        orphan_payloads=[],
        temporary_files=[],
        missing_branch="E",
        remaining_nominal_branches=479,
        nominal_total_after_resume=1537,
        reusable_branch=dict(sha256=resume.PARTIAL_SHA, terminal_verified=True),
        exit_proof=dict(
            status="PASS", survivors=[], unknown=[], locks_verified=3, snapshots=[{}, {}]
        ),
    )
    stdout = write_json(area.evidence / "prefix_stdout.txt", result)
    proof = dict(
        schema="independent-label-prefix-audit-v1",
        status="PASS",
        task=resume.original.TASK,
        manifest=resume.MANIFEST,
        failed_unit=resume.FAILED_UNIT,
        scientific_dispatches=0,
        model_fits=0,
        policy_calls=0,
        new_games=0,
        optimizer_updates=0,
        source_modified=False,
        execution=dict(exit_code=0, OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1, MKL_NUM_THREADS=1),
        archive=dict(
            source=str(source),
            source_sha256=sha(source),
            stdout=str(stdout),
            stdout_sha256=sha(stdout),
        ),
        result=result,
    )
    return write_json(area.evidence / "prefix.json", proof)


def environment_proof(area):
    output = dict(
        device="cpu",
        threads=1,
        finite=True,
        torch_version="fixture",
        numpy_version="fixture",
        result=[[19, 22], [43, 50]],
        expected=[[19, 22], [43, 50]],
    )
    stdout = write_json(area.evidence / "environment_stdout.txt", output)
    source = area.evidence / "environment.py"
    source.write_text("# archived fixture source\n", encoding="utf8")
    stderr = area.evidence / "environment_stderr.txt"
    stderr.write_bytes(b"")
    proof = dict(
        schema="e6-compressed-cpu-environment-check-v1",
        task=resume.original.TASK,
        manifest=resume.MANIFEST,
        status="PASS",
        exit_code=0,
        policy_calls=0,
        optimizer_updates=0,
        threads=1,
        stdout=resume.pin(stdout),
        source=resume.pin(source),
        stderr=resume.pin(stderr),
        actual=output,
    )
    return write_json(area.evidence / "environment.json", proof)


def operation(area, *, mode="NTFS", records=None):
    target = (area.library if mode == "EXE:LZX" else area.scope) / "immutable.log"
    target.write_bytes(b"identical logical bytes\n")
    if records is None:
        first = dict(
            Phase="BEGIN",
            Path=str(target),
            Bytes=target.stat().st_size,
            Sha=sha(target).upper(),
            Free=resume.FLOOR + 16 * 2**20,
        )
        last = first | dict(Phase="END", Exit=0)
        if mode == "EXE:LZX":
            first["Mode"] = last["Mode"] = mode
        records = [first, last]
    path = area.evidence / "compression.jsonl"
    path.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf8")
    return dict(path=str(path), sha256=sha(path), mode=mode, files=1), target


def compression_proof(area):
    operation_row, target = operation(area)
    environment = environment_proof(area)
    builder = area.evidence / "compression_builder.py"
    builder.write_text("# archived fixture builder\n", encoding="utf8")
    proof = dict(
        schema="e6-transparent-compression-proof-v1",
        task=resume.original.TASK,
        manifest=resume.MANIFEST,
        failed_unit=resume.FAILED_UNIT,
        status="PASS",
        scientific_dispatches=0,
        disk_floor_bytes=resume.FLOOR,
        source_freeze=resume.FREEZE,
        scientific_sources_byte_identical=True,
        scientific_payloads_deleted=0,
        scientific_payloads_moved=0,
        scientific_payload_encodings_changed=0,
        budget=resume.EXPECTED_BUDGET,
        free_before=resume.FLOOR + 2**20,
        free_after=resume.REGISTRATION_FREE + 2**20,
        scopes=[str(area.scope)],
        operations=[operation_row],
        environment_check=resume.pin(environment),
        builder=resume.pin(builder),
        target_files=1,
        minimum_d_free=resume.FLOOR + 16 * 2**20,
    )
    return write_json(area.evidence / "compression.json", proof), target


def test_prefix_requires_matching_actual_stdout_source_and_exact_cursor(area):
    path = prefix_proof(area)
    refs = resume.prefix_evidence(path)
    assert set(refs) == {"proof", "source", "stdout"}
    proof = json.loads(path.read_text("utf8"))
    proof["result"]["complete_label_pairs"] = 527
    write_json(path, proof)
    with pytest.raises(ValueError, match="exact stopped cursor"):
        resume.prefix_evidence(path)
    path = prefix_proof(area)
    source = Path(json.loads(path.read_text("utf8"))["archive"]["source"])
    source.write_text("changed source", encoding="utf8")
    with pytest.raises(Refused, match="SHA mismatch"):
        resume.prefix_evidence(path)


def test_evidence_paths_cannot_escape_even_with_a_valid_hash(area):
    outside = area.root / "outside.json"
    outside.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="escapes"):
        resume.pinned(dict(path=str(outside), sha256=sha(outside)))
    with pytest.raises(ValueError, match="explicit path and SHA"):
        resume.pinned(dict(status=True))


def test_compression_reads_every_before_after_pair_and_current_bytes(area):
    path, target = compression_proof(area)
    result = resume.compression_evidence(path)
    assert result["operations"][0]["files"] == 1
    target.write_bytes(b"unexpected logical byte change")
    with pytest.raises(Refused, match="SHA mismatch"):
        resume.compression_evidence(path)


@pytest.mark.parametrize(
    "mutation", ["missing_end", "sha", "exit", "floor", "outside", "temporary", "count", "phase"]
)
def test_incomplete_or_unsafe_compression_cannot_be_registered(area, mutation):
    op, target = operation(area)
    rows = [json.loads(line) for line in Path(op["path"]).read_text("utf8").splitlines()]
    if mutation == "missing_end":
        rows.pop()
    elif mutation == "sha":
        rows[1]["Sha"] = "a" * 64
    elif mutation == "exit":
        rows[1]["Exit"] = 1
    elif mutation == "floor":
        rows[1]["Free"] = resume.FLOOR - 1
    elif mutation == "outside":
        rows[0]["Path"] = rows[1]["Path"] = str(area.root / "outside.bin")
    elif mutation == "temporary":
        rows[0]["Free"] = resume.FLOOR + target.stat().st_size
    elif mutation == "phase":
        rows[1]["Phase"] = "PASS"
    path = Path(op["path"])
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
    op["sha256"] = sha(path)
    if mutation == "count":
        op["files"] = 2
    with pytest.raises((ValueError, Refused)):
        resume.compression_log(op, [area.scope], current=True)


def test_lzx_library_mode_and_missing_timestamps_are_explicitly_supported(area):
    op, target = operation(area, mode="EXE:LZX")
    result = resume.compression_log(op, [area.library], current=True)
    assert result["targets"] == [str(target.resolve())]
    rows = [json.loads(line) for line in Path(op["path"]).read_text("utf8").splitlines()]
    for row in rows:
        row.pop("Mode")
    op, _ = operation(area, mode="NTFS", records=rows)
    with pytest.raises(ValueError, match="separately registered mode"):
        resume.compression_log(op, [area.library], current=True)


def test_environment_proof_requires_real_known_matrix_result(area):
    path = environment_proof(area)
    assert resume.environment_evidence(resume.pin(path))["proof"] == resume.pin(path)
    row = json.loads(path.read_text("utf8"))
    stdout = Path(row["stdout"]["path"])
    result = json.loads(stdout.read_text("utf8"))
    result["result"] = [[1, 2], [3, 4]]
    write_json(stdout, result)
    row["stdout"] = resume.pin(stdout)
    write_json(path, row)
    with pytest.raises(ValueError, match="real successful"):
        resume.environment_evidence(resume.pin(path))


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_freeze", "wrong"),
        ("disk_floor_bytes", 29 * 2**30),
        ("manifest", "wrong"),
        ("status", True),
        ("free_after", 31 * 2**30 - 1),
    ],
)
def test_compression_proof_cannot_change_identity_or_lower_headroom(area, field, value):
    path, _ = compression_proof(area)
    proof = json.loads(path.read_text("utf8"))
    proof[field] = value
    write_json(path, proof)
    with pytest.raises(ValueError, match="original physical repair"):
        resume.compression_evidence(path)


def test_committed_sources_pin_new_test_and_authorization_together(area, monkeypatch):
    for name in (resume.SOURCE, resume.TEST, resume.AUTH):
        path = area.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf8")
    dirty = False

    def git(*args):
        if args[0] == "branch":
            return "codex/next-generation-ai"
        if args[0] == "ls-files":
            return "\n".join((resume.SOURCE, resume.TEST, resume.AUTH))
        if args[0] == "diff":
            return resume.SOURCE if dirty else ""
        if args[0] == "rev-parse":
            return "1" * 40
        return ""

    monkeypatch.setattr(resume.ops, "git", git)
    result = resume.committed_sources()
    assert set(result["files"]) == {resume.SOURCE, resume.TEST, resume.AUTH}
    dirty = True
    with pytest.raises(ValueError, match="must all be committed"):
        resume.committed_sources()


def test_old_or_different_fault_is_not_reclassified_as_disk_recovery(monkeypatch):
    state = dict(stage="DEPENDENCY_STOP", dispatch_allowed=True)
    fault = deepcopy(resume.EXPECTED_FAULT)
    monkeypatch.setattr(
        resume.ops, "get", lambda name: state if name == "control/status.json" else fault
    )
    monkeypatch.setattr(resume.ops, "exists", lambda name: False)
    monkeypatch.setattr(
        resume.ops,
        "authority_sha",
        lambda label: {
            "manifest": resume.MANIFEST,
            "freeze": resume.FREEZE,
            "status": resume.FAILED_STATUS,
        }[label],
    )
    fault["indices"] = [263, 0]
    with pytest.raises(ValueError, match="matching original disk-reserve failure"):
        resume.stopped_failure()


def test_independent_exit_requires_three_locks_and_no_registered_survivors(area, monkeypatch):
    primary = area.evidence / "control"
    owner = area.evidence / "owner"
    for folder in (primary, primary / "worker", owner):
        folder.mkdir(parents=True)
        (folder / "controller.lock").touch()
    monkeypatch.setattr(resume.ops, "CONTROL", primary)
    monkeypatch.setattr(resume.ops, "OWNER", owner)
    monkeypatch.setattr(
        resume,
        "verify_exit",
        lambda roots, locks: dict(status="PENDING", survivors=[dict(pid=1)], unknown=[]),
    )
    with pytest.raises(ValueError, match="independently exited"):
        resume.independent_exit()
    (owner / "controller.lock").unlink()
    with pytest.raises(ValueError, match="three original locks"):
        resume.independent_exit()


@pytest.fixture
def registration(area, monkeypatch):
    authorization = area.root / resume.AUTH
    authorization.parent.mkdir(parents=True)
    authorization.write_text("authorized ordinary disk repair", encoding="utf8")
    monkeypatch.setattr(resume.original, "actual_context", lambda: dict(model="fixture"))
    monkeypatch.setattr(resume, "independent_exit", lambda: dict(status="PASS"))
    monkeypatch.setattr(resume, "controller_lock", lambda path: nullcontext())
    admit = Mock()
    monkeypatch.setattr(resume, "_original_admit", admit)
    monkeypatch.setattr(
        resume, "stopped_failure", lambda: dict(previous_status_sha=resume.FAILED_STATUS)
    )
    monkeypatch.setattr(resume, "committed_sources", lambda: dict(commit="1" * 40, files={}))
    monkeypatch.setattr(
        resume, "prefix_evidence", lambda path: dict(proof=dict(path=str(path), sha256="a" * 64))
    )
    monkeypatch.setattr(
        resume,
        "compression_evidence",
        lambda path: dict(proof=dict(path=str(path), sha256="b" * 64)),
    )
    prefix = dict(
        counts=resume.EXPECTED_BUDGET,
        completed_pairs=528,
        resume_cursor=[264, 0],
        nominal_final_attempts=1537,
        added_budget=0,
    )
    monkeypatch.setattr(resume, "prefix_snapshot", lambda: prefix)
    monkeypatch.setattr(resume, "archive_evidence", lambda *args: [dict(role="fixture")])
    monkeypatch.setattr(resume.ops, "guard", Mock())
    monkeypatch.setattr(resume.ops, "check_capacity", Mock())
    put = Mock(return_value="registered")
    monkeypatch.setattr(resume.ops, "put", put)
    monkeypatch.setattr(resume.time, "time", lambda: resume.ops.CUTS["07:00"] - 600)
    monkeypatch.setattr(
        resume.psutil, "disk_usage", lambda path: SimpleNamespace(free=resume.REGISTRATION_FREE)
    )
    return SimpleNamespace(put=put, admit=admit, prefix=prefix)


def test_registration_preserves_manifest_prefix_and_budget_without_dispatch(registration):
    resume.register()
    registration.admit.assert_called_once_with(sources=True)
    registration.put.assert_called_once()
    name, receipt = registration.put.call_args.args
    assert name == resume.REPAIR
    assert receipt["manifest"] == resume.MANIFEST and receipt["freeze"] == resume.FREEZE
    assert receipt["prefix"] == registration.prefix
    assert receipt["added_budget"] == 0 and receipt["continuation_cap"] == 1600
    assert receipt["failure"]["previous_status_sha"] == resume.FAILED_STATUS
    assert receipt["evidence_archive"] == [dict(role="fixture")]


def test_registration_never_writes_approval_when_31gib_or_proofs_are_missing(
    registration, monkeypatch
):
    monkeypatch.setattr(
        resume.psutil, "disk_usage", lambda path: SimpleNamespace(free=resume.REGISTRATION_FREE - 1)
    )
    with pytest.raises(OSError, match="31 GiB"):
        resume.register()
    registration.put.assert_not_called()
    monkeypatch.setattr(
        resume.psutil, "disk_usage", lambda path: SimpleNamespace(free=resume.REGISTRATION_FREE)
    )
    monkeypatch.setattr(
        resume, "compression_evidence", Mock(side_effect=ValueError("missing proof"))
    )
    with pytest.raises(ValueError, match="missing proof"):
        resume.register()
    registration.put.assert_not_called()


def test_install_changes_only_module_routing_and_admission(monkeypatch):
    monkeypatch.setattr(resume.ops, "MODULE", resume.ops.MODULE)
    monkeypatch.setattr(resume.ops, "admit", resume.ops.admit)
    functions = {
        name: getattr(resume.original, name)
        for name in ("worker", "science", "startup", "validity", "gates", "scene")
    }
    seed = resume.ops.seed
    caps = deepcopy(resume.ops.CAPS)
    resume.install()
    assert resume.ops.MODULE == resume.MODULE and resume.ops.admit is resume.admit
    assert resume.ops.seed is seed and resume.ops.CAPS == caps
    assert all(getattr(resume.original, name) is function for name, function in functions.items())


def test_every_runtime_admission_keeps_original_checks_and_signed_evidence(monkeypatch):
    original = Mock()
    signed = Mock(side_effect=ValueError("tampered maintenance source"))
    monkeypatch.setattr(resume, "_original_admit", original)
    monkeypatch.setattr(resume, "signed_repair", signed)
    with pytest.raises(ValueError, match="tampered"):
        resume.admit(sources=True)
    original.assert_called_once_with(sources=True)
    signed.assert_called_once_with()


def test_new_worker_delegates_to_original_code_and_prepare_is_unavailable(monkeypatch):
    monkeypatch.setattr(resume, "install", Mock())
    monkeypatch.setattr(resume, "signed_repair", Mock())
    worker = Mock()
    monkeypatch.setattr(resume.original, "worker", worker)
    resume.main(["worker", "ticket", "labels", "264", "0"])
    worker.assert_called_once_with("ticket", "labels", [264, 0])
    with pytest.raises(SystemExit, match="Invalid"):
        resume.main(["prepare"])


@pytest.fixture
def runtime_receipt(area, monkeypatch):
    prefix = prefix_proof(area)
    compressed, _ = compression_proof(area)
    sources = {}
    for name in (resume.SOURCE, resume.TEST, resume.AUTH):
        path = area.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("committed fixture\n", encoding="utf8")
        sources[name] = sha(path)
    primary, backup = area.root / "P", area.root / "F"
    status = dict(stage="DEPENDENCY_STOP", dispatch_allowed=True)
    fault_name = f"control/faults/{resume.FAILED_UNIT}.json"
    for root in (primary, backup):
        write_json(root / f"control/status_versions/{resume.FAILED_STATUS}.json", status)
        write_json(root / fault_name, resume.EXPECTED_FAULT)
    failure_refs = {}
    for name in ("monitor", "closed", "stderr", "stdout"):
        path = area.evidence / (name + ".json")
        write_json(path, dict(name=name))
        failure_refs[name] = resume.pin(path)
    failure = dict(
        previous_status_sha=resume.FAILED_STATUS,
        previous_state=status,
        fault=dict(path=fault_name, sha256=sha(backup / fault_name)),
        **failure_refs,
    )
    row = dict(
        schema="e6-selection-disk-reserve-repair-v1",
        task=resume.original.TASK,
        manifest=resume.MANIFEST,
        freeze=resume.FREEZE,
        failed_unit=resume.FAILED_UNIT,
        original_disk_floor_bytes=resume.FLOOR,
        continuation_cap=1600,
        added_budget=0,
        registration_free_bytes=resume.REGISTRATION_FREE,
        prefix=dict(
            resume_cursor=[264, 0],
            counts=resume.EXPECTED_BUDGET,
            nominal_final_attempts=1537,
            reusable_p=dict(sha256=resume.PARTIAL_SHA),
        ),
        sources=dict(commit="1" * 40, files=sources),
        authorization=dict(path=resume.AUTH, sha256=sources[resume.AUTH]),
        failure=failure,
        prefix_evidence=resume.prefix_evidence(prefix),
        compression=resume.compression_evidence(compressed),
    )
    monkeypatch.setattr(resume.ops, "PRIMARY", primary)
    monkeypatch.setattr(resume.ops, "BACKUP", backup)

    def store(name, raw, binary=False):
        assert binary
        for root in (primary, backup):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        return sha(backup / name)

    monkeypatch.setattr(resume.ops, "put", store)
    monkeypatch.setattr(resume.ops, "exists", lambda name: (backup / name).exists())
    row["evidence_archive"] = resume.archive_evidence(
        row["prefix_evidence"], row["compression"], row["failure"], row["sources"]
    )
    monkeypatch.setattr(
        resume.ops,
        "get",
        lambda name: (
            row if name == resume.REPAIR else json.loads((backup / name).read_text("utf8"))
        ),
    )
    monkeypatch.setattr(
        resume.ops,
        "authority_sha",
        lambda label: {"manifest": resume.MANIFEST, "freeze": resume.FREEZE}[label],
    )
    monkeypatch.setattr(resume.ops, "git", lambda *args: "")
    actual_checked = resume.checked

    def checked(path, digest):
        if Path(path).name == resume.FAILED_STATUS + ".json":
            assert digest == resume.FAILED_STATUS
            return path
        return actual_checked(path, digest)

    monkeypatch.setattr(resume, "checked", checked)
    return row


def test_signed_runtime_admission_accepts_only_the_bound_maintenance_image(runtime_receipt):
    assert resume.signed_repair() is runtime_receipt


@pytest.mark.parametrize(
    "mutation",
    [
        "source",
        "test",
        "stdout",
        "compression_log",
        "compression_identity",
        "manifest",
        "fault_path",
        "budget",
        "uncommitted",
    ],
)
def test_signed_runtime_rejects_tampering_or_different_recovery(
    runtime_receipt, area, monkeypatch, mutation
):
    row = runtime_receipt
    if mutation in {"source", "test"}:
        path = area.root / (resume.SOURCE if mutation == "source" else resume.TEST)
        path.write_text("changed uncommitted bytes", encoding="utf8")
    elif mutation == "stdout":
        entry = next(item for item in row["evidence_archive"] if item["role"] == "prefix_stdout")
        (resume.ops.BACKUP / entry["relative_path"]).write_text("changed", encoding="utf8")
    elif mutation == "compression_log":
        entry = next(
            item for item in row["evidence_archive"] if item["role"] == "compression_log_00"
        )
        (resume.ops.BACKUP / entry["relative_path"]).write_text("changed", encoding="utf8")
    elif mutation == "compression_identity":
        row["compression"]["proof"]["sha256"] = "f" * 64
    elif mutation == "manifest":
        row["manifest"] = "another experiment"
    elif mutation == "fault_path":
        row["failure"]["fault"]["path"] = "control/faults/old.json"
    elif mutation == "budget":
        row["added_budget"] = 1
    else:
        monkeypatch.setattr(
            resume.ops, "git", lambda *args: resume.SOURCE if args[0] == "diff" else ""
        )
    with pytest.raises((ValueError, Refused)):
        resume.signed_repair()


def test_runtime_reads_explicit_dual_archive_even_without_workspace_proofs(runtime_receipt, area):
    preserve = {(area.root / name).resolve() for name in (resume.SOURCE, resume.TEST, resume.AUTH)}
    for entry in runtime_receipt["evidence_archive"]:
        original = Path(entry["source_path"])
        if original.resolve() not in preserve and original.exists():
            original.unlink()
    assert resume.signed_repair() is runtime_receipt


def test_missing_one_archive_copy_cannot_fall_back_to_workspace(runtime_receipt):
    first = runtime_receipt["evidence_archive"][0]
    assert Path(first["source_path"]).is_file()
    (resume.ops.BACKUP / first["relative_path"]).unlink()
    with pytest.raises(Refused, match="missing/nonregular"):
        resume.signed_repair()


def test_archive_cannot_escape_maintenance_directory(runtime_receipt):
    runtime_receipt["evidence_archive"][0]["relative_path"] = "../outside.json"
    with pytest.raises(ValueError, match="escapes"):
        resume.signed_repair()
