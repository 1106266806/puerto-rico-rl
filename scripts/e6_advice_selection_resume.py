"""Resume the same E6 selection experiment after a lossless disk repair.

The original scientific runner, manifest, freeze, seeds, budgets and worker are
unchanged. Registration verifies the stopped prefix and the physical repair;
subsequent admissions pin that evidence and this separately committed adapter.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil  # type: ignore[import-untyped]  # Existing runtime dependency.
from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, verify_exit

from scripts import e6_advice_selection as original

ops, control = original.ops, original.control
MODULE = "scripts.e6_advice_selection_resume"
SOURCE = "scripts/e6_advice_selection_resume.py"
TEST = "tests/training/test_e6_advice_selection_resume.py"
AUTH = "prompts/prompt186_E6_ADVICE_DISK_RESERVE_RECOVERY.md"
REPAIR = "control/repairs/disk_reserve_01.json"
ARCHIVE = "control/repairs/disk_reserve_01_evidence"
FAILED_UNIT = "8a3cf4d8f142408f89d5c8296059d1fb"
MANIFEST = "6b009734bf9878ea1c47d99737702cea657560bb62a253a38a33ae8ab9491082"
FREEZE = "7a95349d190d173540e2c06503e5d886d070adb339ac45103965a1115c9cd122"
FAILED_STATUS = "0e37889f7cd6ea56907d14d8599ad162cd906220c9a6ee8eb32bd4fb10f5d413"
PARTIAL = "labels/264_0_P.json"
PARTIAL_SHA = "04ecbbbf970ac291bd6b763c4a079106effc8e5bfb48e98cf5c7f93ff0d4aebd"
FLOOR, REGISTRATION_FREE = 30 * 2**30, 31 * 2**30
EVIDENCE_ROOT = ops.ROOT / "runs/engineering_validation"
PREFIX_PROOF = EVIDENCE_ROOT / "e6_public_advice_selection_01_disk_prefix_audit.json"
COMPRESSION_PROOF = EVIDENCE_ROOT / "e6_public_advice_selection_01_compression_proof.json"
ALLOWED_SCOPES = (
    original.CONTROL,
    ops.ROOT / ".venv/gpu/Lib/site-packages/torch/lib",
    ops.ROOT / ".venv/gpu/Lib/site-packages",
    ops.ROOT / "runs/toolchains/python/cpython-3.12.15-windows-x86_64-none/Lib",
    ops.ROOT / ".mypy_cache",
    EVIDENCE_ROOT / "advice_selection_work_mypy",
    EVIDENCE_ROOT / "mypy_advice_selector",
)
LIBRARY_SCOPE = ops.ROOT / ".venv/gpu/Lib/site-packages/torch/lib"
EXPECTED_BUDGET = dict(
    collection=384, continuation=1058, qualification=52, fit=0, evaluation=0, test=0
)
EXPECTED_FAULT = dict(
    error="OSError('Coverage projected disk reserve: D:/')",
    indices=[264, 0],
    phase="labels",
    type="OSError",
)
_original_admit = ops.admit


def evidence_path(value: str | Path) -> Path:
    """Resolve only ordinary evidence files inside this checkout's audit root."""
    path = Path(value)
    if not path.is_absolute():
        path = ops.ROOT / path
    resolved = path.resolve()
    if not resolved.is_relative_to(EVIDENCE_ROOT.resolve()) or not resolved.is_file():
        raise ValueError("Repair evidence path escapes the registered audit root or is missing")
    return resolved


def pin(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=sha(path))


def pinned(reference: dict[str, Any]) -> Path:
    if not isinstance(reference, dict) or set(reference) != {"path", "sha256"}:
        raise ValueError("A repair evidence reference needs an explicit path and SHA")
    return checked(evidence_path(reference["path"]), reference["sha256"])


def stdout_object(path: Path) -> dict[str, Any]:
    lines = [line for line in path.read_text(encoding="utf8").splitlines() if line.strip()]
    if not lines:
        raise ValueError("Repair evidence has no actual stdout")
    result = json.loads(lines[-1])
    if not isinstance(result, dict):
        raise ValueError("Repair stdout must end in a JSON object")
    return result


