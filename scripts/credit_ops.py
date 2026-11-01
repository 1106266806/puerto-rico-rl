"""Immutable credit-experiment metadata and dual-copy I/O, without Torch imports."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
from experiment_ops.core import (
    checked,
    copy_verified,
    encoded,
    io,
    publish,
    publish_bytes,
    read,
    sha,
)

CONTROL = ROOT / "runs/engineering_validation/expert_pool_credit_01"
ID = "EXPERT_POOL_CREDIT_01"


def manifest():
    return read(CONTROL / "manifest.json")


def put(relative, value):
    m = manifest()
    if time.time() >= m["window"]["writer_end"]:
        raise TimeoutError("credit writer cutoff")
    data = encoded(value)
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / relative, data)
    a, b = (io(Path(m[k]) / relative) for k in ("primary", "backup"))
    checked(b, sha(a))
    if os.path.samestat(a.stat(), b.stat()):
        raise ValueError("credit backup aliases primary")
    return sha(a)


def get(relative):
    m = manifest()
    a, b = (Path(m[k]) / relative for k in ("primary", "backup"))
    if not io(a).exists() and not io(b).exists():
        return None
    checked(b, sha(a))
    return read(a)


def prepare():
    parent = ROOT / "runs/engineering_validation/expert_pool_p2_01/manifest.json"
    old = read(parent)
    checked(parent, "385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5")
    if time.time() >= old["window"]["network_end"]:
        raise TimeoutError("engineering cutoff")
    session = Path(
        "C:/Users/Lenovo/.codex/sessions/2026/10/30/rollout-2026-10-30T20-19-54-01a18c8a-b7f9-7592-98f1-51228a2004f5_01a18cc0-9651-7f22-9e7d-525b30bb8a4f.jsonl"
    )
    import json

    contexts = []
    with session.open(encoding="utf-8") as stream:
        for line in stream:
            if '"type":"turn_context"' in line:
                row = json.loads(line)
                if row.get("type") == "turn_context":
                    contexts.append(row)
    context = contexts[-1]
    p = context["payload"]
    if (p.get("model"), p.get("effort")) != ("gpt-6.1-sol", "xhigh"):
        raise ValueError("actual context is not Sol/xhigh")
    seal = (
        ROOT / "runs/engineering_validation/expert_pool_p2_diag_01/storage_v2/delivery_seal01.json"
    )
    if read(seal)["status"] != "COMPLETE_DIAGNOSTIC_NO_EXTENSION":
        raise ValueError("parent not sealed")
    value = dict(
        protocol=ID,
        thread_id=old["thread_id"],
        window=old["window"],
        primary="D:/PuertoRicoArtifacts/" + ID,
        backup="C:/Users/Lenovo/PuertoRicoArtifactBackup/" + ID,
        experts=old["experts"],
        expert_backup=old["expert_backup"],
        authorization="prompts/prompt145_EXPERT_POOL_CREDIT_IMPLEMENTATION.md",
        authorization_sha256=sha(ROOT / "prompts/prompt145_EXPERT_POOL_CREDIT_IMPLEMENTATION.md"),
        review_sha256=sha(ROOT / "reports/report196_EXPERT_POOL_P2_CREDIT_REVIEW_AND_NEXT_PLAN.md"),
        parent_seal_sha256=sha(seal),
        requests=str(CONTROL / "agent_requests"),
        seed_root=9400000,
        groups=["C0S", "C1M", "C1S", "C0M"],
        updates=64,
        eval_blocks=384,
        created_at=time.time(),
        context=dict(
            model=p["model"],
            effort=p["effort"],
            turn_id=p["turn_id"],
            timestamp=context["timestamp"],
            source=str(session),
            service_tier=p.get("service_tier", "default"),
        ),
    )
    publish(CONTROL / "manifest.json", value)
    put("control/manifest.json", value)
    ledger = Path(
        "D:/PuertoRicoArtifacts/EXPERT_POOL_P2_DIAG_01/revisions/storage_int_v2/control/inherited_history07.json"
    )
    put(
        "control/inherited_history00.json",
        dict(
            parent_sha256=sha(ledger),
            inherited=read(ledger),
            attempts=[],
            policy="schema2 per-root cumulative ten; no reset",
        ),
    )
    for name in ("expert_manifest.json", "manifest.json"):
        # Expert pool's actual asset manifest is located by the immutable loader below.
        candidate = Path(old["experts"]) / name
        if candidate.exists():
            copy_verified(candidate, Path(value["primary"]) / "sources" / name)
            copy_verified(candidate, Path(value["backup"]) / "sources" / name)
    print(
        json.dumps(dict(manifest_sha256=sha(CONTROL / "manifest.json"), context=value["context"]))
    )


def precheck():
    m = manifest()
    expected = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
    files = {}
    for key in ("experts", "expert_backup"):
        asset_manifest = Path(m[key]) / "control/expert_manifest.json"
        checked(asset_manifest, expected)
        for relative, digest in read(asset_manifest)["files"].items():
            checked(Path(m[key]) / relative, digest)
            files[key + "/" + relative] = digest
    parent = ROOT / "runs/engineering_validation/expert_pool_p2_diag_01/storage_v2"
    frozen = read(parent / "execution.json")
    for name, digest in frozen["files"].items():
        checked(ROOT / name, digest)
    import psutil

    from scripts.training_process_safety import identity

    exits = read(parent / "final_external_exit01.json")
    survivors, unknown = [], []
    population = {}
    for path in list(parent.glob("**/native/*.json")) + list(parent.glob("**/identity.json")):
        row = read(path)
        if "pid" in row and "created_ticks" in row:
            population[row["pid"], str(row["created_ticks"])] = row
    if len(population) < exits["registered_identities"]:
        raise ValueError("parent native identity enumeration incomplete")
    for row in population.values():
        current = identity(row["pid"])
        if current is not None and current.created_ticks == int(row["created_ticks"]):
            survivors.append(row)
        elif current is None and psutil.pid_exists(row["pid"]):
            unknown.append(row)
    if survivors or unknown:
        raise ValueError(f"parent exit unproven: {survivors=} {unknown=}")
    value = dict(
        status="PASS",
        expert_manifest_sha256=expected,
        assets=files,
        original_files_checked=len(frozen["files"]),
        registered_identities=len(population),
        survivors=survivors,
        unknown=unknown,
        parent_seal_sha256=m["parent_seal_sha256"],
    )
    publish(CONTROL / "precheck.json", value)
    put("control/precheck.json", value)
    copy_verified(
        Path(m["experts"]) / "control/expert_manifest.json",
        Path(m["primary"]) / "sources/expert_manifest.json",
    )
    copy_verified(
        Path(m["experts"]) / "control/expert_manifest.json",
        Path(m["backup"]) / "sources/expert_manifest.json",
    )


def freeze():
    import subprocess

    m = manifest()
    if time.time() >= m["window"]["network_end"]:
        raise TimeoutError("freeze after engineering cutoff")
    changed = subprocess.check_output(["git", "diff", "--name-only"], cwd=ROOT, text=True).strip()
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True
    ).strip()
    if changed or staged:
        raise ValueError("source must be locally committed before freeze")
    names = subprocess.check_output(
        [
            "git",
            "ls-files",
            "src",
            "scripts",
            "experiment_ops",
            "tests",
            "configs",
            "pyproject.toml",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    for name in ("scripts/credit_work.py", "src/puerto_rico/rl/expert_pool_credit_train.py"):
        if name not in names:
            raise ValueError("new execution source is not committed")
    files = {name: sha(ROOT / name) for name in names if (ROOT / name).is_file()}
    value = dict(
        status="FROZEN",
        manifest_sha256=sha(CONTROL / "manifest.json"),
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        files=files,
        environment=environment(),
        at=time.time(),
        source_scope="all tracked engine, adapters, execution, tests, config",
    )
    publish(CONTROL / "execution.json", value)
    put("control/execution.json", value)
    for name in files:
        for key in ("primary", "backup"):
            copy_verified(ROOT / name, Path(m[key]) / "sources/repository" / name)


def check_freeze():
    e = read(CONTROL / "execution.json")
    if e["manifest_sha256"] != sha(CONTROL / "manifest.json"):
        raise ValueError("frozen parent identity mismatch")
    for relative, digest in e["files"].items():
        checked(ROOT / relative, digest)
    if e["environment"] != environment():
        raise ValueError("frozen interpreter/package environment changed")
    m = manifest()
    for key in ("experts", "expert_backup"):
        checked(
            Path(m[key]) / "control/expert_manifest.json",
            "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd",
        )
    return e


def environment():
    import importlib.metadata as metadata

    versions, fingerprints = {}, {}
    for name in ("torch", "numpy", "psutil"):
        distribution = metadata.distribution(name)
        versions[name] = distribution.version
        for item in distribution.files or []:
            text = str(item).replace("\\", "/")
            if (
                text.endswith(".dist-info/METADATA")
                or text.endswith("torch/version.py")
                or text.endswith(".pyd")
            ):
                path = Path(distribution.locate_file(item))
                if path.is_file():
                    fingerprints[str(path)] = sha(path)
    fingerprints[sys.executable] = sha(Path(sys.executable))
    return dict(
        python=sys.version,
        interpreter=sys.executable,
        versions=versions,
        files=fingerprints,
        scope="interpreter, package metadata, version and extension modules; unchanged venv",
    )


def admit():
    m = manifest()
    e = check_freeze()
    gate = read(CONTROL / "qualification_ready.json")
    if gate["status"] != "PASS" or gate["execution_sha256"] != sha(CONTROL / "execution.json"):
        raise ValueError("qualification not bound to frozen execution")
    heartbeat = read(CONTROL / "heartbeat_trigger.json")
    if (
        heartbeat.get("manifest_sha256"),
        heartbeat.get("model"),
        heartbeat.get("effort"),
        heartbeat.get("origin"),
    ) != (sha(CONTROL / "manifest.json"), "gpt-6.1-sol", "xhigh", "scheduled_heartbeat"):
        raise ValueError("genuine scheduled heartbeat missing")
    if (
        heartbeat.get("thread_id") != m["thread_id"]
        or heartbeat.get("automation_id") != "credit-1536"
    ):
        raise ValueError("heartbeat thread/automation binding mismatch")
    import json
    from datetime import datetime

    matched = None
    with Path(heartbeat["source"]).open(encoding="utf-8") as stream:
        for line in stream:
            if '"type":"turn_context"' in line:
                candidate = json.loads(line)
                if candidate.get("type") == "turn_context" and candidate["payload"].get(
                    "turn_id"
                ) == heartbeat.get("turn_id"):
                    matched = candidate
    if matched is None or matched["timestamp"] != heartbeat["context_timestamp"]:
        raise ValueError("actual heartbeat turn_context not found")
    if (matched["payload"].get("model"), matched["payload"].get("effort")) != (
        "gpt-6.1-sol",
        "xhigh",
    ):
        raise ValueError("actual heartbeat model/effort differs")
    if (
        datetime.fromisoformat(matched["timestamp"].replace("Z", "+00:00")).timestamp()
        < m["created_at"]
    ):
        raise ValueError("heartbeat context predates this task")
    if gate["plan_sha256"] != sha(CONTROL / "night_plan.json"):
        raise ValueError("qualified controller plan changed")
    budget = read(CONTROL / "budget_gate.json")
    if (
        not budget["enter_production"]
        or time.time() + budget["required_seconds"] >= m["window"]["compute_end"]
    ):
        raise ValueError("complete budget no longer fits")
    value = dict(
        status="PASS",
        execution_sha256=sha(CONTROL / "execution.json"),
        qualification_sha256=sha(CONTROL / "qualification_ready.json"),
        heartbeat_sha256=sha(CONTROL / "heartbeat_trigger.json"),
        budget_sha256=sha(CONTROL / "budget_gate.json"),
        commit=e["commit"],
        at=time.time(),
    )
    publish(CONTROL / "production_admission.json", value)
    put("control/production_admission.json", value)


def ready():
    import xml.etree.ElementTree as ET

    m = manifest()
    execution = check_freeze()
    for relative, digest in execution["files"].items():
        copies = [Path(m[key]) / "sources/repository" / relative for key in ("primary", "backup")]
        for path in copies:
            checked(path, digest)
        if os.path.samestat(io(copies[0]).stat(), io(copies[1]).stat()):
            raise ValueError("frozen source backup is an alias")
    tests = CONTROL / "contracts04.xml"
    control_tests = CONTROL / "control_contracts02.xml"
    suites = list(ET.parse(tests).iter("testsuite")) + list(
        ET.parse(control_tests).iter("testsuite")
    )
    if not suites or any(
        int(s.get("failures", 0)) or int(s.get("errors", 0)) or int(s.get("skipped", 0))
        for s in suites
    ):
        raise ValueError("contract tests not passed")
    if sum(int(s.get("tests", 0)) for s in suites) != 23:
        raise ValueError("qualification contract count differs from required23")
    evidence, update_bounds = {}, {}
    for group in m["groups"]:
        labels = [f"full03_{group}_{mode}" for mode in ("base", "cold", "logger")]
        labels += [
            f"full03_{group}_{location}_{mode}"
            for location in ("collection", "optimization")
            for mode in ("stop", "resume")
        ]
        for label in labels:
            path = CONTROL / "commands" / label / "accepted.json"
            if read(path)["status"] != "PASS":
                raise ValueError("actual entry not accepted")
            evidence[str(path.relative_to(CONTROL))] = sha(path)
        for mode, location in (
            ("cold", "full"),
            ("logger", "full"),
            ("resume", "collection"),
            ("resume", "optimization"),
        ):
            if get(f"qualification/full03/{group}_{mode}_{location}.json")["status"] != "PASS":
                raise ValueError("full-state comparison missing")
        bounds = [
            get(f"timing/qualification/full03/{group}/{i:04}.json")["seconds_with_save"]
            for i in (1, 2, 3)
        ]
        public = CONTROL / "commands" / f"public_{group}" / "accepted.json"
        if read(public)["status"] != "PASS":
            raise ValueError("public entry cold qualification missing")
        entry_time = read(CONTROL / "entry_receipts" / f"cold_{group}_entry03.json")
        if entry_time["status"] != "PASS" or not 0 < entry_time["seconds"] <= 600:
            raise ValueError("public entry complete time invalid")
        bounds.append(entry_time["seconds"])
        evidence[str(public.relative_to(CONTROL))] = sha(public)
        if not all(0 < t <= 600 for t in bounds):
            raise ValueError("complete update qualification failed")
        update_bounds[group] = max(bounds)
    conditions = (
        "init_argmax",
        "init_sample",
        "C0S_argmax",
        "C1M_sample",
        "C1S_argmax",
        "C0M_sample",
        "Random",
        "E6",
    )
    blocks = []
    for condition in conditions:
        path = CONTROL / "commands" / f"eval_{condition}" / "accepted.json"
        if read(path)["status"] != "PASS":
            raise ValueError("evaluation entry not accepted")
        evidence[str(path.relative_to(CONTROL))] = sha(path)
        independent = CONTROL / "commands" / f"independent_eval_{condition}" / "accepted.json"
        if read(independent)["status"] != "PASS":
            raise ValueError("independent qualification worlds not validated")
        evidence[str(independent.relative_to(CONTROL))] = sha(independent)
        for table in (*[f"T{i}" for i in range(1, 7)], "R", "Bridge"):
            row = get(f"qualification/evaluation/{condition}/{table}/00.json")
            if not row or not 0 < row["seconds_with_save"] <= 300:
                raise ValueError("evaluation path incomplete")
            blocks.append(row["seconds_with_save"])
            independent_row = get(f"qualification/independent_evaluation/{condition}/{table}.json")
            if (
                not independent_row
                or independent_row["status"] != "PASS"
                or not 0 < independent_row["seconds_with_save"] <= 300
            ):
                raise ValueError("independent four-seat qualification incomplete")
            blocks.append(independent_row["seconds_with_save"])
    for case in ("native", "worker-exit", "worker-ipc", "transaction", "models", "evaluation"):
        path = CONTROL / "commands" / f"fault_{case}" / "accepted.json"
        if read(path)["status"] != "PASS":
            raise ValueError("failure rehearsal incomplete")
        evidence[str(path.relative_to(CONTROL))] = sha(path)
    schedule = get("control/schedule.json")
    checked(ROOT / "src/puerto_rico/rl/expert_pool_credit.py", schedule["generator_sha256"])
    for item in schedule["training"].values():
        if item["rows"] != 131076:
            raise ValueError("finite training prefix incomplete")
        for key in ("primary", "backup"):
            checked(Path(m[key]) / item["path"], item["sha256"])
    evaluation = get("schedule/evaluation.json")
    if (
        evaluation["count"],
        evaluation["conditions"],
        evaluation["total_games"],
        len(evaluation["rows"]),
    ) != (128, 12, 1536, 128):
        raise ValueError("finite evaluation manifest incomplete")
    checked(Path(m["primary"]) / "schedule/evaluation.json", schedule["evaluation_sha256"])
    plan = dict(
        schema=1,
        protocol=ID,
        manifest_sha256=sha(CONTROL / "manifest.json"),
        execution_sha256=sha(CONTROL / "execution.json"),
        controller="controller01",
        outer="outer01",
        groups=m["groups"],
        updates_each=64,
        evaluation_blocks=384,
        window=m["window"],
        command=["scripts/credit_supervisor.py", "outer"],
        recovery="new operational revision; never restart terminal",
    )
    publish(CONTROL / "night_plan.json", plan)
    put("control/night_plan.json", plan)
    overhead = (
        17 * 90 + 600
    )  # mandatory waits + conservative startup/exit/maintenance + bounded audit
    raw = sum(64 * t for t in update_bounds.values()) + 384 * max(blocks) + overhead
    required = raw * 1.5 + 7200
    budget = dict(
        enter_production=time.time() + required < m["window"]["compute_end"],
        update_max_seconds=update_bounds,
        evaluation_max_seconds=max(blocks),
        startup_exit_resource_wait_maintenance_allowance=overhead,
        raw_seconds=raw,
        risk_multiplier=1.5,
        recovery_reserve_seconds=7200,
        required_seconds=required,
        available_seconds=m["window"]["compute_end"] - time.time(),
        at=time.time(),
    )
    publish(CONTROL / "budget_gate.json", budget)
    put("control/budget_gate.json", budget)
    value = dict(
        status="PASS",
        execution_sha256=sha(CONTROL / "execution.json"),
        contract_tests_sha256=sha(tests),
        control_tests_sha256=sha(control_tests),
        actual_entry_evidence=evidence,
        budget_sha256=sha(CONTROL / "budget_gate.json"),
        plan_sha256=sha(CONTROL / "night_plan.json"),
        historical_safety_inheritance=(
            "unchanged p2_native/monitor/storage plus new native fault rehearsals"
        ),
        production_started=False,
        heartbeat_status="PENDING_REAL_TRIGGER"
        if not (CONTROL / "heartbeat_trigger.json").exists()
        else "TRIGGER_EXISTS_PENDING_ADMISSION",
    )
    publish(CONTROL / "qualification_ready.json", value)
    put("control/qualification_ready.json", value)
    print(budget)


def history():
    inherited = get("control/inherited_history00.json")
    old = inherited["inherited"]
    counts = dict(old["attempts_by_issue"])
    increments = {
        "sandbox_hardlink_permission": 1,
        "supplemental_legacy_process_probe": 1,
        "credit_training_reexport": 1,
        "automation_target_binding": 1,
    }
    for issue, rounds in increments.items():
        counts[issue] = counts.get(issue, 0) + rounds
    result = dict(
        parent_sha256=sha(Path(manifest()["primary"]) / "control/inherited_history00.json"),
        attempts_by_issue=counts,
        no_reset=True,
        aggregate_resource_events=old["aggregate_resource_events"],
        repair=[dict(issue=k, added=v) for k, v in increments.items()],
        recorded_at=time.time(),
        evidence=[
            (
                "control_contracts01.xml retained hardlink failure; "
                "control_contracts02.xml same assertions elevated PASS"
            ),
            (
                "G0 registered_identities count parsed from raw native population; "
                "109 exact identities checked"
            ),
            "F401 removed explicit re-export; corrected before full03, no production involved",
            "automation create required destination=thread; corrected actual credit-1536 ACTIVE",
        ],
        development_revisions=[
            dict(
                name="full01",
                disposition="three healthy engineering updates; source preparation superseded",
            ),
            dict(
                name="full02",
                disposition=(
                    "healthy base/cold/logger; idle qualifier stopped "
                    "before final entry qualification"
                ),
            ),
            dict(
                name="full03",
                disposition=(
                    "current full qualification; same engineering seed, distinct attempts"
                ),
            ),
        ],
        scientific_training_updates=0,
        qualification_scope="receipts and interruption logs independent of production",
    )
    publish(CONTROL / "inherited_history01.json", result)
    put("control/inherited_history01.json", result)
    config = Path("C:/Users/Lenovo/.codex/automations/credit-1536/automation.toml")
    for key in ("primary", "backup"):
        copy_verified(config, Path(manifest()[key]) / "control/automation_config01.toml")
    put(
        "control/automation_configured01.json",
        dict(
            automation_id="credit-1536",
            status="ACTIVE",
            interval_minutes=30,
            config_sha256=sha(config),
            true_scheduled_trigger="PENDING_SEPARATE_EVIDENCE",
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["prepare", "precheck", "history", "freeze", "ready", "admit"]
    )
    globals()[parser.parse_args().mode]()
