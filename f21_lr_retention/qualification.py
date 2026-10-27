"""Same-source, actual PPO recovery and genuine main-chat support repair."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read, sha
from experiment_ops.native import controller_lock, register

from f21_lr_retention import bridge, control, storage


def qualify(m: dict[str, Any], path: Path) -> dict[str, Any]:
    if m["domain"] != "qualification":
        raise Refused("qualification seed domain required")
    root = Path(m["evidence"]) / "qualification"
    register(root)
    with controller_lock(root):
        if (root / "claim.json").exists():
            raise Refused("qualification already claimed; failed attempt remains immutable")
        publish(
            root / "claim.json",
            {"manifest": str(path), "sha256": sha(path), "identity": register(root)},
        )
        preflight = control.preflight(m, path)
        publish(root / "preflight.json", preflight)
        # Actual gradient/receipt crash boundaries, independent of the six equivalence cases.
        boundary = "commit_boundary"
        from experiment_ops.native import run

        from f21_lr_retention.protocol import command

        boundary_failures = []
        for target, failure, expected in ((1, "before_commit", 0), (2, "after_commit", 2)):
            failed = run(
                command(
                    path,
                    sha(path),
                    "_worker",
                    "--kind",
                    "train",
                    "--label",
                    boundary,
                    "--arm",
                    "A",
                    "--rep",
                    "0",
                    "--target",
                    str(target),
                    "--fail-at",
                    failure,
                ),
                Path(m["repository"]),
                root / "boundaries",
                m["window"]["compute_end"] - 30,
                900,
            )
            if failed["exit_code"] == 0 or storage.progress(m, boundary)[0] != expected:
                raise Refused("actual commit crash boundary did not preserve expected cursor")
            control.unit(
                m,
                path,
                "train",
                "--label",
                boundary,
                "--arm",
                "A",
                "--rep",
                "0",
                "--target",
                str(target),
            )
            if storage.progress(m, boundary)[0] != target:
                raise Refused("committed update repeated or missing after crash recovery")
            boundary_failures.append(failed)
        history = read(Path(m["inherited_history"]["path"]))
        cases: list[dict[str, Any]] = []
        for rep in range(3):
            for arm in ("A", "B"):
                prefix = f"s{rep}{arm}"
                continuous, clean, fault = (prefix + x for x in ("_continuous", "_clean", "_fault"))
                control.event(m, "RECOVERY_STARTED", arm=arm, replicate=rep)
                control.batch(
                    m,
                    path,
                    [
                        (
                            "train",
                            [
                                "--label",
                                continuous,
                                "--arm",
                                arm,
                                "--rep",
                                str(rep),
                                "--target",
                                "9",
                            ],
                        ),
                        (
                            "train",
                            ["--label", clean, "--arm", arm, "--rep", str(rep), "--target", "4"],
                        ),
                    ],
                )
                control.batch(
                    m,
                    path,
                    [
                        (
                            "train",
                            ["--label", clean, "--arm", arm, "--rep", str(rep), "--target", "9"],
                        ),
                        (
                            "train",
                            ["--label", fault, "--arm", arm, "--rep", str(rep), "--target", "4"],
                        ),
                    ],
                )
                issue = ("control_inventory_namespace", "output_encoding", "startup_argv")[rep]
                spec, revision_root = bridge.prepare(m, path, fault, arm, rep, issue, history)
                control.event(
                    m, "REAL_AGENT_REPAIR_PENDING", spec=str(spec), root=str(revision_root)
                )
                repair = bridge.wait(m, spec, revision_root)
                history = repair["history"]
                result = control.unit(
                    m, path, "compare", "--label", ",".join((continuous, clean, fault))
                )
                proof = read(Path(result["directory"]) / "stdout.log")
                cases.append(
                    {
                        "arm": arm,
                        "replicate": rep,
                        "comparison": proof,
                        "comparison_command": result,
                        "repair": repair,
                        "revision_spec": str(spec),
                        "revision_spec_sha256": sha(spec),
                    }
                )
                publish(root / "cases" / (prefix + ".json"), cases[-1])
                control.event(m, "RECOVERY_PASSED", arm=arm, replicate=rep)
        # Actual four-seat evaluation on both frozen tables uses the same production worker.
        control.batch(
            m,
            path,
            [
                (
                    "evaluate",
                    [
                        "--split",
                        "qualification",
                        "--model",
                        "F21",
                        "--table",
                        table,
                        "--index",
                        "0",
                    ],
                )
                for table in ("strategic", "experts")
            ],
        )
        from f21_lr_retention.protocol import storage_budget

        for case in cases:
            for key in (
                "decoded_full_state_exact",
                "next_batch_exact",
                "next_gradient_update_exact",
            ):
                if case["comparison"][key] is not True:
                    raise Refused("actual recovery qualification failed")
        sizes = [
            p.stat().st_size
            for p in storage.run_root(m).glob("training/*/updates/u*/attempts/*/state.pt")
        ]
        budget = storage_budget(m, max(sizes))
        if budget["status"] != "PASS":
            raise Refused("complete retained-checkpoint storage budget not available")
        result = {
            "status": "PASS",
            "source_hashes": m["source_hashes"],
            "inputs": m["inputs"],
            "science": m["science"],
            "cases": cases,
            "qualification_updates": 162,
            "qualification_samples": 331776,
            "qualification_games": 8,
            "additional_boundary_committed_updates": 2,
            "boundary_failures": boundary_failures,
            "history": history,
            "storage": budget,
            "at": time.time(),
            "scope": "Actual Strategic/LR recovery; component failure matrix bound separately",
        }
        publish(root / "qualification_result.json", result)
        return result
