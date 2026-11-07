"""Versioned current-source component acceptance, leaving old receipts immutable."""

# ruff: noqa: E402
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, sha

from scripts import critic_ops as ops

NAME = "control/component_acceptance_v2.json"


def qualify():
    temporary = (ops.CONTROL.parent / ("critic_component_" + uuid.uuid4().hex)).resolve()
    if not temporary.is_relative_to(ROOT.resolve()) or temporary.exists():
        raise ValueError("unsafe test temp")
    names = [
        "tests/training/" + name
        for name in (
            "test_critic_separation.py",
            "test_critic_statistics.py",
            "test_objective_refinement.py",
            "test_p2_transaction_identity.py",
            "test_p2_native_population.py",
            "test_training_runtime_safety.py",
        )
    ]
    command = [
        str(ops.PYTHON),
        "-m",
        "pytest",
        *names,
        "--basetemp",
        str(temporary),
        "-q",
        "--tb=short",
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )
    ops.put(
        "control/component_v2_executions/" + uuid.uuid4().hex + ".json",
        dict(
            command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr
        ),
    )
    if result.returncode:
        raise RuntimeError("current-source component qualification failed")
    paths = list((ROOT / "scripts").glob("critic*.py")) + list(
        (ROOT / "src/puerto_rico/rl").glob("critic*.py")
    )
    paths += [ROOT / name for name in names]
    paths += [
        ROOT / "docs/critic-separation-protocol.md",
        ROOT / "prompts/prompt168_CRITIC_SEPARATION_IMPLEMENTATION.md",
    ]
    ops.put(
        NAME,
        dict(
            status="PASS",
            command=command,
            exit_code=result.returncode,
            old_receipt_preserved="control/component_acceptance.json",
            files=[dict(path=p.relative_to(ROOT).as_posix(), sha256=sha(p)) for p in sorted(paths)],
        ),
    )


def validate(digest):
    checked(ops.PRIMARY / NAME, digest)
    checked(ops.BACKUP / NAME, digest)
    receipt = ops.get(NAME)
    if receipt["status"] != "PASS" or receipt["exit_code"]:
        raise ValueError("current component acceptance missing")
    for row in receipt["files"]:
        checked(ROOT / row["path"], row["sha256"])
    from scripts.critic_night import _night, inspect

    inspect(False)
    _night.response(
        status="PASS",
        checks=dict(
            regression=True,
            full_required_checks=True,
            scientific_semantics_unchanged=True,
            repair_outside_frozen_dependencies=True,
            scientific_state_unchanged=True,
        ),
    )


if __name__ == "__main__":
    {"qualify": qualify, "validate": lambda: validate(sys.argv[2])}[sys.argv[1]]()
