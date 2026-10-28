"""Actual final-entry evaluation recovery, repair and 360-game qualification."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read, sha
from experiment_ops.native import controller_lock, register

from f21_mixed_robustness import bridge, control, statistics, storage
from f21_mixed_robustness.protocol import TABLES, keys


def qualify(m: dict[str, Any], path: Path) -> dict[str, Any]:
    if m["domain"] != "qualification":
        raise Refused("qualification-only seed domain required")
    root = Path(m["evidence"]) / "qualification"
    register(root)
    with controller_lock(root):
        if (root / "claim.json").exists():
            raise Refused("duplicate qualification/old failure preserved")
        publish(
            root / "claim.json",
            {"manifest": str(path), "sha256": sha(path), "identity": register(root)},
        )
        preflight = control.preflight(m, path)
        publish(root / "preflight.json", preflight)
        failures = []
        # Both real interruption boundaries use the final worker; no training calculations.
        for index, boundary, committed in ((0, "before_commit", False), (1, "after_commit", True)):
            result = control.unit(
                m,
                path,
                "evaluate",
                "--split",
                "qualification",
                "--model",
                "F21",
                "--table",
                "E",
                "--index",
                str(index),
                "--fail-at",
                boundary,
                allow_failure=True,
            )
            d = storage.directory(m, "qualification", "F21", "E", index)
            if result["exit_code"] == 0 or (d / "receipt.json").exists() != committed:
                raise Refused("actual commit-boundary behavior differs")
            attempts = list(d.glob("attempts/*/games.json"))
            before_data = read(attempts[-1])["rows"]
            control.unit(
                m,
                path,
                "evaluate",
                "--split",
                "qualification",
                "--model",
                "F21",
                "--table",
                "E",
                "--index",
                str(index),
            )
            receipt = storage.verify(m, d)
            if read(d / receipt["identity"]["data_file"])["rows"] != before_data:
                raise Refused("recomputed or inherited four-seat block differs")
            if committed and len(list(d.glob("attempts/*/games.json"))) != 1:
                raise Refused("committed unit recomputed")
            failures.append(result)
        prior = read(Path(m["inherited_history"]["path"]))
        for issue in ("control_inventory_namespace", "output_encoding", "startup_argv"):
            spec, controller = bridge.prepare(m, path, issue, "A", 0, issue, prior)
            control.event(m, "REAL_AGENT_REPAIR_WAIT", issue=issue, spec=str(spec))
            repaired = bridge.wait(m, spec, controller)
            prior = repaired["history"]
            publish(root / (issue + "_result.json"), repaired)
        tasks = [
            (
                "evaluate",
                [
                    "--split",
                    "qualification",
                    "--model",
                    name,
                    "--table",
                    table,
                    "--index",
                    str(index),
                ],
            )
            for name, table, index in keys("qualification", qualified=True)
        ]
        for i in range(0, len(tasks), 2):
            control.batch(m, path, tasks[i : i + 2])
        for table in TABLES:
            control.unit(m, path, "replay", "--table", table)
        storage.exact(m, qualified=True)
        data = statistics.rows(m, "qualification", tuple(TABLES), qualified=True)
        if len(data) != 360:
            raise Refused("360 qualification games required")
        # A random-opponent block is actually rerun without committing, proving paired stream reset.
        comparison = control.unit(m, path, "random_equivalence")
        result = {
            "status": "PASS",
            "science": m["science"],
            "inputs": m["inputs"],
            "source_hashes": m["source_hashes"],
            "qualification_games": 360,
            "replay_games": 360,
            "updates": 0,
            "samples": 0,
            "boundary_failures": failures,
            "random_equivalence": comparison,
            "history": prior,
            "actual_sol_repair": True,
        }
        publish(root / "qualification_result.json", result)
        return result
