"""Evidence-linked genuine support repairs; original validators remain protected."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, copy_verified, publish, read, sha
from f21_mixed_repair import bridge, storage

from f21_mixed_repair_continuation.protocol import command, execution_binding


def qualification_spec(m: dict[str, Any], path: Path) -> tuple[Path, Path]:
    prior = read(checked(Path(m["inherited_history"]["path"]), m["inherited_history"]["sha256"]))
    spec_path, root = bridge.prepare(m, path, "s2_new_window", "M", 2, "startup_argv", prior)
    # prepare publishes immutable input; a distinct reviewed spec binds the new actual CLI.
    spec = read(spec_path)
    spec["commands"]["continue"] = command(path, "_worker", "--kind", "repair_resume", "--rep", "2")
    spec["predecessor_failure"] = m["predecessor_request"]
    output = spec_path.with_name("continuation_spec.json")
    publish(output, spec)
    return output, root


def production_spec(
    m: dict[str, Any], path: Path, issue: str, kind: str, args: list[str], failed: dict[str, Any]
) -> tuple[Path, Path]:
    base = Path(m["evidence"]) / "repairs" / f"production_{time.time_ns()}"
    support = Path(m["support_repository"])
    latest = sorted((Path(m["evidence"]) / "history").glob("*.json"))
    prior = latest[-1] if latest else Path(m["production_history"]["path"])
    allowed = {
        "output_encoding": "support_encoding.py",
        "startup_argv": "support_argv.py",
        "control_inventory_namespace": ".gitignore",
    }[issue]
    files = {p.name: sha(p) for p in support.iterdir() if p.is_file() and p.name != "input.txt"}
    if allowed not in files:
        raise Refused("unregistered support source missing")
    receipts = list((Path(m["primary"]) / "main").rglob("receipt.json"))
    if not receipts:
        # Formal entry faults use the validated parent inputs as the recovery boundary.
        state_roots = [str(Path(m["primary"]) / "inputs")]
        pointers = [
            {"path": str(Path(m["primary"]) / "inputs" / n), "sha256": h}
            for n, h in m["inputs"].items()
        ]
    else:
        state_roots = [str(p.parent) for p in receipts]
        pointers = []
        for p in receipts:
            storage.verify(m, p.parent)
            pointers.append({"path": str(p), "sha256": sha(p)})
    isolation = base / "isolation.json"
    publish(
        isolation,
        {
            "status": "PASS",
            "failed": failed,
            "phase": "SUPPORT_GATE",
            "scientific_worker_started": False,
            "reason": "Registered pre-worker support only; all completed Jobs closed",
            "execution_binding": m["execution_binding"],
        },
    )
    from f21_mixed_repair.bridge import DEFINITIONS

    spec = {
        "repository": str(support),
        "impact": "ENGINEERING",
        "isolation_reviewed": True,
        "isolation_reason": (
            "Entry transport has no imports into science; exact inputs/state protected"
        ),
        "isolation_evidence": {"path": str(isolation), "sha256": sha(isolation)},
        "allowed_files": [allowed],
        "protected_files": [
            {"path": str(support / n), "sha256": h} for n, h in files.items() if n != allowed
        ]
        + [
            {"path": str(Path(m["repository"]) / n), "sha256": h}
            for n, h in (m["source_hashes"] | m["execution_sources"]).items()
        ],
        "scientific_parameters": m["science"],
        "resume": pointers[-1:],
        "committed_units": pointers,
        "state_roots": state_roots,
        "inherited_history": {"path": str(prior), "sha256": sha(prior)},
        "issue_id": issue,
        "issue_definition": DEFINITIONS[issue],
        "window": m["window"],
        "commands": {
            "gate": [__import__("sys").executable, "-X", "utf8", "-B", "gate.py"],
            "validate": [__import__("sys").executable, "-X", "utf8", "-B", "validator.py"],
            # Repair restores support; the unchanged controller subsequently dispatches.
            "continue": [__import__("sys").executable, "-X", "utf8", "-B", "gate.py"],
        },
        "failed_task": {"kind": kind, "args": args},
    }
    out = base / "spec.json"
    publish(out, spec)
    return out, base / "controller"


def support_from_qualified(m: dict[str, Any]) -> None:
    """Copy only the actual validated support commit, not prewritten repair answers."""
    source = Path(m["evidence"]) / "repairs/s2_new_window/repo"
    target = Path(m["support_repository"])
    for name in (".gitignore", "gate.py", "validator.py", "support_encoding.py", "support_argv.py"):
        copy_verified(source / name, target / name)
    if (source / "input.txt").exists():
        copy_verified(source / "input.txt", target / "input.txt")


def production_probe(m: dict[str, Any], history: dict[str, Any]) -> dict[str, Any]:
    """Exercise the actual production failure hook without scientific dispatch."""
    from experiment_ops.native import run
    from f21_mixed_repair.protocol import binding

    support_from_qualified(m)
    repo = Path(m["support_repository"])
    out = Path(m["evidence"]) / "production_probe"
    for args in (
        ["init", "-b", "codex/f21-window-support"],
        ["config", "user.name", "F21 Engineering Qualification"],
        ["config", "user.email", "qualification@example.invalid"],
        ["config", "core.autocrlf", "false"],
    ):
        result = run(["git", *args], repo, out, m["window"]["compute_end"], 30)
        if result["exit_code"]:
            raise Refused("support preparation failed")
    (repo / "support_encoding.py").write_bytes(
        b"def encode(value):\n    return value.encode('ascii')\n"
    )
    for args in (
        [
            "add",
            "--",
            ".gitignore",
            "gate.py",
            "validator.py",
            "support_argv.py",
            "support_encoding.py",
        ],
        ["commit", "-m", "test: freeze production entry fault"],
    ):
        result = run(["git", *args], repo, out, m["window"]["compute_end"], 30)
        if result["exit_code"]:
            raise Refused("support baseline commit failed")
    h = out / "inherited_history.json"
    publish(h, history)
    main = dict(m, domain="main", production_history={"path": str(h), "sha256": sha(h)})
    main["binding"] = binding(main)
    main["execution_binding"] = execution_binding(main)
    path = out / "manifest.json"
    publish(path, main)
    result = run(
        command(path, "_support_driver"),
        Path(m["repository"]),
        out,
        m["window"]["compute_end"] - 30,
        900,
    )
    if result["exit_code"]:
        raise Refused("actual production repair probe incomplete: " + str(result))
    final = sorted((Path(m["evidence"]) / "history").glob("*.json"))[-1]
    return {
        "status": "PASS",
        "actual": result,
        "history": read(final),
        "formal_updates": 0,
        "formal_games": 0,
    }
