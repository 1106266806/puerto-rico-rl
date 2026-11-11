"""Repair monitoring and revalidate one committed unit without changing its science."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, checked, publish, read, sha
from experiment_ops.native import controller_lock
from experiment_ops.native import register as register_process

from scripts import e6_advice_selection as original
from scripts import e6_advice_selection_monitor as monitoring
from scripts import e6_advice_selection_resume as previous

ops, control = previous.ops, previous.control
MODULE = "scripts.e6_advice_selection_monitor_resume"
AUTH = "prompts/prompt187_E6_ADVICE_MONITOR_GAP_RECOVERY.md"
SOURCES = (
    "scripts/e6_advice_selection_monitor.py",
    "scripts/e6_advice_selection_monitor_resume.py",
    "tests/training/test_e6_advice_selection_monitor.py",
    "tests/training/test_e6_advice_selection_monitor_resume.py",
    AUTH,
)
FAILED = "5d1e71b7d9ab4fcfacc05801e905b367"
FAILED_STATUS = "e80e99e442fd0e7ea49cbdd4b9f0d78de5b1822947232e5b303a4f779abe360a"
REPAIR = "control/repairs/monitor_gap_01.json"
ARCHIVE = "control/repairs/monitor_gap_01_evidence"
REPLAY = "control/repairs/monitor_gap_01_replay.json"
QROOT = original.CONTROL / "monitor_qualification"
QPROOF = QROOT / "result.json"
PREFIX = previous.EVIDENCE_ROOT / "e6_public_advice_selection_01_monitor_prefix_audit.json"
COUNTS = dict(collection=384, continuation=1537, evaluation=588, qualification=52, fit=1, test=0)
_old_science = control.science


def check_prefix(document: dict[str, Any]) -> None:
    """Require the exact complete prefix, without making a partial strength judgment."""
    expected = dict(
        status="PASS",
        task=original.TASK,
        manifest=previous.MANIFEST,
        source_freeze=previous.FREEZE,
        complete_triples=196,
        confirmation_games=588,
        failed_unit=FAILED,
        failed_indices=[16, 0],
        budget_counts=COUNTS,
        gate_sha="7c7cd5855b4c98391ba53c152c42892f9b4ce5651efc0a39fe4ad08f192acbc5",
        dataset_sha="346861dd5f6baca9fb0e06d9d4f95ff093d9f590b27dde296cfbeadd5236d3cc",
        orphan_payloads=[],
        temporary_files=[],
        fresh_engine_games=0,
        policy_calls=0,
        fits=0,
    )
    if any(document.get(key) != value for key, value in expected.items()):
        raise ValueError("The independent prefix proof does not match this exact monitor stop")
    names = {
        original.eval_path(16, 0, seat).removesuffix(".json") + suffix
        for seat in range(4)
        for suffix in (".json", "_P.json", "_E.json", "_G.json")
    }
    if set(document.get("failed_unit_receipts", {})) != names:
        raise ValueError("The prefix proof must bind all four triples and twelve original arms")
    if any(
        len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
        for value in document["failed_unit_receipts"].values()
    ):
        raise ValueError("The prefix proof has an invalid original receipt SHA")


def check_replay_payload(reference: dict[str, Any], replayed: dict[str, Any]) -> None:
    """Every saved semantic, RNG, teacher and opponent field must be identical."""
    if set(reference) != set(replayed):
        raise ValueError("Replayed game payload fields changed")
    if reference != replayed:
        raise ValueError("Replayed complete game differs from the original committed payload")


def archive(reference: dict[str, str], role: str) -> dict[str, str]:
    source = checked(previous.evidence_path(reference["path"]), reference["sha256"])
    relative = f"{ARCHIVE}/{role}_{reference['sha256']}{source.suffix}"
    if not ops.exists(relative):
        if ops.put(relative, source.read_bytes(), True) != reference["sha256"]:
            raise ValueError("Maintenance evidence changed during archival")
    for root in (ops.PRIMARY, ops.BACKUP):
        checked(root / relative, reference["sha256"])
    return dict(path=relative, sha256=reference["sha256"])


def archived(reference: dict[str, str]) -> Path:
    relative = Path(reference["path"])
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not relative.as_posix().startswith(ARCHIVE + "/")
    ):
        raise ValueError("Maintenance evidence archive escaped its scope")
    copies = [checked(root / relative, reference["sha256"]) for root in (ops.PRIMARY, ops.BACKUP)]
    if os.path.samestat(copies[0].stat(), copies[1].stat()):
        raise ValueError("Maintenance evidence replicas are not independent")
    return copies[1]


def source_identity() -> dict[str, Any]:
    if ops.git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("Monitor repair requires the approved development branch")
    if set(ops.git("ls-files", "--error-unmatch", *SOURCES).splitlines()) != set(SOURCES):
        raise ValueError("Monitor repair sources must all be tracked")
    if ops.git("diff", "--name-only", "HEAD", "--", *SOURCES):
        raise ValueError("Monitor repair sources differ from their local commit")
    commit = ops.git("rev-parse", "HEAD")
    ops.git("cat-file", "-e", commit + "^{commit}")
    return dict(commit=commit, files={name: sha(ops.ROOT / name) for name in SOURCES})


def check_monitor_case(
    case: dict[str, Any],
    asynchronous: dict[str, Any],
    witness: dict[str, Any],
    closures: list[dict[str, Any]],
    implementation: str,
) -> None:
    """A different resource fault cannot stand in for an intentional scan failure."""
    kind = case["kind"]
    capacity, journal = asynchronous["capacity"], asynchronous["journal"]
    if (
        kind not in {"actual_scan", "scan_error", "scan_timeout"}
        or case["calls"] < 2
        or asynchronous["implementation_sha256"] != implementation
        or asynchronous["original_resource_gap"] != 2.0
        or asynchronous["per_write_capacity_check_retained"] is not True
        or capacity["thread_alive"]
        or journal is None
        or journal["thread_alive"]
        or journal["status"] != "PASS"
        or journal["error"] is not None
        or journal["pending_segments"] != 0
        or journal["durable_sha256"] != journal["queued_sha256"]
        or journal["maximum_resource_age"] > 2.0
        or journal["maximum_write_age"] > 2.0
        or capacity["scan_timeout"] != 10.0
        or capacity["refresh_after"] != 15.0
        or capacity["maximum_snapshot_age"] != 30.0
        or capacity["maximum_success_age"] > 30.0
        or capacity["updates_original_size_cache"] is not False
        or not closures
        or any(c.get("all_job_processes_exited") is not True for c in closures)
    ):
        raise ValueError("The monitoring qualification lacks its exact resource or thread proof")
    attempts = capacity["attempts"]
    if not attempts or attempts[0]["attempt"] != 1 or attempts[0]["status"] != "PASS":
        raise ValueError("No actual successful capacity scan preceded the native child")
    if kind == "actual_scan":
        if (
            case["failure"] is not None
            or asynchronous["status"] != "PASS"
            or asynchronous["errors"]
            or capacity["status"] != "PASS"
            or capacity["error"] is not None
            or capacity["fault"] is not None
            or witness["status"] != "PASS"
            or witness["result"]["exit_code"] != 0
            or any(c.get("error") is not None or c.get("exit_code") != 0 for c in closures)
            or len(capacity["scans"]) < 2
        ):
            raise ValueError(
                "The real-scan native qualification did not pass unchanged supervision"
            )
    else:
        expected = "SCANNER_EXCEPTION" if kind == "scan_error" else "SCAN_TIMEOUT"
        fault = capacity["fault"]
        if (
            case["failure"] is None
            or case["elapsed"] >= 42
            or asynchronous["status"] != "FAIL"
            or not asynchronous["errors"]
            or capacity["status"] != "FAIL"
            or not isinstance(fault, dict)
            or fault.get("kind") != expected
            or fault.get("attempt") != 2
            or len(attempts) != 2
            or attempts[1]["attempt"] != 2
            or not capacity["error"]
            or len(capacity["scans"]) != 1
        ):
            raise ValueError(
                "Another failure cannot satisfy the intentional scanner-fault qualification"
            )
        if kind == "scan_error" and (
            fault.get("exception_type") != "OSError"
            or "Intentional capacity-scan exception" not in fault.get("message", "")
        ):
            raise ValueError("The native qualification did not observe its injected scan exception")
        if kind == "scan_timeout" and fault.get("scan_elapsed", 0) <= 10:
            raise ValueError(
                "The native qualification did not observe its exact pending-scan timeout"
            )
        resource_errors = witness.get("errors", [])
        if any("capacity" not in str(error).lower() for error in resource_errors):
            raise ValueError("An independent resource failure cannot qualify the scanner fault")
        for error in asynchronous["errors"] + [c.get("error") for c in closures if c.get("error")]:
            message = str(error).lower()
            if "capacity" not in message and not (
                resource_errors and "durable outer witness failed" in message
            ):
                raise ValueError("The injected scanner fault did not cause this native shutdown")


def qualification_references(document: dict[str, Any]) -> dict[str, dict[str, str]]:
    references = {}
    for i, case in enumerate(document["cases"]):
        references[f"qualification_{i}_monitor"] = case["monitor"]
        references[f"qualification_{i}_async"] = case["asynchronous"]
        references.update(
            {f"qualification_{i}_closed_{j}": ref for j, ref in enumerate(case["closed"])}
        )
    return references


def check_qualification(
    document: dict[str, Any], sources: dict[str, Any], paths: dict[str, Path]
) -> None:
    if (
        document.get("status") != "PASS"
        or document.get("sources") != sources
        or [case["kind"] for case in document["cases"]]
        != ["actual_scan", "scan_error", "scan_timeout"]
        or any(document.get(key) != 0 for key in ("science_games", "policy_calls", "fits"))
    ):
        raise ValueError("The actual monitoring qualification contract changed")
    implementation = sources["files"]["scripts/e6_advice_selection_monitor.py"]
    for i, case in enumerate(document["cases"]):
        check_monitor_case(
            case,
            read(paths[f"qualification_{i}_async"]),
            read(paths[f"qualification_{i}_monitor"]),
            [read(paths[f"qualification_{i}_closed_{j}"]) for j in range(len(case["closed"]))],
            implementation,
        )


def monitor_qualification() -> None:
    """Exercise actual resource sampling and fail-closed Job cleanup without a game."""
    if QPROOF.exists() or time.time() >= ops.CUTS["07:00"]:
        raise ValueError("Monitor qualification already exists or its repair window is closed")
    sources = source_identity()
    records = []
    for kind in ("actual_scan", "scan_error", "scan_timeout"):
        root = QROOT / kind
        # The production dispatcher performs this reconciliation before every
        # unit; qualification mirrors it before its resource sampler is live.
        ops.check_capacity(refresh=True)
        calls = 0
        default = monitoring.readonly_capacity

        def scan(kind: str = kind, default: Any = default) -> Any:
            nonlocal calls
            calls += 1
            if calls == 2 and kind == "scan_error":
                raise OSError("Intentional capacity-scan exception")
            if calls == 2 and kind == "scan_timeout":
                time.sleep(11.5)
            return default(ops)

        monitor = monitoring.make_monitor(ops, readonly_capacity=scan)
        command = [str(ops.PYTHON), "-B", "-c", "import time; time.sleep(42)"]
        began = time.monotonic()
        failure = None
        try:
            result = monitor.run(command, root, min(original.SCIENCE - 120, time.time() + 100), 80)
            if kind != "actual_scan" or result["exit_code"] != 0:
                raise ValueError("An injected monitoring fault failed to stop its native child")
            evidence = monitor.audit(root)
        except Exception as error:
            failure = repr(error)
            if kind == "actual_scan":
                raise
            evidence = dict(expected_failure=True)
        elapsed = time.monotonic() - began
        witness = read(root / "monitor_result.json")
        asynchronous = read(root / "async_monitor.json")
        closed = list(root.rglob("closed.json"))
        if (
            not closed
            or any(read(path).get("all_job_processes_exited") is not True for path in closed)
            or calls < 2
            or kind != "actual_scan"
            and (failure is None or elapsed >= 42)
        ):
            raise ValueError("The controlled monitoring unit did not fail closed in time")
        record = dict(
            kind=kind,
            calls=calls,
            elapsed=elapsed,
            failure=failure,
            audit=evidence,
            monitor=previous.pin(root / "monitor_result.json"),
            asynchronous=previous.pin(root / "async_monitor.json"),
            closed=[previous.pin(path) for path in closed],
            witness=witness,
        )
        check_monitor_case(
            record,
            asynchronous,
            witness,
            [read(path) for path in closed],
            sources["files"]["scripts/e6_advice_selection_monitor.py"],
        )
        records.append(record)
    publish(
        QPROOF,
        dict(
            status="PASS",
            sources=sources,
            cases=records,
            science_games=0,
            policy_calls=0,
            fits=0,
            finished_at=time.time(),
        ),
    )
    print(json.dumps(dict(status="PASS", qualification=str(QPROOF), cases=len(records))))


def register_repair(prefix: Path = PREFIX) -> None:
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Monitor repair registration cutoff")
    previous.admit(sources=True)
    context, sources = original.actual_context(), source_identity()
    proof = read(prefix)
    check_prefix(proof)
    qualification = read(QPROOF)
    qualification_refs = qualification_references(qualification)
    check_qualification(
        qualification,
        sources,
        {role: previous.pinned(ref) for role, ref in qualification_refs.items()},
    )
    closure = previous.independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(original.WORKER_LOCK),
    ):
        if (
            ops.authority_sha("status") != FAILED_STATUS
            or ops.exists(REPAIR)
            or ops.get("control/status.json").get("reason") != "ValueError('monitor time gap')"
            or {key: ops.budget_used(key) for key in COUNTS} != COUNTS
        ):
            raise ValueError("The exact original stopped cursor or accumulated budget changed")
        monitor_path = original.CONTROL / "units" / FAILED / "monitor_result.json"
        failed = read(monitor_path)
        if (
            failed.get("status") != "PASS"
            or failed.get("errors") != []
            or failed["result"]["exit_code"] != 0
        ):
            raise ValueError("This is not the exact post-exit monitor-audit failure")
        try:
            original.control.monitor.audit(monitor_path.parent)
        except ValueError as error:
            if str(error) != "monitor time gap":
                raise
        else:
            raise ValueError("The original unit no longer has its preserved monitor gap")
        references = {
            "prefix": previous.pin(prefix),
            "qualification": previous.pin(QPROOF),
            "failed_monitor": previous.pin(monitor_path),
        }
        # The prefix audit pins its implementation, stdout and bounded native closure.
        for role, value in proof.get("archive", {}).items():
            if isinstance(value, dict) and set(value) == {"path", "sha256"}:
                references["prefix_" + role] = value
        references.update(qualification_refs)
        references.update(
            {
                f"qualification_file_{i}": previous.pin(path)
                for i, path in enumerate(sorted(QROOT.rglob("*")))
                if path.is_file()
            }
        )
        archived_refs = {role: archive(ref, role) for role, ref in references.items()}
        # Source files are also retained in the independent dual archive.
        for i, name in enumerate(SOURCES):
            raw = checked(ops.ROOT / name, sources["files"][name]).read_bytes()
            relative = f"{ARCHIVE}/source_{i}_{sources['files'][name]}{Path(name).suffix}"
            if not ops.exists(relative):
                ops.put(relative, raw, True)
            archived_refs[f"source_{i}"] = dict(path=relative, sha256=sources["files"][name])
        ops.put(
            REPAIR,
            dict(
                status="REGISTERED",
                task=original.TASK,
                context=context,
                manifest=previous.MANIFEST,
                freeze=previous.FREEZE,
                original_failed_status=FAILED_STATUS,
                failed_unit=FAILED,
                sources=sources,
                evidence=archived_refs,
                required_replay=[16, 0],
                original_budget=COUNTS,
                replay_games=12,
                expected_final_physical_games=1740,
                thresholds_unchanged=True,
                registered_at=time.time(),
                exit=closure,
            ),
        )
    print(json.dumps(dict(status="REGISTERED", repair=REPAIR, sha256=sha(ops.BACKUP / REPAIR))))


def signed_repair() -> dict[str, Any]:
    previous.signed_repair()
    row: dict[str, Any] = ops.get(REPAIR)
    if (
        row.get("status") != "REGISTERED"
        or row.get("task") != original.TASK
        or row.get("manifest") != previous.MANIFEST
        or row.get("freeze") != previous.FREEZE
        or row.get("failed_unit") != FAILED
        or row.get("original_failed_status") != FAILED_STATUS
        or row.get("required_replay") != [16, 0]
        or row.get("original_budget") != COUNTS
        or row.get("replay_games") != 12
        or row.get("thresholds_unchanged") is not True
        or set(row["sources"]["files"]) != set(SOURCES)
    ):
        raise ValueError("The original monitor-repair credential changed")
    for name, digest in row["sources"]["files"].items():
        checked(ops.ROOT / name, digest)
    ops.git("cat-file", "-e", row["sources"]["commit"] + "^{commit}")
    checked(ops.PRIMARY / f"control/status_versions/{FAILED_STATUS}.json", FAILED_STATUS)
    checked(ops.BACKUP / f"control/status_versions/{FAILED_STATUS}.json", FAILED_STATUS)
    documents = {role: archived(ref) for role, ref in row["evidence"].items()}
    prefix = read(documents["prefix"])
    check_prefix(prefix)
    for name, digest in prefix["failed_unit_receipts"].items():
        for root in (ops.PRIMARY, ops.BACKUP):
            checked(root / name, digest)
    checked(
        original.CONTROL / "units" / FAILED / "monitor_result.json",
        row["evidence"]["failed_monitor"]["sha256"],
    )
    q = read(documents["qualification"])
    check_qualification(q, row["sources"], documents)
    return row


def admit(*, sources: bool = False) -> None:
    previous.admit(sources=sources)
    signed_repair()


def replay_worker(token: str) -> None:
    root = original.CONTROL / "units" / token
    expected = dict(
        token=token,
        stage="monitor_replay",
        indices=[16, 0],
        directory=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=original.SCIENCE - 120,
    )
    if (
        len(token) != 32
        or any(c not in "0123456789abcdef" for c in token)
        or read(original.CONTROL / "tickets" / f"{token}.json") != expected
        or time.time() >= expected["expires"]
        or ops.exists(REPLAY)
    ):
        raise ValueError("Invalid, expired or already completed monitor revalidation ticket")
    register_process(root / "worker")
    with controller_lock(original.WORKER_LOCK):
        admit(sources=True)
        original.gates("evaluate", [16, 0])
        with (root / "claimed").open("xb") as marker:
            marker.write(token.encode("ascii"))
            marker.flush()
            os.fsync(marker.fileno())
        for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[variable] = "1"
        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_advice_selection_work as work
        from scripts.e6_student_data import parent_model

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        lease, resource = Deadline(original.SCIENCE - 120, 570), Resources("cpu")

        def check() -> None:
            lease.check()
            resource.check()
            ops.guard()

        model, digest = parent_model(0)  # type: ignore[no-untyped-call]  # Frozen loader.
        gate_receipt, saved = work.loaded(work.GATE_PATH)
        rows = []
        teacher_queries = {mode: 0 for mode in ("P", "E", "G")}
        budget_before = ops.budget_used("evaluation")
        for scene in ops.schedule()["evaluation"][16]:
            games = {}
            name = original.eval_path(16, 0, scene["seat"])
            triple = ops.get(name)
            for mode in ("P", "E", "G"):
                check()
                old_name = name.removesuffix(".json") + f"_{mode}.json"
                receipt, reference = work.loaded(old_name)
                expected_identity = dict(
                    scene=scene,
                    parent=0,
                    model=digest,
                    mode=mode,
                    capture_root=False,
                    gate=gate_receipt["sha256"] if mode == "G" else None,
                    manifest=ops.authority_sha("manifest"),
                )
                if receipt != triple["arms"][mode] or receipt["identity"] != expected_identity:
                    raise ValueError(
                        "The replay source is not the original registered complete arm"
                    )
                budget_index = ops.budget_used("evaluation")
                budget_sha = ops.reserve("evaluation", [16, 0, scene["seat"], mode])
                budget_files = list(
                    (ops.BACKUP / "budget/evaluation").glob(f"{budget_index:04}_*.json")
                )
                if len(budget_files) != 1 or sha(budget_files[0]) != budget_sha:
                    raise ValueError("The replay did not obtain its exact new physical reservation")
                budget_path = budget_files[0].relative_to(ops.BACKUP).as_posix()
                value = work.run(
                    scene, model, 0, mode, check, False, saved["model"] if mode == "G" else None
                )
                check_replay_payload(reference, value)
                teacher_queries[mode] += value["queries"]
                new_name = (
                    f"control/repairs/monitor_gap_01_replays/{token}/{scene['seat']}_{mode}.json"
                )
                fresh = work.checkpoint(
                    new_name,
                    value,
                    identity=expected_identity,
                    original=dict(path=old_name, sha256=sha(ops.BACKUP / old_name)),
                    replay_token=token,
                    budget_sha256=budget_sha,
                    budget_path=budget_path,
                )
                rows.append(
                    dict(
                        original=old_name,
                        original_receipt_sha256=sha(ops.BACKUP / old_name),
                        replay=new_name,
                        replay_receipt_sha256=sha(ops.BACKUP / new_name),
                        budget_sha256=budget_sha,
                        budget_path=budget_path,
                        budget_index=budget_index,
                        payload_sha256=fresh["sha256"],
                    )
                )
                games[mode] = value
            work.validate_triple(games["P"], games["E"], games["G"])
        ops.put(
            f"control/repairs/monitor_gap_01_replays/{token}/complete.json",
            dict(
                status="PASS",
                token=token,
                failed_unit=FAILED,
                games=12,
                rows=rows,
                complete_payload_equality=True,
                teacher_queries=teacher_queries,
                budget_before=budget_before,
                budget_after=ops.budget_used("evaluation"),
            ),
        )


def check_complete_replay(token: str, complete: dict[str, Any]) -> None:
    """Bind each of the twelve real reruns to its old arm and new physical reservation."""
    ordered = [
        (original.eval_path(16, 0, seat).removesuffix(".json") + f"_{mode}.json", seat, mode)
        for seat in range(4)
        for mode in ("P", "E", "G")
    ]
    if (
        complete.get("status") != "PASS"
        or complete.get("token") != token
        or complete.get("failed_unit") != FAILED
        or complete.get("games") != 12
        or complete.get("complete_payload_equality") is not True
        or len(complete["rows"]) != 12
        or [entry["original"] for entry in complete["rows"]] != [item[0] for item in ordered]
        or complete["budget_before"] < 588
        or complete["budget_after"] != complete["budget_before"] + 12
        or complete["budget_after"] > ops.CAPS["evaluation"]
    ):
        raise ValueError(
            "The completed replay lacks its twelve unique expected arms and reservations"
        )
    prefix = read(archived(ops.get(REPAIR)["evidence"]["prefix"]))
    for position, (entry, (old_name, seat, mode)) in enumerate(
        zip(complete["rows"], ordered, strict=True)
    ):
        new_name = f"control/repairs/monitor_gap_01_replays/{token}/{seat}_{mode}.json"
        budget_index = complete["budget_before"] + position
        budget_path = Path(entry["budget_path"])
        if (
            entry["original_receipt_sha256"] != prefix["failed_unit_receipts"][old_name]
            or entry["replay"] != new_name
            or entry["budget_index"] != budget_index
            or budget_path.parent.as_posix() != "budget/evaluation"
            or not budget_path.name.startswith(f"{budget_index:04}_")
        ):
            raise ValueError("A replay arm lost its exact original identity or new budget slot")
        for role in ("original", "replay"):
            for asset in (ops.PRIMARY, ops.BACKUP):
                checked(asset / entry[role], entry[role + "_receipt_sha256"])
        source, replay = ops.get(old_name), ops.get(new_name)
        if (
            replay["identity"] != source["identity"]
            or replay["replay_token"] != token
            or replay["original"] != dict(path=old_name, sha256=entry["original_receipt_sha256"])
            or replay["sha256"] != entry["payload_sha256"]
            or replay["budget_sha256"] != entry["budget_sha256"]
            or replay["budget_path"] != entry["budget_path"]
        ):
            raise ValueError("The replay receipt does not bind its source, full payload and budget")
        for receipt in (source, replay):
            payload = Path(receipt["payload"])
            if payload.is_absolute() or ".." in payload.parts:
                raise ValueError("A replay payload escaped the task asset roots")
            copies = [
                checked(asset / payload, receipt["sha256"]) for asset in (ops.PRIMARY, ops.BACKUP)
            ]
            if os.path.samestat(copies[0].stat(), copies[1].stat()):
                raise ValueError("Replay payload replicas are not physically independent")
        for asset in (ops.PRIMARY, ops.BACKUP):
            checked(asset / budget_path, entry["budget_sha256"])
        reservation = ops.get(entry["budget_path"])
        if reservation["stage"] != "evaluation" or reservation["logical"] != [16, 0, seat, mode]:
            raise ValueError("The physical replay reservation belongs to a different logical arm")


def validated_replay() -> dict[str, Any]:
    row: dict[str, Any] = ops.get(REPLAY)
    token = row["token"]
    if row.get("status") != "PASS" or row.get("failed_unit") != FAILED or row.get("games") != 12:
        raise ValueError("The monitor replay has not been admitted")
    root = original.CONTROL / "units" / token
    checked(root / "monitor_result.json", row["monitor_sha256"])
    control.monitor.audit(root)
    name = f"control/repairs/monitor_gap_01_replays/{token}/complete.json"
    if row["complete_path"] != name:
        raise ValueError("The replay credential lost its fixed completion receipt")
    for asset in (ops.PRIMARY, ops.BACKUP):
        checked(asset / name, row["complete_sha256"])
    check_complete_replay(token, ops.get(name))
    return row


def dispatch_replay() -> None:
    if ops.exists(REPLAY):
        validated_replay()
        return
    if (
        time.time() + 720 >= original.SCIENCE
        or ops.CAPS["evaluation"] - ops.budget_used("evaluation") < 12
    ):
        raise TimeoutError(
            "The next complete replay unit cannot fit its bound or physical allowance"
        )
    admit()
    token = uuid.uuid4().hex
    root = original.CONTROL / "units" / token
    ops.ticket(
        token,
        dict(
            token=token,
            stage="monitor_replay",
            indices=[16, 0],
            directory=str(root),
            manifest=ops.authority_sha("manifest"),
            expires=original.SCIENCE - 120,
        ),
    )
    result = control.monitor.run(
        [str(ops.PYTHON), "-m", MODULE, "worker", token, "monitor_replay", "16", "0"],
        root,
        original.SCIENCE - 120,
        600,
    )
    witness = read(root / "monitor_result.json")
    checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
    if witness["status"] != "PASS" or result["exit_code"] != 0:
        raise ValueError("The original unit replay did not pass its new native supervision")
    audit = control.monitor.audit(root)
    complete_name = f"control/repairs/monitor_gap_01_replays/{token}/complete.json"
    complete = ops.get(complete_name)
    check_complete_replay(token, complete)
    ops.put(
        REPLAY,
        dict(
            status="PASS",
            token=token,
            failed_unit=FAILED,
            games=12,
            complete_path=complete_name,
            complete_sha256=sha(ops.BACKUP / complete_name),
            monitor_sha256=sha(root / "monitor_result.json"),
            result=result,
            audit=audit,
            original_receipts_preserved=True,
            admitted_at=time.time(),
        ),
    )
    validated_replay()


def science() -> None:
    dispatch_replay()
    _old_science()


def install() -> None:
    previous.install()
    ops.MODULE, ops.admit = MODULE, admit
    control.monitor = monitoring.make_monitor(ops)
    control.science = science


def main(argv: list[str]) -> None:
    if argv == ["qualify-monitor"]:
        monitor_qualification()
        return
    if argv and argv[0] == "register":
        parser = argparse.ArgumentParser()
        parser.add_argument("--prefix-proof", type=Path, default=PREFIX)
        args = parser.parse_args(argv[1:])
        register_repair(args.prefix_proof)
        return
    install()
    signed_repair()
    if len(argv) >= 3 and argv[0] == "worker":
        _, token, stage, *indices = argv
        if stage == "monitor_replay" and indices == ["16", "0"]:
            replay_worker(token)
        else:
            validated_replay()
            original.worker(token, stage, [int(i) for i in indices])
    elif len(argv) == 1 and argv[0] in {"run", "supervise", "seal", "witness", "finalize"}:
        getattr(control, argv[0])()
    else:
        raise ValueError("Invalid monitor repair command")


if __name__ == "__main__":
    main(sys.argv[1:])