def prefix_document(proof: dict[str, Any], emitted: dict[str, Any]) -> None:
    result, execution = (proof[key] for key in ("result", "execution"))
    if (
        proof.get("schema") != "independent-label-prefix-audit-v1"
        or proof.get("status") != "PASS"
        or proof.get("task") != original.TASK
        or proof.get("manifest") != MANIFEST
        or proof.get("failed_unit") != FAILED_UNIT
        or execution.get("exit_code") != 0
        or any(
            execution.get(key) != 1
            for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        )
        or any(
            proof.get(key) != 0
            for key in (
                "scientific_dispatches",
                "model_fits",
                "policy_calls",
                "new_games",
                "optimizer_updates",
            )
        )
        or proof.get("source_modified") is not False
        or result != emitted
        or result.get("status") != "PASS"
        or result.get("manifest") != MANIFEST
        or result.get("failed_cursor") != [264, 0]
        or result.get("collection_games") != 384
        or result.get("complete_label_pairs") != 528
        or result.get("complete_source_games") != 264
        or result.get("committed_branches") != 1057
        or result.get("budget_counts") != EXPECTED_BUDGET
        or result.get("orphan_payloads") != []
        or result.get("temporary_files") != []
        or result.get("missing_branch") != "E"
        or result.get("remaining_nominal_branches") != 479
        or result.get("nominal_total_after_resume") != 1537
        or result.get("reusable_branch", {}).get("sha256") != PARTIAL_SHA
        or result.get("reusable_branch", {}).get("terminal_verified") is not True
    ):
        raise ValueError(
            "Independent disk-prefix proof does not describe this exact stopped cursor"
        )
    exit_proof = result.get("exit_proof", {})
    if (
        exit_proof.get("status") != "PASS"
        or exit_proof.get("survivors") != []
        or exit_proof.get("unknown") != []
        or exit_proof.get("locks_verified") != 3
        or len(exit_proof.get("snapshots", [])) != 2
    ):
        raise ValueError("The prefix audit has no complete independent native exit proof")


def prefix_evidence(path: str | Path) -> dict[str, Any]:
    path = evidence_path(path)
    proof = read(path)
    archive = proof["archive"]
    source = pinned(dict(path=archive["source"], sha256=archive["source_sha256"]))
    stdout = pinned(dict(path=archive["stdout"], sha256=archive["stdout_sha256"]))
    prefix_document(proof, stdout_object(stdout))
    return dict(proof=pin(path), source=pin(source), stdout=pin(stdout))


def environment_document(proof: dict[str, Any], output: dict[str, Any]) -> None:
    expected = [[19, 22], [43, 50]]
    if (
        proof.get("schema") != "e6-compressed-cpu-environment-check-v1"
        or proof.get("task") != original.TASK
        or proof.get("manifest") != MANIFEST
        or proof.get("status") != "PASS"
        or proof.get("exit_code") != 0
        or proof.get("policy_calls") != 0
        or proof.get("optimizer_updates") != 0
        or proof.get("threads") != 1
        or output.get("device") != "cpu"
        or output.get("threads") != 1
        or output.get("finite") is not True
        or output.get("result") != expected
        or output.get("expected") != expected
        or not isinstance(output.get("torch_version"), str)
        or not output.get("torch_version")
        or not isinstance(output.get("numpy_version"), str)
        or not output.get("numpy_version")
        or proof.get("actual") != output
    ):
        raise ValueError(
            "The compressed environment lacks a real successful single-thread CPU check"
        )


def environment_evidence(reference: dict[str, Any]) -> dict[str, Any]:
    path = pinned(reference)
    proof = read(path)
    paths = {key: pinned(proof[key]) for key in ("source", "stdout", "stderr")}
    environment_document(proof, stdout_object(paths["stdout"]))
    return dict(proof=pin(path), **{key: pin(value) for key, value in paths.items()})


