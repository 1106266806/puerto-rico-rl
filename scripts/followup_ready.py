"""Explicit qualification, fixed schedules and full remaining-budget gates."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read, sha

from scripts.followup_ops import CONTROL, check_freeze, get, manifest, put


def extra() -> None:
    from scripts.followup_supervisor import dispatch

    for group in ("C0M", "C1M"):
        for mode in ("argmax", "sample"):
            dispatch(
                f"qual_fresh_{group}_{mode}",
                ["scripts/followup_fresh_eval.py", "qual_eval", group, "--policy", mode],
                8 * 300,
                8,
            )


def budget() -> dict[str, Any]:
    m = manifest()
    bounds = {}
    for group in ("C0M", "C1M"):
        durations = []
        for variant in ("base", "cold", "logger", "resume_collection", "resume_optimization"):
            row = get(f"timing/qualification/{group}/{variant}/0065.json")
            if row is None:
                raise ValueError("complete update timing missing")
            durations.append(row["seconds_with_save"])
        bounds[group] = max(durations)
    block_times = []
    for path in (Path(m["primary"]) / "eval").rglob("*.json"):
        row = read(path)
        if "seconds_with_save" in row:
            block_times.append(row["seconds_with_save"])
    if not block_times:
        raise ValueError("new entry timings missing")
    # Maintenance is bounded by the measured wrapper/native startup + audit costs, floor1200.
    overhead = sum(
        read(p)["result"].get("seconds", 0)
        for p in (CONTROL / "commands").glob("fault_*/accepted.json")
    )
    overhead = max(1200.0, overhead)
    raw = sum(64 * v for v in bounds.values()) + 256 * max(block_times) + overhead
    required = raw * 1.5 + 7200
    available = m["window"]["compute_end"] - time.time()
    result = dict(
        enter_production=required < available,
        update_bounds=bounds,
        max_eval_block_seconds=max(block_times),
        maintenance=overhead,
        raw_seconds=raw,
        risk_multiplier=1.5,
        recovery_reserve=7200,
        required_seconds=required,
        available_seconds=available,
        at=time.time(),
    )
    publish(CONTROL / "budget_gate.json", result)
    put("control/budget_gate.json", result)
    return result


def ready() -> None:
    m = manifest()
    check_freeze()
    required = []
    for group in ("C0M", "C1M"):
        for variant in (
            "base",
            "cold",
            "logger",
            "stop_collection",
            "resume_collection",
            "stop_optimization",
            "resume_optimization",
        ):
            required.append(f"train_{group}_{variant}")
            row = get(f"qualification/train_{group}_{variant}.json")
            if row is None or row["status"] != (
                "INJECTED" if variant.startswith("stop_") else "PASS"
            ):
                raise ValueError("recovery qualification incomplete")
    for case in ("native", "worker-exit", "worker-ipc", "evaluation"):
        required.append("fault_" + case)
    for group in ("C0S", "C1S", "C0M", "C1M"):
        for mode in ("argmax", "sample"):
            required.append(f"equivalence_{group}_{mode}")
            for table in [f"T{i}" for i in range(1, 7)]:
                for index in range(4):
                    if get(f"eval/equivalence/{group}_64_{mode}/{table}/{index:02}.json") is None:
                        raise ValueError("full old-path equivalence missing")
    for mode in ("H_role", "H_other"):
        required.append("qual_hybrid_" + mode)
    for group in ("C0M", "C1M"):
        for mode in ("argmax", "sample"):
            required.append(f"qual_fresh_{group}_{mode}")
    evidence = {}
    for label in required:
        path = CONTROL / "commands" / label / "accepted.json"
        if read(path)["status"] != "PASS":
            raise ValueError("native command not accepted")
        evidence[label] = sha(path)
    tree = ET.parse(CONTROL / "contracts04.xml").getroot()
    if any(
        int(s.get("failures", "0")) or int(s.get("errors", "0")) for s in tree.iter("testsuite")
    ):
        raise ValueError("contract failures")
    if sum(int(s.get("tests", "0")) for s in tree.iter("testsuite")) != 15:
        raise ValueError("contract count incomplete")
    analysis_tests = ET.parse(CONTROL / "analysis_contracts01.xml").getroot()
    if (
        any(
            int(s.get("failures", "0")) or int(s.get("errors", "0"))
            for s in analysis_tests.iter("testsuite")
        )
        or sum(int(s.get("tests", "0")) for s in analysis_tests.iter("testsuite")) != 2
    ):
        raise ValueError("analysis/budget contract incomplete")
    result = dict(
        status="PASS",
        execution_sha256=sha(CONTROL / "execution.json"),
        commands=evidence,
        contract_sha256=sha(CONTROL / "contracts04.xml"),
        analysis_contract_sha256=sha(CONTROL / "analysis_contracts01.xml"),
        actual_full_equivalence_games=768,
        at=time.time(),
    )
    publish(CONTROL / "qualification_ready.json", result)
    put("control/qualification_ready.json", result)
    plan = dict(
        protocol=m["protocol"],
        manifest_sha256=sha(CONTROL / "manifest.json"),
        execution_sha256=sha(CONTROL / "execution.json"),
        qualification_sha256=sha(CONTROL / "qualification_ready.json"),
        window=m["window"],
        controller="controller01",
        outer="outer01",
        command=["scripts/followup_controller.py", "outer"],
        requests=str(CONTROL / "agent_requests"),
        F1_games=256,
        F2_new_updates=128,
        F3_games=1024,
    )
    publish(CONTROL / "night_plan.json", plan)
    put("control/night_plan.json", plan)


def schedule() -> None:
    from puerto_rico.rl.expert_pool_credit import TABLES, evaluation_episode

    rows = []
    for stage in ("F1", "F3"):
        for table in TABLES:
            for i in range(4):
                for seat in range(4):
                    row = evaluation_episode(table, i, seat)
                    if stage == "F3":
                        digest = hashlib.sha256(
                            json.dumps(
                                ["EXPERT_POOL_CREDIT_FOLLOWUP_01", 9500000, "eval-game", table, i],
                                separators=(",", ":"),
                            ).encode()
                        ).digest()
                        row.update(
                            seed=int.from_bytes(digest[:4], "big") & 0x7FFFFFFF,
                            stream="credit-followup/evaluation",
                        )
                    rows.append(dict(stage=stage, spec=row))
    put(
        "control/evaluation_schedule.json",
        dict(
            rows=rows,
            F1_conditions=["H_role", "H_other"],
            F3_conditions=[
                f"{g}_{u}_{mode}"
                for u in (64, 128)
                for g in ("C0M", "C1M")
                for mode in ("argmax", "sample")
            ],
            production_games=1280,
            at=time.time(),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["extra", "ready", "budget", "schedule"])
    globals()[p.parse_args().mode]()
