"""Complete only missing qualifications, with explicit predecessor evidence."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, publish, read, sha
from experiment_ops.native import controller_lock, register
from f21_mixed_repair import statistics, storage
from f21_mixed_repair.control import event, required_storage
from f21_mixed_repair.protocol import TABLES, keys
from f21_mixed_repair.qualification import require_planned_failure

from f21_mixed_repair_continuation import control, recovery


def qualify(m: dict[str, Any], path: Path) -> dict[str, Any]:
    if m["domain"] != "qualification":
        raise Refused("qualification domain required")
    root = Path(m["evidence"]) / "qualification"
    register(root)
    with controller_lock(root):
        if (root / "claim.json").exists():
            raise Refused("duplicate qualification; terminal remains immutable")
        publish(
            root / "claim.json",
            {"manifest": str(path), "sha256": sha(path), "identity": register(root)},
        )
        publish(root / "preflight.json", control.preflight(m, path, None))
        inherited = []
        for rep in range(3):
            for arm in ("C", "M"):
                for suffix in ("_continuous", "_clean", "_fault"):
                    count, _ = storage.progress(m, f"s{rep}{arm}{suffix}", full=True)
                    if count != (4 if rep == 2 and suffix == "_fault" else 9):
                        raise Refused("migrated exact qualification cursor differs")
                if rep < 2:
                    item = m["inherited_cases"][f"s{rep}{arm}"]
                    old = read(checked(Path(item["path"]), item["sha256"]))
                    if not all(
                        old["comparison"][k]
                        for k in (
                            "eighth_state_exact",
                            "decoded_full_state_exact",
                            "next_batch_exact",
                            "next_gradient_update_exact",
                        )
                    ):
                        raise Refused("predecessor case did not pass original comparator")
                    inherited.append(item)
        spec, controller = recovery.qualification_spec(m, path)
        event(m, "REAL_AGENT_REPAIR_WAIT", issue="startup_argv", spec=str(spec))
        repaired = control.wait_revision(m, spec, controller)
        cases = []
        for arm in ("C", "M"):
            labels = ",".join(f"s2{arm}{s}" for s in ("_continuous", "_clean", "_fault"))
            result = control.unit(m, path, "compare", "--label", labels)
            proof = read(Path(result["directory"]) / "stdout.log")
            if not all(
                proof[k]
                for k in (
                    "eighth_state_exact",
                    "decoded_full_state_exact",
                    "next_batch_exact",
                    "next_gradient_update_exact",
                )
            ):
                raise Refused("new-window actual update differs")
            case = {
                "replicate": 2,
                "arm": arm,
                "comparison": proof,
                "command": result,
                "repair": repaired,
            }
            publish(root / "cases" / f"s2{arm}.json", case)
            cases.append(case)
        production = recovery.production_probe(m, repaired["history"])
        failures = []
        for index, boundary, committed in ((0, "before_commit", False), (1, "after_commit", True)):
            args = [
                "--split",
                "qualification",
                "--model",
                "F21",
                "--table",
                "E",
                "--index",
                str(index),
            ]
            failed = control.unit(
                m, path, "evaluate", *args, "--fail-at", boundary, allow_failure=True
            )
            require_planned_failure(failed, boundary)
            d = storage.directory(m, "qualification", "F21", "E", index)
            if (d / "receipt.json").exists() != committed:
                raise Refused("evaluation commit boundary differs")
            before = read(next(d.glob("attempts/*/games.json")))
            control.unit(m, path, "evaluate", *args)
            receipt = storage.verify(m, d)
            if read(d / receipt["identity"]["data_file"])["rows"] != before["rows"]:
                raise Refused("interrupted evaluation recomputation differs")
            if committed and len(list(d.glob("attempts/*/games.json"))) != 1:
                raise Refused("committed transaction recomputed")
            failures.append(failed)
        tasks = [
            (
                "evaluate",
                ["--split", "qualification", "--model", n, "--table", t, "--index", str(i)],
            )
            for n, t, i in keys("qualification", qualified=True)
        ]
        for i in range(0, len(tasks), 2):
            control.batch(m, path, tasks[i : i + 2])
        for table in TABLES:
            control.unit(m, path, "replay", "--table", table)
        storage.exact(m, qualified=True)
        if len(statistics.rows(m, "qualification", tuple(TABLES), qualified=True)) != 384:
            raise Refused("complete qualification evaluation absent")
        sizes = [
            p.stat().st_size
            for p in storage.run_root(m).glob("training/*/updates/u*/attempts/*/state.pt")
        ]
        required = required_storage("main", max(sizes))
        free = {k: shutil.disk_usage(m[k]).free for k in ("primary", "backup")}
        if min(free.values()) < required + 10 * 1024**3:
            raise Refused("complete retained states and reserve cannot fit")
        result = {
            "status": "PASS",
            "science": m["science"],
            "inputs": m["inputs"],
            "source_hashes": m["source_hashes"],
            "execution_sources": m["execution_sources"],
            "inherited_cases": inherited,
            "new_cases": cases,
            "migration": m["migration"],
            "qualification_updates": 162,
            "qualification_samples": 331776,
            "new_qualification_updates": 10,
            "qualification_games": 384,
            "replay_games": 384,
            "additional_boundary_updates": 2,
            "uncommitted_gradient_attempts": 1,
            "uncommitted_game_attempts": 4,
            "boundary_failures": failures,
            "history": production["history"],
            "production_entry_repair": production,
            "actual_sol_repair": True,
            "storage": {
                "required_bytes_each": required,
                "free": free,
                "max_state_bytes": max(sizes),
            },
        }
        publish(root / "qualification_result.json", result)
        return result
