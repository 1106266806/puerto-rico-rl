"""Require new-tree test functions and preserve the complete original coverage."""

import os
from pathlib import Path
from typing import Any


def pytest_collection_finish(session: Any) -> None:
    root = Path(__file__).resolve().parents[2]
    for item in session.items:
        source = Path(item.obj.__code__.co_filename).resolve()
        if not source.is_relative_to(root / "tests"):
            raise AssertionError(f"test executed from historical tree: {item.nodeid}: {source}")
    if os.getenv("F47_RECORD_COLLECTION") == "1":
        from scripts.f47_testmap import record_collection

        record_collection([item.nodeid for item in session.items])
