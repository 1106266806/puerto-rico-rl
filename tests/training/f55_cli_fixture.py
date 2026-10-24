"""ENGINEERING ONLY: isolated real CLI source copy and external-boundary doubles."""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from scripts.f55_context import DEADLINE, ENGINEERING, PROTOCOL, RUN_ROOT, SCOPE, T0, WORKSPACE
from scripts.f55_protocol import canonical, runtime_identity, sha, source_files


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(canonical(value))
        stream.flush()
        os.fsync(stream.fileno())


def build_case(case: str) -> tuple[Path, Path]:
    """Copy source bytes into an engineering tree; never rewrite an actual run."""
    directory = WORKSPACE / "runs/f55t/c" / uuid.uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    names = source_files()
    for name in names:
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((WORKSPACE / name).read_bytes())
    script = directory / "scripts/f55_run.py"
    text = script.read_text(encoding="utf-8")
    anchor = 'if __name__ == "__main__":\n    raise SystemExit(main())'
    injection = (
        'if __name__ == "__main__":\n'
        "    from tests.training.f55_cli_fixture import install_external_doubles\n"
        "    install_external_doubles(globals())\n"
        "    raise SystemExit(main())"
    )
    assert text.count(anchor) == 1
    text = text.replace(anchor, injection)
    if case == "original_bug":
        assert text.count('return {**value, "status": "ACCEPTED"}') == 1
        text = text.replace('return {**value, "status": "ACCEPTED"}', "return value")
    script.write_text(text, encoding="utf-8", newline="\n")
    run = directory / RUN_ROOT.relative_to(WORKSPACE)
    eng = directory / ENGINEERING.relative_to(WORKSPACE)
    # Materialize all frozen prerequisites. They remain explicitly engineering fixtures.
    paths = [
        RUN_ROOT / item
        for item in (
            "implementation_window.json",
            "input_manifest.json",
            "manifest.json",
            "runtime_context.json",
            "bootstrap_draws.npz",
            "pilot_spec.json",
            "frozen_plan.json",
            "seed_manifest.json",
            "original_checkout_guard.json",
            "protected_inventory.json",
            "v1_admission.json",
        )
    ]
    paths += [
        ENGINEERING / item
        for item in (
            "engineering_seed_scope/seed_manifest.json",
            "engineering_eval_scope/seed_manifest.json",
            "qualification_test_map.json",
            "handoff_acceptance.json",
            "quota_policy_override.json",
            "safety_policy.json",
            "repair_model.json",
            "execution_model.json",
            "planning_origin.json",
            "inherited_history_receipt.json",
            "source_binding_manifest.json",
            "spawn_entry_inventory.json",
            "spawn_preflight.json",
            "execution_preflight_inventory.json",
            "execution_preflight_result.json",
            "historical_context_registry.json",
            "historical_authority_registry.json",
            "historical_context_preflight.json",
            "final_preflight_contracts.json",
        )
    ]
    values = {
        p.relative_to(WORKSPACE).as_posix(): {"engineering_fixture_only": True} for p in paths
    }
    values[(RUN_ROOT / "implementation_window.json").relative_to(WORKSPACE).as_posix()] = dict(
        protocol=PROTOCOL,
        run_scope=SCOPE,
        window_id="0001" if case == "wrong_window" else "0003",
        started_at=T0,
        deadline_at=DEADLINE,
        engineering_fixture_only=True,
    )
    values[(ENGINEERING / "historical_context_registry.json").relative_to(WORKSPACE).as_posix()] = {
        "files": {},
        "engineering_fixture_only": True,
    }
    # Explicitly empty engineering namespaces reserve no seeds and remain parseable.
    for name in values:
        if name.endswith("seed_manifest.json"):
            values[name] = dict(namespaces={}, engineering_fixture_only=True)
    modules: dict[str, Any] = {}
    for name in names:
        path = Path(name)
        if path.suffix != ".py":
            continue
        pieces = list(path.with_suffix("").parts)
        if pieces[0] == "src":
            pieces.pop(0)
        package = pieces[-1] == "__init__"
        if package:
            pieces.pop()
        if pieces[0] not in {"scripts", "tests", "puerto_rico", "validation"}:
            continue
        key = ".".join(pieces)
        modules[key] = dict(
            path=str(directory / name), sha256=sha(directory / name), package=package
        )
    for prefix, folder in (
        ("scripts", "scripts"),
        ("tests", "tests"),
        ("puerto_rico", "src/puerto_rico"),
        ("validation", "validation"),
    ):
        modules.setdefault(prefix, dict(namespace=True, locations=[str(directory / folder)]))
    binding = dict(
        version="f52_authenticated_source_router_v1",
        managed_prefixes=["scripts", "tests", "puerto_rico", "validation"],
        current_root=str(directory),
        allowed_source_roots=[str(directory)],
        native_registration_root=str(eng / "source_bootstrap/native"),
        modules=modules,
        engineering_fixture_only=True,
    )
    values[(ENGINEERING / "source_binding_manifest.json").relative_to(WORKSPACE).as_posix()] = (
        binding
    )
    for name, value in values.items():
        write(directory / name, value)
    frozen = dict(
        protocol=PROTOCOL,
        run_scope=SCOPE,
        runtime=runtime_identity(),
        files={name: sha(directory / name) for name in names},
        artifacts={name: sha(directory / name) for name in values},
        engineering_fixture_only=True,
    )
    write(run / "source_manifest.json", frozen)
    write(
        eng / "local_source_receipt.json",
        dict(
            status="ENGINEERING_FIXTURE_ONLY",
            source_manifest_sha256=sha(run / "source_manifest.json"),
        ),
    )
    write(
        run / "validation_v1.json",
        dict(
            status="PASS",
            source_manifest_sha256=sha(run / "source_manifest.json"),
            wall_seconds=7930.686851024628,
            engineering_fixture_only=True,
        ),
    )
    write(
        run / "pilot_result.json",
        dict(
            status="PASS",
            samples=1 if case == "partial_pilot" else 196608,
            updates=96,
            wall_seconds=1e8 if case == "budget_refused" else 862,
            engineering_fixture_only=True,
        ),
    )
    write(
        run / "cal_result.json",
        dict(
            status="PASS",
            games=448,
            tasks=112,
            wall_seconds=285,
            engineering_fixture_only=True,
        ),
    )
    tables = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")
    models = ("H", "s0U", "s0R", "s1U", "s1R", "s2U", "s2R")
    tasks = []
    for table_index, table in enumerate(tables):
        for model_index, model in enumerate(models):
            for seed_index in range(4):
                index = len(tasks)
                tasks.append(dict(table_id=table, model_id=model, seed_index=seed_index))
                seconds = (2000 + 100 * table_index + 10 * model_index + seed_index) / 1000
                write(
                    run / f"cal/transactions/{index:05d}.json",
                    dict(wall_seconds=seconds, engineering_fixture_only=True),
                )
    assert len(tasks) == 112
    write(run / "cal_task_manifest.json", dict(tasks=tasks, engineering_fixture_only=True))
    write(eng / "engineering_cli_case.json", dict(case=case, engineering_fixture_only=True))
    if case == "wrong_source":
        with (directory / "scripts/f55_spec.py").open("ab") as stream:
            stream.write(b"\n# deliberate engineering SHA mismatch\n")
    return directory, run


