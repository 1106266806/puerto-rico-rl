"""Session storage remains durable and private beyond Windows MAX_PATH."""

from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from puerto_rico.server import session_journal as journal
from puerto_rico.server.app import create_app
from puerto_rico.server.filesystem import io_path, windows_path
from puerto_rico.server.frozen_policy import FrozenPolicyProvider, file_hash
from puerto_rico.server.human_session import HumanSessionStore


def deep_root(base: Path, length: int = 310) -> Path:
    result = base.resolve()
    while len(str(result)) + 81 < length:
        result /= "long_" + "x" * 74
    result /= "z" * max(1, length - len(str(result)) - 1)
    io_path(result).mkdir(parents=True, exist_ok=True)
    return result


def test_windows_normalization_and_unc() -> None:
    assert windows_path(r"C:\a\..\b") == "\\\\?\\C:\\b"
    assert windows_path("\\\\server\\share\\a\\..\\b") == "\\\\?\\UNC\\server\\share\\b"
    extended = "\\\\?\\C:\\a"
    assert windows_path(extended) == extended
    assert windows_path(windows_path("relative/../session")) == windows_path("session")
    with pytest.raises(ValueError, match="device"):
        windows_path("\\\\.\\PhysicalDrive0")


def test_non_windows_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    import puerto_rico.server.filesystem as filesystem

    original = Path("relative/session")
    # Replace the module's OS view, not global os.name (which affects pathlib).
    from types import SimpleNamespace

    monkeypatch.setattr(filesystem, "os", SimpleNamespace(name="posix"))
    assert filesystem.io_path(original) is original


@pytest.mark.skipif(os.name != "nt", reason="Windows path boundary")
@pytest.mark.parametrize("length", [259, 260, 262, 380])
def test_real_boundary_publication(tmp_path: Path, length: int) -> None:
    # write_once adds a dot, 32-character UUID and .tmp to the target name.
    target_name = "value.json"
    root = deep_root(tmp_path, length - len(target_name) - 39)
    target = root / target_name
    temporary_length = len(str(target.with_name("." + target.name + "." + "a" * 32 + ".tmp")))
    assert temporary_length == length
    journal.write_once(target, {"text": "中文"})
    assert journal.read_verified(target) == {"text": "中文"}
    journal.write_once(io_path(target), {"text": "中文"})
    with pytest.raises(ValueError, match="differs"):
        journal.write_once(target, {"text": "different"})
    assert sorted(p.name for p in io_path(root).iterdir()) == [target_name]


def test_chinese_relative_and_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    target = Path("中文") / ".." / "会话" / "record.json"
    journal.write_once(target, {"ok": True})
    assert journal.read_verified(target) == {"ok": True}
    assert io_path(io_path(target)) == io_path(target)
    assert HumanSessionStore(target.parent).root == io_path(target.parent)


def test_concurrent_immutable_publication(tmp_path: Path) -> None:
    target = deep_root(tmp_path) / "record.json"
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: journal.write_once(target, {"a": 1}), range(12)))
    assert journal.read_verified(target) == {"a": 1}

    def attempt(value: int) -> bool:
        try:
            journal.write_once(target, {"a": value})
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(attempt, [1, 2])) == [True, False]


@pytest.mark.parametrize("operation", ["write", "fsync", "readback", "publish"])
def test_fault_never_publishes_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    target = tmp_path / "record.json"

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise OSError("injected " + operation)

    # Restore shared IO before pytest emits its call report and fsyncs evidence.
    with monkeypatch.context() as patch:
        if operation == "fsync":
            patch.setattr(journal.os, "fsync", fail)
        elif operation == "publish":
            patch.setattr(journal.os, "link", fail)
        elif operation == "readback":
            patch.setattr(journal, "read_verified", fail)
        else:
            original = Path.open

            class Partial:
                def __init__(self, stream: Any):
                    self.stream = stream

                def __enter__(self) -> Any:
                    return self

                def __exit__(self, *args: Any) -> None:
                    self.stream.close()

                def write(self, data: bytes) -> None:
                    self.stream.write(data[:7])
                    self.stream.flush()
                    raise OSError("injected write")

            def partial(path: Path, *args: Any, **kwargs: Any) -> Any:
                stream = original(path, *args, **kwargs)
                return Partial(stream) if args and args[0] == "xb" else stream

            patch.setattr(Path, "open", partial)
        with pytest.raises(OSError, match="injected") as error:
            journal.write_once(target, {"a": 1})
    assert any("operation=" in note for note in error.value.__notes__)
    assert not target.exists()
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("primary", [False, True])
def test_cleanup_keeps_first_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, primary: bool
) -> None:
    first = OSError("publication failed")

    def publish(*args: Any) -> None:
        raise first

    def cleanup(*args: Any, **kwargs: Any) -> None:
        raise PermissionError("cleanup denied")

    with monkeypatch.context() as patch:
        if primary:
            patch.setattr(journal.os, "link", publish)
        patch.setattr(Path, "unlink", cleanup)
        with pytest.raises(OSError) as error:
            journal.write_once(tmp_path / "record.json", {"a": 1})
    if primary:
        assert error.value is first
        assert any("cleanup also failed" in note for note in first.__notes__)
    else:
        assert isinstance(error.value, PermissionError)


