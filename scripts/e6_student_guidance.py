"""Sequential G1 controller: full roots, outcome-blind selection, full pairs."""

# ruff: noqa: E402 -- standalone controller bootstrap.
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil
from experiment_ops.core import checked, read
from experiment_ops.native import controller_lock, register

from scripts import e6_student_rev02_monitor as monitor
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_guidance_selection import infer, match_roots
from scripts.e6_student_query import seed


def startup() -> None:
    readings = []
    while time.time() + 540 < ops.cutoff("07:30"):
        ops.guard()
        readings.append(dict(at=time.time(), available=psutil.virtual_memory().available))
        if len(readings) >= 2 and all(r["available"] >= 11.25 * 2**30 for r in readings[-2:]):
            ops.put(
                "guidance/startup_headroom.json", dict(readings=readings, required=11.25 * 2**30)
            )
            return
        time.sleep(30)
    raise TimeoutError("guidance startup reached protected dispatch boundary")


def unit(command: str, *indexes: int) -> None:
    if time.time() + 540 >= ops.cutoff("07:30"):
        raise TimeoutError("single G1 unit cannot fit maximum plus recovery reserve")
    suffix = command + "_" + "_".join(f"{i:03}" for i in indexes)
    result = monitor.run(
        [
            str(ops.PYTHON),
            "-m",
            "scripts.e6_student_guidance_worker",
            command,
            *(str(i) for i in indexes),
        ],
        ops.CONTROL / ("g1_outer_" + suffix),
        ops.cutoff("07:30"),
        420,
    )
    if result["exit_code"] != 0:
        raise ValueError("G1 actual worker/closure failed: " + json.dumps(result))


def main() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        ops.freeze_check()
        qualification = ops.get("qualification/G0_complete.json")
        if qualification["status"] != "PASS":
            raise ValueError("G0 must be complete before G1")
        if ops.get("qualification/boundary_acceptance.json")["status"] != "PASS":
            raise ValueError("G0 special building/production boundaries are incomplete")
        original = ops.BACKUP / (
            "control/freeze_versions/" + qualification["source_freeze"] + ".json"
        )
        checked(original, qualification["source_freeze"])
        for row in read(original)["files"]:
            checked(ROOT / row["path"], row["sha256"])
        plan_name = "guidance/plan.json"
        if not (ops.PRIMARY / plan_name).exists():
            ops.put(
                plan_name,
                dict(
                    status="REGISTERED_BEFORE_G1",
                    complete_root_games=384,
                    selected_roots=96,
                    paired_continuations=768,
                    parent_count=3,
                    classes=4,
                    per_class=8,
                    seat_quota=2,
                    max_round=6,
                    repeats=4,
                    formal_updates=0,
                    ppo_updates=0,
                    selection=(
                        "One lowest SHA candidate per game/class is sufficient; fixed "
                        "parent/class/seat/repeat slots, SHA-ordered augmenting matching; "
                        "one root per original four-seat scenario."
                    ),
                    inference="10000 root bootstrap replicates stratified by parent/class",
                    gates="docs/e6-student-guidance-imitation-protocol.md section 5 unchanged",
                    source_freeze=ops.authority_sha("freeze"),
                    G0_freeze=qualification["source_freeze"],
                ),
            )
        if not (ops.PRIMARY / "guidance/startup_headroom.json").exists():
            startup()
        paths, candidates = [], []
        for index in range(384):
            name = f"guidance/collection/attempt00/{index:03}.json"
            if not (ops.PRIMARY / name).exists():
                unit("collect", index)
            row = ops.get(name)
            if row["status"] != "PASS" or row["completed_games"] != 1:
                raise ValueError("preserved G1 root failure requires bounded engineering review")
            paths.append(dict(index=index, receipt=name, sha256=row["sha256"]))
            candidates.extend(row["roots"])
            ops.put(
                "control/status.json",
                dict(
                    stage="G1_ROOT_COLLECTION",
                    completed=len(paths),
                    total=384,
                    paired_continuations=0,
                    formal_updates=0,
                    ppo_updates=0,
                ),
            )
            if (index + 1) % 4 == 0:
                print(json.dumps(dict(stage="G1_ROOT_COLLECTION", completed=index + 1)), flush=True)
        if not (ops.PRIMARY / "guidance/collection_complete.json").exists():
            ops.put(
                "guidance/collection_complete.json", dict(status="PASS", games=384, paths=paths)
            )
        selection_name = "guidance/selection.json"
        if not (ops.PRIMARY / selection_name).exists():
            try:
                selected = match_roots(candidates)
            except ValueError as error:
                if not str(error).startswith("G1_COVERAGE_INSUFFICIENT"):
                    raise
                ops.put(
                    selection_name,
                    dict(
                        status="G1_COVERAGE_INSUFFICIENT",
                        error=str(error),
                        candidate_count=len(candidates),
                        complete_root_games=384,
                        continuations=0,
                    ),
                )
                ops.put(
                    "control/status.json",
                    dict(
                        stage="G1_COVERAGE_INSUFFICIENT",
                        dispatch_allowed=False,
                        root_games=384,
                        formal_updates=0,
                        ppo_updates=0,
                    ),
                )
                return
            ops.put(
                selection_name,
                dict(
                    status="PASS",
                    roots=selected,
                    candidate_count=len(candidates),
                    outcome_fields_read=False,
                ),
            )
        if ops.get(selection_name)["status"] != "PASS":
            return
        pairs = []
        for root in range(96):
            for repeat in range(4):
                name = f"guidance/paired/{root:02}_{repeat}.json"
                if not (ops.PRIMARY / name).exists():
                    unit("paired", root, repeat)
                row = ops.get(name)
                if row["status"] != "PASS" or row["completed_continuations"] != 2:
                    raise ValueError("G1 paired continuation failure")
                pairs.append(row)
                ops.put(
                    "control/status.json",
                    dict(
                        stage="G1_PAIRED_CONTINUATIONS",
                        completed=len(pairs) * 2,
                        total=768,
                        root_games=384,
                        formal_updates=0,
                        ppo_updates=0,
                    ),
                )
            print(
                json.dumps(dict(stage="G1_PAIRED_CONTINUATIONS", completed=len(pairs) * 2)),
                flush=True,
            )
        result = infer(pairs, seed("G", "bootstrap"))
        result.update(root_games=384, continuations=768, formal_updates=0, ppo_updates=0)
        ops.put("guidance/result.json", result)
        ops.put(
            "control/status.json",
            dict(
                stage=result["status"],
                dispatch_allowed=False,
                root_games=384,
                continuations=768,
                formal_updates=0,
                ppo_updates=0,
                next_action="A/B implementation/entry admission"
                if result["status"] == "G1_ADMITTED"
                else "Complete report and seal; no imitation or TEST",
            ),
        )
        print(json.dumps({k: v for k, v in result.items() if k != "roots"}), flush=True)


if __name__ == "__main__":
    main()