def compression_log(
    operation: dict[str, Any], scopes: list[Path], *, current: bool
) -> dict[str, Any]:
    """Read every recorded before/after pair; no status-only approval is accepted."""
    path = pinned(dict(path=operation["path"], sha256=operation["sha256"]))
    if operation.get("mode") not in {"NTFS", "EXE:LZX"}:
        raise ValueError("Unregistered transparent compression mode")
    pending = None
    files = 0
    targets = []
    minimum_free = None
    for line in path.read_text(encoding="utf8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        raw_target = Path(record["Path"])
        target = raw_target.resolve()
        if not raw_target.is_absolute() or not any(
            target.is_relative_to(scope) for scope in scopes
        ):
            raise ValueError("Compression target escapes its explicit allowed scope")
        if target.is_relative_to(LIBRARY_SCOPE.resolve()) and operation["mode"] != "EXE:LZX":
            raise ValueError("The library sub-scope must retain its separately registered mode")
        if (
            record.get("Mode", "NTFS") != operation["mode"]
            or type(record.get("Bytes")) is not int
            or record["Bytes"] < 0
            or type(record.get("Free")) is not int
            or record["Free"] < FLOOR
        ):
            raise ValueError("Compression record changed bytes, mode, or the original disk floor")
        minimum_free = record["Free"] if minimum_free is None else min(minimum_free, record["Free"])
        if record.get("Phase") == "BEGIN":
            margin = (8 if operation["mode"] == "EXE:LZX" else 1) * 2**20
            if pending is not None or record["Free"] - FLOOR < record["Bytes"] + margin:
                raise ValueError("Compression lacks paired BEGIN/END or temporary-copy headroom")
            pending = record
        elif record.get("Phase") == "END":
            if (
                pending is None
                or any(record.get(key) != pending.get(key) for key in ("Path", "Bytes", "Sha"))
                or type(record.get("Exit")) is not int
                or record["Exit"] != 0
            ):
                raise ValueError("Compression before/after path, size, SHA, or exit differs")
            if current:
                checked(target, record["Sha"])
                if target.stat().st_size != record["Bytes"]:
                    raise ValueError("Compressed file logical size changed after the operation")
            files += 1
            targets.append(str(target))
            pending = None
        else:
            raise ValueError("Unknown compression operation phase")
    if (
        pending is not None
        or type(operation.get("files")) is not int
        or files != operation["files"]
        or not files
    ):
        raise ValueError("Incomplete or incorrectly counted transparent compression log")
    return dict(
        log=pin(path),
        mode=operation["mode"],
        files=files,
        targets=targets,
        minimum_d_free=minimum_free,
    )


def compression_header(proof: dict[str, Any]) -> list[Path]:
    """Validate scope and original safety semantics independently of log hashing."""
    scopes = [Path(value).resolve() for value in proof.get("scopes", [])]
    allowed = {value.resolve() for value in ALLOWED_SCOPES}
    if (
        proof.get("schema") != "e6-transparent-compression-proof-v1"
        or proof.get("task") != original.TASK
        or proof.get("manifest") != MANIFEST
        or proof.get("failed_unit") != FAILED_UNIT
        or proof.get("status") != "PASS"
        or proof.get("scientific_dispatches") != 0
        or proof.get("disk_floor_bytes") != FLOOR
        or proof.get("source_freeze") != FREEZE
        or proof.get("scientific_sources_byte_identical") is not True
        or any(
            proof.get(key) != 0
            for key in (
                "scientific_payloads_deleted",
                "scientific_payloads_moved",
                "scientific_payload_encodings_changed",
            )
        )
        or proof.get("budget") != EXPECTED_BUDGET
        or type(proof.get("free_before")) is not int
        or proof["free_before"] < FLOOR
        or type(proof.get("free_after")) is not int
        or proof["free_after"] < REGISTRATION_FREE
        or not scopes
        or len(set(scopes)) != len(scopes)
        or any(scope not in allowed for scope in scopes)
        or not isinstance(proof.get("operations"), list)
        or not proof["operations"]
    ):
        raise ValueError(
            "Transparent compression proof does not bind this original physical repair"
        )
    return scopes


def compression_evidence(path: str | Path, *, current: bool = True) -> dict[str, Any]:
    path = evidence_path(path)
    proof = read(path)
    scopes = compression_header(proof)
    detailed = [
        compression_log(operation, scopes, current=current) for operation in proof["operations"]
    ]
    targets = {target for operation in detailed for target in operation["targets"]}
    if (
        proof.get("target_files") != len(targets)
        or sum(operation["files"] for operation in detailed) != len(targets)
        or proof.get("minimum_d_free") != min(operation["minimum_d_free"] for operation in detailed)
    ):
        raise ValueError(
            "Compression unique target inventory or minimum observed free space differs"
        )
    logs = [
        {key: value for key, value in row.items() if key != "targets"}
        | dict(
            targets_sha256=hashlib.sha256(
                json.dumps(row["targets"], ensure_ascii=False).encode("utf8")
            ).hexdigest()
        )
        for row in detailed
    ]
    environment = environment_evidence(proof["environment_check"])
    builder = pinned(proof["builder"])
    return dict(proof=pin(path), operations=logs, environment=environment, builder=pin(builder))


def committed_sources() -> dict[str, Any]:
    paths = (SOURCE, TEST, AUTH)
    if ops.git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("Disk repair requires the original development branch")
    tracked = set(ops.git("ls-files", "--error-unmatch", *paths).splitlines())
    if tracked != set(paths) or ops.git("diff", "--name-only", "HEAD", "--", *paths):
        raise ValueError("Disk repair source, tests and authorization must all be committed")
    commit = ops.git("rev-parse", "HEAD")
    ops.git("cat-file", "-e", commit + "^{commit}")
    return dict(commit=commit, files={path: sha(ops.ROOT / path) for path in paths})


def independent_exit() -> dict[str, Any]:
    roots = (ops.CONTROL, ops.OWNER)
    locks = [
        dict(path=str(path), sha256=sha(path))
        for root in roots
        for path in root.rglob("controller.lock")
    ]
    if len(locks) != 3:
        raise ValueError("The stopped selection owner must expose all three original locks")
    proof = verify_exit(list(roots), locks)
    if proof["status"] != "PASS" or proof["survivors"] or proof["unknown"]:
        raise ValueError("Original selection processes have not independently exited")
    return proof


def stopped_failure() -> dict[str, Any]:
    state = ops.get("control/status.json")
    fault_name = f"control/faults/{FAILED_UNIT}.json"
    fault = ops.get(fault_name)
    if (
        ops.authority_sha("manifest") != MANIFEST
        or ops.authority_sha("freeze") != FREEZE
        or ops.authority_sha("status") != FAILED_STATUS
        or state.get("stage") != "DEPENDENCY_STOP"
        or state.get("dispatch_allowed") is not True
        or fault != EXPECTED_FAULT
        or ops.exists(REPAIR)
        or ops.exists("control/seal.json")
    ):
        raise ValueError("No matching original disk-reserve failure is eligible for repair")
    monitor_path = ops.CONTROL / "units" / FAILED_UNIT / "monitor_result.json"
    monitor = read(monitor_path)
    result = monitor["result"]
    location = Path(result["directory"]).resolve()
    unit = (ops.CONTROL / "units" / FAILED_UNIT).resolve()
    if not location.is_relative_to(unit):
        raise ValueError("Failed unit closure path escapes its registered native scope")
    closed_path = checked(location / "closed.json", result["closed_sha256"])
    stderr_path = checked(location / "stderr.log", result["stderr_sha256"])
    stdout_path = checked(location / "stdout.log", result["stdout_sha256"])
    closed = read(closed_path)
    stderr = stderr_path.read_text(encoding="utf8")
    if (
        monitor.get("status") != "PASS"
        or monitor.get("errors") != []
        or not monitor.get("samples")
        or result.get("exit_code") != 1
        or closed.get("all_job_processes_exited") is not True
        or closed.get("error") is not None
        or "Coverage projected disk reserve: D:/" not in stderr
        or "checkpoint(branch, outcome" not in stderr
    ):
        raise ValueError("The failed unit did not close with the registered pre-write disk guard")
    return dict(
        previous_state=state,
        previous_status_sha=FAILED_STATUS,
        fault=dict(path=fault_name, sha256=sha(ops.BACKUP / fault_name)),
        monitor=pin(monitor_path),
        closed=pin(closed_path),
        stderr=pin(stderr_path),
        stdout=pin(stdout_path),
    )


def prefix_snapshot() -> dict[str, Any]:
    """Check the unchanged committed prefix; never run an existing game again."""
    schedule = ops.schedule()
    manifest = ops.authority_sha("manifest")
    receipts: dict[str, str] = {}
    payloads: dict[str, str] = {}
    membership = [
        {
            path.relative_to(root).as_posix(): path.stat().st_size
            for path in root.rglob("*")
            if path.is_file() and not path.relative_to(root).as_posix().startswith(ARCHIVE + "/")
        }
        for root in (ops.PRIMARY, ops.BACKUP)
    ]
    if (
        membership[0] != membership[1]
        or len(membership[0]) != 5076
        or sum(membership[0].values()) != 7248178741
    ):
        raise ValueError(
            "The stopped asset membership no longer matches the independent prefix audit"
        )

    def receipt(name: str) -> dict[str, Any]:
        value: dict[str, Any] = ops.get(name)
        receipts[name] = sha(ops.BACKUP / name)
        if "payload" in value:
            payloads[value["payload"]] = value["sha256"]
        return value

    collection = [receipt(f"collection/{i:03}.json") for i in range(384)]
    if ops.get(original.QUAL) != dict(status="PASS", manifest=manifest, cases=4):
        raise ValueError("Original four-table qualification cannot be rerun or replaced")
    if ops.get("collection/complete.json").get("games") != 384:
        raise ValueError("Original collection is incomplete")
    for i, source in enumerate(collection):
        case = schedule["collection"][i]
        ident = source["identity"]
        if (
            ident["scene"],
            ident["parent"],
            ident["manifest"],
            ident["mode"],
            ident["capture_root"],
            ident["gate"],
        ) != (case["scene"], case["parent"], manifest, "O", True, None):
            raise ValueError("Original collection parent or scenario identity changed")
    expected_pairs = {f"labels/{i:03}_{r}.json" for i in range(264) for r in range(2)}
    actual_pairs = {
        p.relative_to(ops.BACKUP).as_posix() for p in (ops.BACKUP / "labels").glob("???_?.json")
    }
    if expected_pairs != actual_pairs:
        raise ValueError("Committed label pairs are not exactly the original 528-prefix")
    expected_branches = set()
    for i in range(264):
        for repeat in range(2):
            pair = receipt(f"labels/{i:03}_{repeat}.json")
            identity = dict(index=i, repeat=repeat, collection=collection[i]["sha256"])
            seed = ops.seed("continuation", i, repeat)
            if (
                pair.get("status") != "PASS"
                or pair.get("seed") != seed
                or any(pair.get(key) != value for key, value in identity.items())
            ):
                raise ValueError("A committed label pair changed its source or continuation stream")
            for side in ("P", "E"):
                name = f"labels/{i:03}_{repeat}_{side}.json"
                expected_branches.add(name)
                branch = receipt(name)
                if branch != pair["arms"][side] or branch["identity"] != identity | dict(
                    side=side, seed=seed, model=collection[i]["identity"]["model"]
                ):
                    raise ValueError("Committed continuation arm lost its original identity")
    partial = receipt(PARTIAL)
    expected_branches.add(PARTIAL)
    expected_partial = dict(
        index=264,
        repeat=0,
        collection=collection[264]["sha256"],
        side="P",
        seed=ops.seed("continuation", 264, 0),
        model=collection[264]["identity"]["model"],
    )
    if partial["identity"] != expected_partial or partial["sha256"] != PARTIAL_SHA:
        raise ValueError("The reusable original P arm has changed")
    actual_branches = {
        p.relative_to(ops.BACKUP).as_posix()
        for p in (ops.BACKUP / "labels").glob("???_?_[PE].json")
    }
    if (
        actual_branches != expected_branches
        or ops.exists("labels/264_0_E.json")
        or ops.exists("labels/264_0.json")
    ):
        raise ValueError("Unexpected completed E arm or result outside the stopped prefix")
    for name, digest in payloads.items():
        for root in (ops.PRIMARY, ops.BACKUP):
            checked(root / name, digest)
    # This only loads a trusted already-committed terminal image. No actor,
    # expert model, inference, rule advancement or new scientific unit is run.
    import pickle

    from puerto_rico.core.replay import state_hash

    saved = ops.load(partial["payload"], partial["sha256"])
    env = pickle.loads(saved["lane"]["env"])
    scene = collection[264]["identity"]["scene"]
    if (
        not env.terminated
        or env.truncated
        or saved["result"]["spec"] != scene
        or saved["lane"]["spec"] != scene
        or not saved["result"]["replay_verified"]
        or env.final_scores != saved["result"]["scores"]
        or env.ranking_groups != saved["result"]["ranking_groups"]
        or state_hash(env.state) != saved["result"]["state_hash"]
    ):
        raise ValueError("Reusable P arm lacks its original verified natural terminal")
    counts = {stage: ops.budget_used(stage) for stage in EXPECTED_BUDGET}
    logical: Counter[tuple[Any, ...]] = Counter()
    for path in (ops.BACKUP / "budget/continuation").glob("*.json"):
        name = path.relative_to(ops.BACKUP).as_posix()
        value = receipt(name)
        if value["stage"] != "continuation":
            raise ValueError("Continuation attempt changed its budget category")
        logical[tuple(value["logical"])] += 1
    expected_logical = Counter(
        (i, r, side) for i in range(264) for r in range(2) for side in ("P", "E")
    )
    expected_logical.update(((264, 0, "P"), (264, 0, "E")))
    if (
        counts != EXPECTED_BUDGET
        or logical != expected_logical
        or ops.CAPS["continuation"] != 1600
        or any(
            ops.exists(name)
            for name in (
                "labels/complete.json",
                "learning/gate.json",
                "evaluation/complete.json",
                "result.json",
            )
        )
    ):
        raise ValueError("Original attempt ledger or remaining scientific boundary changed")
    return dict(
        receipts=receipts,
        payloads=payloads,
        counts=counts,
        completed_pairs=528,
        completed_branches=1057,
        resume_cursor=[264, 0],
        reusable_p=partial,
        next_side="E",
        remaining_nominal_branches=479,
        nominal_final_attempts=1537,
        added_budget=0,
    )


def archive_evidence(
    prefix: dict[str, Any],
    compression: dict[str, Any],
    failure: dict[str, Any],
    sources: dict[str, Any],
) -> list[dict[str, str]]:
    """Copy original evidence bytes to both existing task roots before signing."""
    references = {"prefix_" + role: value for role, value in prefix.items()}
    references["compression_proof"] = compression["proof"]
    references["compression_builder"] = compression["builder"]
    references.update(
        {
            f"compression_log_{i:02}": value["log"]
            for i, value in enumerate(compression["operations"])
        }
    )
    references.update(
        {"environment_" + role: value for role, value in compression["environment"].items()}
    )
    references.update(
        {"failure_" + key: failure[key] for key in ("monitor", "closed", "stderr", "stdout")}
    )
    references.update(
        {
            "maintenance_" + role: dict(path=str(ops.ROOT / name), sha256=sources["files"][name])
            for role, name in (("source", SOURCE), ("test", TEST), ("authorization", AUTH))
        }
    )
    archived = []
    for role, reference in references.items():
        source = checked(Path(reference["path"]), reference["sha256"])
        suffix = source.suffix
        relative = f"{ARCHIVE}/{role}_{reference['sha256']}{suffix}"
        raw = source.read_bytes()
        if ops.exists(relative):
            for root in (ops.PRIMARY, ops.BACKUP):
                checked(root / relative, reference["sha256"])
        else:
            if ops.put(relative, raw, True) != reference["sha256"]:
                raise ValueError("Archived repair evidence bytes changed while copying")
        archived.append(
            dict(
                role=role,
                source_path=str(source.resolve()),
                relative_path=relative,
                sha256=reference["sha256"],
            )
        )
    return archived


def verified_archive(rows: list[dict[str, Any]]) -> dict[tuple[str, str], Path]:
    """Require both independent copies; there is no workspace or one-disk fallback."""
    if not rows:
        raise ValueError("Disk repair lacks its independent dual evidence archive")
    roles = set()
    result = {}
    for row in rows:
        if set(row) != {"role", "source_path", "relative_path", "sha256"} or row["role"] in roles:
            raise ValueError("Invalid or duplicate repair evidence archive role")
        roles.add(row["role"])
        relative = Path(row["relative_path"])
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not relative.as_posix().startswith(ARCHIVE + "/")
        ):
            raise ValueError(
                "Repair evidence archive path escapes the task's maintenance directory"
            )
        copies = [root / relative for root in (ops.PRIMARY, ops.BACKUP)]
        for root, path in zip((ops.PRIMARY, ops.BACKUP), copies, strict=True):
            if not path.resolve().is_relative_to((root / ARCHIVE).resolve()):
                raise ValueError("Repair evidence archive contains a redirected path")
            checked(path, row["sha256"])
        if os.path.samestat(copies[0].stat(), copies[1].stat()):
            raise ValueError("Repair evidence archive replicas alias the same file")
        result[str(Path(row["source_path"]).resolve()), row["sha256"].lower()] = copies[1]
    return result


