"""Explicit new-protocol CLI; historical runners are never restarted."""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "src")]

if "--execution-manifest" in sys.argv:
    import os

    index = sys.argv.index("--execution-manifest")
    os.environ["OPS_EXECUTION_MANIFEST"] = str(Path(sys.argv[index + 1]).resolve(strict=True))
    del sys.argv[index : index + 2]

from ops_reliability.common import PROTOCOL  # noqa: E402

if PROTOCOL == "OPS_RELIABILITY_02":
    from ops_reliability.entry02 import main
else:
    from ops_reliability.entry import main

if __name__ == "__main__":
    raise SystemExit(main())
