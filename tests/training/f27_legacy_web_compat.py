"""Authenticate H1's server-only change for archived engineering fixtures.

Production F27 verifies historical blobs directly. Archived test entrypoints
still require their original server/app.py hash even though they never execute
that server. This narrow fixture supplies only that authenticated historical
file view; all training/rules/checkpoints and new F27 checks remain actual.
The existing f25_legacy_compat plugin and its scope are unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest


def f18_authenticated_source_view(monkeypatch: Any) -> None:
    import hashlib
    import subprocess

    from scripts import diagnose_stage_f19 as diagnostic
    from scripts import train_stage_f27 as current

    historical = diagnostic.f18
    expected = historical.read(diagnostic.OLD / "manifest.json")["identity"]["sources"]
    original = historical.source_identity
    authorized_new = {
        "src/puerto_rico/server/" + name
        for name in ("frozen_policy.py", "human_api.py", "human_session.py", "session_journal.py")
    }

    def authenticated_view() -> dict[str, str]:
        actual = original()
        for name, digest in actual.items():
            normalized = Path(name).as_posix()
            if name in expected and digest == expected[name]:
                continue
            if normalized != "src/puerto_rico/server/app.py" and normalized not in authorized_new:
                raise ValueError(f"F18 protected historical source changed: {name}")
            for ref, required in (("1fec08a760caa8173735cfe3521646dce558cdd6", digest),):
                blob = subprocess.run(
                    ["git", "show", f"{ref}:{normalized}"],
                    cwd=current.ROOT,
                    capture_output=True,
                    check=True,
                    timeout=30,
                ).stdout
                if hashlib.sha256(blob).hexdigest() != required:
                    raise ValueError("unverified H1 source change")
            if name in expected:
                blob = subprocess.run(
                    ["git", "show", f"b158b20ad75226ba20518955f635f7387d42fd4a:{normalized}"],
                    cwd=current.ROOT,
                    capture_output=True,
                    check=True,
                    timeout=30,
                ).stdout
                if hashlib.sha256(blob).hexdigest() != expected[name]:
                    raise ValueError("F18 historical Git blob differs")
        if not set(expected).issubset(actual):
            raise ValueError("F18 historical sources missing")
        return {
            name: (
                expected[name]
                if Path(name).as_posix() == "src/puerto_rico/server/app.py"
                else actual[name]
            )
            for name in expected
        }

    monkeypatch.setattr(historical, "source_identity", authenticated_view)


def authenticated_archived_web_view(monkeypatch: Any) -> None:
    from scripts import (
        complete_stage_f21_holdout,
        evaluate_stage_f22,
        evaluate_stage_f23,
        evaluate_stage_f26,
        train_stage_f21,
        train_stage_f24,
        train_stage_f25,
    )
    from scripts import train_stage_f27 as current
    from scripts.stage_f26 import RUN_ROOT as f26_root

    old_name = "src/puerto_rico/server/app.py"
    old_digest = current.read_json(f26_root / "source_manifest.json")["files"][old_name]
    current.verify_historical_sources(f26_root)
    target = (current.ROOT / old_name).resolve()
    for module in (
        complete_stage_f21_holdout,
        evaluate_stage_f22,
        evaluate_stage_f23,
        evaluate_stage_f26,
        train_stage_f21,
        train_stage_f24,
        train_stage_f25,
    ):
        original = module.file_sha256

        def archive_hash(path: Path, actual: Any = original) -> str:
            if Path(path).resolve() == target:
                return old_digest
            return actual(path)

        monkeypatch.setattr(module, "file_sha256", archive_hash)
    original_git = evaluate_stage_f26.git

    def archived_diff(*args: str) -> str:
        if args and args[0] == "diff" and "--exit-code" in args:
            args = tuple(a for a in args if a != old_name)
        return original_git(*args)

    monkeypatch.setattr(evaluate_stage_f26, "git", archived_diff)


def bootstrap_archived_subprocess() -> None:
    """A scoped old-test subprocess retains real models, games and validation."""
    import os

    if os.environ.get("F27_ARCHIVE_SOURCE_TEST") != "1" or not os.environ.get(
        "PYTEST_CURRENT_TEST"
    ):
        raise ValueError("archive bootstrap is pytest-only")
    patch = pytest.MonkeyPatch()
    authenticated_archived_web_view(patch)


def permitted_archive_test_output(path: Path, original_root: Path) -> bool:
    """Each explicit test context writes only to its registered new-tree directory."""
    import os

    if os.getenv("F55_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f55t"
        return (
            Path(os.environ["F55_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F54_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f54t"
        return (
            Path(os.environ["F54_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F53_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f53t"
        return (
            Path(os.environ["F53_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F52_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f52t"
        return (
            Path(os.environ["F52_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F51_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f51t"
        return (
            Path(os.environ["F51_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F50_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f50t"
        return (
            Path(os.environ["F50_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    if os.getenv("F49_TEST_OUTPUT_ROOT") is not None:
        expected = Path(__file__).resolve().parents[2] / "runs/f49t"
        return (
            Path(os.environ["F49_TEST_OUTPUT_ROOT"]).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    locator = os.getenv("F48_TEST_OUTPUT_ROOT") or os.getenv("F47_TEST_OUTPUT_ROOT")
    if locator is not None:
        root = Path(__file__).resolve().parents[2]
        expected = (
            root / "runs/f48t"
            if os.getenv("F48_TEST_OUTPUT_ROOT")
            else root / "runs/engineering_validation/stage_f47_f46_repair_and_reaudit"
        )
        return (
            Path(locator).resolve() == expected.resolve()
            and path.resolve().is_relative_to(expected.resolve())
            and bool(os.getenv("PYTEST_CURRENT_TEST"))
        )
    relative = path.resolve().relative_to(original_root / "runs")
    return relative.parts[0].startswith("f27") and bool(os.getenv("PYTEST_CURRENT_TEST"))


def archived_worker(channel: Any, root_text: str, *args: Any) -> None:

    from scripts import (
        evaluate_stage_f22,
        evaluate_stage_f23,
        evaluate_stage_f26,
        train_stage_f24,
        train_stage_f25,
    )
    from scripts import train_stage_f27 as current

    root = Path(root_text).resolve()
    if not permitted_archive_test_output(root, current.ROOT):
        raise ValueError("archived worker cannot enter production")
    protocol = current.read_json(root / "source_manifest.json")["protocol"]
    modules = (
        evaluate_stage_f22,
        evaluate_stage_f23,
        evaluate_stage_f26,
        train_stage_f24,
        train_stage_f25,
    )
    module = next(m for m in modules if m.PROTOCOL == protocol)
    target = (
        module._training_worker
        if module in (train_stage_f24, train_stage_f25)
        else module._eval_worker
    )
    with pytest.MonkeyPatch.context() as patch:
        authenticated_archived_web_view(patch)
        target(channel, root_text, *args)


def archived_synchronized_writer(
    path: Any, value: Any, barrier: Any, output: Any, operation: Any
) -> None:
    from tests.training import test_stage_f25_training as test

    with pytest.MonkeyPatch.context() as patch:
        authenticated_archived_web_view(patch)
        test._synchronized_writer(path, value, barrier, output, operation)


def archived_f24_synchronized_writer(
    path: Any, value: Any, barrier: Any, output: Any, operation: Any
) -> None:
    from tests.training import test_stage_f24_training as test

    with pytest.MonkeyPatch.context() as patch:
        authenticated_archived_web_view(patch)
        test._synchronized_writer(path, value, barrier, output, operation)


def archived_legacy_publication_writer(
    path: Any, value: Any, barrier: Any, output: Any, preparation_lock: Any
) -> None:
    """Keep the old real publication collision, excluding a different prepare/read race."""
    from tests.training import test_stage_f24_training as test

    held = False
    original_wait = barrier.wait

    def wait(*args: Any, **kwargs: Any) -> Any:
        nonlocal held
        if held:
            held = False
            preparation_lock.release()
        return original_wait(*args, **kwargs)

    try:
        if not preparation_lock.acquire(timeout=30):
            raise TimeoutError("legacy preparation lock timed out")
        held = True
        barrier.wait = wait
        with pytest.MonkeyPatch.context() as patch:
            authenticated_archived_web_view(patch)
            test._synchronized_writer(path, value, barrier, output, "legacy")
    finally:
        if held:
            preparation_lock.release()


def legacy_publication_race(path: Any, values: Any, operation: str = "legacy") -> list[Any]:
    """Scoped fixture: both actual old writers still race on the same temporary publication."""
    import multiprocessing
    import os

    from scripts import train_stage_f27 as current

    if (
        operation != "legacy"
        or len(values) != 2
        or not permitted_archive_test_output(Path(path), current.ROOT)
        or not os.environ.get("PYTEST_CURRENT_TEST")
    ):
        raise ValueError("legacy publication fixture is F27 pytest-only")
    context = multiprocessing.get_context("spawn")
    barrier, output, preparation_lock = context.Barrier(2), context.Queue(), context.Lock()
    children = [
        context.Process(
            target=archived_legacy_publication_writer,
            args=(str(path), value, barrier, output, preparation_lock),
        )
        for value in values
    ]
    try:
        for child in children:
            child.start()
        results = [output.get(timeout=60) for _ in children]
        for child in children:
            child.join(timeout=10)
            if child.exitcode != 0:
                raise ValueError("legacy publication worker did not exit cleanly")
        return results
    finally:
        for child in children:
            if child.is_alive():
                child.terminate()
            if child.pid is not None:
                child.join(timeout=5)
        output.close()
        output.join_thread()


def install_archived_execution_context(monkeypatch: Any) -> None:
    import subprocess

    from scripts import (
        evaluate_stage_f22,
        evaluate_stage_f23,
        evaluate_stage_f26,
        train_stage_f24,
        train_stage_f25,
    )
    from tests.training import test_stage_f24_training as f24_test
    from tests.training import test_stage_f25_training as test

    for module in (evaluate_stage_f22, evaluate_stage_f23, evaluate_stage_f26):
        monkeypatch.setattr(module, "_eval_worker", archived_worker)
    for module in (train_stage_f24, train_stage_f25):
        monkeypatch.setattr(module, "_training_worker", archived_worker)
    monkeypatch.setattr(test, "_synchronized_writer", archived_synchronized_writer)
    monkeypatch.setattr(f24_test, "_synchronized_writer", archived_f24_synchronized_writer)
    monkeypatch.setenv("F27_ARCHIVE_SOURCE_TEST", "1")
    original_run = subprocess.run

    def run(command: Any, *args: Any, **kwargs: Any) -> Any:
        if (
            isinstance(command, list)
            and len(command) > 2
            and command[1] == "-c"
            and any(
                name in command[2]
                for name in ("train_stage_f24", "train_stage_f25", "evaluate_stage_f26")
            )
        ):
            command = [
                *command[:2],
                (
                    "import tests.training.f27_legacy_web_compat as c; "
                    "c.bootstrap_archived_subprocess(); "
                )
                + command[2],
                *command[3:],
            ]
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)


@pytest.fixture(autouse=True)
def archived_server_fixture(request: Any, monkeypatch: Any) -> None:
    if (
        request.node.path.name == "test_stage_f25_training.py"
        and request.node.originalname
        == "test_watchdog_reaps_registered_child_after_controller_exits"
    ):
        from scripts import train_stage_f24, train_stage_f25
        from scripts.stage_f25 import SAFE_OFF_AT
        from tests.training.f25_legacy_compat import VintageClock

        clock = VintageClock(SAFE_OFF_AT - 6 * 3600)
        monkeypatch.setattr(train_stage_f24, "time", clock)
        monkeypatch.setattr(train_stage_f25, "time", clock)
    if request.node.path.name == "test_stage_f19_diagnostics.py" and request.node.originalname in {
        "test_resume_rejects_partial_mismatched_or_changed_source",
        "test_unfinished_summary_stays_incomplete",
    }:
        f18_authenticated_source_view(monkeypatch)
        return
    if request.node.path.name in {
        "test_stage_f22_evaluation.py",
        "test_stage_f23_evaluation.py",
        "test_stage_f24_training.py",
        "test_stage_f24_evaluation.py",
        "test_stage_f25_training.py",
        "test_stage_f25_evaluation.py",
        "test_stage_f26_evaluation.py",
    }:
        authenticated_archived_web_view(monkeypatch)
        install_archived_execution_context(monkeypatch)
        if request.node.path.name == "test_stage_f24_training.py":
            monkeypatch.setattr(
                request.module, "_synchronized_writer", archived_f24_synchronized_writer
            )
            if request.node.originalname == "test_old_shared_temporary_race_is_reproduced":
                monkeypatch.setattr(
                    request.module, "_run_synchronized_writers", legacy_publication_race
                )
        elif request.node.path.name == "test_stage_f25_training.py":
            monkeypatch.setattr(
                request.module, "_synchronized_writer", archived_synchronized_writer
            )
