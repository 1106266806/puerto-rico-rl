"""Actual final-entry gradient recovery and real main-chat support revisions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read, sha
from experiment_ops.native import controller_lock, register

from f21_mixed_repair import bridge, control, statistics, storage
from f21_mixed_repair.protocol import TABLES, keys


def require_planned_failure(result: dict[str, Any], boundary: str) -> None:
    """An unrelated startup error cannot count as the registered interruption."""
    raw = read(Path(result["directory"]) / "stdout.log")
    expected = "planned " + boundary.replace("_", "-") + " interruption"
    if result["exit_code"] == 0 or expected not in raw.get("error", ""):
        raise Refused("failure does not match the registered injection")


def qualify(m: dict[str, Any], path: Path) -> dict[str, Any]:
    if m["domain"] != "qualification":
        raise Refused("qualification domain required")
    root = Path(m["evidence"]) / "qualification"
    register(root)
    with controller_lock(root):
        if (root / "claim.json").exists():
            raise Refused("duplicate qualification/old terminal retained")
        publish(
            root / "claim.json",
            {"manifest": str(path), "sha256": sha(path), "identity": register(root)},
        )
        publish(root / "preflight.json", control.preflight(m, path))
        failures = []
        for target, boundary, expected in ((1, "before_commit", 0), (2, "after_commit", 2)):
            args = [
                "--label",
                "commit_boundary",
                "--arm",
                "M",
                "--rep",
                "0",
                "--target",
                str(target),
            ]
            failed = control.unit(
                m, path, "train", *args, "--fail-at", boundary, allow_failure=True
            )
            require_planned_failure(failed, boundary)
            if failed["exit_code"] == 0 or storage.progress(m, "commit_boundary")[0] != expected:
                raise Refused("actual commit boundary differs")
            before = list(storage.case(m, "commit_boundary").glob("updates/u*/attempts/*/state.pt"))
            control.unit(m, path, "train", *args)
            if storage.progress(m, "commit_boundary")[0] != target:
                raise Refused("bad post-crash cursor")
            if boundary == "after_commit" and len(
                list(storage.case(m, "commit_boundary").glob("updates/u*/attempts/*/state.pt"))
            ) != len(before):
                raise Refused("committed gradient recomputed")
            if boundary == "before_commit":
                import torch
                from ops_reliability.training import decoded_state, equal

                _, committed_state = storage.progress(m, "commit_boundary")
                if committed_state is None:
                    raise Refused("recomputed committed state missing")
                equal(
                    decoded_state(torch.load(before[0], map_location="cpu", weights_only=False)),
                    decoded_state(
                        torch.load(committed_state, map_location="cpu", weights_only=False)
                    ),
                )
            failures.append(failed)
        history = read(Path(m["inherited_history"]["path"]))
        cases = []
        for rep in range(3):
            for arm in ("C", "M"):
                prefix = f"s{rep}{arm}"

                def task(
                    suffix: str, target: int, prefix: str = prefix, arm: str = arm, rep: int = rep
                ) -> tuple[str, list[str]]:
                    return "train", [
                        "--label",
                        prefix + suffix,
                        "--arm",
                        arm,
                        "--rep",
                        str(rep),
                        "--target",
                        str(target),
                    ]

                control.batch(m, path, [task("_continuous", 9), task("_clean", 4)])
                control.batch(m, path, [task("_clean", 9), task("_fault", 4)])
            issue = ("control_inventory_namespace", "output_encoding", "startup_argv")[rep]
            spec, controller = bridge.prepare(
                m, path, f"s{rep}_paired_fault", "M", rep, issue, history
            )
            control.event(m, "REAL_AGENT_REPAIR_WAIT", replicate=rep, issue=issue, spec=str(spec))
            repaired = bridge.wait(m, spec, controller)
            history = repaired["history"]
            for arm in ("C", "M"):
                labels = ",".join(
                    f"s{rep}{arm}" + suffix for suffix in ("_continuous", "_clean", "_fault")
                )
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
                    raise Refused("actual gradient recovery differs")
                cases.append(
                    {
                        "replicate": rep,
                        "arm": arm,
                        "comparison": proof,
                        "repair": repaired,
                        "command": result,
                    }
                )
                publish(root / "cases" / f"s{rep}{arm}.json", cases[-1])
            control.event(m, "RECOVERY_PAIR_PASSED", replicate=rep)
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
            if failed["exit_code"] == 0 or (d / "receipt.json").exists() != committed:
                raise Refused("evaluation commit boundary differs")
            attempt = next(d.glob("attempts/*/games.json"))
            before_data = read(attempt)
            control.unit(m, path, "evaluate", *args)
            receipt = storage.verify(m, d)
            if read(d / receipt["identity"]["data_file"])["rows"] != before_data["rows"]:
                raise Refused("recomputed evaluation differs")
            if committed and len(list(d.glob("attempts/*/games.json"))) != 1:
                raise Refused("committed game repeated")
            failures.append(failed)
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
        rows = statistics.rows(m, "qualification", tuple(TABLES), qualified=True)
        if len(rows) != 384:
            raise Refused("384 qualification games required")
        sizes = [
            p.stat().st_size
            for p in storage.run_root(m).glob("training/*/updates/u*/attempts/*/state.pt")
        ]
        import shutil

        required = control.required_storage("main", max(sizes))
        free = {k: shutil.disk_usage(m[k]).free for k in ("primary", "backup")}
        if min(free.values()) < required + 10 * 1024**3:
            raise Refused("retained checkpoint budget and reserve do not fit")
        result = {
            "status": "PASS",
            "science": m["science"],
            "inputs": m["inputs"],
            "source_hashes": m["source_hashes"],
            "cases": cases,
            "qualification_updates": 162,
            "qualification_samples": 331776,
            "qualification_games": 384,
            "replay_games": 384,
            "boundary_failures": failures,
            "additional_boundary_updates": 2,
            "uncommitted_gradient_attempts": 1,
            "uncommitted_game_attempts": 4,
            "history": history,
            "storage": {
                "required_bytes_each": required,
                "free": free,
                "max_state_bytes": max(sizes),
            },
            "actual_sol_repair": True,
        }
        publish(root / "qualification_result.json", result)
        return result
