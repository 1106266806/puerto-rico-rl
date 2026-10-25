"""Reproduce the actual long-Chinese-path failure and exercise the fixed native Job."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts.night_process import run_tree
from scripts.training_runtime_safety import _publication_path

from f55_night_preparation.audit import OUTPUT, ROOT


def original() -> Any:
    path = OUTPUT / "component_original/night_process.py"
    spec = importlib.util.spec_from_file_location("preserved_original_night_process", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("target_length", [250, 255])
def test_original_long_evidence_directory_reproduces_206_before_dispatch(
    tmp_path: Path, target_length: int
) -> None:
    # The production commands parent already exists; the failing child is250-255 chars.
    assert len(str(tmp_path)) < target_length - 1
    target = tmp_path / ("a" * (target_length - len(str(tmp_path)) - 1))
    assert len(str(target)) == target_length
    with pytest.raises(OSError) as caught:
        original().run_tree(
            [sys.executable, "-B", "-c", "raise AssertionError('must not start')"],
            ROOT,
            target,
            time.time() + 30,
        )
    assert caught.value.winerror == 206
    assert not _publication_path(target / "launch.json").exists()


@pytest.mark.parametrize("extra", [130, 170])
def test_fixed_long_evidence_path_runs_real_child_and_preserves_original_path_identity(
    tmp_path: Path, extra: int
) -> None:
    target = tmp_path / ("中文_" + "a" * extra) / "command"
    assert len(str(target)) > 260
    assert (
        run_tree(
            [sys.executable, "-B", "-c", "print('REAL_LONG_PATH_CHILD')"],
            ROOT,
            target,
            time.time() + 30,
        )
        == 0
    )
    io = _publication_path(target)
    assert (io / "stdout.log").read_text().strip() == "REAL_LONG_PATH_CHILD"
    launch = json.loads((io / "launch.json").read_bytes())
    assert type(launch["created_ticks"]) is int
    assert launch["deadline"] > time.time()
    assert json.loads((io / "closed.json").read_bytes())["all_job_processes_exited"]


def test_original_receipt_writer_reproduces_206_in_existing_long_parent(tmp_path: Path) -> None:
    parent = tmp_path / ("a" * (255 - len(str(tmp_path)) - 1))
    _publication_path(parent).mkdir()
    path = OUTPUT / "component_original/night_rehearsal_worker.py"
    spec = importlib.util.spec_from_file_location("original_receipt_writer", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with pytest.raises(OSError) as caught:
        module.write(parent / "receipt.json", {"value": 1})
    assert caught.value.winerror == 206


def test_fixed_long_receipt_is_exclusive_and_supervisor_reads_and_hashes_it(
    tmp_path: Path,
) -> None:
    import hashlib

    from scripts.night_recovery import digest, read
    from scripts.night_rehearsal_worker import write

    parent = tmp_path / ("a" * (255 - len(str(tmp_path)) - 1))
    _publication_path(parent).mkdir()
    path = parent / "receipt.json"
    write(path, {"value": 1})
    raw = _publication_path(path).read_bytes()
    assert read(path) == {"value": 1}
    assert digest(path) == hashlib.sha256(raw).hexdigest()
    with pytest.raises(FileExistsError):
        write(path, {"value": 2})
    assert _publication_path(path).read_bytes() == raw