def test_503_logs_chain_without_public_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    store = HumanSessionStore(tmp_path)
    private = str(tmp_path / "private_model")

    def fail(*args: Any, **kwargs: Any) -> Any:
        try:
            raise FileNotFoundError(private)
        except FileNotFoundError as exc:
            raise OSError("session persistence") from exc

    monkeypatch.setattr(store, "create", fail)
    with caplog.at_level(logging.ERROR, logger="puerto_rico.server.human_api"):
        response = TestClient(create_app(human_store=store)).post("/api/human-games", json={})
    assert response.status_code == 503
    assert private not in response.text
    assert "correlation=" in caplog.text and "operation=create" in caplog.text
    assert "FileNotFoundError" in caplog.text and private in caplog.text


@pytest.mark.parametrize("model_id", ["F21", "F32_s0U"])
def test_deep_real_model_full_game_restore_and_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model_id: str
) -> None:
    from tests.integration import test_h_frozen_selection as h_tests
    from tests.integration import test_human_policy_session as f21_tests

    provider = FrozenPolicyProvider() if model_id == "F21" else FrozenPolicyProvider(model_id)
    provider.get()
    before = provider.identity()
    root = deep_root(tmp_path)
    if model_id == "F21":
        f21_tests.test_real_model_api_full_game_and_semantic_replay(root, provider, monkeypatch)
    else:
        h_tests.test_h_model_api_full_game_and_semantic_replay(root, provider, monkeypatch)
    assert provider.identity() == before
    # Every completed session is independently re-entered by a fresh interpreter.
    import json
    import subprocess
    import sys

    store = HumanSessionStore(root, provider)
    for directory in io_path(root).iterdir():
        if not directory.is_dir():
            continue
        session = store.get(directory.name)
        assert session.env.done
        expected = session.fingerprint()
        code = (
            "import json,sys;from pathlib import Path;"
            "from puerto_rico.server.human_session import HumanSessionStore;"
            "print(json.dumps(HumanSessionStore(Path(sys.argv[1]))"
            ".get(sys.argv[2]).fingerprint()))"
        )
        result = subprocess.run(
            [sys.executable, "-c", code, str(root), directory.name],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == expected
    from puerto_rico.server.frozen_policy import CHECKPOINT, CHECKPOINT_SHA256

    if model_id == "F21":
        assert file_hash(CHECKPOINT) == CHECKPOINT_SHA256


def test_deep_annotation_and_duplicate_requests(tmp_path: Path) -> None:
    from tests.integration import test_human_policy_session as original

    provider = FrozenPolicyProvider()
    provider.get()
    original.test_duplicate_stale_illegal_requests_and_annotations(deep_root(tmp_path), provider)


def test_competing_different_content_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Barrier

    target = deep_root(tmp_path) / "race.json"
    barrier = Barrier(2)
    original = journal.os.link

    def synchronized(source: Path, destination: Path) -> None:
        barrier.wait(timeout=10)
        original(source, destination)

    def attempt(value: int) -> tuple[int, bool]:
        try:
            journal.write_once(target, {"winner": value})
            return value, True
        except ValueError:
            return value, False

    with monkeypatch.context() as patch:
        patch.setattr(journal.os, "link", synchronized)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [0, 1]))
    winners = [value for value, passed in results if passed]
    assert len(winners) == 1
    assert journal.read_verified(target) == {"winner": winners[0]}
