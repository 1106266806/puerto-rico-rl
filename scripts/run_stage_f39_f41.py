"""Authorized F36--F38 status, preflight, all, pause, and delivery entrypoint."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from scripts.train_stage_f40 import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