def archived_reference(reference: dict[str, Any], archive: dict[tuple[str, str], Path]) -> Path:
    origin = Path(reference["path"])
    if not origin.is_absolute():
        origin = ops.ROOT / origin
    key = str(origin.resolve()), reference["sha256"].lower()
    if key not in archive:
        raise ValueError("A required original repair reference is missing from the dual archive")
    return archive[key]


def register(
    prefix_proof: str | Path = PREFIX_PROOF,
    compression_proof: str | Path = COMPRESSION_PROOF,
    authorization: str | Path = AUTH,
) -> None:
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Disk repair registration cutoff")
    auth_path = Path(authorization)
    if not auth_path.is_absolute():
        auth_path = ops.ROOT / auth_path
    if auth_path.resolve() != (ops.ROOT / AUTH).resolve():
        raise ValueError("Disk repair requires its exact archived user authorization")
    context = original.actual_context()
    exit_proof = independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(original.WORKER_LOCK),
    ):
        _original_admit(sources=True)
        failure = stopped_failure()
        sources = committed_sources()
        prefix_proof_ref = prefix_evidence(prefix_proof)
        compression = compression_evidence(compression_proof)
        prefix = prefix_snapshot()
        archived = archive_evidence(prefix_proof_ref, compression, failure, sources)
        ops.guard()
        ops.check_capacity(refresh=True)
        free = psutil.disk_usage("D:/").free
        if free < REGISTRATION_FREE:
            raise OSError("Disk repair requires 31 GiB actual D-drive headroom before registration")
        result = ops.put(
            REPAIR,
            dict(
                schema="e6-selection-disk-reserve-repair-v1",
                task=original.TASK,
                manifest=MANIFEST,
                freeze=FREEZE,
                failed_unit=FAILED_UNIT,
                failure=failure,
                context=context,
                exit_proof=exit_proof,
                sources=sources,
                authorization=dict(path=AUTH, sha256=sha(auth_path)),
                prefix_evidence=prefix_proof_ref,
                compression=compression,
                evidence_archive=archived,
                prefix=prefix,
                registered_at=time.time(),
                registration_free_bytes=free,
                original_disk_floor_bytes=FLOOR,
                continuation_cap=1600,
                added_budget=0,
            ),
        )
        print(
            json.dumps(
                dict(
                    repair=result, resume_cursor=[264, 0], reuse="P", rerun="E", inherited_pairs=528
                )
            ),
            flush=True,
        )


