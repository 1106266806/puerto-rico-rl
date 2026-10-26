"""Fail-closed native registration for Python children of this experiment only."""

from __future__ import annotations

import os
import sys

readonly = (
    len(sys.argv) > 1
    and sys.argv[1] in {"status", "verify"}
    and os.path.abspath(sys.argv[0])
    == os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "ops_reliability.py")
    )
)

if os.environ.get("OPS_REGISTER_ROOT") and not readonly:
    try:
        from pathlib import Path

        from ops_reliability.common import EVIDENCE, register

        if Path(os.environ["OPS_REGISTER_ROOT"]).resolve() != EVIDENCE.resolve():
            raise ValueError("foreign OPS bootstrap registry")
        register("python_bootstrap")
        main_name = Path(sys.argv[0]).name
        if (main_name == "hook.py" and (Path.cwd() / "ops_control.json").exists()) or (
            main_name == "ops_reliability.py"
            and len(sys.argv) > 1
            and sys.argv[1] in {"observer", "driver"}
        ):
            from ops_reliability.initialization import arm

            arm()
    except BaseException as error:
        sys.stderr.write(f"OPS native bootstrap failed: {error!r}\n")
        sys.stderr.flush()
        os._exit(126)