def install_external_doubles(namespace: dict[str, Any]) -> None:
    """Only quota and network push boundaries change; parser/main/admit are untouched."""
    from scripts import f55_backup
    from scripts.f55_context import ENGINEERING as eng

    specification = json.loads((eng / "engineering_cli_case.json").read_bytes())
    if specification.get("engineering_fixture_only") is not True:
        raise ValueError("engineering-only adapter context required")
    case = specification["case"]

    def quota(stage: str, finish: float) -> dict[str, Any]:
        if case == "quota_unavailable":
            raise ValueError("ENGINEERING_DOUBLE ordinary usage unavailable")
        value = dict(
            source="ENGINEERING_DOUBLE_NOT_REAL_API",
            engineering_fixture_only=True,
            stage=stage,
            observed_at=time.time(),
        )
        write(eng / "engineering_quota_double.json", value)
        return value

    def push(purpose: str) -> dict[str, Any]:
        if case == "push_pending":
            raise OSError("ENGINEERING_DOUBLE network unavailable")
        write(
            eng / "engineering_push_double.json",
            dict(purpose=purpose, engineering_fixture_only=True, network_used=False),
        )
        return dict(status="ENGINEERING_DOUBLE_NOT_REAL_PUSH")

    namespace["quota_gate"] = quota
    f55_backup.push = push


def execute_case(directory: Path, label: str) -> tuple[dict[str, Any], str]:
    """Actually run __main__; a genuine read-only Git locator supports asset discovery."""
    from scripts.f55_native import run_command

    environment = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("F55_", "VALIDATION_", "F42_", "F53_", "F54_"))
    }
    environment.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join((str(directory), str(directory / "src"))),
    )
    if label.startswith("expired"):
        environment["F55_PHASE_FINISH"] = str(time.time() - 1)
    command_label = "cli_" + label + "_" + uuid.uuid4().hex
    locator = directory / ".git"
    if locator.exists() or not directory.resolve().is_relative_to(
        (WORKSPACE / "runs/f55t/c").resolve()
    ):
        raise ValueError("isolated engineering Git locator boundary differs")
    raw = (WORKSPACE / ".git").read_bytes()
    ledger = directory / "engineering_git_locator.json"
    if not ledger.exists():
        write(
            ledger,
            dict(
                engineering_fixture_only=True,
                origin=str(WORKSPACE / ".git"),
                source_sha256=sha(WORKSPACE / ".git"),
                purpose="READ_ONLY_ASSET_DISCOVERY",
            ),
        )
    with locator.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        try:
            run_command(
                [sys.executable, "-B", str(directory / "scripts/f55_run.py"), "admit"],
                command_label,
                time.time() + 90,
                environment,
            )
        except RuntimeError as error:
            if "ordinary command failure" not in str(error):
                raise
    finally:
        # Remove only this exact ephemeral pointer, after native child/Job closure.
        if locator.read_bytes() != raw:
            raise ValueError("engineering Git locator changed")
        locator.unlink()
    command = ENGINEERING / "commands" / command_label
    return (
        json.loads((command / "exit.json").read_bytes()),
        (command / "output.log").read_text(encoding="utf-8"),
    )
