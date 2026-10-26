"""Explicit new-protocol CLI; historical runners are never restarted."""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "src")]

from ops_reliability.entry import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
