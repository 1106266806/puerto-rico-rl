"""Build a no-training Git-inventory failure for actual main-chat Sol qualification."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import publish, sha
from experiment_ops.native import run

GATE = """import pathlib, subprocess
root=pathlib.Path.cwd()
names=subprocess.check_output(["git","ls-files","--cached","--others","--exclude-standard","-z"]).split(b"\\0")
for raw in filter(None,names):
    name=raw.decode("utf8")
    if not (root/name).is_file():
        raise RuntimeError("missing/nonregular source: "+name)
required={"science.py","validator.py","continue_fixture.py",".gitignore"}
assert required <= {n.decode("utf8") for n in filter(None,names)}, "required dependency hidden"
"""

VALIDATOR = """import pathlib,subprocess,sys
subprocess.run([sys.executable,"-B","gate.py"],check=True)
for name in ["science.py","validator.py","continue_fixture.py","gate.py"]:
    result=subprocess.run(["git","check-ignore","-q",name])
    assert result.returncode==1, "scientific dependency hidden"
assert pathlib.Path("science.py").read_bytes()==b"FROZEN_OPAQUE_SCIENCE = 17\\n"
"""

CONTINUE = """import json,pathlib
root=pathlib.Path.cwd()
state=json.loads((root.parent/"state/resume.json").read_bytes())
assert state["cursor"]==4 and state["committed_units"]==[1,2,3,4]
target=root.parent/"continued.json"
assert not target.exists(), "committed continuation must not run twice"
target.write_text(json.dumps({"cursor":8,"inherited":[1,2,3,4],"new_dummy_units":[5,6,7,8],
    "new_scientific_updates":0,"new_scientific_games":0}),encoding="utf8")
"""


def prepare(
    directory: Path, window: dict[str, float], inherited: dict[str, Any] | None = None
) -> tuple[Path, dict[str, Any]]:
    """No seed/model/optimizer; only four committed opaque counters and Git metadata."""
    repository = directory / "repo"
    repository.mkdir(parents=True, exist_ok=False)
    (repository / ".gitignore").write_bytes(b"runs/\n")
    (repository / "gate.py").write_text(GATE, encoding="utf8")
    (repository / "validator.py").write_text(VALIDATOR, encoding="utf8")
    (repository / "continue_fixture.py").write_text(CONTINUE, encoding="utf8")
    (repository / "science.py").write_bytes(b"FROZEN_OPAQUE_SCIENCE = 17\n")
    logs = directory / "preparation"
    for cwd, argv in [
        (repository, ["git", "init", "-b", "codex/engineering-fixture"]),
        (repository, ["git", "config", "user.name", "Engineering Fixture"]),
        (repository, ["git", "config", "user.email", "fixture@example.invalid"]),
        (repository, ["git", "config", "core.autocrlf", "false"]),
        (
            repository,
            [
                "git",
                "add",
                "--",
                ".gitignore",
                "gate.py",
                "validator.py",
                "science.py",
                "continue_fixture.py",
            ],
        ),
        (repository, ["git", "commit", "-m", "test: freeze no-training inventory fixture"]),
    ]:
        result = run(argv, cwd, logs, window["compute_end"], 30)
        if result["exit_code"] != 0:
            raise RuntimeError(result)
    for name in ("rehearsal01", "rehearsal02"):
        path = repository / name
        path.mkdir()
        result = run(["git", "init"], path, logs, window["compute_end"], 30)
        if result["exit_code"] != 0:
            raise RuntimeError(result)
        (path / "qualification.txt").write_text("isolated fixture", encoding="utf8")
    resume = directory / "state/resume.json"
    publish(resume, {"cursor": 4, "committed_units": [1, 2, 3, 4], "opaque_rng": [9, 17]})
    prior = directory / "inherited_history.json"
    publish(
        prior,
        inherited
        or {
            "attempts_by_issue": {"control_inventory_namespace": 2, "other_root": 9},
            "definitions": {
                "control_inventory_namespace": "nested qualification repository inventory",
                "other_root": "distinct historical root",
            },
            "repair_intervals": [[1, 11], [5, 15]],
        },
    )
    isolation = directory / "isolation.json"
    publish(
        isolation,
        {
            "status": "PASS",
            "scope": "NO_TRAINING_FIXTURE",
            "reason": (
                "Only .gitignore may change; executables and opaque state pinned; "
                "original gate rejects hidden required files."
            ),
        },
    )
    protected = [
        {"path": str(repository / name), "sha256": sha(repository / name)}
        for name in ("gate.py", "validator.py", "continue_fixture.py", "science.py")
    ]
    for source in (Path(__file__).resolve().parents[2] / "experiment_ops").glob("*.py"):
        protected.append({"path": str(source), "sha256": sha(source)})
    pointer = {"path": str(resume), "sha256": sha(resume)}
    spec = {
        "repository": str(repository),
        "impact": "ENGINEERING",
        "isolation_reviewed": True,
        "isolation_reason": "Git inventory only; original validators and opaque state pinned",
        "isolation_evidence": {"path": str(isolation), "sha256": sha(isolation)},
        "allowed_files": [".gitignore"],
        "protected_files": protected,
        "scientific_parameters": {"training": False, "samples": 0, "games": 0},
        "resume": [pointer],
        "committed_units": [pointer],
        "state_roots": [str(resume.parent)],
        "inherited_history": {"path": str(prior), "sha256": sha(prior)},
        "issue_id": "control_inventory_namespace",
        "issue_definition": "nested qualification repository inventory",
        "window": window,
        "commands": {
            "gate": [sys.executable, "-X", "utf8", "-B", "gate.py"],
            "validate": [sys.executable, "-X", "utf8", "-B", "validator.py"],
            "continue": [sys.executable, "-X", "utf8", "-B", "continue_fixture.py"],
        },
    }
    path = directory / "revision_spec.json"
    publish(path, spec)
    return path, spec