def signed_repair() -> dict[str, Any]:
    row: dict[str, Any] = ops.get(REPAIR)
    if (
        row.get("schema") != "e6-selection-disk-reserve-repair-v1"
        or row.get("task") != original.TASK
        or row.get("manifest") != MANIFEST
        or ops.authority_sha("manifest") != MANIFEST
        or row.get("freeze") != FREEZE
        or ops.authority_sha("freeze") != FREEZE
        or row.get("failed_unit") != FAILED_UNIT
        or row.get("original_disk_floor_bytes") != FLOOR
        or row.get("continuation_cap") != 1600
        or row.get("added_budget") != 0
        or row.get("registration_free_bytes", 0) < REGISTRATION_FREE
        or row.get("prefix", {}).get("resume_cursor") != [264, 0]
        or row.get("prefix", {}).get("counts") != EXPECTED_BUDGET
        or row.get("prefix", {}).get("nominal_final_attempts") != 1537
        or row.get("prefix", {}).get("reusable_p", {}).get("sha256") != PARTIAL_SHA
    ):
        raise ValueError("Disk repair authority or preserved original cursor changed")
    sources = row["sources"]
    if set(sources.get("files", {})) != {SOURCE, TEST, AUTH}:
        raise ValueError("Disk repair does not pin all newly committed dependencies")
    ops.git("cat-file", "-e", sources["commit"] + "^{commit}")
    if ops.git("diff", "--name-only", sources["commit"], "--", SOURCE, TEST, AUTH):
        raise ValueError("Disk repair dependencies differ from their registered local commit")
    for name, digest in sources["files"].items():
        checked(ops.ROOT / name, digest)
    authorization = row["authorization"]
    if authorization.get("path") != AUTH or authorization.get("sha256") != sources["files"][AUTH]:
        raise ValueError("Disk repair authorization changed")
    failure = row["failure"]
    if failure.get("fault", {}).get("path") != f"control/faults/{FAILED_UNIT}.json":
        raise ValueError("Repair fault is not the original registered disk failure")
    status_name = f"control/status_versions/{FAILED_STATUS}.json"
    for root in (ops.PRIMARY, ops.BACKUP):
        checked(root / status_name, FAILED_STATUS)
        checked(root / failure["fault"]["path"], failure["fault"]["sha256"])
    if failure.get("previous_status_sha") != FAILED_STATUS or failure.get("previous_state") != read(
        ops.BACKUP / status_name
    ):
        raise ValueError("The original stopped status was not preserved")
    if ops.get(failure["fault"]["path"]) != EXPECTED_FAULT:
        raise ValueError("The original registered disk fault changed")
    archive = verified_archive(row["evidence_archive"])
    for key in ("monitor", "closed", "stderr", "stdout"):
        archived_reference(failure[key], archive)
    for name, digest in sources["files"].items():
        archived_reference(dict(path=str(ops.ROOT / name), sha256=digest), archive)
    prefix_refs = row["prefix_evidence"]
    for reference in prefix_refs.values():
        archived_reference(reference, archive)
    prefix_proof = read(archived_reference(prefix_refs["proof"], archive))
    prefix_document(prefix_proof, stdout_object(archived_reference(prefix_refs["stdout"], archive)))
    for key in ("source", "stdout"):
        proof_reference = dict(
            path=prefix_proof["archive"][key], sha256=prefix_proof["archive"][key + "_sha256"]
        )
        archived_reference(proof_reference, archive)
    compression = row["compression"]
    proof_path = archived_reference(compression["proof"], archive)
    # Registration checked the current byte image of all historical compressed
    # files. Runtime pins those immutable operation logs, rather than re-reading
    # every DLL and archived log before every scientific unit.
    proof = read(proof_path)
    compression_header(proof)
    operations = proof["operations"]
    if len(operations) != len(compression["operations"]):
        raise ValueError("Compression operation inventory changed")
    for operation, recorded in zip(operations, compression["operations"], strict=True):
        origin = Path(operation["path"])
        if not origin.is_absolute():
            origin = ops.ROOT / origin
        reference = dict(path=str(origin.resolve()), sha256=operation["sha256"])
        if (
            reference != recorded["log"]
            or operation["files"] != recorded["files"]
            or operation["mode"] != recorded["mode"]
        ):
            raise ValueError("Registered compression log changed")
        archived_reference(recorded["log"], archive)
    if archived_reference(proof["builder"], archive) != archived_reference(
        compression["builder"], archive
    ):
        raise ValueError("Compression evidence builder changed")
    environment_path = archived_reference(proof["environment_check"], archive)
    environment = read(environment_path)
    for key in ("source", "stdout", "stderr"):
        archived_reference(environment[key], archive)
    environment_document(
        environment, stdout_object(archived_reference(environment["stdout"], archive))
    )
    return row


def admit(*, sources: bool = False) -> None:
    _original_admit(sources=sources)
    signed_repair()


def install() -> None:
    """Change only the executable module route and its extra admission check."""
    ops.MODULE = MODULE
    ops.admit = admit


def main(argv: list[str]) -> None:
    if not argv:
        raise SystemExit("Invalid disk-reserve repair command")
    if argv and argv[0] == "register":
        parser = argparse.ArgumentParser()
        parser.add_argument("--prefix-proof", default=str(PREFIX_PROOF))
        parser.add_argument("--compression-proof", default=str(COMPRESSION_PROOF))
        parser.add_argument("--authorization", default=AUTH)
        parsed = parser.parse_args(argv[1:])
        register(parsed.prefix_proof, parsed.compression_proof, parsed.authorization)
        return
    install()
    signed_repair()
    mode, *args = argv
    if mode == "worker" and len(args) >= 2:
        original.worker(args[0], args[1], [int(i) for i in args[2:]])
    elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
        getattr(control, mode)()
    else:
        raise SystemExit("Invalid disk-reserve repair command")


if __name__ == "__main__":
    main(sys.argv[1:])
