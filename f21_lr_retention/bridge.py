"""Real main-chat engineering requests, preserving scientific resume identities."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from experiment_ops import revision
from experiment_ops.core import Refused, publish, read, sha
from experiment_ops.native import controller_lock, run

from f21_lr_retention import storage
from f21_lr_retention.protocol import command

DEFINITIONS = {
    "control_inventory_namespace": (
        "Control Git inventory includes isolated rehearsal repositories as source"
    ),
    "output_encoding": "Outer UTF8 text encoding and newline preservation",
    "startup_argv": "Outer argument transport preserves argument boundaries and Unicode",
}


def prepare(
    m: dict[str, Any],
    manifest: Path,
    label: str,
    arm: str,
    rep: int,
    issue: str,
    prior: dict[str, Any],
) -> tuple[Path, Path]:
    """Freeze an isolated support repository before producing any agent request."""
    base = Path(m["evidence"]) / "repairs" / label
    repo = base / "repo"
    repo.mkdir(parents=True, exist_ok=False)
    common = f"""from pathlib import Path
import subprocess,sys
from f21_lr_retention.protocol import load
from f21_lr_retention.storage import progress
m=load(Path({str(manifest)!r}),{sha(manifest)!r})
assert progress(m,{label!r})[0]==4, 'resume cursor changed'
"""
    gate = (
        common
        + """argv=['git','ls-files','--cached','--others','--exclude-standard','-z']
names=subprocess.check_output(argv).split(b'\\0')
names={x.decode('utf8') for x in names if x}
required={'.gitignore','gate.py','validator.py','support_encoding.py','support_argv.py'}
assert required<=names, 'required dependency hidden'
for name in names:
    assert Path(name).is_file(), 'missing/nonregular source: '+name
from support_encoding import encode
assert encode('资格中文')=='资格中文'.encode('utf8')
from support_argv import build
code="import sys;assert sys.argv[1]=='中文 单参数'"
args=[sys.executable,'-X','utf8','-B','-c',code,'中文 单参数']
subprocess.run(build(args),check=True,timeout=30)
"""
    )
    validator = """import subprocess,sys
subprocess.run([sys.executable,'-X','utf8','-B','gate.py'],check=True,timeout=120)
for name in ['gate.py','validator.py','support_encoding.py','support_argv.py']:
    assert subprocess.run(['git','check-ignore','-q',name]).returncode==1, 'required file hidden'
"""
    files = {
        ".gitignore": "runs/\n",
        "gate.py": gate,
        "validator.py": validator,
        "support_encoding.py": "def encode(value):\n    return value.encode('ascii')\n"
        if issue == "output_encoding"
        else "def encode(value):\n    return value.encode('utf8')\n",
        "support_argv.py": "def build(value):\n    return ' '.join(value).split()\n"
        if issue == "startup_argv"
        else "def build(value):\n    return list(value)\n",
    }
    for name, text in files.items():
        (repo / name).write_bytes(text.encode("utf8"))

    def git(args: list[str], cwd: Path = repo) -> None:
        result = run(["git", *args], cwd, base / "preparation", m["window"]["compute_end"], 30)
        if result["exit_code"] != 0:
            raise Refused(f"support repository preparation failed: {result}")

    git(["init", "-b", "codex/f21-support-qualification"])
    git(["config", "user.name", "F21 Engineering Qualification"])
    git(["config", "user.email", "qualification@example.invalid"])
    git(["config", "core.autocrlf", "false"])
    git(["add", "--", *files])
    git(["commit", "-m", "test: freeze support boundary and original validation"])
    if issue == "control_inventory_namespace":
        for name in ("rehearsal01", "rehearsal02"):
            path = repo / name
            path.mkdir()
            git(["init"], path)
            (path / "input.txt").write_bytes(b"qualification repository\n")
    selected = {
        "control_inventory_namespace": ".gitignore",
        "output_encoding": "support_encoding.py",
        "startup_argv": "support_argv.py",
    }[issue]
    scientific = []
    for i in range(1, 5):
        directory = storage.case(m, label) / "updates" / f"u{i:04}"
        storage.verify(m, directory)
        scientific.append(directory)
    isolation = base / "isolation.json"
    publish(
        isolation,
        {
            "status": "PASS",
            "reason": (
                "Only isolated pre-entry support code changes; no support imports in scientific "
                "worker; all committed states and frozen dependencies pinned."
            ),
            "source_hashes": m["source_hashes"],
            "binding": m["binding"],
            "planned_qualification_fault": True,
        },
    )
    history = base / "inherited_history.json"
    publish(history, prior)
    protected = [
        {"path": str(repo / name), "sha256": sha(repo / name)} for name in files if name != selected
    ]
    protected += [
        {"path": str(Path(m["repository"]) / name), "sha256": value}
        for name, value in m["source_hashes"].items()
    ]
    pointers = [
        {"path": str(path / "receipt.json"), "sha256": sha(path / "receipt.json")}
        for path in scientific
    ]
    spec = {
        "repository": str(repo),
        "impact": "ENGINEERING",
        "isolation_reviewed": True,
        "isolation_reason": (
            "Pre-entry inventory/Unicode/argv only; worker never imports support repository"
        ),
        "isolation_evidence": {"path": str(isolation), "sha256": sha(isolation)},
        "allowed_files": [selected],
        "protected_files": protected,
        "scientific_parameters": m["science"],
        "resume": pointers[-1:],
        "committed_units": pointers,
        "state_roots": [str(p) for p in scientific],
        "inherited_history": {"path": str(history), "sha256": sha(history)},
        "issue_id": issue,
        "issue_definition": DEFINITIONS[issue],
        "window": m["window"],
        "commands": {
            "gate": [sys.executable, "-X", "utf8", "-B", "gate.py"],
            "validate": [sys.executable, "-X", "utf8", "-B", "validator.py"],
            "continue": command(
                manifest,
                sha(manifest),
                "_worker",
                "--kind",
                "train",
                "--label",
                label,
                "--arm",
                arm,
                "--rep",
                str(rep),
                "--target",
                "9",
            ),
        },
    }
    path = base / "revision_spec.json"
    publish(path, spec)
    return path, base / "controller"


def wait(m: dict[str, Any], spec_path: Path, root: Path) -> dict[str, Any]:
    spec = read(spec_path)
    with controller_lock(root):
        result = revision.start(spec, root)
    while result["status"] == "PENDING_AGENT":
        if time.time() >= m["window"]["network_end"]:
            raise Refused("agent-response window ended; original state preserved")
        requests = revision.pending(root)
        if requests and all((p.parent / "response.json").exists() for p in requests):
            raise Refused("inconsistent pending response state")
        # Advance only after the current actual request has a response.
        requested = sorted((root / "requests").glob("*/request.json"))
        if requested and (requested[-1].parent / "response.json").exists():
            with controller_lock(root):
                result = revision.advance(root)
        else:
            time.sleep(0.5)
    if result["status"] != "COMPLETE":
        raise Refused(f"real engineering repair did not complete: {result}")
    prior = read(Path(spec["inherited_history"]["path"]))
    history = result["history"]
    base_seconds = float(prior.get("historical_repair_seconds", 0))
    history["historical_repair_seconds"] = base_seconds
    history["historical_sources"] = prior.get("historical_sources", [])
    history["repair_seconds_total"] = base_seconds + history["repair_seconds"]
    history["time_risk_90min"] = history["repair_seconds_total"] >= 5400
    return result
